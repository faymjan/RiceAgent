"""Run the disposable Page-aware RAG 50-PDF engineering pilot.

The runner is deliberately bounded:

* it reads the existing corpus audit CSV files and the original PDFs;
* it writes reports only below an explicitly supplied ``.runtime`` directory;
* it uses a temporary SQLite database and temporary knowledge storage;
* it never writes PostgreSQL or Milvus and never calls a live LLM;
* it never serializes private absolute source paths.

Selection is deterministic.  Duplicate SHA-256 groups first choose a stable
technical-topic representative and then the lexicographically smallest
relative physical path in that topic.  Each topic/page stratum is
then ordered by SHA-256(``20260811|<pdf sha256>``), with deterministic same-
stratum replacement when a file fails the final existence/hash/native-text/
50-MiB gate.

This is an ENGINEERING_EVAL, not a final thesis dataset or an agronomic
accuracy evaluation.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib
import inspect
import json
import math
import re
import sys
import tempfile
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

import fitz
from sqlalchemy import func, select
from starlette.datastructures import Headers, UploadFile


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.db import session as db_session  # noqa: E402
from app.db.models import (  # noqa: E402
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgeIngestionTask,
    KnowledgePage,
    Organization,
    User,
)
from app.schemas.knowledge import KnowledgeSearchRequest  # noqa: E402
from app.services import knowledge_service  # noqa: E402


PILOT_ID = "PAGE_AWARE_RAG_PILOT_20260811"
PILOT_ORG_ID = "pa"
PILOT_USER_ID = "pa_admin"
SELECTION_SEED = "20260811"
TRACEABILITY_STATUS = "EXACT_ORIGINAL_FILENAME"
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
EXPECTED_PHYSICAL_ELIGIBLE = 1339
EXPECTED_UNIQUE_ELIGIBLE = 1316

TOPIC_BASIC = "水稻基础科学与遗传育种"
TOPIC_SMART = "水稻数据、模型与智慧农业"
TOPIC_PRODUCTION = "水稻全流程生产技术（从种到收）"
TOPIC_PROTECTION = "水稻病虫草害与逆境管理（植保）"

TOPIC_BAND_QUOTAS: dict[str, dict[str, int]] = {
    TOPIC_BASIC: {"SHORT": 7, "MEDIUM": 11, "LONG": 6},
    TOPIC_SMART: {"SHORT": 3, "MEDIUM": 8, "LONG": 5},
    TOPIC_PRODUCTION: {"SHORT": 2, "MEDIUM": 3, "LONG": 1},
    TOPIC_PROTECTION: {"SHORT": 0, "MEDIUM": 2, "LONG": 2},
}
EXPECTED_UNIQUE_TOPIC_COUNTS = {
    TOPIC_BASIC: 974,
    TOPIC_SMART: 325,
    TOPIC_PRODUCTION: 13,
    TOPIC_PROTECTION: 4,
}
BAND_ORDER = {"SHORT": 0, "MEDIUM": 1, "LONG": 2}

REQUIRED_TRACE_COLUMNS = {
    "source_file",
    "source_mapping_status",
    "matched_pdf_relative_path",
    "matched_pdf_sha256",
}
REQUIRED_TECHNICAL_COLUMNS = {
    "file_name",
    "relative_path",
    "topic",
    "file_size",
    "sha256",
    "page_count",
    "readable",
    "native_text_available",
    "ocr_required",
    "text_layer_status",
}
REQUIRED_LEGACY_ENTRY_COLUMNS = {"source_file", "source_title"}

REPORT_FILENAMES = {
    "manifest_csv": "PILOT_SELECTION_MANIFEST.csv",
    "manifest_json": "PILOT_SELECTION_MANIFEST.json",
    "ingestion_md": "PAGE_AWARE_INGESTION_REPORT.md",
    "ingestion_json": "PAGE_AWARE_INGESTION_METRICS.json",
    "provenance_md": "PAGE_PROVENANCE_AUDIT.md",
    "citation_md": "CITATION_RESOLUTION_AUDIT.md",
    "chunk_md": "CHUNK_QUALITY_AUDIT.md",
    "queryset_json": "PILOT_QUERYSET.json",
    "queryset_md": "PILOT_QUERYSET.md",
    "retrieval_md": "RETRIEVAL_EVALUATION.md",
    "retrieval_json": "RETRIEVAL_METRICS.json",
    "legacy_md": "LEGACY_KB_REGRESSION.md",
    "hybrid_md": "HYBRID_RAG_ANALYSIS.md",
    "failure_md": "FAILURE_CASE_ANALYSIS.md",
    "idempotency_md": "IDEMPOTENCY_REPORT.md",
    "rollback_md": "ROLLBACK_READINESS.md",
    "summary_json": "PAGE_AWARE_RAG_50_PDF_PILOT_SUMMARY.json",
}


class PilotError(RuntimeError):
    """A fail-closed pilot validation error."""


@dataclass(frozen=True)
class PilotCandidate:
    original_filename: str
    relative_source_path: str
    sha256: str
    page_count: int
    file_size: int
    topic_group: str
    page_band: str
    title: str
    authors: str | None
    publication_year: int | None
    publisher_or_organization: str | None
    standard_number: str | None
    document_type: str
    region: str | None
    text_layer_status: str
    duplicate_status: str
    legacy_source_files: tuple[str, ...]
    legacy_source_title: str | None


@dataclass(frozen=True)
class FileVerification:
    valid: bool
    reason: str
    pre_sha256: str | None = None
    actual_page_count: int = 0
    actual_file_size: int = 0
    native_text_pages: int = 0
    image_pages: int = 0
    native_text_status: str = "NOT_CHECKED"
    ocr_required: bool = False
    verification_seconds: float = 0.0


@dataclass(frozen=True)
class SelectedPilotPdf:
    pilot_index: int
    candidate: PilotCandidate
    verification: FileVerification
    selection_rank: int
    selection_key_sha256: str


@dataclass
class LoadedPool:
    physical_eligible_count: int
    unique_eligible_count: int
    unique_topic_counts: dict[str, int]
    candidates: list[PilotCandidate]
    legacy_source_to_sha: dict[str, str]
    trace_rows: list[dict[str, str]]


@dataclass
class PhaseAResult:
    ingestion_rows: list[dict[str, Any]] = field(default_factory=list)
    pages: list[dict[str, Any]] = field(default_factory=list)
    chunks: list[dict[str, Any]] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    queryset: list[dict[str, Any]] = field(default_factory=list)
    retrieval_cases: list[dict[str, Any]] = field(default_factory=list)
    failures: dict[str, list[dict[str, Any]]] = field(default_factory=lambda: defaultdict(list))
    idempotency: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)
    page_integrity: dict[str, Any] = field(default_factory=dict)
    citation_metrics: dict[str, Any] = field(default_factory=dict)
    chunk_metrics: dict[str, Any] = field(default_factory=dict)
    retrieval_metrics: dict[str, Any] = field(default_factory=dict)
    ingestion_metrics: dict[str, Any] = field(default_factory=dict)
    source_immutability: dict[str, Any] = field(default_factory=dict)
    record_identity: dict[str, list[str]] = field(default_factory=dict)
    cleanup_verified: bool = False
    legacy: dict[str, Any] = field(default_factory=dict)
    hybrid: dict[str, Any] = field(default_factory=dict)


def _clean_text(value: Any) -> str:
    return str(value or "").strip()


def _bool(value: Any) -> bool:
    return _clean_text(value).lower() in {"1", "true", "yes", "y"}


def _int(value: Any, *, default: int = 0) -> int:
    text = _clean_text(value)
    if not text:
        return default
    try:
        return int(float(text))
    except ValueError:
        return default


def _optional(value: Any) -> str | None:
    text = _clean_text(value)
    return None if not text or text.upper() == "UNKNOWN" else text


def _normalized_relative(value: str) -> str:
    raw = _clean_text(value).replace("\\", "/")
    path = PurePosixPath(raw)
    if not raw or path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise PilotError("unsafe_relative_source_path")
    if re.match(r"^[A-Za-z]:", raw):
        raise PilotError("absolute_source_path_rejected")
    return path.as_posix()


def _normalized_legacy_source(value: str) -> str:
    return _normalized_relative(value).casefold()


def _resolve_source(corpus_root: Path, relative_path: str) -> Path:
    root = corpus_root.resolve()
    candidate = root.joinpath(*PurePosixPath(_normalized_relative(relative_path)).parts).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise PilotError("source_path_outside_corpus_root") from exc
    return candidate


def _page_band(page_count: int) -> str:
    if 1 <= page_count <= 8:
        return "SHORT"
    if 9 <= page_count <= 20:
        return "MEDIUM"
    if page_count >= 21:
        return "LONG"
    raise PilotError("invalid_page_count")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _read_csv(path: Path, required: set[str]) -> list[dict[str, str]]:
    if not path.is_file():
        raise PilotError(f"required_audit_csv_missing:{path.name}")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = set(reader.fieldnames or [])
        missing = sorted(required - fields)
        if missing:
            raise PilotError(f"audit_csv_columns_missing:{path.name}:{','.join(missing)}")
        return [dict(row) for row in reader]


def load_eligible_pool(audit_root: Path) -> LoadedPool:
    """Join source traceability to physical PDF technical truth.

    The physical count is kept before SHA de-duplication.  For each SHA group,
    the canonical representative uses the greatest exact technical topic label
    followed by the smallest normalized relative path.  This reproduces 1339
    physical / 1316 unique SHA
    and the 974/325/13/4 topic distribution from the approved audit.
    """

    trace_rows = _read_csv(audit_root / "source_traceability.csv", REQUIRED_TRACE_COLUMNS)
    technical_rows = _read_csv(audit_root / "pdf_technical_status.csv", REQUIRED_TECHNICAL_COLUMNS)
    legacy_rows = _read_csv(audit_root / "legacy_entry_audit.csv", REQUIRED_LEGACY_ENTRY_COLUMNS)

    legacy_titles: dict[str, set[str]] = defaultdict(set)
    for row in legacy_rows:
        source_file = _clean_text(row.get("source_file"))
        source_title = _optional(row.get("source_title"))
        if source_file and source_title:
            legacy_titles[_normalized_legacy_source(source_file)].add(source_title)
    inconsistent_titles = [source for source, titles in legacy_titles.items() if len(titles) > 1]
    if inconsistent_titles:
        raise PilotError("legacy_source_title_inconsistent")

    technical_by_relative: dict[str, dict[str, str]] = {}
    for row in technical_rows:
        relative = _normalized_relative(row["relative_path"])
        if relative in technical_by_relative:
            raise PilotError("duplicate_technical_relative_path")
        technical_by_relative[relative] = row

    joined_by_sha: dict[str, list[tuple[dict[str, str], dict[str, str], str]]] = defaultdict(list)
    physical_count = 0
    for trace in trace_rows:
        if _clean_text(trace.get("source_mapping_status")) != TRACEABILITY_STATUS:
            continue
        relative_raw = _clean_text(trace.get("matched_pdf_relative_path"))
        if not relative_raw:
            continue
        relative = _normalized_relative(relative_raw)
        technical = technical_by_relative.get(relative)
        if technical is None:
            continue
        if not (
            _bool(technical.get("readable"))
            and _bool(technical.get("native_text_available"))
            and not _bool(technical.get("ocr_required"))
        ):
            continue
        sha = _clean_text(technical.get("sha256")).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            continue
        trace_sha = _clean_text(trace.get("matched_pdf_sha256")).lower()
        if not re.fullmatch(r"[0-9a-f]{64}", trace_sha):
            raise PilotError("trace_pdf_sha256_invalid")
        if trace_sha != sha:
            raise PilotError("trace_and_technical_pdf_sha256_mismatch")
        if _int(technical.get("page_count")) <= 0:
            continue
        physical_count += 1
        joined_by_sha[sha].append((technical, trace, relative))

    candidates: list[PilotCandidate] = []
    source_to_sha: dict[str, str] = {}
    for sha, rows in joined_by_sha.items():
        canonical_topic = max(_clean_text(item[0].get("topic")) for item in rows)
        canonical_rows = [item for item in rows if _clean_text(item[0].get("topic")) == canonical_topic]
        canonical_rows.sort(
            key=lambda item: (item[2].casefold(), _clean_text(item[1].get("source_file")).casefold())
        )
        technical, representative_trace, relative = canonical_rows[0]
        legacy_sources = tuple(
            sorted(
                {
                    _normalized_relative(row_trace["source_file"])
                    for _technical, row_trace, _relative in rows
                    if _clean_text(row_trace.get("source_file"))
                },
                key=str.casefold,
            )
        )
        for source_file in legacy_sources:
            normalized = _normalized_legacy_source(source_file)
            previous = source_to_sha.get(normalized)
            if previous is not None and previous != sha:
                raise PilotError("legacy_source_maps_to_multiple_pdf_sha256")
            source_to_sha[normalized] = sha

        representative_source = _clean_text(representative_trace.get("source_file"))
        representative_titles = (
            legacy_titles.get(_normalized_legacy_source(representative_source), set())
            if representative_source
            else set()
        )

        page_count = _int(technical.get("page_count"))
        duplicate_status = (
            "EXACT_DUPLICATE_CANONICAL_REPRESENTATIVE" if len(rows) > 1 else "UNIQUE_SHA256"
        )
        title = _optional(technical.get("title")) or Path(relative).stem
        candidates.append(
            PilotCandidate(
                original_filename=_clean_text(technical.get("file_name")) or Path(relative).name,
                relative_source_path=relative,
                sha256=sha,
                page_count=page_count,
                file_size=_int(technical.get("file_size")),
                topic_group=_clean_text(technical.get("topic")),
                page_band=_page_band(page_count),
                title=title,
                authors=_optional(technical.get("authors")),
                publication_year=_int(technical.get("publication_year")) or None,
                publisher_or_organization=_optional(technical.get("journal_or_publisher")),
                standard_number=_optional(technical.get("standard_number")),
                document_type=(_optional(technical.get("document_type")) or "OTHER").upper(),
                region=_optional(technical.get("region")),
                text_layer_status=_clean_text(technical.get("text_layer_status")),
                duplicate_status=duplicate_status,
                legacy_source_files=legacy_sources,
                legacy_source_title=next(iter(representative_titles), None),
            )
        )

    candidates.sort(key=lambda item: (item.relative_source_path.casefold(), item.sha256))
    topic_counts: dict[str, int] = defaultdict(int)
    for candidate in candidates:
        topic_counts[candidate.topic_group] += 1
    return LoadedPool(
        physical_eligible_count=physical_count,
        unique_eligible_count=len(candidates),
        unique_topic_counts=dict(sorted(topic_counts.items())),
        candidates=candidates,
        legacy_source_to_sha=source_to_sha,
        trace_rows=trace_rows,
    )


def verify_candidate_file(candidate: PilotCandidate, corpus_root: Path) -> FileVerification:
    started = time.perf_counter()
    try:
        path = _resolve_source(corpus_root, candidate.relative_source_path)
        if not path.is_file():
            return FileVerification(False, "SOURCE_FILE_MISSING", verification_seconds=time.perf_counter() - started)
        actual_size = path.stat().st_size
        if actual_size > MAX_UPLOAD_BYTES:
            return FileVerification(
                False,
                "UPLOAD_GATE_EXCEEDED_50_MIB",
                actual_file_size=actual_size,
                verification_seconds=time.perf_counter() - started,
            )
        if actual_size != candidate.file_size:
            return FileVerification(
                False,
                "FILE_SIZE_MISMATCH",
                actual_file_size=actual_size,
                verification_seconds=time.perf_counter() - started,
            )
        sha = _sha256_file(path)
        if sha != candidate.sha256:
            return FileVerification(
                False,
                "SHA256_MISMATCH",
                pre_sha256=sha,
                actual_file_size=actual_size,
                verification_seconds=time.perf_counter() - started,
            )

        native_pages = 0
        image_pages = 0
        with fitz.open(path) as pdf:
            if pdf.needs_pass:
                return FileVerification(
                    False,
                    "ENCRYPTED_PDF",
                    pre_sha256=sha,
                    actual_page_count=pdf.page_count,
                    actual_file_size=actual_size,
                    verification_seconds=time.perf_counter() - started,
                )
            actual_pages = pdf.page_count
            for page_index in range(actual_pages):
                page = pdf.load_page(page_index)
                text = (page.get_text("text", sort=True) or "").strip()
                if len(text) >= settings.knowledge_min_native_text_chars_per_page:
                    native_pages += 1
                if page.get_images(full=True):
                    image_pages += 1
        if actual_pages != candidate.page_count:
            return FileVerification(
                False,
                "PAGE_COUNT_MISMATCH",
                pre_sha256=sha,
                actual_page_count=actual_pages,
                actual_file_size=actual_size,
                native_text_pages=native_pages,
                image_pages=image_pages,
                verification_seconds=time.perf_counter() - started,
            )
        ratio = native_pages / actual_pages if actual_pages else 0.0
        scanned = actual_pages > 0 and ratio < settings.knowledge_min_text_page_ratio and image_pages > 0
        ocr_required = native_pages == 0 and (scanned or image_pages > 0)
        if native_pages == 0:
            return FileVerification(
                False,
                "NO_NATIVE_TEXT",
                pre_sha256=sha,
                actual_page_count=actual_pages,
                actual_file_size=actual_size,
                native_text_pages=0,
                image_pages=image_pages,
                native_text_status="NO_NATIVE_TEXT",
                ocr_required=ocr_required,
                verification_seconds=time.perf_counter() - started,
            )
        if ocr_required:
            return FileVerification(
                False,
                "OCR_REQUIRED",
                pre_sha256=sha,
                actual_page_count=actual_pages,
                actual_file_size=actual_size,
                native_text_pages=native_pages,
                image_pages=image_pages,
                native_text_status="NATIVE_TEXT_INSUFFICIENT",
                ocr_required=True,
                verification_seconds=time.perf_counter() - started,
            )
        return FileVerification(
            True,
            "PASS",
            pre_sha256=sha,
            actual_page_count=actual_pages,
            actual_file_size=actual_size,
            native_text_pages=native_pages,
            image_pages=image_pages,
            native_text_status="NATIVE_TEXT_VERIFIED",
            ocr_required=False,
            verification_seconds=time.perf_counter() - started,
        )
    except PilotError:
        raise
    except Exception:
        return FileVerification(False, "PDF_VERIFICATION_ERROR", verification_seconds=time.perf_counter() - started)


def _selection_key(candidate: PilotCandidate, seed: str) -> str:
    return hashlib.sha256(f"{seed}|{candidate.sha256}".encode("utf-8")).hexdigest()


def deterministic_select(
    candidates: Sequence[PilotCandidate],
    *,
    corpus_root: Path,
    quotas: Mapping[str, Mapping[str, int]] = TOPIC_BAND_QUOTAS,
    seed: str = SELECTION_SEED,
    verifier: Callable[[PilotCandidate, Path], FileVerification] = verify_candidate_file,
) -> tuple[list[SelectedPilotPdf], list[dict[str, Any]]]:
    selected_unordered: list[tuple[PilotCandidate, FileVerification, int, str]] = []
    exclusions: list[dict[str, Any]] = []
    for topic, band_quotas in quotas.items():
        for band in ("SHORT", "MEDIUM", "LONG"):
            quota = int(band_quotas.get(band, 0))
            pool = [item for item in candidates if item.topic_group == topic and item.page_band == band]
            ordered = sorted(pool, key=lambda item: (_selection_key(item, seed), item.sha256, item.relative_source_path.casefold()))
            accepted = 0
            for rank, candidate in enumerate(ordered, 1):
                if accepted >= quota:
                    break
                if candidate.file_size > MAX_UPLOAD_BYTES:
                    verification = FileVerification(False, "UPLOAD_GATE_EXCEEDED_50_MIB")
                else:
                    verification = verifier(candidate, corpus_root)
                if not verification.valid:
                    exclusions.append(
                        {
                            "relative_source_path": candidate.relative_source_path,
                            "sha256": candidate.sha256,
                            "topic_group": topic,
                            "page_band": band,
                            "reason": verification.reason,
                            "selection_rank": rank,
                        }
                    )
                    continue
                accepted += 1
                selected_unordered.append((candidate, verification, rank, _selection_key(candidate, seed)))
            if accepted != quota:
                raise PilotError(f"insufficient_verified_candidates:{topic}:{band}:{accepted}/{quota}")

    selected_unordered.sort(
        key=lambda item: (
            list(quotas).index(item[0].topic_group),
            BAND_ORDER[item[0].page_band],
            item[3],
            item[0].relative_source_path.casefold(),
        )
    )
    selected = [
        SelectedPilotPdf(index, candidate, verification, rank, key)
        for index, (candidate, verification, rank, key) in enumerate(selected_unordered, 1)
    ]
    if len({item.candidate.sha256 for item in selected}) != len(selected):
        raise PilotError("selected_sha256_not_unique")
    if any(item.verification.ocr_required for item in selected):
        raise PilotError("selected_pdf_requires_ocr")
    return selected, exclusions


def _legacy_title(selected: SelectedPilotPdf) -> str:
    return selected.candidate.legacy_source_title or ""


def manifest_rows(selected: Sequence[SelectedPilotPdf]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in selected:
        candidate = item.candidate
        rows.append(
            {
                "pilot_index": item.pilot_index,
                "original_filename": candidate.original_filename,
                "relative_source_path": candidate.relative_source_path,
                "sha256": candidate.sha256,
                "pre_sha256": item.verification.pre_sha256,
                "page_count": item.verification.actual_page_count,
                "file_size": item.verification.actual_file_size,
                "source_id": None,
                "legacy_source_title": item.candidate.legacy_source_title,
                "legacy_source_file": candidate.legacy_source_files[0] if candidate.legacy_source_files else "",
                "legacy_source_files": list(candidate.legacy_source_files),
                "traceability_status": TRACEABILITY_STATUS,
                "native_text_status": item.verification.native_text_status,
                "ocr_required": item.verification.ocr_required,
                "duplicate_status": candidate.duplicate_status,
                "topic_group": candidate.topic_group,
                "page_band": candidate.page_band,
                "selection_reason": "DETERMINISTIC_TOPIC_PAGE_BAND_QUOTA",
                "selection_seed": SELECTION_SEED,
                "selection_rank_within_stratum": item.selection_rank,
                "selection_key_sha256": item.selection_key_sha256,
            }
        )
    return rows


def ensure_runtime_output(output_dir: Path) -> Path:
    resolved = output_dir.resolve()
    if ".runtime" not in resolved.parts:
        raise PilotError("output_dir_must_be_below_dot_runtime")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _assert_report_safe(value: Any, *, field_path: str = "root") -> None:
    if isinstance(value, Mapping):
        for key, item in value.items():
            _assert_report_safe(item, field_path=f"{field_path}.{key}")
        return
    if isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _assert_report_safe(item, field_path=f"{field_path}[{index}]")
        return
    if isinstance(value, str):
        value_fingerprint = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
        if re.search(r"(?i)(?<![A-Za-z0-9])[A-Z]:[\\/]", value):
            raise PilotError(
                f"private_absolute_path_in_report:{field_path}:{value_fingerprint}"
            )
        for raw_token in re.split(r"\s+", value):
            token = raw_token.strip("`'\"<>()[]{}.,;:")
            if not token:
                continue
            if token == "/":
                continue
            if token.startswith("\\\\"):
                raise PilotError(
                    f"private_absolute_path_in_report:{field_path}:{value_fingerprint}"
                )
            windows_path = PureWindowsPath(token)
            rooted_windows_path = bool(re.match(r"^\\[^\\\s]+\\[^\\\s]+", token))
            if rooted_windows_path or (windows_path.drive and len(token) > 2):
                raise PilotError(
                    f"private_absolute_path_in_report:{field_path}:{value_fingerprint}"
                )
            if PurePosixPath(token).is_absolute() and not token.startswith("/api/"):
                raise PilotError(f"absolute_path_in_report:{field_path}:{value_fingerprint}")


def _write_json(output_dir: Path, filename: str, payload: Any) -> None:
    _assert_report_safe(payload)
    (output_dir / filename).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _write_text(output_dir: Path, filename: str, text: str) -> None:
    _assert_report_safe(text)
    (output_dir / filename).write_text(text.rstrip() + "\n", encoding="utf-8")


def write_manifest(
    output_dir: Path,
    *,
    pool: LoadedPool,
    selected: Sequence[SelectedPilotPdf],
    exclusions: Sequence[Mapping[str, Any]],
) -> None:
    rows = manifest_rows(selected)
    csv_rows = []
    for row in rows:
        csv_row = dict(row)
        csv_row["legacy_source_files"] = "|".join(row["legacy_source_files"])
        csv_rows.append(csv_row)
    with (output_dir / REPORT_FILENAMES["manifest_csv"]).open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(csv_rows[0]))
        writer.writeheader()
        writer.writerows(csv_rows)
    payload = {
        "pilot_id": PILOT_ID,
        "evaluation_boundary": ["ENGINEERING_EVAL", "NOT_FINAL_THESIS_DATASET", "NO_LIVE_LLM"],
        "physical_eligible_count": pool.physical_eligible_count,
        "unique_sha256_eligible_count": pool.unique_eligible_count,
        "unique_topic_counts": pool.unique_topic_counts,
        "selected_count": len(rows),
        "selected_unique_sha256": len({row["sha256"] for row in rows}),
        "selected_ocr_required": sum(bool(row["ocr_required"]) for row in rows),
        "selection_seed": SELECTION_SEED,
        "selection_key_material": "20260811|sha256",
        "topic_page_band_quotas": TOPIC_BAND_QUOTAS,
        "replacement_exclusions": list(exclusions),
        "documents": rows,
    }
    _write_json(output_dir, REPORT_FILENAMES["manifest_json"], payload)


def _percentile(values: Sequence[float | int], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    rank = max(0, min(len(ordered) - 1, math.ceil(percentile * len(ordered)) - 1))
    return round(ordered[rank], 6)


def _distribution(values: Sequence[float | int]) -> dict[str, float]:
    return {
        "p50": _percentile(values, 0.50),
        "p90": _percentile(values, 0.90),
        "p95": _percentile(values, 0.95),
        "max": round(max((float(value) for value in values), default=0.0), 6),
    }


def _normalize_evidence_text(value: str) -> str:
    return re.sub(r"\s+", "", (value or "").replace("\x00", "")).casefold()


def _report_pdf_text_excerpt(value: str, *, max_characters: int = 300) -> str:
    """Mark slash-leading extracted text as content, not a filesystem path."""

    excerpt = re.sub(r"\s+", " ", value or "").strip()[:max_characters]
    if excerpt.startswith("/"):
        return f"[PDF_TEXT]{excerpt}"
    return excerpt


def _stable_chunk_fingerprint(sha256: str, chunk: KnowledgeChunk) -> str:
    text_sha256 = hashlib.sha256((chunk.chunk_text or "").encode("utf-8")).hexdigest()
    return "|".join(
        (
            sha256,
            str(chunk.page_start),
            str(chunk.page_end),
            str(chunk.chunk_index),
            text_sha256,
        )
    )


def _anchor_candidates(text: str) -> list[tuple[str, int, int]]:
    """Return <=8-character/word anchors with positions, before retrieval."""

    # Preserve English word boundaries so an anchor never invents a token by
    # concatenating adjacent words.  Chinese runs remain contiguous naturally.
    compact = re.sub(r"\s+", " ", text or "").strip()
    output: list[tuple[str, int, int]] = []
    for match in re.finditer(r"[A-Za-z0-9_\-]{3,}|[\u3400-\u9fff]{3,}", compact):
        token = match.group(0)
        if re.fullmatch(r"[A-Za-z0-9_\-]+", token):
            width = min(8, len(token))
            for offset in range(0, max(1, len(token) - width + 1), max(3, width)):
                part = token[offset : offset + width]
                output.append((part, match.start() + offset, match.start() + offset + len(part)))
        else:
            width = min(6, len(token))
            for offset in range(0, max(1, len(token) - width + 1), max(3, width)):
                part = token[offset : offset + width]
                output.append((part, match.start() + offset, match.start() + offset + len(part)))
    deduped: list[tuple[str, int, int]] = []
    seen: set[str] = set()
    for item in output:
        if item[0].casefold() not in seen:
            seen.add(item[0].casefold())
            deduped.append(item)
    return deduped


def _task_counts(db: Any) -> dict[str, int]:
    return {
        "documents": int(db.scalar(select(func.count()).select_from(KnowledgeDocument)) or 0),
        "versions": int(db.scalar(select(func.count()).select_from(KnowledgeDocumentVersion)) or 0),
        "pages": int(db.scalar(select(func.count()).select_from(KnowledgePage)) or 0),
        "chunks": int(db.scalar(select(func.count()).select_from(KnowledgeChunk)) or 0),
        "tasks": int(db.scalar(select(func.count()).select_from(KnowledgeIngestionTask)) or 0),
    }


def _source_id_for_sha(sha256: str) -> str:
    return f"pilot_asset_sha256_{sha256}"


def _ingest_one(selected: SelectedPilotPdf, corpus_root: Path) -> tuple[str, str | None, bool]:
    candidate = selected.candidate
    path = _resolve_source(corpus_root, candidate.relative_source_path)
    with db_session.get_session_factory()() as db, path.open("rb") as stream:
        upload = UploadFile(
            file=stream,
            filename=candidate.original_filename,
            headers=Headers({"content-type": "application/pdf"}),
        )
        response = knowledge_service.create_document_upload(
            db,
            upload=upload,
            org_id=PILOT_ORG_ID,
            user_id=PILOT_USER_ID,
            title=candidate.title,
            document_type=candidate.document_type,
            crop="rice",
            region=candidate.region,
            year=candidate.publication_year,
            authors=candidate.authors,
            publisher_or_organization=candidate.publisher_or_organization,
            standard_number=candidate.standard_number,
            language="zh-CN",
            source_id=None,
            asset_id=_source_id_for_sha(candidate.sha256),
        )
        return response.document.document_id, response.ingestion_task_id, response.duplicate


def _collect_relations(
    selected: Sequence[SelectedPilotPdf],
    result: PhaseAResult,
    document_by_sha: Mapping[str, str],
) -> tuple[dict[str, list[KnowledgeChunk]], dict[str, KnowledgeDocumentVersion]]:
    chunks_by_sha: dict[str, list[KnowledgeChunk]] = {}
    versions_by_sha: dict[str, KnowledgeDocumentVersion] = {}
    valid_chunks = 0
    total_chunks = 0
    page_status_counts: dict[str, int] = defaultdict(int)
    empty_pages = 0
    near_empty_pages = 0
    abnormally_long_pages = 0
    encoding_anomaly_pages = 0
    with db_session.get_session_factory()() as db:
        for item in selected:
            sha = item.candidate.sha256
            document_id = document_by_sha.get(sha)
            if not document_id:
                continue
            document = db.get(KnowledgeDocument, document_id)
            version = db.get(KnowledgeDocumentVersion, document.current_version_id) if document else None
            if not document or not version:
                result.failures["PROVENANCE_GAPS"].append({"sha256": sha, "reason": "DOCUMENT_OR_VERSION_MISSING"})
                continue
            versions_by_sha[sha] = version
            pages = list(
                db.scalars(
                    select(KnowledgePage)
                    .where(KnowledgePage.document_version_id == version.version_id)
                    .order_by(KnowledgePage.page_number)
                )
            )
            page_numbers = {page.page_number for page in pages}
            chunks = list(
                db.scalars(
                    select(KnowledgeChunk)
                    .where(KnowledgeChunk.document_version_id == version.version_id)
                    .order_by(KnowledgeChunk.chunk_index)
                )
            )
            chunks_by_sha[sha] = chunks
            for page in pages:
                page_status_counts[page.extraction_status] += 1
                empty_pages += int(page.text_length == 0 or page.extraction_status == "EMPTY")
                near_empty_pages += int(0 < page.text_length < settings.knowledge_min_native_text_chars_per_page)
                abnormally_long = page.text_length > 100_000
                encoding_anomaly = "\ufffd" in page.extracted_text or "\x00" in page.extracted_text
                abnormally_long_pages += int(abnormally_long)
                encoding_anomaly_pages += int(encoding_anomaly)
                if page.extraction_status == "FAILED":
                    result.failures["PAGE_EXTRACTION_FAILURES"].append(
                        {"sha256": sha, "page_number": page.page_number, "reason": "EXTRACTION_FAILED"}
                    )
                if encoding_anomaly:
                    result.failures["PAGE_EXTRACTION_FAILURES"].append(
                        {"sha256": sha, "page_number": page.page_number, "reason": "ENCODING_ANOMALY"}
                    )
                if abnormally_long:
                    result.failures["PAGE_EXTRACTION_FAILURES"].append(
                        {"sha256": sha, "page_number": page.page_number, "reason": "ABNORMALLY_LONG_PAGE"}
                    )
                result.pages.append(
                    {
                        "sha256": sha,
                        "document_id": document_id,
                        "document_version_id": version.version_id,
                        "page_number": page.page_number,
                        "text_length": page.text_length,
                        "extraction_status": page.extraction_status,
                    }
                )
            for chunk in chunks:
                total_chunks += 1
                relation_valid = (
                    chunk.document_id == document_id
                    and chunk.document_version_id == version.version_id
                    and chunk.page_start >= 1
                    and chunk.page_end <= version.page_count
                    and all(page in page_numbers for page in range(chunk.page_start, chunk.page_end + 1))
                    and bool(chunk.chunk_text.strip())
                )
                valid_chunks += int(relation_valid)
                if not relation_valid:
                    result.failures["PROVENANCE_GAPS"].append(
                        {"sha256": sha, "chunk_id": chunk.chunk_id, "reason": "INVALID_CHUNK_RELATION"}
                    )
                result.chunks.append(
                    {
                        "sha256": sha,
                        "document_id": document_id,
                        "document_version_id": version.version_id,
                        "chunk_id": chunk.chunk_id,
                        "chunk_index": chunk.chunk_index,
                        "page_start": chunk.page_start,
                        "page_end": chunk.page_end,
                        "length": len(chunk.chunk_text),
                        "relation_valid": relation_valid,
                    }
                )
    result.provenance = {
        "total_chunks": total_chunks,
        "valid_page_aware_chunks": valid_chunks,
        "coverage": valid_chunks / total_chunks if total_chunks else 0.0,
        "gap_count": total_chunks - valid_chunks,
    }
    result.page_integrity = {
        "total_pages": len(result.pages),
        "status_counts": dict(sorted(page_status_counts.items())),
        "empty_pages": empty_pages,
        "near_empty_pages": near_empty_pages,
        "abnormally_long_pages_over_100000_chars": abnormally_long_pages,
        "encoding_anomaly_pages": encoding_anomaly_pages,
        "extraction_failed_pages": page_status_counts.get("FAILED", 0),
        "expected_empty_or_non_text_pages": empty_pages,
        "empty_or_non_text_page_locations": [
            {"sha256": row["sha256"], "page_number": row["page_number"]}
            for row in result.pages
            if row["text_length"] == 0 or row["extraction_status"] == "EMPTY"
        ],
        "near_empty_page_locations": [
            {"sha256": row["sha256"], "page_number": row["page_number"]}
            for row in result.pages
            if 0 < row["text_length"] < settings.knowledge_min_native_text_chars_per_page
        ],
        "empty_page_classification_basis": (
            "PARSER_EMPTY_WITHOUT_PARSE_EXCEPTION; DISTINCT_FROM_EXTRACTION_STATUS_FAILED"
        ),
    }
    return chunks_by_sha, versions_by_sha


def _citation_sample(chunks_by_sha: Mapping[str, Sequence[KnowledgeChunk]], minimum: int) -> list[tuple[str, KnowledgeChunk]]:
    chosen: list[tuple[str, KnowledgeChunk]] = []
    seen: set[str] = set()
    for sha in sorted(chunks_by_sha):
        chunks = list(chunks_by_sha[sha])
        for chunk in ([chunks[0], chunks[-1]] if len(chunks) > 1 else chunks):
            if chunk.chunk_id not in seen:
                chosen.append((sha, chunk))
                seen.add(chunk.chunk_id)
    remainder = [
        (sha, chunk)
        for sha, chunks in chunks_by_sha.items()
        for chunk in chunks
        if chunk.chunk_id not in seen
    ]
    remainder.sort(
        key=lambda item: hashlib.sha256(
            f"{SELECTION_SEED}|citation|{_stable_chunk_fingerprint(item[0], item[1])}".encode(
                "utf-8"
            )
        ).hexdigest()
    )
    chosen.extend(remainder[: max(0, minimum - len(chosen))])
    return chosen


def _audit_citations(
    result: PhaseAResult,
    chunks_by_sha: Mapping[str, Sequence[KnowledgeChunk]],
    versions_by_sha: Mapping[str, KnowledgeDocumentVersion],
    *,
    minimum: int,
) -> None:
    sample = _citation_sample(chunks_by_sha, minimum)
    if len(sample) < minimum:
        result.failures["CITATION_FAILURES"].append(
            {"reason": "INSUFFICIENT_UNIQUE_CITATION_SAMPLE", "actual": len(sample), "required": minimum}
        )
    resolved = correct_document = correct_page = text_verified = 0
    with db_session.get_session_factory()() as db:
        for sha, chunk in sample:
            version = versions_by_sha[sha]
            try:
                citation = knowledge_service.resolve_citation(
                    db,
                    chunk_id=chunk.chunk_id,
                    org_id=PILOT_ORG_ID,
                )
                resolved += 1
                document_ok = citation.document_id == chunk.document_id and citation.document_version_id == version.version_id
                page_ok = citation.page_start == chunk.page_start and citation.page_end == chunk.page_end
                correct_document += int(document_ok)
                correct_page += int(page_ok)
                page_texts = list(
                    db.scalars(
                        select(KnowledgePage.extracted_text).where(
                            KnowledgePage.document_version_id == version.version_id,
                            KnowledgePage.page_number >= chunk.page_start,
                            KnowledgePage.page_number <= chunk.page_end,
                        )
                    )
                )
                evidence_ok = _normalize_evidence_text(chunk.chunk_text) in _normalize_evidence_text("\n".join(page_texts))
                text_verified += int(evidence_ok)
                if not (document_ok and page_ok and evidence_ok):
                    result.failures["CITATION_FAILURES"].append(
                        {"sha256": sha, "chunk_id": chunk.chunk_id, "reason": "CITATION_MISMATCH"}
                    )
                result.citations.append(
                    {
                        "sha256": sha,
                        "chunk_id": chunk.chunk_id,
                        "resolved": True,
                        "correct_document": document_ok,
                        "correct_page": page_ok,
                        "evidence_text_verified": evidence_ok,
                    }
                )
            except Exception:
                result.failures["CITATION_FAILURES"].append(
                    {"sha256": sha, "chunk_id": chunk.chunk_id, "reason": "RESOLVER_ERROR"}
                )
                result.citations.append({"sha256": sha, "chunk_id": chunk.chunk_id, "resolved": False})
    denominator = len(sample) or 1
    result.citation_metrics = {
        "sample_size": len(sample),
        "minimum_required": minimum,
        "citation_resolvable_rate": resolved / denominator,
        "correct_document_citation_rate": correct_document / denominator,
        "correct_page_citation_rate": correct_page / denominator,
        "page_evidence_text_verification_rate": text_verified / denominator,
    }


def _build_queryset(
    selected: Sequence[SelectedPilotPdf],
    chunks_by_sha: Mapping[str, Sequence[KnowledgeChunk]],
    document_by_sha: Mapping[str, str],
) -> list[dict[str, Any]]:
    document_tokens: dict[str, set[str]] = {}
    chunk_anchor_index: dict[str, list[tuple[KnowledgeChunk, list[tuple[str, int, int]]]]] = {}
    for sha, chunks in chunks_by_sha.items():
        indexed = [(chunk, _anchor_candidates(chunk.chunk_text)) for chunk in chunks]
        indexed = [(chunk, anchors) for chunk, anchors in indexed if len(anchors) >= 2]
        chunk_anchor_index[sha] = indexed
        document_tokens[sha] = {
            anchor.casefold()
            for _chunk, anchors in indexed
            for anchor, _start, _end in anchors
        }
    document_frequency: dict[str, int] = defaultdict(int)
    for tokens in document_tokens.values():
        for token in tokens:
            document_frequency[token] += 1
    document_count = max(1, len(document_tokens))

    queryset: list[dict[str, Any]] = []
    for item in selected:
        sha = item.candidate.sha256
        indexed_chunks = chunk_anchor_index.get(sha, [])
        if not indexed_chunks:
            continue
        best: tuple[float, str, KnowledgeChunk, str, str] | None = None
        for chunk, anchors in indexed_chunks:
            ranked_anchors = sorted(
                anchors,
                key=lambda value: (
                    -math.log((document_count + 1) / (document_frequency[value[0].casefold()] + 1)),
                    value[0].casefold(),
                    value[1],
                ),
            )[:30]
            for first_index, first in enumerate(ranked_anchors):
                for second in ranked_anchors[first_index + 1 :]:
                    if first[0].casefold() == second[0].casefold():
                        continue
                    if not (first[2] + 2 <= second[1] or second[2] + 2 <= first[1]):
                        continue
                    idf_score = sum(
                        math.log((document_count + 1) / (document_frequency[anchor.casefold()] + 1)) + 1.0
                        for anchor in (first[0], second[0])
                    )
                    tie = hashlib.sha256(
                        (
                            f"{SELECTION_SEED}|query|{_stable_chunk_fingerprint(sha, chunk)}|"
                            f"{first[0]}|{second[0]}"
                        ).encode("utf-8")
                    ).hexdigest()
                    candidate = (idf_score, tie, chunk, first[0], second[0])
                    if best is None or (-candidate[0], candidate[1]) < (-best[0], best[1]):
                        best = candidate
        if best is None:
            continue
        _score, _tie, chunk, anchor_one, anchor_two = best
        short_title = re.sub(r"\s+", " ", item.candidate.title).strip()[:80]
        query_text = f"《{short_title}》中“{anchor_one}”与“{anchor_two}”涉及哪一页？"
        evidence_text = _report_pdf_text_excerpt(chunk.chunk_text)
        normalized_query = _normalize_evidence_text(query_text)
        normalized_evidence = _normalize_evidence_text(evidence_text)
        if normalized_query in normalized_evidence or normalized_evidence in normalized_query:
            raise PilotError("query_and_gold_evidence_must_not_be_mutual_substrings")
        queryset.append(
            {
                "query_id": f"PA50-Q-{item.pilot_index:03d}",
                "query": query_text,
                "anchors": [anchor_one, anchor_two],
                "gold_document_sha": sha,
                "gold_document_id": document_by_sha[sha],
                "gold_page": chunk.page_start,
                "gold_chunk_id": chunk.chunk_id,
                "gold_evidence": evidence_text,
                "topic_group": item.candidate.topic_group,
                "generation_method": "DETERMINISTIC_TITLE_PLUS_TWO_HIGH_IDF_NONCONTIGUOUS_ANCHORS",
                "legacy_source_available": bool(item.candidate.legacy_source_files),
            }
        )
    return queryset


def _rank_metrics(cases: Sequence[Mapping[str, Any]], *, include_page: bool = True) -> dict[str, Any]:
    count = len(cases) or 1
    doc_ranks = [case.get("document_rank") for case in cases]
    page_ranks = [case.get("page_rank") for case in cases]
    metrics: dict[str, Any] = {
        "query_count": len(cases),
        "document_recall_at_1": sum(rank is not None and rank <= 1 for rank in doc_ranks) / count,
        "document_recall_at_3": sum(rank is not None and rank <= 3 for rank in doc_ranks) / count,
        "document_recall_at_5": sum(rank is not None and rank <= 5 for rank in doc_ranks) / count,
        "mrr": sum((1.0 / rank) if rank else 0.0 for rank in doc_ranks) / count,
    }
    if include_page:
        metrics.update(
            {
                "page_hit_at_1": sum(rank is not None and rank <= 1 for rank in page_ranks) / count,
                "page_hit_at_3": sum(rank is not None and rank <= 3 for rank in page_ranks) / count,
                "page_hit_at_5": sum(rank is not None and rank <= 5 for rank in page_ranks) / count,
            }
        )
    else:
        metrics.update({"page_hit_at_1": "N/A", "page_hit_at_3": "N/A", "page_hit_at_5": "N/A"})
    return metrics


def _evaluate_page_aware(result: PhaseAResult) -> None:
    cases: list[dict[str, Any]] = []
    latencies: list[float] = []
    scores: list[float] = []
    with db_session.get_session_factory()() as db:
        for query in result.queryset:
            started = time.perf_counter()
            response = knowledge_service.search_documents(
                db,
                org_id=PILOT_ORG_ID,
                request=KnowledgeSearchRequest(query=query["query"], top_k=5),
            )
            latency = time.perf_counter() - started
            latencies.append(latency)
            hits = response.results
            scores.extend(hit.retrieval_score for hit in hits)
            document_rank = next(
                (index for index, hit in enumerate(hits, 1) if hit.document_id == query["gold_document_id"]),
                None,
            )
            page_rank = next(
                (
                    index
                    for index, hit in enumerate(hits, 1)
                    if hit.document_id == query["gold_document_id"]
                    and hit.page_start <= query["gold_page"] <= hit.page_end
                ),
                None,
            )
            case = {
                "query_id": query["query_id"],
                "gold_document_sha": query["gold_document_sha"],
                "gold_page": query["gold_page"],
                "document_rank": document_rank,
                "page_rank": page_rank,
                "hit_count": len(hits),
                "latency_seconds": round(latency, 6),
            }
            if document_rank is None or page_rank is None:
                result.failures["RETRIEVAL_FAILURES"].append(
                    {
                        "query_id": query["query_id"],
                        "sha256": query["gold_document_sha"],
                        "reason": "DOCUMENT_NOT_TOP5" if document_rank is None else "PAGE_NOT_TOP5",
                    }
                )
            cases.append(case)
    result.retrieval_cases = cases
    result.retrieval_metrics = {
        **_rank_metrics(cases),
        "retrieval_mode": "KEYWORD_PAGE_CHUNK",
        "latency_seconds": _distribution(latencies),
        "score_distribution": _distribution(scores),
    }


def _chunk_quality(result: PhaseAResult) -> None:
    lengths = [row["length"] for row in result.chunks]
    chunks_by_sha = {
        row["sha256"]: int(row.get("chunk_count") or 0)
        for row in result.ingestion_rows
        if row.get("sha256")
    }
    per_pdf_counts = list(chunks_by_sha.values())
    result.chunk_metrics = {
        "total_chunks": len(result.chunks),
        "chunks_per_pdf": {
            "pdf_count": len(chunks_by_sha),
            "min": min(per_pdf_counts, default=0),
            **_distribution(per_pdf_counts),
            "by_sha256": dict(sorted(chunks_by_sha.items())),
        },
        "chunk_length_characters": _distribution(lengths),
        "empty_chunks": sum(length == 0 for length in lengths),
        "near_empty_chunks_under_40_chars": sum(0 < length < 40 for length in lengths),
        "very_long_chunks_over_configured_size": sum(length > settings.knowledge_chunk_size_chars for length in lengths),
        "cross_page_chunks": sum(row["page_start"] != row["page_end"] for row in result.chunks),
    }


def _run_idempotency(
    selected: Sequence[SelectedPilotPdf],
    corpus_root: Path,
    document_by_sha: Mapping[str, str],
    result: PhaseAResult,
) -> None:
    with db_session.get_session_factory()() as db:
        before = _task_counts(db)
    reused = 0
    issues = 0
    for item in selected:
        try:
            document_id, task_id, duplicate = _ingest_one(item, corpus_root)
            ok = duplicate and task_id is None and document_id == document_by_sha.get(item.candidate.sha256)
            reused += int(ok)
            if not ok:
                issues += 1
                result.failures["DUPLICATE_HANDLING_ISSUES"].append(
                    {"sha256": item.candidate.sha256, "reason": "SAME_SHA_NOT_REUSED"}
                )
        except Exception:
            issues += 1
            result.failures["DUPLICATE_HANDLING_ISSUES"].append(
                {"sha256": item.candidate.sha256, "reason": "IDEMPOTENCY_RERUN_ERROR"}
            )
    with db_session.get_session_factory()() as db:
        after = _task_counts(db)
    result.idempotency = {
        "status": "PASS" if issues == 0 and before == after and reused == len(selected) else "FAIL",
        "same_sha_attempts": len(selected),
        "same_sha_reused": reused,
        "counts_before": before,
        "counts_after": after,
        "uncontrolled_delta": {key: after[key] - before[key] for key in before},
    }


def merge_hybrid_hits(
    legacy_hits: Sequence[Mapping[str, Any]],
    page_hits: Sequence[Mapping[str, Any]],
    *,
    top_k: int,
) -> list[dict[str, Any]]:
    """Mirror the application's rank fusion without comparing raw scores."""

    if top_k <= 0:
        return []
    fused_scores: dict[str, float] = defaultdict(float)
    first_seen: dict[str, int] = {}
    chosen: dict[str, dict[str, Any]] = {}
    for source_index, (origin, hits) in enumerate(
        (("LEGACY", legacy_hits), ("PAGE_AWARE", page_hits))
    ):
        for rank, raw_hit in enumerate(hits, 1):
            row = dict(raw_hit, retrieval_origin=origin)
            identity = _clean_text(row.get("chunk_id") or row.get("knowledge_id"))
            if not identity:
                identity = f"missing:{source_index}:{rank}"
            fused_scores[identity] += 1.0 / rank
            if identity not in chosen:
                chosen[identity] = row
                first_seen[identity] = len(first_seen)
            elif chosen[identity].get("page_start") is None and row.get("page_start") is not None:
                chosen[identity] = row
    ordered = sorted(
        chosen,
        key=lambda identity: (
            -fused_scores[identity],
            0
            if chosen[identity].get("page_start") is not None
            and chosen[identity].get("page_end") is not None
            else 1,
            first_seen[identity],
        ),
    )
    return [chosen[identity] for identity in ordered[:top_k]]


