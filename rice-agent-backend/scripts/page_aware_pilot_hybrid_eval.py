from __future__ import annotations

import math
import os
import re
import statistics
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from pathlib import Path, PureWindowsPath
from typing import Any, Iterable, Iterator, Mapping, Sequence


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_EXACT_TRACE_STATUSES = frozenset({"EXACT_ORIGINAL_FILENAME"})
_METRIC_KS = (1, 3, 5)


@dataclass(frozen=True)
class QueryCase:
    case_id: str
    query: str
    gold_sha256: str
    gold_page: int
    gold_chunk_id: str | None = None
    evidence_excerpt: str = ""
    topic: str = ""
    query_mode: str = "RULE_CONSTRUCTED_METADATA_ASSISTED"
    anchors: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        normalized_sha = self.gold_sha256.strip().lower()
        if not self.case_id.strip():
            raise ValueError("case_id is required")
        if not self.query.strip():
            raise ValueError("query is required")
        if not _SHA256_RE.fullmatch(normalized_sha):
            raise ValueError("gold_sha256 must be a 64-character hexadecimal digest")
        if self.gold_page < 1:
            raise ValueError("gold_page must be one-based")
        object.__setattr__(self, "gold_sha256", normalized_sha)

    @property
    def query_id(self) -> str:
        """Compatibility alias for pilot runners that call cases query IDs."""

        return self.case_id


@dataclass(frozen=True)
class EvalHit:
    mode: str
    rank: int
    raw_score: float
    source_kind: str
    mapped_sha256: str | None
    mapping_status: str
    page_start: int | None
    page_end: int | None
    knowledge_id: str
    chunk_id: str | None = None
    source_reference: str | None = None

    def is_gold_document(self, case: QueryCase) -> bool:
        return self.mapped_sha256 == case.gold_sha256

    def is_gold_page(self, case: QueryCase) -> bool:
        return (
            self.is_gold_document(case)
            and self.page_start is not None
            and self.page_end is not None
            and self.page_start <= case.gold_page <= self.page_end
        )


@dataclass(frozen=True)
class LegacySourceShaIndex:
    source_to_sha256: Mapping[str, str]
    ambiguous_sources: frozenset[str] = field(default_factory=frozenset)
    rejected_row_count: int = 0

    def resolve(self, source_file: str | None) -> tuple[str | None, str]:
        normalized = normalize_legacy_source(source_file)
        if not normalized:
            return None, "LEGACY_SOURCE_EMPTY"
        if normalized in self.ambiguous_sources:
            return None, "LEGACY_SOURCE_AMBIGUOUS"
        sha256 = self.source_to_sha256.get(normalized)
        if sha256:
            return sha256, "EXACT_NORMALIZED_SOURCE_FILE"
        return None, "LEGACY_SOURCE_UNMAPPED"


def normalize_legacy_source(value: str | None) -> str:
    """Normalize a complete legacy source key without fuzzy/basename matching."""

    if value is None:
        return ""
    normalized = unicodedata.normalize("NFKC", str(value)).strip()
    if not normalized or "\x00" in normalized:
        return ""
    normalized = normalized.replace("/", "\\")
    while normalized.startswith(".\\"):
        normalized = normalized[2:]
    normalized = re.sub(r"\\{2,}", r"\\", normalized)
    return normalized.casefold()


def build_legacy_source_sha_index(
    trace_rows: Iterable[Mapping[str, Any]],
    *,
    exact_statuses: frozenset[str] = _EXACT_TRACE_STATUSES,
) -> LegacySourceShaIndex:
    """Build a strict source-file-to-SHA index from audited exact mappings.

    A normalized source that points at more than one distinct SHA is retained as
    ambiguous and can never count as a retrieval success.  No title, basename,
    suffix, or path-existence heuristic is used.
    """

    candidates: dict[str, set[str]] = {}
    rejected = 0
    for row in trace_rows:
        status = str(row.get("source_mapping_status") or "").strip().upper()
        source = normalize_legacy_source(row.get("source_file"))
        sha256 = str(row.get("matched_pdf_sha256") or "").strip().lower()
        if status not in exact_statuses or not source or not _SHA256_RE.fullmatch(sha256):
            rejected += 1
            continue
        candidates.setdefault(source, set()).add(sha256)

    ambiguous = frozenset(source for source, shas in candidates.items() if len(shas) != 1)
    unique = {
        source: next(iter(shas))
        for source, shas in candidates.items()
        if source not in ambiguous
    }
    return LegacySourceShaIndex(
        source_to_sha256=unique,
        ambiguous_sources=ambiguous,
        rejected_row_count=rejected,
    )


