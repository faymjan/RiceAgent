from __future__ import annotations

import hashlib
import json
import logging
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import fitz
from fastapi import HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.local_storage import copy_stream_with_hash_limited, ensure_dir, safe_filename
from app.core.config import settings
from app.db.models import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgeIngestionTask,
    KnowledgePage,
)
from app.db.session import get_session_factory
from app.schemas.knowledge import (
    CitationResolution,
    KnowledgeDocumentList,
    KnowledgeDocumentPublic,
    KnowledgeIngestionStatusPublic,
    KnowledgeSearchHit,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeUploadResponse,
)

logger = logging.getLogger(__name__)
PDF_MAGIC = b"%PDF-"
ALLOWED_PDF_MIME_TYPES = {"application/pdf", "application/x-pdf"}


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _storage_root() -> Path:
    root = Path(settings.knowledge_storage_root)
    if not root.is_absolute():
        root = Path(__file__).resolve().parents[2] / root
    return ensure_dir(root)


def _temporary_path() -> Path:
    return ensure_dir(_storage_root() / "_tmp") / f"upload_{uuid.uuid4().hex}.pdf"


def _version_path(org_id: str, document_id: str, version_id: str) -> Path:
    return ensure_dir(_storage_root() / "documents" / org_id / document_id) / f"{version_id}.pdf"


def _verify_pdf(upload: UploadFile, filename: str) -> None:
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail={"error": "pdf_extension_required"})
    mime = (upload.content_type or "").lower().split(";", 1)[0].strip()
    if mime not in ALLOWED_PDF_MIME_TYPES:
        raise HTTPException(
            status_code=400,
            detail={"error": "pdf_mime_required", "received_mime": mime or "missing"},
        )


def _verify_magic(path: Path) -> None:
    with path.open("rb") as stream:
        if stream.read(len(PDF_MAGIC)) != PDF_MAGIC:
            raise HTTPException(status_code=400, detail={"error": "invalid_pdf_signature"})


