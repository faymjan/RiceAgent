"""Provision the approved five-document Page-aware live corpus.

This runner deliberately accepts only the frozen Pilot manifest, performs a
complete source identity preflight before writing, and uses the production
knowledge service rather than a parallel store.  Its only database writes are
KnowledgeDocument/Version/Page/Chunk/IngestionTask rows for this batch.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

import fitz
from sqlalchemy import delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from starlette.datastructures import Headers, UploadFile

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings  # noqa: E402
from app.db.models import (  # noqa: E402
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgeIngestionTask,
    KnowledgePage,
    Organization,
)
from app.db.session import get_session_factory  # noqa: E402
from app.services import knowledge_service  # noqa: E402


SYSTEM_ACTOR_ID = "system_page_aware_provisioner"
PILOT_ID = "PAGE_AWARE_RAG_PILOT_20260811"
APPROVED_SHA256S = (
    "0f5a2a88c221c4d96b0aae4a5deaf86da8d3e3fe6d3a533f1fe8d8efd218971f",
    "66507697d3a86f2d425e1c01d06a43dd3ea2ee4a815c2272fef936b55e62e8bc",
    "6a9093a1f2dd26f9438e287fa82842b86163e0cd68ce0542f711df718544c0f1",
    "803837c835d44082eb37b4d67182642d779eb50797d9d116f5b8fdb6baf55a69",
    "87197ed563a12a26a51fefa2c5d3143bb8f7627599a802ef2c14039cc39fc870",
)


class ProvisioningError(RuntimeError):
    """Fail-closed provisioning error with no claim of a ready corpus."""


@dataclass(frozen=True)
class SelectedDocument:
    pilot_index: int
    title: str
    topic: str
    original_filename: str
    relative_source_path: str
    sha256: str
    page_count: int
    file_size: int
    query_id: str | None
    query: str | None
    gold_page: int | None


@dataclass(frozen=True)
class SourceVerification:
    sha256: str
    exists: bool
    file_size: int
    page_count: int
    native_text_pages: int
    expected_file_size: int
    expected_page_count: int
    expected_sha256: str
    status: str


def _utc_stamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def default_batch_id() -> str:
    return f"page_aware_live_v1_20260813_{_utc_stamp()}"


def _safe_relative_path(value: str) -> Path:
    path = Path(str(value).replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts:
        raise ProvisioningError("unsafe_pilot_relative_path")
    return path


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def load_selection(manifest_path: Path, queryset_path: Path) -> list[SelectedDocument]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("pilot_id") != PILOT_ID:
        raise ProvisioningError("unexpected_pilot_manifest")
    queries = json.loads(queryset_path.read_text(encoding="utf-8")).get("queries", [])
    queries_by_sha = {str(row.get("gold_document_sha")): row for row in queries}
    documents_by_sha = {str(row.get("sha256")): row for row in manifest.get("documents", [])}
    if set(APPROVED_SHA256S) - set(documents_by_sha):
        raise ProvisioningError("approved_sha_missing_from_pilot_manifest")
    selected: list[SelectedDocument] = []
    for sha256 in APPROVED_SHA256S:
        row = documents_by_sha[sha256]
        if (
            row.get("duplicate_status") != "UNIQUE_SHA256"
            or row.get("native_text_status") != "NATIVE_TEXT_VERIFIED"
            or row.get("ocr_required") is not False
            or row.get("traceability_status") != "EXACT_ORIGINAL_FILENAME"
        ):
            raise ProvisioningError(f"pilot_eligibility_rejected:{sha256}")
        query = queries_by_sha.get(sha256)
        selected.append(
            SelectedDocument(
                pilot_index=int(row["pilot_index"]),
                title=str(row.get("legacy_source_title") or Path(str(row["original_filename"])).stem),
                topic=str(row["topic_group"]),
                original_filename=str(row["original_filename"]),
                relative_source_path=str(row["relative_source_path"]),
                sha256=sha256,
                page_count=int(row["page_count"]),
                file_size=int(row["file_size"]),
                query_id=str(query["query_id"]) if query else None,
                query=str(query["query"]) if query else None,
                gold_page=int(query["gold_page"]) if query else None,
            )
        )
    return selected


def verify_source(document: SelectedDocument, corpus_root: Path) -> SourceVerification:
    path = (corpus_root / _safe_relative_path(document.relative_source_path)).resolve()
    try:
        path.relative_to(corpus_root.resolve())
    except ValueError as exc:
        raise ProvisioningError("source_path_outside_corpus_root") from exc
    if not path.is_file():
        return SourceVerification(document.sha256, False, 0, 0, 0, document.file_size, document.page_count, document.sha256, "MISSING")
    actual_sha = _sha256_file(path)
    native_text_pages = 0
    try:
        pdf = fitz.open(path)
        try:
            page_count = pdf.page_count
            for page_index in range(page_count):
                if len((pdf.load_page(page_index).get_text("text", sort=True) or "").strip()) >= settings.knowledge_min_native_text_chars_per_page:
                    native_text_pages += 1
        finally:
            pdf.close()
    except Exception as exc:
        raise ProvisioningError(f"source_parse_failed:{document.sha256}:{type(exc).__name__}") from exc
    actual_size = path.stat().st_size
    status = "PASS" if (
        actual_sha == document.sha256
        and actual_size == document.file_size
        and page_count == document.page_count
        and native_text_pages == page_count
    ) else "MISMATCH"
    return SourceVerification(document.sha256, True, actual_size, page_count, native_text_pages, document.file_size, document.page_count, document.sha256, status)


def preflight_sources(selection: Iterable[SelectedDocument], corpus_root: Path) -> list[SourceVerification]:
    verifications = [verify_source(item, corpus_root) for item in selection]
    if any(item.status != "PASS" for item in verifications):
        raise ProvisioningError("source_identity_preflight_failed")
    return verifications


def knowledge_counts(db: Session) -> dict[str, int]:
    return {
        "documents": int(db.scalar(select(func.count()).select_from(KnowledgeDocument)) or 0),
        "versions": int(db.scalar(select(func.count()).select_from(KnowledgeDocumentVersion)) or 0),
        "pages": int(db.scalar(select(func.count()).select_from(KnowledgePage)) or 0),
        "chunks": int(db.scalar(select(func.count()).select_from(KnowledgeChunk)) or 0),
        "ingestion_tasks": int(db.scalar(select(func.count()).select_from(KnowledgeIngestionTask)) or 0),
    }


def assert_runtime_target(db: Session, *, org_id: str) -> dict[str, Any]:
    url = make_url(settings.rice_agent_database_url)
    if not settings.rice_agent_database_url or url.get_backend_name() != "postgresql":
        raise ProvisioningError("formal_postgresql_runtime_required")
    if not db.get(Organization, org_id):
        raise ProvisioningError("target_organization_not_found")
    revision = db.execute(text("SELECT version_num FROM public.alembic_version ORDER BY version_num")).scalars().all()
    return {"db_host": url.host, "db_port": url.port, "db_name": url.database, "schema": "public", "alembic_revision": revision}


def _source_path(document: SelectedDocument, corpus_root: Path) -> Path:
    return corpus_root / _safe_relative_path(document.relative_source_path)


def _batch_documents(db: Session, *, batch_id: str, org_id: str) -> list[KnowledgeDocument]:
    return list(db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.org_id == org_id, KnowledgeDocument.source_id == batch_id)))


def batch_manifest(db: Session, *, batch_id: str, org_id: str) -> dict[str, Any]:
    documents = _batch_documents(db, batch_id=batch_id, org_id=org_id)
    document_ids = [row.document_id for row in documents]
    versions = list(db.scalars(select(KnowledgeDocumentVersion).where(KnowledgeDocumentVersion.document_id.in_(document_ids)))) if document_ids else []
    version_ids = [row.version_id for row in versions]
    pages = list(db.scalars(select(KnowledgePage).where(KnowledgePage.document_version_id.in_(version_ids)))) if version_ids else []
    chunks = list(db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_version_id.in_(version_ids)))) if version_ids else []
    tasks = list(db.scalars(select(KnowledgeIngestionTask).where(KnowledgeIngestionTask.document_version_id.in_(version_ids)))) if version_ids else []
    return {
        "batch_id": batch_id,
        "document_ids": sorted(document_ids),
        "version_ids": sorted(version_ids),
        "page_ids": sorted(row.page_id for row in pages),
        "chunk_ids": sorted(row.chunk_id for row in chunks),
        "ingestion_task_ids": sorted(row.task_id for row in tasks),
    }


def rollback_batch(db: Session, *, batch_id: str, org_id: str, remove_files: bool = True) -> dict[str, Any]:
    manifest = batch_manifest(db, batch_id=batch_id, org_id=org_id)
    if not manifest["document_ids"]:
        return manifest
    version_ids = manifest["version_ids"]
    document_ids = manifest["document_ids"]
    versions = list(db.scalars(select(KnowledgeDocumentVersion).where(KnowledgeDocumentVersion.version_id.in_(version_ids))))
    storage_dirs = [
        knowledge_service._version_path(org_id, version.document_id, version.version_id).parent
        for version in versions
    ]
    db.execute(delete(KnowledgeIngestionTask).where(KnowledgeIngestionTask.document_version_id.in_(version_ids)))
    db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_version_id.in_(version_ids)))
    db.execute(delete(KnowledgePage).where(KnowledgePage.document_version_id.in_(version_ids)))
    db.execute(delete(KnowledgeDocumentVersion).where(KnowledgeDocumentVersion.version_id.in_(version_ids)))
    db.execute(delete(KnowledgeDocument).where(KnowledgeDocument.document_id.in_(document_ids), KnowledgeDocument.source_id == batch_id))
    db.commit()
    if remove_files:
        for directory in storage_dirs:
            if directory.is_dir():
                shutil.rmtree(directory)
    return manifest


def provision(db: Session, *, selection: Sequence[SelectedDocument], corpus_root: Path, org_id: str, batch_id: str) -> dict[str, Any]:
    if _batch_documents(db, batch_id=batch_id, org_id=org_id):
        raise ProvisioningError("batch_id_already_exists")
    created: list[dict[str, Any]] = []
    try:
        for document in selection:
            path = _source_path(document, corpus_root)
            with path.open("rb") as stream:
                upload = UploadFile(
                    filename=document.original_filename,
                    file=stream,
                    headers=Headers({"content-type": "application/pdf"}),
                )
                response = knowledge_service.create_document_upload(
                    db,
                    upload=upload,
                    org_id=org_id,
                    user_id=SYSTEM_ACTOR_ID,
                    title=document.title,
                    document_type="OTHER",
                    crop="rice",
                    language="zh-CN",
                    source_id=batch_id,
                )
            if response.duplicate or not response.ingestion_task_id:
                raise ProvisioningError(f"unexpected_duplicate_or_missing_task:{document.sha256}")
            knowledge_service.process_ingestion(response.ingestion_task_id)
            task = db.get(KnowledgeIngestionTask, response.ingestion_task_id)
            loaded = db.get(KnowledgeDocument, response.document.document_id)
            if not task or not loaded or task.status != "SUCCESS" or loaded.knowledge_status != "AVAILABLE":
                raise ProvisioningError(f"ingestion_not_ready:{document.sha256}")
            created.append({"sha256": document.sha256, "document_id": loaded.document_id, "version_id": task.document_version_id, "task_id": task.task_id})
        return {"status": "PASS", "created": created, "manifest": batch_manifest(db, batch_id=batch_id, org_id=org_id)}
    except Exception:
        rollback_batch(db, batch_id=batch_id, org_id=org_id)
        raise


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pilot-manifest", type=Path, required=True)
    parser.add_argument("--pilot-queryset", type=Path, required=True)
    parser.add_argument("--corpus-root", type=Path, required=True)
    parser.add_argument("--org-id", default="org_demo")
    parser.add_argument("--batch-id", default=None)
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument("--rollback-batch-id", default=None)
    parser.add_argument("--inspect-batch-id", default=None)
    parser.add_argument("--manifest-output", type=Path, default=None)
    args = parser.parse_args(argv)
    db = get_session_factory()()
    try:
        target = assert_runtime_target(db, org_id=args.org_id)
        if args.rollback_batch_id:
            print(json.dumps({"rollback": rollback_batch(db, batch_id=args.rollback_batch_id, org_id=args.org_id), "target": target}, ensure_ascii=False))
            return 0
        if args.inspect_batch_id:
            manifest = batch_manifest(db, batch_id=args.inspect_batch_id, org_id=args.org_id)
            if args.manifest_output:
                output = args.manifest_output.resolve()
                runtime_root = (REPOSITORY_ROOT / ".runtime").resolve()
                try:
                    output.relative_to(runtime_root)
                except ValueError as exc:
                    raise ProvisioningError("manifest_output_must_be_under_runtime") from exc
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(json.dumps({"manifest": manifest, "target": target}, ensure_ascii=False))
            return 0
        selection = load_selection(args.pilot_manifest, args.pilot_queryset)
        verification = preflight_sources(selection, args.corpus_root)
        if args.preflight_only:
            print(json.dumps({"target": target, "selection": [asdict(item) for item in selection], "verification": [asdict(item) for item in verification]}, ensure_ascii=False))
            return 0
        batch_id = args.batch_id or default_batch_id()
        before = knowledge_counts(db)
        result = provision(db, selection=selection, corpus_root=args.corpus_root, org_id=args.org_id, batch_id=batch_id)
        after = knowledge_counts(db)
        print(json.dumps({"batch_id": batch_id, "target": target, "before": before, "after": after, "selection": [asdict(item) for item in selection], "verification": [asdict(item) for item in verification], **result}, ensure_ascii=False))
        return 0
    except ProvisioningError as exc:
        print(json.dumps({"status": "FAIL_CLOSED", "error": str(exc)}, ensure_ascii=False))
        return 2
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