@contextmanager
def offline_legacy_environment(local_model_path: str | Path | None = None) -> Iterator[None]:
    """Temporarily force Hugging Face/Transformers into process-local offline mode.

    This helper only mutates ``os.environ`` for the lifetime of the context and
    restores every prior value.  It never writes a dotenv file or downloads a
    model.  Callers should enter it before importing application settings when
    they also need ``RAG_MODEL_LOCAL_ONLY`` reflected in the settings singleton.
    """

    updates = {
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "TOKENIZERS_PARALLELISM": "false",
        "NO_PROXY": "127.0.0.1,localhost",
        "no_proxy": "127.0.0.1,localhost",
    }
    if local_model_path is not None:
        updates["RAG_MODEL_LOCAL_ONLY"] = "true"
        updates["RAG_MODEL_LOCAL_PATH"] = str(Path(local_model_path))
    # Pymilvus inherits proxy variables and can incorrectly route the local
    # 127.0.0.1 gRPC connection through an HTTP proxy.  Remove them only for
    # this context and restore the exact process environment afterwards.
    proxy_keys = {
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    }
    touched = set(updates) | proxy_keys
    previous = {key: os.environ.get(key) for key in touched}
    for key in proxy_keys:
        os.environ.pop(key, None)
    os.environ.update(updates)
    try:
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _items(value: Any) -> list[Any]:
    if value is None:
        return []
    if hasattr(value, "results"):
        return list(value.results)
    if isinstance(value, Mapping) and "results" in value:
        return list(value["results"])
    return list(value)


def _value(item: Any, name: str, default: Any = None) -> Any:
    if isinstance(item, Mapping):
        return item.get(name, default)
    return getattr(item, name, default)


def page_aware_hits_to_evidence(hits_or_response: Any) -> list[Any]:
    """Convert Page-aware search hits exactly as the RAG service does."""

    from app.schemas.search import EvidenceItem

    evidence: list[EvidenceItem] = []
    for hit in _items(hits_or_response):
        evidence.append(
            EvidenceItem(
                knowledge_id=str(_value(hit, "chunk_id")),
                topic_no="PDF_KB",
                topic_name="VERSIONED_PDF_KNOWLEDGE",
                source_file=str(_value(hit, "document_access_reference")),
                source_title=str(_value(hit, "title")),
                section_path=str(_value(hit, "citation_label")),
                content=str(_value(hit, "snippet")),
                score=float(_value(hit, "retrieval_score", 0.0)),
                document_id=_value(hit, "document_id"),
                document_version_id=_value(hit, "document_version_id"),
                chunk_id=_value(hit, "chunk_id"),
                page_start=_value(hit, "page_start"),
                page_end=_value(hit, "page_end"),
                citation_label=_value(hit, "citation_label"),
                citation_resolver_reference=(
                    f"/api/knowledge/citations/{_value(hit, 'chunk_id')}"
                ),
                document_access_reference=_value(hit, "document_access_reference"),
                source_id=_value(hit, "source_id"),
                file_sha256=_value(hit, "file_sha256"),
                is_ocr_text=bool(_value(hit, "is_ocr_text", False)),
                knowledge_status=_value(hit, "knowledge_status"),
                document_version=_value(hit, "version_number"),
            )
        )
    return evidence


def legacy_hits_to_evidence(hits_or_response: Any) -> list[Any]:
    """Validate Legacy search results as the shared RAG EvidenceItem schema."""

    from app.schemas.search import EvidenceItem

    evidence: list[EvidenceItem] = []
    for hit in _items(hits_or_response):
        if isinstance(hit, EvidenceItem):
            evidence.append(hit)
        elif hasattr(hit, "model_dump"):
            evidence.append(EvidenceItem.model_validate(hit.model_dump()))
        else:
            evidence.append(EvidenceItem.model_validate(hit))
    return evidence