def _load_callback(spec: str | None) -> Callable[..., Sequence[Mapping[str, Any]]] | None:
    if not spec:
        return None
    if ":" not in spec:
        raise PilotError("legacy_callback_must_be_module_colon_function")
    module_name, function_name = spec.split(":", 1)
    callback = getattr(importlib.import_module(module_name), function_name, None)
    if not callable(callback):
        raise PilotError("legacy_callback_not_callable")
    return callback


def _run_optional_legacy_hybrid(
    result: PhaseAResult,
    *,
    callback: Callable[..., Sequence[Mapping[str, Any]]] | None,
    legacy_source_to_sha: Mapping[str, str],
    selected_records: Sequence[Mapping[str, Any]],
) -> None:
    result.legacy = {
        "page_aware_synthetic_40": "SEPARATE_EXISTING_FIXTURE_NOT_LEGACY",
        "legacy_40_fixture_regression": "NOT_RUN_NO_VERSIONED_40_CASE_SET",
        "pilot_query_legacy_readonly": "NOT_RUN",
        "milvus_writes": 0,
    }
    result.hybrid = {
        "status": "NOT_RUN",
        "execution_status": "NOT_RUN",
        "merge_mode": "RECIPROCAL_RANK_FUSION_BY_RETRIEVER_RANK",
        "milvus_writes": 0,
    }
    if callback is None:
        return
    callback_parameters = inspect.signature(callback).parameters
    sanitized_trace_rows = [
        {"source_file": source_file, "matched_pdf_sha256": sha256}
        for source_file, sha256 in sorted(legacy_source_to_sha.items())
    ]
    hybrid_cases: list[dict[str, Any]] = []
    legacy_cases: list[dict[str, Any]] = []
    for query, page_case in zip(result.queryset, result.retrieval_cases, strict=True):
        with db_session.get_session_factory()() as db:
            callback_context = {
                "query": query["query"],
                "top_k": 5,
                "db": db,
                "org_id": PILOT_ORG_ID,
                "selected_records": list(selected_records),
                "query_case": dict(query),
                "trace_rows": sanitized_trace_rows,
                "legacy_source_index": dict(legacy_source_to_sha),
            }
            callback_kwargs = {
                key: value
                for key, value in callback_context.items()
                if key in callback_parameters or any(
                    parameter.kind == inspect.Parameter.VAR_KEYWORD
                    for parameter in callback_parameters.values()
                )
            }
            try:
                raw_legacy = [dict(item) for item in callback(**callback_kwargs)]
            except Exception:
                result.failures["HYBRID_MERGE_FAILURES"].append(
                    {"query_id": query["query_id"], "reason": "LEGACY_READONLY_CALLBACK_ERROR"}
                )
                continue
            for hit in raw_legacy:
                source_file = _clean_text(hit.get("source_file"))
                hit["mapped_sha256"] = (
                    legacy_source_to_sha.get(_normalized_legacy_source(source_file)) if source_file else None
                )
            legacy_rank = next(
                (
                    index
                    for index, hit in enumerate(raw_legacy, 1)
                    if hit.get("mapped_sha256") == query["gold_document_sha"]
                ),
                None,
            )
            legacy_cases.append(
                {"query_id": query["query_id"], "document_rank": legacy_rank, "page_rank": None}
            )
            page_hits = []
            response = knowledge_service.search_documents(
                db,
                org_id=PILOT_ORG_ID,
                request=KnowledgeSearchRequest(query=query["query"], top_k=5),
            )
            for hit in response.results:
                page_hits.append(
                    {
                        "knowledge_id": hit.chunk_id,
                        "chunk_id": hit.chunk_id,
                        "score": hit.retrieval_score,
                        "mapped_sha256": hit.file_sha256,
                        "page_start": hit.page_start,
                        "page_end": hit.page_end,
                    }
                )
        hybrid = merge_hybrid_hits(raw_legacy, page_hits, top_k=5)
        doc_rank = next(
            (index for index, hit in enumerate(hybrid, 1) if hit.get("mapped_sha256") == query["gold_document_sha"]),
            None,
        )
        page_rank = next(
            (
                index
                for index, hit in enumerate(hybrid, 1)
                if hit.get("mapped_sha256") == query["gold_document_sha"]
                and hit.get("retrieval_origin") == "PAGE_AWARE"
                and int(hit.get("page_start") or 0) <= query["gold_page"] <= int(hit.get("page_end") or 0)
            ),
            None,
        )
        hybrid_cases.append(
            {
                "query_id": query["query_id"],
                "document_rank": doc_rank,
                "page_rank": page_rank,
                "legacy_hits": sum(hit["retrieval_origin"] == "LEGACY" for hit in hybrid),
                "page_aware_hits": sum(hit["retrieval_origin"] == "PAGE_AWARE" for hit in hybrid),
            }
        )
    result.legacy.update(
        {
            "pilot_query_legacy_readonly": "EXECUTED",
            "pilot_query_metrics": _rank_metrics(legacy_cases, include_page=False),
        }
    )
    result.hybrid.update(
        {
            "status": "PARTIAL" if len(hybrid_cases) == len(result.queryset) else "FAIL",
            "execution_status": "EXECUTED",
            "pilot_query_metrics": _rank_metrics(hybrid_cases),
            "source_distribution": {
                "legacy_hits": sum(case["legacy_hits"] for case in hybrid_cases),
                "page_aware_hits": sum(case["page_aware_hits"] for case in hybrid_cases),
            },
        }
    )