def _public_document(db: Session, document: KnowledgeDocument) -> KnowledgeDocumentPublic:
    version = db.get(KnowledgeDocumentVersion, document.current_version_id) if document.current_version_id else None
    return KnowledgeDocumentPublic(
        document_id=document.document_id,
        source_id=document.source_id,
        asset_id=document.asset_id,
        original_file_name=document.original_file_name,
        title=document.title,
        document_type=document.document_type,
        crop=document.crop,
        region=document.region,
        year=document.year,
        authors=document.authors,
        publisher_or_organization=document.publisher_or_organization,
        standard_number=document.standard_number,
        language=document.language,
        knowledge_status=document.knowledge_status,
        ingestion_status=document.ingestion_status,
        current_version_id=document.current_version_id,
        file_sha256=version.file_sha256 if version else None,
        page_count=version.page_count if version else 0,
        file_size=version.file_size if version else 0,
        mime_type=version.mime_type if version else None,
        parser_type=version.parser_type if version else None,
        parser_version=version.parser_version if version else None,
        ocr_status=version.ocr_status if version else None,
        vector_index_status=version.vector_index_status if version else None,
        version_number=version.version_number if version else None,
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def create_document_upload(
    db: Session,
    *,
    upload: UploadFile,
    org_id: str,
    user_id: str,
    title: str | None = None,
    document_type: str = "OTHER",
    crop: str | None = None,
    region: str | None = None,
    year: int | None = None,
    authors: str | None = None,
    publisher_or_organization: str | None = None,
    standard_number: str | None = None,
    language: str = "zh-CN",
    source_id: str | None = None,
    asset_id: str | None = None,
    document_id: str | None = None,
) -> KnowledgeUploadResponse:
    filename = safe_filename(upload.filename or "document.pdf", "document.pdf")
    _verify_pdf(upload, filename)
    tmp_path = _temporary_path()
    max_size = settings.knowledge_pdf_max_size_mb * 1024 * 1024
    try:
        try:
            file_sha256, file_size = copy_stream_with_hash_limited(
                upload.file,
                tmp_path,
                max_size_bytes=max_size,
            )
        except ValueError as exc:
            if str(exc) == "file_size_limit_exceeded":
                raise HTTPException(
                    status_code=413,
                    detail={"error": "knowledge_pdf_too_large", "max_size_bytes": max_size},
                ) from exc
            raise
        _verify_magic(tmp_path)

        duplicate_version = db.scalar(
            select(KnowledgeDocumentVersion).where(
                KnowledgeDocumentVersion.org_id == org_id,
                KnowledgeDocumentVersion.file_sha256 == file_sha256,
            )
        )
        if duplicate_version:
            duplicate_document = db.get(KnowledgeDocument, duplicate_version.document_id)
            if duplicate_document is None:
                raise HTTPException(status_code=409, detail={"error": "orphaned_duplicate_version"})
            return KnowledgeUploadResponse(
                duplicate=True,
                duplicate_status="FILE_SHA256_DUPLICATE",
                document=_public_document(db, duplicate_document),
                ingestion_task_id=None,
            )

        supersedes_version_id: str | None = None
        if document_id:
            document = db.get(KnowledgeDocument, document_id)
            if not document or document.org_id != org_id:
                raise HTTPException(status_code=404, detail="knowledge document not found")
            supersedes_version_id = document.current_version_id
            next_version_number = int(
                db.scalar(
                    select(func.max(KnowledgeDocumentVersion.version_number)).where(
                        KnowledgeDocumentVersion.document_id == document.document_id
                    )
                )
                or 0
            ) + 1
            document.original_file_name = filename
            if title:
                document.title = title.strip()
        else:
            document = KnowledgeDocument(
                document_id=_id("kb_doc"),
                org_id=org_id,
                source_id=source_id,
                asset_id=asset_id,
                original_file_name=filename,
                title=(title or Path(filename).stem).strip() or "Untitled PDF",
                document_type=(document_type or "OTHER").upper(),
                crop=crop,
                region=region,
                year=year,
                authors=authors,
                publisher_or_organization=publisher_or_organization,
                standard_number=standard_number,
                language=language or "zh-CN",
                knowledge_status="CANDIDATE",
                ingestion_status="UPLOADED",
                created_by=user_id,
            )
            db.add(document)
            db.flush()
            next_version_number = 1

        version_id = _id("kb_ver")
        final_path = _version_path(org_id, document.document_id, version_id)
        tmp_path.replace(final_path)
        version = KnowledgeDocumentVersion(
            version_id=version_id,
            document_id=document.document_id,
            org_id=org_id,
            version_number=next_version_number,
            file_sha256=file_sha256,
            file_size=file_size,
            mime_type="application/pdf",
            storage_name=final_path.name,
            parser_type=settings.knowledge_pdf_parser,
            parser_version=settings.knowledge_pdf_parser_version,
            chunker_version=settings.knowledge_chunker_version,
            embedding_model=settings.rag_model_name or settings.embedding_model_name,
            vector_index_status="QUEUED",
            ocr_status="PENDING_DETECTION",
            supersedes_version_id=supersedes_version_id,
        )
        task = KnowledgeIngestionTask(
            task_id=_id("kb_ingest"),
            document_id=document.document_id,
            document_version_id=version_id,
            org_id=org_id,
            status="QUEUED",
            progress_percent=0,
            current_step="queued",
        )
        if supersedes_version_id:
            db.query(KnowledgeChunk).filter(
                KnowledgeChunk.document_version_id == supersedes_version_id
            ).update({KnowledgeChunk.is_active: False})
        document.current_version_id = version_id
        document.ingestion_status = "QUEUED"
        db.add_all([version, task])
        db.commit()
        db.refresh(document)
        return KnowledgeUploadResponse(
            duplicate=False,
            document=_public_document(db, document),
            ingestion_task_id=task.task_id,
        )
    finally:
        tmp_path.unlink(missing_ok=True)


def _split_page_text(text: str) -> list[str]:
    text = "\n".join(line.rstrip() for line in text.replace("\x00", "").splitlines()).strip()
    if not text:
        return []
    size = max(200, int(settings.knowledge_chunk_size_chars))
    overlap = min(max(0, int(settings.knowledge_chunk_overlap_chars)), size // 3)
    chunks: list[str] = []
    cursor = 0
    while cursor < len(text):
        end = min(len(text), cursor + size)
        if end < len(text):
            candidates = [text.rfind(mark, cursor + size // 2, end) for mark in ("\n", "。", "；", "！", "？")]
            boundary = max(candidates)
            if boundary > cursor:
                end = boundary + 1
        part = text[cursor:end].strip()
        if part:
            chunks.append(part)
        if end >= len(text):
            break
        cursor = max(cursor + 1, end - overlap)
    return chunks


def _parse_version(db: Session, task: KnowledgeIngestionTask, version: KnowledgeDocumentVersion) -> tuple[int, int, list[str]]:
    path = _version_path(task.org_id, task.document_id, version.version_id)
    if not path.is_file():
        raise FileNotFoundError("retained_pdf_missing")
    warnings: list[str] = []
    native_text_pages = 0
    pages_with_images = 0
    db.query(KnowledgePage).filter(KnowledgePage.document_version_id == version.version_id).delete()
    db.query(KnowledgeChunk).filter(KnowledgeChunk.document_version_id == version.version_id).delete()
    pdf = fitz.open(path)
    try:
        version.page_count = pdf.page_count
        for page_index in range(pdf.page_count):
            page_number = page_index + 1
            page_warnings: list[str] = []
            text = ""
            extraction_status = "SUCCESS"
            has_images = False
            try:
                page = pdf.load_page(page_index)
                text = page.get_text("text", sort=True) or ""
                has_images = bool(page.get_images(full=True))
                if has_images:
                    pages_with_images += 1
                    page_warnings.append("page_contains_images_complex_layout_may_be_lossy")
                if not text.strip():
                    extraction_status = "EMPTY"
                    page_warnings.append("blank_or_no_text_layer")
                elif len(text.strip()) < settings.knowledge_min_native_text_chars_per_page:
                    extraction_status = "LOW_TEXT"
                    page_warnings.append("native_text_below_threshold")
                else:
                    native_text_pages += 1
            except Exception as exc:
                extraction_status = "FAILED"
                page_warnings.append(f"page_parse_failed:{type(exc).__name__}")
                warnings.append(f"page_{page_number}_parse_failed")
            normalized = text.strip()
            db.add(
                KnowledgePage(
                    page_id=_id("kb_page"),
                    document_id=task.document_id,
                    document_version_id=version.version_id,
                    page_number=page_number,
                    extracted_text=normalized,
                    text_length=len(normalized),
                    extraction_status=extraction_status,
                    parser_version=version.parser_version,
                    page_hash=hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
                    warnings_json=_json(page_warnings),
                    text_source="NATIVE",
                )
            )
        db.flush()
    finally:
        pdf.close()
    return native_text_pages, pages_with_images, warnings


def _chunk_version(db: Session, task: KnowledgeIngestionTask, version: KnowledgeDocumentVersion) -> int:
    pages = list(
        db.scalars(
            select(KnowledgePage)
            .where(KnowledgePage.document_version_id == version.version_id)
            .order_by(KnowledgePage.page_number)
        )
    )
    chunk_index = 0
    seen_chunk_hashes: set[str] = set()
    for page in pages:
        parts = _split_page_text(page.extracted_text)
        for part in parts:
            heading_line = next((line.strip() for line in part.splitlines() if line.strip()), "")
            heading = heading_line[:300] if len(heading_line) <= 120 else None
            # Some native-text PDFs expose duplicate overlay text on the same
            # physical page.  Retain the text once on that page so duplicate
            # overlays neither violate the unique hash nor occupy retrieval
            # slots with identical evidence.
            stable_material = f"{version.version_id}|{page.page_number}|{part}".encode("utf-8")
            chunk_hash = hashlib.sha256(stable_material).hexdigest()
            if chunk_hash in seen_chunk_hashes:
                continue
            seen_chunk_hashes.add(chunk_hash)
            metadata = {
                "document_id": task.document_id,
                "document_version_id": version.version_id,
                "page_start": page.page_number,
                "page_end": page.page_number,
                "parser_version": version.parser_version,
                "chunker_version": version.chunker_version,
                "text_source": page.text_source,
            }
            db.add(
                KnowledgeChunk(
                    chunk_id=_id("kb_chunk"),
                    document_id=task.document_id,
                    document_version_id=version.version_id,
                    page_start=page.page_number,
                    page_end=page.page_number,
                    chunk_index=chunk_index,
                    chunk_text=part,
                    chunk_hash=chunk_hash,
                    token_estimate=max(1, (len(part) + 1) // 2),
                    heading=heading,
                    section_path=f"page {page.page_number}" + (f" / {heading}" if heading else ""),
                    parser_version=version.parser_version,
                    chunker_version=version.chunker_version,
                    metadata_json=_json(metadata),
                    is_active=True,
                    vector_index_status="KEYWORD_INDEXED",
                )
            )
            chunk_index += 1
    db.flush()
    return chunk_index


def process_ingestion(task_id: str) -> None:
    db = get_session_factory()()
    try:
        task = db.get(KnowledgeIngestionTask, task_id)
        if not task:
            return
        document = db.get(KnowledgeDocument, task.document_id)
        version = db.get(KnowledgeDocumentVersion, task.document_version_id)
        if not document or not version:
            raise RuntimeError("ingestion_records_missing")
        task.status = "PARSING"
        task.current_step = "page_text_extraction"
        task.progress_percent = 15
        task.started_at = _now()
        document.ingestion_status = "PARSING"
        db.commit()

        native_pages, image_pages, warnings = _parse_version(db, task, version)
        task.status = "CHUNKING"
        task.current_step = "page_bounded_chunking"
        task.progress_percent = 60
        document.ingestion_status = "CHUNKING"
        db.commit()

        chunk_count = _chunk_version(db, task, version)
        page_count = version.page_count
        text_ratio = native_pages / page_count if page_count else 0.0
        scanned = page_count > 0 and text_ratio < settings.knowledge_min_text_page_ratio and image_pages > 0
        if scanned and native_pages == 0:
            final_status = "OCR_REQUIRED"
            version.ocr_status = "OCR_REQUIRED_NOT_RUN"
            document.knowledge_status = "CANDIDATE"
            warnings.append("scanned_pdf_detected_no_ocr_provider_configured")
        elif scanned or native_pages < page_count:
            final_status = "PARTIAL"
            version.ocr_status = "PARTIAL_NATIVE_TEXT_OCR_NOT_RUN" if scanned else "NOT_REQUIRED"
            document.knowledge_status = "LIMITED"
            if scanned:
                warnings.append("scanned_or_mixed_pdf_detected")
        else:
            final_status = "SUCCESS"
            version.ocr_status = "NOT_REQUIRED"
            document.knowledge_status = "AVAILABLE"
        if chunk_count == 0 and final_status != "OCR_REQUIRED":
            final_status = "OCR_REQUIRED" if image_pages else "PARTIAL"
            document.knowledge_status = "CANDIDATE" if image_pages else "LIMITED"
            warnings.append("no_searchable_chunks_created")

        task.status = final_status
        task.current_step = "complete" if final_status in {"SUCCESS", "PARTIAL"} else "ocr_required"
        task.progress_percent = 100
        task.warnings_json = _json(sorted(set(warnings)))
        task.finished_at = _now()
        document.ingestion_status = final_status
        version.vector_index_status = (
            "LIVE_VECTOR_READY" if settings.knowledge_live_vector_index_enabled
            else "KEYWORD_INDEX_READY_LIVE_EMBEDDING_BLOCKED_BY_ENVIRONMENT"
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        task = db.get(KnowledgeIngestionTask, task_id)
        if task:
            document = db.get(KnowledgeDocument, task.document_id)
            task.status = "FAILED"
            task.current_step = "failed"
            task.error_code = type(exc).__name__
            task.error_message = "PDF ingestion failed; technical details were recorded internally."
            task.finished_at = _now()
            if document:
                document.ingestion_status = "FAILED"
            db.commit()
        logger.exception("Knowledge PDF ingestion failed task_id=%s: %s", task_id, exc)
    finally:
        db.close()


def get_document(db: Session, *, document_id: str, org_id: str) -> KnowledgeDocumentPublic:
    document = db.get(KnowledgeDocument, document_id)
    if not document or document.org_id != org_id:
        raise HTTPException(status_code=404, detail="knowledge document not found")
    return _public_document(db, document)


def list_documents(db: Session, *, org_id: str) -> KnowledgeDocumentList:
    documents = list(
        db.scalars(
            select(KnowledgeDocument)
            .where(KnowledgeDocument.org_id == org_id, KnowledgeDocument.archived_at.is_(None))
            .order_by(KnowledgeDocument.created_at.desc())
        )
    )
    return KnowledgeDocumentList(total=len(documents), items=[_public_document(db, item) for item in documents])


def get_ingestion_status(db: Session, *, document_id: str, org_id: str) -> KnowledgeIngestionStatusPublic:
    document = db.get(KnowledgeDocument, document_id)
    if not document or document.org_id != org_id:
        raise HTTPException(status_code=404, detail="knowledge document not found")
    task = db.scalar(
        select(KnowledgeIngestionTask)
        .where(KnowledgeIngestionTask.document_id == document_id)
        .order_by(KnowledgeIngestionTask.created_at.desc())
    )
    if not task:
        raise HTTPException(status_code=404, detail="ingestion task not found")
    return KnowledgeIngestionStatusPublic(
        task_id=task.task_id,
        document_id=task.document_id,
        document_version_id=task.document_version_id,
        status=task.status,
        progress_percent=task.progress_percent,
        current_step=task.current_step,
        error_code=task.error_code,
        error_message=task.error_message,
        warnings=_loads(task.warnings_json, []),
        started_at=task.started_at,
        finished_at=task.finished_at,
    )


def original_pdf_path(db: Session, *, document_id: str, org_id: str) -> tuple[Path, str]:
    document = db.get(KnowledgeDocument, document_id)
    if not document or document.org_id != org_id or not document.current_version_id:
        raise HTTPException(status_code=404, detail="knowledge document not found")
    version = db.get(KnowledgeDocumentVersion, document.current_version_id)
    if not version:
        raise HTTPException(status_code=404, detail="knowledge document version not found")
    path = _version_path(org_id, document_id, version.version_id)
    if not path.is_file():
        raise HTTPException(status_code=410, detail="retained PDF is unavailable")
    return path, document.original_file_name


def _terms(text: str) -> set[str]:
    normalized = re.sub(r"\s+", "", text.lower())
    ascii_terms = set(re.findall(r"[a-z0-9_\-]{2,}", normalized))
    cjk = "".join(re.findall(r"[\u3400-\u9fff]", normalized))
    cjk_terms = {cjk[i:i + 2] for i in range(max(0, len(cjk) - 1))}
    if cjk:
        cjk_terms.add(cjk)
    return ascii_terms | cjk_terms


def _lexical_score(query: str, text: str, title: str) -> float:
    query_compact = re.sub(r"\s+", "", query.lower())
    haystack = re.sub(r"\s+", "", f"{title} {text}".lower())
    query_terms = _terms(query)
    if not query_terms:
        return 0.0
    overlap = sum(1 for term in query_terms if term in haystack)
    score = overlap / len(query_terms)
    if query_compact and query_compact in haystack:
        score += 1.0
    return round(score, 6)


def search_documents(db: Session, *, org_id: str, request: KnowledgeSearchRequest) -> KnowledgeSearchResponse:
    query = (
        select(KnowledgeChunk, KnowledgeDocument, KnowledgeDocumentVersion)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.document_id)
        .join(KnowledgeDocumentVersion, KnowledgeChunk.document_version_id == KnowledgeDocumentVersion.version_id)
        .where(
            KnowledgeDocument.org_id == org_id,
            KnowledgeDocument.archived_at.is_(None),
            KnowledgeDocument.knowledge_status.in_(["AVAILABLE", "LIMITED"]),
            KnowledgeDocument.ingestion_status.in_(["SUCCESS", "PARTIAL"]),
            KnowledgeChunk.is_active.is_(True),
            KnowledgeChunk.document_version_id == KnowledgeDocument.current_version_id,
        )
    )
    if request.crop:
        query = query.where(KnowledgeDocument.crop == request.crop)
    if request.region:
        query = query.where(KnowledgeDocument.region == request.region)
    if request.document_type:
        query = query.where(KnowledgeDocument.document_type == request.document_type.upper())
    if request.year is not None:
        query = query.where(KnowledgeDocument.year == request.year)
    ranked: list[tuple[float, KnowledgeChunk, KnowledgeDocument, KnowledgeDocumentVersion]] = []
    for chunk, document, version in db.execute(query):
        score = _lexical_score(request.query, chunk.chunk_text, document.title)
        if score > 0:
            ranked.append((score, chunk, document, version))
    ranked.sort(key=lambda item: (-item[0], item[1].document_id, item[1].chunk_index))
    hits: list[KnowledgeSearchHit] = []
    for score, chunk, document, version in ranked[: request.top_k]:
        page_label = str(chunk.page_start) if chunk.page_start == chunk.page_end else f"{chunk.page_start}-{chunk.page_end}"
        page_sources = list(
            db.scalars(
                select(KnowledgePage.text_source).where(
                    KnowledgePage.document_version_id == version.version_id,
                    KnowledgePage.page_number >= chunk.page_start,
                    KnowledgePage.page_number <= chunk.page_end,
                )
            )
        )
        hits.append(
            KnowledgeSearchHit(
                document_id=document.document_id,
                document_version_id=version.version_id,
                chunk_id=chunk.chunk_id,
                title=document.title,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                snippet=chunk.chunk_text[:500],
                retrieval_score=score,
                source_id=document.source_id,
                file_sha256=version.file_sha256,
                citation_label=f"《{document.title}》，第{page_label}页",
                document_access_reference=f"/api/knowledge/documents/{document.document_id}/file",
                is_ocr_text=any(source == "OCR" for source in page_sources),
                knowledge_status=document.knowledge_status,
                version_number=version.version_number,
                vector_index_status=version.vector_index_status,
            )
        )
    return KnowledgeSearchResponse(
        results=hits,
        total=len(hits),
        retrieval_mode="KEYWORD_PAGE_CHUNK",
        live_embedding_status=(
            "LIVE_VECTOR_READY" if settings.knowledge_live_vector_index_enabled
            else "LIVE_EMBEDDING_BLOCKED_BY_ENVIRONMENT"
        ),
    )


def resolve_citation(db: Session, *, chunk_id: str, org_id: str) -> CitationResolution:
    row = db.execute(
        select(KnowledgeChunk, KnowledgeDocument, KnowledgeDocumentVersion)
        .join(KnowledgeDocument, KnowledgeChunk.document_id == KnowledgeDocument.document_id)
        .join(KnowledgeDocumentVersion, KnowledgeChunk.document_version_id == KnowledgeDocumentVersion.version_id)
        .where(KnowledgeChunk.chunk_id == chunk_id, KnowledgeDocument.org_id == org_id)
    ).first()
    if not row:
        raise HTTPException(status_code=404, detail="citation not found")
    chunk, document, version = row
    if (
        not chunk.is_active
        or document.archived_at is not None
        or document.knowledge_status not in {"AVAILABLE", "LIMITED"}
        or document.ingestion_status not in {"SUCCESS", "PARTIAL"}
        or document.current_version_id != version.version_id
        or chunk.page_start < 1
        or chunk.page_end < chunk.page_start
    ):
        raise HTTPException(status_code=409, detail={"error": "invalid_citation_provenance"})
    page_label = str(chunk.page_start) if chunk.page_start == chunk.page_end else f"{chunk.page_start}-{chunk.page_end}"
    pages = list(
        db.scalars(
            select(KnowledgePage)
            .where(
                KnowledgePage.document_version_id == version.version_id,
                KnowledgePage.page_number >= chunk.page_start,
                KnowledgePage.page_number <= chunk.page_end,
            )
            .order_by(KnowledgePage.page_number)
        )
    )
    expected_pages = list(range(chunk.page_start, chunk.page_end + 1))
    if [page.page_number for page in pages] != expected_pages:
        raise HTTPException(status_code=409, detail={"error": "citation_pages_unresolvable"})
    page_text = "\n".join(page.extracted_text for page in pages)
    if chunk.chunk_text not in page_text:
        raise HTTPException(status_code=409, detail={"error": "citation_text_not_supported"})
    return CitationResolution(
        document_id=document.document_id,
        document_version_id=version.version_id,
        chunk_id=chunk.chunk_id,
        title=document.title,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        citation_label=f"《{document.title}》，第{page_label}页",
        document_access_reference=f"/api/knowledge/documents/{document.document_id}/file",
        file_sha256=version.file_sha256,
        version_number=version.version_number,
        is_ocr_text=any(page.text_source == "OCR" for page in pages),
        knowledge_status=document.knowledge_status,
    )