def _safe_source_reference(source_file: str | None) -> str | None:
    if not source_file:
        return None
    normalized = unicodedata.normalize("NFKC", str(source_file)).replace("/", "\\").strip()
    path = PureWindowsPath(normalized)
    if path.drive or path.root or ".." in path.parts:
        return None
    return normalized


def _evidence_identity(item: Any) -> str:
    return str(_value(item, "chunk_id") or _value(item, "knowledge_id") or "")


def _to_eval_hits(
    evidence: Sequence[Any],
    *,
    mode: str,
    source_kinds: Mapping[int, str] | None,
    legacy_index: LegacySourceShaIndex,
) -> list[EvalHit]:
    hits: list[EvalHit] = []
    for rank, item in enumerate(evidence, 1):
        source_kind = (
            source_kinds.get(id(item), "UNKNOWN")
            if source_kinds is not None
            else ("PAGE_AWARE" if _value(item, "topic_no") == "PDF_KB" else "LEGACY")
        )
        if source_kind == "PAGE_AWARE":
            raw_sha = str(_value(item, "file_sha256") or "").strip().lower()
            if _SHA256_RE.fullmatch(raw_sha):
                mapped_sha, mapping_status = raw_sha, "DIRECT_FILE_SHA256"
            else:
                mapped_sha, mapping_status = None, "PAGE_AWARE_FILE_SHA256_INVALID"
        else:
            mapped_sha, mapping_status = legacy_index.resolve(_value(item, "source_file"))
        hits.append(
            EvalHit(
                mode=mode,
                rank=rank,
                raw_score=float(_value(item, "score", 0.0)),
                source_kind=source_kind,
                mapped_sha256=mapped_sha,
                mapping_status=mapping_status,
                page_start=_optional_int(_value(item, "page_start")),
                page_end=_optional_int(_value(item, "page_end")),
                knowledge_id=str(_value(item, "knowledge_id") or ""),
                chunk_id=(str(_value(item, "chunk_id")) if _value(item, "chunk_id") else None),
                source_reference=_safe_source_reference(_value(item, "source_file")),
            )
        )
    return hits


def _optional_int(value: Any) -> int | None:
    return None if value is None else int(value)


def _first_ranks(case: QueryCase, hits: Sequence[EvalHit]) -> tuple[int | None, int | None]:
    doc_rank = next((hit.rank for hit in hits if hit.is_gold_document(case)), None)
    page_rank = next((hit.rank for hit in hits if hit.is_gold_page(case)), None)
    return doc_rank, page_rank