def _run_real_hybrid_evaluation(
    result: PhaseAResult,
    *,
    trace_rows: Sequence[Mapping[str, Any]],
) -> None:
    """Run the application's actual Legacy, Page-aware, and Hybrid functions."""

    from scripts.page_aware_pilot_hybrid_eval import QueryCase, evaluate_queries

    cases = [
        QueryCase(
            case_id=query["query_id"],
            query=query["query"],
            gold_sha256=query["gold_document_sha"],
            gold_page=int(query["gold_page"]),
            gold_chunk_id=query.get("gold_chunk_id"),
            evidence_excerpt=query.get("gold_evidence", ""),
            topic=query.get("topic_group", ""),
            query_mode=query.get("generation_method", "RULE_CONSTRUCTED_METADATA_ASSISTED"),
            anchors=tuple(query.get("anchors") or ()),
        )
        for query in result.queryset
    ]
    prior_page_metrics = dict(result.retrieval_metrics)
    with db_session.get_session_factory()() as db:
        evaluation = evaluate_queries(
            db,
            PILOT_ORG_ID,
            cases,
            trace_rows,
            top_k=5,
            enable_legacy=True,
        )

    result.retrieval_metrics = {
        "headline_metric_scope": "PAGE_AWARE_ONLY",
        "query_count": evaluation["query_count"],
        "top_k": evaluation["top_k"],
        "metric_rank_semantics": evaluation["metric_rank_semantics"],
        "page_aware_only": evaluation["page_aware"],
        "legacy_only": evaluation["legacy"],
        "hybrid": evaluation["hybrid"],
        "legacy_source_index": evaluation["legacy_source_index"],
        "runner_page_aware_cross_check": prior_page_metrics,
        "failure_count": evaluation["failure_count"],
        "failure_cases": evaluation["failure_cases"],
        "cases": evaluation["cases"],
    }
    result.legacy = {
        "page_aware_synthetic_40": "NOT_RUN",
        "legacy_40_fixture_regression": "NOT_RUN",
        "pilot_query_legacy_readonly": evaluation["legacy"]["status"],
        "pilot_query_metrics": evaluation["legacy"]["metrics"],
        "latency_ms": evaluation["legacy"]["latency_ms"],
        "score_distribution": evaluation["legacy"]["score_distribution"],
        "source_mapping": evaluation["legacy_source_index"],
        "milvus_writes": 0,
    }
    raw_hybrid = evaluation["hybrid"]
    executed = raw_hybrid["status"] not in {
        "BLOCKED_LEGACY_UNAVAILABLE",
        "NOT_RUN_LEGACY_DISABLED",
    }
    hybrid_cases = evaluation["cases"]
    hybrid_misses = sum(
        case["hybrid"]["document_rank"] is None or case["hybrid"]["page_rank"] is None
        for case in hybrid_cases
    )
    quality_status = raw_hybrid["status"]
    if executed and (raw_hybrid["merge_loss_count"] or hybrid_misses):
        quality_status = "PARTIAL"
    result.hybrid = {
        **raw_hybrid,
        "status": quality_status,
        "execution_status": "EXECUTED" if executed else "BLOCKED",
        "upstream_evaluation_status": evaluation["status"],
        "query_miss_count": hybrid_misses,
        "milvus_writes": 0,
    }
    for failure in raw_hybrid["merge_loss_cases"]:
        result.failures["HYBRID_MERGE_FAILURES"].append(dict(failure))


def _page_aware_40_fixture_status(report_path: Path | None) -> dict[str, Any]:
    if report_path is None:
        return {"status": "NOT_RUN", "case_count": 0}
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        passed = payload.get("case_count") == 40 and payload.get("all_hard_gates_passed") is True
        return {
            "status": "PASS" if passed else "FAIL",
            "case_count": int(payload.get("case_count") or 0),
            "all_hard_gates_passed": bool(payload.get("all_hard_gates_passed")),
            "dataset_boundary": "PAGE_AWARE_SYNTHETIC_ENGINEERING_FIXTURE_NOT_LEGACY_GOLD",
        }
    except Exception as exc:
        return {"status": "FAIL", "case_count": 0, "error_type": type(exc).__name__}


def _run_legacy_40_stability(
    pre_snapshot_path: Path | None,
    *,
    output_dir: Path,
) -> dict[str, Any]:
    """Repeat the pre-Pilot Legacy queries and compare ordered IDs/scores."""

    if pre_snapshot_path is None:
        return {"status": "NOT_RUN", "case_count": 0}
    try:
        pre = json.loads(pre_snapshot_path.read_text(encoding="utf-8"))
        pre_rows = list(pre.get("rows") or [])
        if pre.get("case_count") != 40 or len(pre_rows) != 40:
            raise PilotError("legacy_40_pre_snapshot_must_contain_40_cases")

        from scripts.page_aware_pilot_hybrid_eval import offline_legacy_environment

        with offline_legacy_environment():
            from app.services import search_service

            search_service.clear_caches()
            post_rows: list[dict[str, Any]] = []
            errors: list[dict[str, str]] = []
            for row in pre_rows:
                case_id = _clean_text(row.get("case_id"))
                query = _clean_text(row.get("query"))
                try:
                    response = search_service.search(
                        request_id=f"legacy40-post-{case_id}",
                        query=query,
                        top_k=5,
                    )
                    hits = [
                        {"knowledge_id": hit.knowledge_id, "score": round(float(hit.score), 8)}
                        for hit in response.results
                    ]
                except Exception as exc:
                    hits = []
                    errors.append({"case_id": case_id, "error_type": type(exc).__name__})
                post_rows.append({"case_id": case_id, "query": query, "hits": hits})

        post_payload = {
            "boundary": ["LEGACY_RETRIEVAL_STABILITY_SNAPSHOT", "NOT_ACCURACY_GOLD"],
            "case_count": len(post_rows),
            "rows": post_rows,
        }
        _write_json(output_dir, "legacy_40_post.json", post_payload)
        order_mismatches: list[str] = []
        score_mismatches: list[str] = []
        for before, after in zip(pre_rows, post_rows, strict=True):
            case_id = _clean_text(before.get("case_id"))
            before_hits = list(before.get("hits") or [])
            after_hits = list(after.get("hits") or [])
            if [hit.get("knowledge_id") for hit in before_hits] != [
                hit.get("knowledge_id") for hit in after_hits
            ]:
                order_mismatches.append(case_id)
            if len(before_hits) != len(after_hits) or any(
                abs(float(left.get("score") or 0.0) - float(right.get("score") or 0.0)) > 1e-6
                for left, right in zip(before_hits, after_hits)
            ):
                score_mismatches.append(case_id)
        passed = not errors and not order_mismatches and not score_mismatches
        comparison = {
            "status": "PASS" if passed else "FAIL",
            "definition": "ORDERED_TOP5_ID_AND_SCORE_STABILITY_NOT_RETRIEVAL_ACCURACY",
            "case_count": len(post_rows),
            "query_errors": errors,
            "ordered_id_mismatch_count": len(order_mismatches),
            "ordered_id_mismatch_cases": order_mismatches,
            "score_tolerance": 1e-6,
            "score_mismatch_count": len(score_mismatches),
            "score_mismatch_cases": score_mismatches,
        }
        _write_json(output_dir, "LEGACY_40_STABILITY_COMPARISON.json", comparison)
        return comparison
    except Exception as exc:
        return {
            "status": "FAIL",
            "case_count": 0,
            "definition": "ORDERED_TOP5_ID_AND_SCORE_STABILITY_NOT_RETRIEVAL_ACCURACY",
            "error_type": type(exc).__name__,
        }