def _percentile(values: Sequence[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * probability
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] + ((ordered[upper] - ordered[lower]) * fraction)


def _distribution(values: Sequence[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "min": None, "p50": None, "p95": None, "max": None, "mean": None}
    return {
        "count": len(values),
        "min": round(min(values), 6),
        "p50": round(float(_percentile(values, 0.50)), 6),
        "p95": round(float(_percentile(values, 0.95)), 6),
        "max": round(max(values), 6),
        "mean": round(statistics.fmean(values), 6),
    }


def _rank_metrics(
    rows: Sequence[Mapping[str, int | None]],
    *,
    page_applicable: bool,
) -> dict[str, Any]:
    denominator = len(rows)
    document_ranks = [row.get("document_rank") for row in rows]
    document = {
        "denominator": denominator,
        "recall_at": {
            str(k): (sum(rank is not None and rank <= k for rank in document_ranks) / denominator if denominator else None)
            for k in _METRIC_KS
        },
        "mrr": (
            sum((1.0 / rank) if rank is not None else 0.0 for rank in document_ranks) / denominator
            if denominator
            else None
        ),
    }
    if not page_applicable:
        page: dict[str, Any] = {
            "status": "NOT_APPLICABLE_LEGACY_HAS_NO_PAGE_PROVENANCE",
            "denominator": 0,
            "hit_at": {str(k): None for k in _METRIC_KS},
            "mrr": None,
        }
    else:
        page_ranks = [row.get("page_rank") for row in rows]
        page = {
            "status": "APPLICABLE",
            "denominator": denominator,
            "hit_at": {
                str(k): (sum(rank is not None and rank <= k for rank in page_ranks) / denominator if denominator else None)
                for k in _METRIC_KS
            },
            "mrr": (
                sum((1.0 / rank) if rank is not None else 0.0 for rank in page_ranks) / denominator
                if denominator
                else None
            ),
        }
    return {"document": document, "page": page}


def _public_error(exc: Exception) -> dict[str, str]:
    return {"error_type": type(exc).__name__}


def _case_hits_payload(hits: Sequence[EvalHit], case: QueryCase) -> list[dict[str, Any]]:
    payload: list[dict[str, Any]] = []
    for hit in hits:
        item = asdict(hit)
        item["is_gold_document"] = hit.is_gold_document(case)
        item["is_gold_page"] = hit.is_gold_page(case)
        payload.append(item)
    return payload


def _source_distribution(case_hits: Sequence[Sequence[EvalHit]]) -> dict[str, Any]:
    rank_one: dict[str, int] = {}
    top_k: dict[str, int] = {}
    for hits in case_hits:
        if hits:
            rank_one[hits[0].source_kind] = rank_one.get(hits[0].source_kind, 0) + 1
        for hit in hits:
            top_k[hit.source_kind] = top_k.get(hit.source_kind, 0) + 1
    total_rank_one = sum(rank_one.values())
    total_top_k = sum(top_k.values())
    return {
        "rank_one_count": rank_one,
        "rank_one_fraction": {
            key: value / total_rank_one for key, value in sorted(rank_one.items())
        } if total_rank_one else {},
        "top_k_count": top_k,
        "top_k_fraction": {
            key: value / total_top_k for key, value in sorted(top_k.items())
        } if total_top_k else {},
    }


def evaluate_queries(
    db: Any,
    org_id: str,
    cases: Sequence[QueryCase],
    trace_rows: Iterable[Mapping[str, Any]],
    top_k: int = 5,
    enable_legacy: bool = True,
) -> dict[str, Any]:
    """Evaluate Page-aware, Legacy, and reciprocal-rank-fused Hybrid retrieval.

    This function performs only read-only searches.  It does not commit the DB,
    write files, call an LLM, or mutate Milvus.  A Legacy failure is treated as
    a global Legacy/Hybrid block to avoid repeated connection timeouts; every
    Page-aware case still runs and remains independently reportable.
    """

    if not org_id:
        raise ValueError("org_id is required")
    if top_k < max(_METRIC_KS) or top_k > 20:
        raise ValueError("top_k must be between 5 and 20")
    normalized_cases = list(cases)
    if any(not isinstance(case, QueryCase) for case in normalized_cases):
        raise TypeError("cases must contain QueryCase values")

    legacy_index = build_legacy_source_sha_index(trace_rows)

    with offline_legacy_environment():
        from app.schemas.knowledge import KnowledgeSearchRequest
        from app.services import knowledge_service

        if enable_legacy:
            from app.services import rag_service, search_service
            # Ensure this pilot measures a real encode/search pass rather than a
            # result left in this process by an earlier diagnostic call.
            search_service.clear_caches()
        else:
            rag_service = None
            search_service = None

        page_metric_rows: list[dict[str, int | None]] = []
        legacy_metric_rows: list[dict[str, int | None]] = []
        hybrid_metric_rows: list[dict[str, int | None]] = []
        page_latencies: list[float] = []
        legacy_latencies: list[float] = []
        hybrid_merge_latencies: list[float] = []
        hybrid_end_to_end_latencies: list[float] = []
        page_scores: list[float] = []
        legacy_scores: list[float] = []
        hybrid_scores: dict[str, list[float]] = {"LEGACY": [], "PAGE_AWARE": [], "UNKNOWN": []}
        hybrid_case_hits: list[list[EvalHit]] = []
        case_payloads: list[dict[str, Any]] = []
        failure_cases: list[dict[str, Any]] = []
        merge_loss_cases: list[dict[str, Any]] = []
        legacy_block: dict[str, Any] | None = None
        legacy_calls_attempted = 0

        for case in normalized_cases:
            case_failures: list[str] = []
            page_error: dict[str, str] | None = None
            page_started = time.perf_counter()
            try:
                page_response = knowledge_service.search_documents(
                    db,
                    org_id=org_id,
                    request=KnowledgeSearchRequest(query=case.query, top_k=top_k),
                )
                page_evidence = page_aware_hits_to_evidence(page_response)
            except Exception as exc:  # one bad Page-aware case must not hide the rest
                page_evidence = []
                page_error = _public_error(exc)
                case_failures.append("PAGE_AWARE_RETRIEVAL_ERROR")
            page_latency = (time.perf_counter() - page_started) * 1000.0
            page_latencies.append(page_latency)
            page_hits = _to_eval_hits(
                page_evidence,
                mode="PAGE_AWARE",
                source_kinds={id(item): "PAGE_AWARE" for item in page_evidence},
                legacy_index=legacy_index,
            )
            page_scores.extend(hit.raw_score for hit in page_hits)
            page_doc_rank, page_page_rank = _first_ranks(case, page_hits)
            page_metric_rows.append({"document_rank": page_doc_rank, "page_rank": page_page_rank})
            if page_error is None:
                if not page_hits:
                    case_failures.append("PAGE_AWARE_NO_HITS")
                elif page_doc_rank is None:
                    case_failures.append("PAGE_AWARE_DOC_MISS")
                elif page_page_rank is None:
                    case_failures.append("PAGE_AWARE_PAGE_MISS")

            legacy_hits: list[EvalHit] = []
            legacy_evidence: list[Any] = []
            legacy_error: dict[str, str] | None = None
            legacy_doc_rank: int | None = None
            hybrid_hits: list[EvalHit] = []
            hybrid_doc_rank: int | None = None
            hybrid_page_rank: int | None = None

            if enable_legacy and legacy_block is None:
                legacy_started = time.perf_counter()
                legacy_calls_attempted += 1
                try:
                    legacy_response = search_service.search(
                        request_id=f"page-aware-pilot-{case.case_id}",
                        query=case.query,
                        top_k=top_k,
                    )
                    legacy_evidence = legacy_hits_to_evidence(legacy_response)
                except Exception as exc:
                    legacy_error = _public_error(exc)
                    legacy_block = {"case_id": case.case_id, **legacy_error}
                    case_failures.append("LEGACY_RETRIEVAL_ERROR")
                legacy_latency = (time.perf_counter() - legacy_started) * 1000.0
                legacy_latencies.append(legacy_latency)

                if legacy_error is None:
                    legacy_hits = _to_eval_hits(
                        legacy_evidence,
                        mode="LEGACY",
                        source_kinds={id(item): "LEGACY" for item in legacy_evidence},
                        legacy_index=legacy_index,
                    )
                    legacy_scores.extend(hit.raw_score for hit in legacy_hits)
                    legacy_doc_rank, _ = _first_ranks(case, legacy_hits)
                    legacy_metric_rows.append({"document_rank": legacy_doc_rank, "page_rank": None})
                    if not legacy_hits:
                        case_failures.append("LEGACY_NO_HITS")
                    elif all(hit.mapped_sha256 is None for hit in legacy_hits):
                        if any(hit.mapping_status == "LEGACY_SOURCE_AMBIGUOUS" for hit in legacy_hits):
                            case_failures.append("LEGACY_SOURCE_AMBIGUOUS")
                        else:
                            case_failures.append("LEGACY_SOURCE_UNMAPPED")
                    if legacy_doc_rank is None:
                        case_failures.append("LEGACY_DOC_MISS")

                    source_kinds = {id(item): "LEGACY" for item in legacy_evidence}
                    source_kinds.update({id(item): "PAGE_AWARE" for item in page_evidence})
                    hybrid_started = time.perf_counter()
                    merged = rag_service._merge_evidence(legacy_evidence, page_evidence, top_k)
                    hybrid_latency = (time.perf_counter() - hybrid_started) * 1000.0
                    hybrid_merge_latencies.append(hybrid_latency)
                    hybrid_end_to_end_latencies.append(
                        page_latency + legacy_latency + hybrid_latency
                    )
                    hybrid_hits = _to_eval_hits(
                        merged,
                        mode="HYBRID",
                        source_kinds=source_kinds,
                        legacy_index=legacy_index,
                    )
                    hybrid_case_hits.append(hybrid_hits)
                    for hit in hybrid_hits:
                        hybrid_scores.setdefault(hit.source_kind, []).append(hit.raw_score)
                    hybrid_doc_rank, hybrid_page_rank = _first_ranks(case, hybrid_hits)
                    hybrid_metric_rows.append(
                        {"document_rank": hybrid_doc_rank, "page_rank": hybrid_page_rank}
                    )

                    upstream_doc_hit = legacy_doc_rank is not None or page_doc_rank is not None
                    upstream_page_hit = page_page_rank is not None
                    identities_legacy = {_evidence_identity(item) for item in legacy_evidence} - {""}
                    identities_page = {_evidence_identity(item) for item in page_evidence} - {""}
                    cross_source_collisions = identities_legacy & identities_page
                    gold_doc_identities = {
                        (hit.chunk_id or hit.knowledge_id)
                        for hit in [*legacy_hits, *page_hits]
                        if hit.is_gold_document(case)
                    }
                    gold_page_identities = {
                        (hit.chunk_id or hit.knowledge_id)
                        for hit in page_hits
                        if hit.is_gold_page(case)
                    }
                    gold_doc_collision = bool(cross_source_collisions & gold_doc_identities)
                    gold_page_collision = bool(cross_source_collisions & gold_page_identities)
                    losses: list[str] = []
                    if upstream_doc_hit and hybrid_doc_rank is None:
                        losses.append(
                            "HYBRID_IDENTITY_COLLISION"
                            if gold_doc_collision
                            else "HYBRID_RANK_FUSION_TRUNCATION"
                        )
                    if upstream_page_hit and hybrid_page_rank is None:
                        losses.append(
                            "HYBRID_PAGE_IDENTITY_COLLISION"
                            if gold_page_collision
                            else "HYBRID_PAGE_RANK_FUSION_TRUNCATION"
                        )
                    if not upstream_doc_hit:
                        case_failures.append("HYBRID_UPSTREAM_BOTH_MISS")
                    for loss in losses:
                        if loss not in case_failures:
                            case_failures.append(loss)
                    if losses:
                        merge_loss_cases.append(
                            {
                                "case_id": case.case_id,
                                "loss_codes": losses,
                                "legacy_document_rank": legacy_doc_rank,
                                "page_document_rank": page_doc_rank,
                                "page_page_rank": page_page_rank,
                            }
                        )
            elif enable_legacy:
                case_failures.append("LEGACY_SKIPPED_AFTER_BLOCK")

            if case_failures:
                failure_cases.append({"case_id": case.case_id, "codes": list(dict.fromkeys(case_failures))})
            case_payloads.append(
                {
                    "case_id": case.case_id,
                    "gold_sha256": case.gold_sha256,
                    "gold_page": case.gold_page,
                    "page_aware": {
                        "document_rank": page_doc_rank,
                        "page_rank": page_page_rank,
                        "latency_ms": round(page_latency, 6),
                        "error": page_error,
                        "hits": _case_hits_payload(page_hits, case),
                    },
                    "legacy": {
                        "document_rank": legacy_doc_rank,
                        "page_rank": None,
                        "error": legacy_error,
                        "hits": _case_hits_payload(legacy_hits, case),
                    },
                    "hybrid": {
                        "document_rank": hybrid_doc_rank,
                        "page_rank": hybrid_page_rank,
                        "hits": _case_hits_payload(hybrid_hits, case),
                    },
                    "failure_codes": list(dict.fromkeys(case_failures)),
                }
            )

    page_failed_count = sum(
        case["page_aware"]["error"] is not None for case in case_payloads
    )
    page_status = "PASS" if page_failed_count == 0 else (
        "BLOCKED" if page_failed_count == len(normalized_cases) and normalized_cases else "PARTIAL"
    )
    if not enable_legacy:
        legacy_status = "DISABLED"
        hybrid_status = "NOT_RUN_LEGACY_DISABLED"
        legacy_metrics = None
        hybrid_metrics = None
    elif legacy_block is not None:
        legacy_status = "BLOCKED"
        hybrid_status = "BLOCKED_LEGACY_UNAVAILABLE"
        legacy_metrics = None
        hybrid_metrics = None
    else:
        legacy_status = "PASS"
        legacy_metrics = _rank_metrics(legacy_metric_rows, page_applicable=False)
        hybrid_metrics = _rank_metrics(hybrid_metric_rows, page_applicable=True)
        hybrid_quality_issue = bool(merge_loss_cases) or any(
            row.get("document_rank") is None or row.get("page_rank") is None
            for row in hybrid_metric_rows
        )
        hybrid_status = "PARTIAL" if hybrid_quality_issue else "PASS"

    overall_status = "PASS"
    if page_status == "BLOCKED":
        overall_status = "BLOCKED"
    elif (
        page_status != "PASS"
        or (enable_legacy and legacy_status != "PASS")
        or hybrid_status == "PARTIAL"
    ):
        overall_status = "PARTIAL"

    return {
        "status": overall_status,
        "query_count": len(normalized_cases),
        "top_k": top_k,
        "metric_rank_semantics": "RAW_EVIDENCE_RANK_NO_DOCUMENT_DEDUPLICATION",
        "page_aware": {
            "status": page_status,
            "metrics": _rank_metrics(page_metric_rows, page_applicable=True),
            "latency_ms": _distribution(page_latencies),
            "score_distribution": _distribution(page_scores),
        },
        "legacy": {
            "status": legacy_status,
            "metrics": legacy_metrics,
            "latency_ms": _distribution(legacy_latencies),
            "score_distribution": _distribution(legacy_scores),
            "calls_attempted": legacy_calls_attempted,
            "block": legacy_block,
            "page_metric_status": "NOT_APPLICABLE_LEGACY_HAS_NO_PAGE_PROVENANCE",
        },
        "hybrid": {
            "status": hybrid_status,
            "execution_status": (
                "EXECUTED" if hybrid_status in {"PASS", "PARTIAL"} else hybrid_status
            ),
            "metrics": hybrid_metrics,
            "merge_latency_ms": _distribution(hybrid_merge_latencies),
            "end_to_end_retrieval_latency_ms": _distribution(hybrid_end_to_end_latencies),
            "score_distribution_by_source": {
                key: _distribution(values)
                for key, values in sorted(hybrid_scores.items())
                if values
            },
            "source_distribution": _source_distribution(hybrid_case_hits),
            "merge_policy": "RECIPROCAL_RANK_FUSION_BY_RETRIEVER_RANK",
            "tie_break_policy": "CITATION_CAPABLE_THEN_FIRST_SEEN",
            "score_calibration_warning": (
                "RAW_SCORES_RETAINED_FOR_DIAGNOSTICS_NOT_USED_FOR_CROSS_RETRIEVER_ORDER"
            ),
            "merge_loss_count": len(merge_loss_cases),
            "merge_loss_cases": merge_loss_cases,
        },
        "legacy_source_index": {
            "unique_source_count": len(legacy_index.source_to_sha256),
            "ambiguous_source_count": len(legacy_index.ambiguous_sources),
            "rejected_row_count": legacy_index.rejected_row_count,
            "mapping_policy": "STRICT_EXACT_NORMALIZED_SOURCE_FILE_ONLY",
        },
        "failure_count": len(failure_cases),
        "failure_cases": failure_cases,
        "cases": case_payloads,
    }


__all__ = [
    "EvalHit",
    "LegacySourceShaIndex",
    "QueryCase",
    "build_legacy_source_sha_index",
    "evaluate_queries",
    "legacy_hits_to_evidence",
    "normalize_legacy_source",
    "offline_legacy_environment",
    "page_aware_hits_to_evidence",
]