def _phase_settings(temporary_root: Path) -> dict[str, Any]:
    old = {
        "knowledge_storage_root": settings.knowledge_storage_root,
        "knowledge_ingestion_inline": settings.knowledge_ingestion_inline,
        "knowledge_pdf_max_size_mb": settings.knowledge_pdf_max_size_mb,
        "knowledge_live_vector_index_enabled": settings.knowledge_live_vector_index_enabled,
    }
    # Keep the disposable storage hierarchy short enough for Windows hosts that
    # still enforce MAX_PATH when the caller supplies a deeply nested .runtime.
    settings.knowledge_storage_root = str(temporary_root / "k")
    settings.knowledge_ingestion_inline = False
    settings.knowledge_pdf_max_size_mb = 50
    settings.knowledge_live_vector_index_enabled = False
    return old


def _restore_settings(old: Mapping[str, Any]) -> None:
    for key, value in old.items():
        setattr(settings, key, value)


def run_phase_a(
    *,
    selected: Sequence[SelectedPilotPdf],
    corpus_root: Path,
    output_dir: Path,
    legacy_source_to_sha: Mapping[str, str],
    trace_rows: Sequence[Mapping[str, Any]] | None = None,
    citation_minimum: int = 100,
    legacy_callback: Callable[..., Sequence[Mapping[str, Any]]] | None = None,
    legacy_40_pre_snapshot: Path | None = None,
    page_aware_40_report: Path | None = None,
    runtime_callback: Callable[[PhaseAResult], None] | None = None,
) -> PhaseAResult:
    """Run the full disposable ingestion/retrieval/citation/idempotency phase."""

    result = PhaseAResult()
    temporary_path: Path | None = None
    previous_override = getattr(db_session, "_override_database_url", None)
    with tempfile.TemporaryDirectory(prefix="pa-", dir=output_dir) as temp_name:
        temporary_path = Path(temp_name)
        old_settings = _phase_settings(temporary_path)
        parse_original = knowledge_service._parse_version
        chunk_original = knowledge_service._chunk_version
        phase_timings: dict[str, dict[str, float]] = defaultdict(dict)

        def timed_parse(db: Any, task: KnowledgeIngestionTask, version: KnowledgeDocumentVersion):
            started = time.perf_counter()
            try:
                return parse_original(db, task, version)
            finally:
                phase_timings[task.task_id]["extraction_seconds"] = time.perf_counter() - started

        def timed_chunk(db: Any, task: KnowledgeIngestionTask, version: KnowledgeDocumentVersion):
            started = time.perf_counter()
            try:
                return chunk_original(db, task, version)
            finally:
                phase_timings[task.task_id]["chunking_seconds"] = time.perf_counter() - started

        knowledge_service._parse_version = timed_parse
        knowledge_service._chunk_version = timed_chunk
        document_by_sha: dict[str, str] = {}
        try:
            database_url = f"sqlite:///{(temporary_path / 'pilot.sqlite3').as_posix()}"
            db_session.configure_database_for_tests(database_url)
            with db_session.get_session_factory()() as db:
                db.add(Organization(id=PILOT_ORG_ID, name="Page-aware Pilot Org"))
                db.add(
                    User(
                        id=PILOT_USER_ID,
                        org_id=PILOT_ORG_ID,
                        username=PILOT_USER_ID,
                        role="org_admin",
                    )
                )
                db.commit()

            for item in selected:
                sha = item.candidate.sha256
                started = time.perf_counter()
                ingestion_stage = "UPLOAD"
                try:
                    document_id, task_id, duplicate = _ingest_one(item, corpus_root)
                    document_by_sha[sha] = document_id
                    if duplicate or not task_id:
                        raise PilotError("fresh_disposable_ingestion_unexpected_duplicate")
                    ingestion_stage = "PROCESSING"
                    knowledge_service.process_ingestion(task_id)
                    ingestion_stage = "VALIDATION"
                    with db_session.get_session_factory()() as db:
                        document = db.get(KnowledgeDocument, document_id)
                        task = db.get(KnowledgeIngestionTask, task_id)
                        version = db.get(KnowledgeDocumentVersion, document.current_version_id) if document else None
                        page_count = int(
                            db.scalar(
                                select(func.count()).select_from(KnowledgePage).where(
                                    KnowledgePage.document_version_id == version.version_id
                                )
                            )
                            or 0
                        ) if version else 0
                        chunk_count = int(
                            db.scalar(
                                select(func.count()).select_from(KnowledgeChunk).where(
                                    KnowledgeChunk.document_version_id == version.version_id
                                )
                            )
                            or 0
                        ) if version else 0
                    status = task.status if task else "MISSING"
                    if (
                        not version
                        or version.file_sha256 != sha
                        or version.page_count != item.candidate.page_count
                        or page_count != item.candidate.page_count
                        or chunk_count <= 0
                        or status not in {"SUCCESS", "PARTIAL"}
                        or (version and version.ocr_status == "OCR_REQUIRED_NOT_RUN")
                    ):
                        result.failures["FAILED_INGESTIONS"].append(
                            {"sha256": sha, "reason": "INGESTION_GATE_FAILED", "status": status}
                        )
                    timing = phase_timings.get(task_id, {})
                    result.ingestion_rows.append(
                        {
                            "sha256": sha,
                            "document_id": document_id,
                            "document_version_id": version.version_id if version else None,
                            "ingestion_task_id": task_id,
                            "status": status,
                            "page_count": page_count,
                            "chunk_count": chunk_count,
                            "upload_and_ingestion_seconds": round(time.perf_counter() - started, 6),
                            "extraction_seconds": round(timing.get("extraction_seconds", 0.0), 6),
                            "chunking_seconds": round(timing.get("chunking_seconds", 0.0), 6),
                            "indexing_seconds": 0.0,
                            "indexing_mode": "KEYWORD_ONLY_NO_VECTOR_WRITE",
                        }
                    )
                except Exception as exc:
                    result.failures["FAILED_INGESTIONS"].append(
                        {
                            "sha256": sha,
                            "reason": type(exc).__name__,
                            "stage": ingestion_stage,
                        }
                    )

            chunks_by_sha, versions_by_sha = _collect_relations(selected, result, document_by_sha)
            _chunk_quality(result)
            _audit_citations(result, chunks_by_sha, versions_by_sha, minimum=citation_minimum)
            result.queryset = _build_queryset(selected, chunks_by_sha, document_by_sha)
            if len(result.queryset) < len(selected):
                result.failures["RETRIEVAL_FAILURES"].append(
                    {"reason": "QUERYSET_DOES_NOT_COVER_EVERY_SELECTED_PDF", "actual": len(result.queryset)}
                )
            _evaluate_page_aware(result)
            if runtime_callback is not None:
                runtime_callback(result)
            if trace_rows is not None:
                _run_real_hybrid_evaluation(result, trace_rows=trace_rows)
            else:
                _run_optional_legacy_hybrid(
                    result,
                    callback=legacy_callback,
                    legacy_source_to_sha=legacy_source_to_sha,
                    selected_records=manifest_rows(selected),
                )
            page_aware_40 = _page_aware_40_fixture_status(page_aware_40_report)
            legacy_40 = _run_legacy_40_stability(
                legacy_40_pre_snapshot,
                output_dir=output_dir,
            )
            result.legacy.update(
                {
                    "page_aware_synthetic_40": page_aware_40["status"],
                    "page_aware_synthetic_40_details": page_aware_40,
                    "legacy_40_fixture_regression": legacy_40["status"],
                    "legacy_40_stability_details": legacy_40,
                }
            )
            _run_idempotency(selected, corpus_root, document_by_sha, result)

            post_hash_pass = 0
            for item in selected:
                path = _resolve_source(corpus_root, item.candidate.relative_source_path)
                post_sha = _sha256_file(path)
                if post_sha == item.verification.pre_sha256 == item.candidate.sha256:
                    post_hash_pass += 1
                else:
                    result.failures["SOURCE_IMMUTABILITY_FAILURES"].append(
                        {"sha256": item.candidate.sha256, "reason": "POST_SHA256_CHANGED"}
                    )
            result.source_immutability = {
                "checked": len(selected),
                "unchanged": post_hash_pass,
                "status": "PASS" if post_hash_pass == len(selected) else "FAIL",
            }
            with db_session.get_session_factory()() as db:
                result.record_identity = {
                    "document_ids": list(db.scalars(select(KnowledgeDocument.document_id).order_by(KnowledgeDocument.document_id))),
                    "version_ids": list(db.scalars(select(KnowledgeDocumentVersion.version_id).order_by(KnowledgeDocumentVersion.version_id))),
                    "page_ids": list(db.scalars(select(KnowledgePage.page_id).order_by(KnowledgePage.page_id))),
                    "chunk_ids": list(db.scalars(select(KnowledgeChunk.chunk_id).order_by(KnowledgeChunk.chunk_id))),
                    "task_ids": list(db.scalars(select(KnowledgeIngestionTask.task_id).order_by(KnowledgeIngestionTask.task_id))),
                }
            ingestion_seconds = [row["upload_and_ingestion_seconds"] for row in result.ingestion_rows]
            extraction_seconds = [row["extraction_seconds"] for row in result.ingestion_rows]
            chunking_seconds = [row["chunking_seconds"] for row in result.ingestion_rows]
            result.ingestion_metrics = {
                "selected_pdfs": len(selected),
                "ingestion_rows": len(result.ingestion_rows),
                "successful_or_partial": sum(row["status"] in {"SUCCESS", "PARTIAL"} for row in result.ingestion_rows),
                "total_pdf_bytes": sum(item.candidate.file_size for item in selected),
                "total_pdf_pages": sum(item.candidate.page_count for item in selected),
                "total_chunks": len(result.chunks),
                "knowledge_table_counts_after_ingestion_before_idempotency_rerun": result.idempotency.get(
                    "counts_before", {}
                ),
                "documents_created": result.idempotency.get("counts_before", {}).get("documents", 0),
                "documents_reused_on_same_sha_rerun": result.idempotency.get("same_sha_reused", 0),
                "versions_created": result.idempotency.get("counts_before", {}).get("versions", 0),
                "versions_reused_on_same_sha_rerun": result.idempotency.get("same_sha_reused", 0),
                "pages_created": result.idempotency.get("counts_before", {}).get("pages", 0),
                "chunks_created": result.idempotency.get("counts_before", {}).get("chunks", 0),
                "ingestion_tasks_created": result.idempotency.get("counts_before", {}).get("tasks", 0),
                "ingestion_seconds": _distribution(ingestion_seconds),
                "extraction_seconds": _distribution(extraction_seconds),
                "chunking_seconds": _distribution(chunking_seconds),
                "indexing_seconds": {"p50": 0.0, "p90": 0.0, "p95": 0.0, "max": 0.0},
                "milvus_writes": 0,
                "postgres_writes": 0,
                "sqlite_disposable_only": True,
            }
        finally:
            knowledge_service._parse_version = parse_original
            knowledge_service._chunk_version = chunk_original
            db_session.reset_engine()
            setattr(db_session, "_override_database_url", previous_override)
            _restore_settings(old_settings)
    result.cleanup_verified = bool(temporary_path is not None and not temporary_path.exists())
    if not result.cleanup_verified:
        result.failures["ROLLBACK_FAILURES"].append({"reason": "DISPOSABLE_DIRECTORY_NOT_REMOVED"})
    return result


def _md_metric_lines(title: str, metrics: Mapping[str, Any]) -> str:
    lines = [f"# {title}", "", "ENGINEERING_EVAL / NOT_FINAL_THESIS_DATASET", ""]
    for key, value in metrics.items():
        if isinstance(value, (dict, list)):
            rendered = json.dumps(value, ensure_ascii=False, sort_keys=True)
        else:
            rendered = str(value)
        lines.append(f"- `{key}`: {rendered}")
    return "\n".join(lines)


def write_phase_reports(output_dir: Path, selected: Sequence[SelectedPilotPdf], result: PhaseAResult) -> dict[str, Any]:
    _write_json(output_dir, REPORT_FILENAMES["ingestion_json"], result.ingestion_metrics)
    _write_text(output_dir, REPORT_FILENAMES["ingestion_md"], _md_metric_lines("Page-aware Ingestion Report", result.ingestion_metrics))
    _write_text(
        output_dir,
        REPORT_FILENAMES["provenance_md"],
        _md_metric_lines(
            "Page Provenance Audit",
            {"chunk_provenance": result.provenance, "page_integrity": result.page_integrity},
        ),
    )
    _write_text(output_dir, REPORT_FILENAMES["citation_md"], _md_metric_lines("Citation Resolution Audit", result.citation_metrics))
    _write_text(output_dir, REPORT_FILENAMES["chunk_md"], _md_metric_lines("Chunk Quality Audit", result.chunk_metrics))
    _write_json(
        output_dir,
        REPORT_FILENAMES["queryset_json"],
        {
            "dataset_boundary": ["ENGINEERING_EVAL", "NOT_FINAL_THESIS_DATASET", "PROGRAMMATIC_GOLD"],
            "query_count": len(result.queryset),
            "queries": result.queryset,
        },
    )
    _write_text(
        output_dir,
        REPORT_FILENAMES["queryset_md"],
        _md_metric_lines(
            "Page-aware RAG Pilot Queryset",
            {"query_count": len(result.queryset), "generation_method": "DETERMINISTIC_CHUNK_ANCHOR_ENGINEERING_QUERY"},
        ),
    )
    _write_json(output_dir, REPORT_FILENAMES["retrieval_json"], result.retrieval_metrics)
    _write_text(output_dir, REPORT_FILENAMES["retrieval_md"], _md_metric_lines("Retrieval Evaluation", result.retrieval_metrics))
    _write_text(output_dir, REPORT_FILENAMES["legacy_md"], _md_metric_lines("Legacy KB Regression", result.legacy))
    _write_text(output_dir, REPORT_FILENAMES["hybrid_md"], _md_metric_lines("Hybrid RAG Analysis", result.hybrid))
    _write_text(
        output_dir,
        REPORT_FILENAMES["failure_md"],
        _md_metric_lines(
            "Failure Case Analysis",
            {key: value for key, value in sorted(result.failures.items())},
        ),
    )
    _write_text(output_dir, REPORT_FILENAMES["idempotency_md"], _md_metric_lines("Idempotency Report", result.idempotency))
    rollback = {
        "status": "PASS" if result.cleanup_verified else "FAIL",
        "cleanup_verified": result.cleanup_verified,
        "identification_strategy": "manifest_sha256_plus_document_version_task_ids",
        "record_identity": result.record_identity,
        "production_cleanup_performed": False,
        "production_writes": 0,
    }
    _write_text(output_dir, REPORT_FILENAMES["rollback_md"], _md_metric_lines("Rollback Readiness", rollback))

    hard_gates = {
        "selected_50_unique_native_pdfs": len(selected) == 50
        and len({item.candidate.sha256 for item in selected}) == 50
        and not any(item.verification.ocr_required for item in selected),
        "all_ingestions_success_or_partial": result.ingestion_metrics.get("successful_or_partial") == len(selected),
        "chunk_page_provenance_100_percent": result.provenance.get("coverage") == 1.0,
        "citation_sample_at_least_100": result.citation_metrics.get("sample_size", 0) >= 100,
        "citation_structural_and_text_100_percent": all(
            result.citation_metrics.get(key) == 1.0
            for key in (
                "citation_resolvable_rate",
                "correct_document_citation_rate",
                "correct_page_citation_rate",
                "page_evidence_text_verification_rate",
            )
        ),
        "queryset_covers_50_pdfs": len(result.queryset) >= 50,
        "page_integrity_has_no_extraction_failure_or_encoding_anomaly": not result.failures.get(
            "PAGE_EXTRACTION_FAILURES"
        ),
        "page_aware_40_engineering_fixture_pass": result.legacy.get("page_aware_synthetic_40") == "PASS",
        "legacy_40_stability_pass": result.legacy.get("legacy_40_fixture_regression") == "PASS",
        "real_hybrid_executed": result.hybrid.get("execution_status") == "EXECUTED"
        and result.hybrid.get("status") in {"PASS", "PARTIAL"},
        "idempotency": result.idempotency.get("status") == "PASS",
        "source_pdf_immutability": result.source_immutability.get("status") == "PASS",
        "cleanup_verified": result.cleanup_verified,
        "no_postgres_or_milvus_writes": result.ingestion_metrics.get("postgres_writes") == 0
        and result.ingestion_metrics.get("milvus_writes") == 0,
    }
    summary = {
        "pilot_id": PILOT_ID,
        "evaluation_type": "ENGINEERING_PAGE_AWARE_RAG_PILOT",
        "not_evaluation_type": ["NOT_FINAL_THESIS_DATASET", "NO_LIVE_LLM", "NO_AGRONOMIC_ACCURACY_CLAIM"],
        "page_aware_rag_50_pdf_pilot_status": "COMPLETE" if all(hard_gates.values()) else "PARTIAL",
        "hard_gates": hard_gates,
        "ingestion": result.ingestion_metrics,
        "provenance": result.provenance,
        "page_integrity": result.page_integrity,
        "citation": result.citation_metrics,
        "chunk_quality": result.chunk_metrics,
        "retrieval": result.retrieval_metrics,
        "idempotency": result.idempotency,
        "source_immutability": result.source_immutability,
        "rollback": rollback,
        "legacy": result.legacy,
        "hybrid": result.hybrid,
        "failed_ingestions": result.failures.get("FAILED_INGESTIONS", []),
        "page_extraction_failures": result.failures.get("PAGE_EXTRACTION_FAILURES", []),
        "provenance_gaps": result.failures.get("PROVENANCE_GAPS", []),
        "citation_failures": result.failures.get("CITATION_FAILURES", []),
        "retrieval_failures": result.failures.get("RETRIEVAL_FAILURES", []),
        "hybrid_merge_failures": result.failures.get("HYBRID_MERGE_FAILURES", []),
        "duplicate_handling_issues": result.failures.get("DUPLICATE_HANDLING_ISSUES", []),
        "production_postgres_writes": 0,
        "production_schema_changed": False,
        "sqlite_governance_promoted": False,
        "milvus_writes": 0,
        "legacy_milvus_modified": False,
        "live_llm_used": False,
        "answer_generation_eval": "DEFERRED_TO_LIVE_LLM_STAGE",
    }
    _write_json(output_dir, REPORT_FILENAMES["summary_json"], summary)
    return summary


def validate_known_baseline(pool: LoadedPool) -> None:
    if pool.physical_eligible_count != EXPECTED_PHYSICAL_ELIGIBLE:
        raise PilotError(
            f"physical_eligible_baseline_mismatch:{pool.physical_eligible_count}/{EXPECTED_PHYSICAL_ELIGIBLE}"
        )
    if pool.unique_eligible_count != EXPECTED_UNIQUE_ELIGIBLE:
        raise PilotError(f"unique_eligible_baseline_mismatch:{pool.unique_eligible_count}/{EXPECTED_UNIQUE_ELIGIBLE}")
    if pool.unique_topic_counts != EXPECTED_UNIQUE_TOPIC_COUNTS:
        raise PilotError("unique_topic_distribution_baseline_mismatch")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Disposable Page-aware RAG 50-PDF Phase-A runner")
    parser.add_argument("--audit-root", type=Path, required=True)
    parser.add_argument("--corpus-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--execute-phase-a",
        action="store_true",
        help="Without this flag only deterministic selection and manifests are produced.",
    )
    parser.add_argument(
        "--allow-baseline-count-mismatch",
        action="store_true",
        help="Testing/regenerated-audit escape hatch; formal 20260811 run must not use it.",
    )
    parser.add_argument(
        "--legacy-readonly-callback",
        default=None,
        help="Optional module:function callback(query=..., top_k=...) returning read-only Legacy hits.",
    )
    parser.add_argument(
        "--legacy-40-pre-snapshot",
        type=Path,
        default=None,
        help="Pre-Pilot 40-query Legacy stability snapshot; the formal run repeats and compares it.",
    )
    parser.add_argument(
        "--page-aware-40-report",
        type=Path,
        default=None,
        help="Runtime report from the existing isolated 40-case Page-aware engineering fixture.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    output_dir = ensure_runtime_output(args.output_dir)
    pool = load_eligible_pool(args.audit_root)
    if not args.allow_baseline_count_mismatch:
        validate_known_baseline(pool)
    selected, exclusions = deterministic_select(pool.candidates, corpus_root=args.corpus_root)
    if len(selected) != 50:
        raise PilotError(f"pilot_selection_count_mismatch:{len(selected)}/50")
    write_manifest(output_dir, pool=pool, selected=selected, exclusions=exclusions)
    if not args.execute_phase_a:
        print(
            json.dumps(
                {
                    "status": "SELECTION_ONLY",
                    "selected": len(selected),
                    "unique_sha256": len({item.candidate.sha256 for item in selected}),
                    "ocr_required": sum(item.verification.ocr_required for item in selected),
                },
                ensure_ascii=False,
            )
        )
        return 0
    callback = _load_callback(args.legacy_readonly_callback)
    result = run_phase_a(
        selected=selected,
        corpus_root=args.corpus_root,
        output_dir=output_dir,
        legacy_source_to_sha=pool.legacy_source_to_sha,
        trace_rows=pool.trace_rows,
        legacy_callback=callback,
        legacy_40_pre_snapshot=args.legacy_40_pre_snapshot,
        page_aware_40_report=args.page_aware_40_report,
    )
    summary = write_phase_reports(output_dir, selected, result)
    print(
        json.dumps(
            {
                "status": summary["page_aware_rag_50_pdf_pilot_status"],
                "selected": len(selected),
                "milvus_writes": 0,
                "postgres_writes": 0,
                "live_llm_used": False,
            },
            ensure_ascii=False,
        )
    )
    return 0 if summary["page_aware_rag_50_pdf_pilot_status"] == "COMPLETE" else 2


if __name__ == "__main__":
    raise SystemExit(main())
