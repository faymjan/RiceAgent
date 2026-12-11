from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.schemas.knowledge import (
    CitationResolution,
    KnowledgeDocumentList,
    KnowledgeDocumentPublic,
    KnowledgeIngestionStatusPublic,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeUploadResponse,
)
from app.services import auth_context_service, authorization_service, knowledge_service

router = APIRouter(prefix="/knowledge")


@router.post("/documents/upload", response_model=KnowledgeUploadResponse)
def upload_pdf_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    document_type: str = Form(default="OTHER"),
    crop: str | None = Form(default=None),
    region: str | None = Form(default=None),
    year: int | None = Form(default=None),
    authors: str | None = Form(default=None),
    publisher_or_organization: str | None = Form(default=None),
    standard_number: str | None = Form(default=None),
    language: str = Form(default="zh-CN"),
    source_id: str | None = Form(default=None),
    asset_id: str | None = Form(default=None),
    document_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> KnowledgeUploadResponse:
    authorization_service.require_governance_privilege(current_user)
    response = knowledge_service.create_document_upload(
        db,
        upload=file,
        org_id=current_user.org_id,
        user_id=current_user.user_id,
        title=title,
        document_type=document_type,
        crop=crop,
        region=region,
        year=year,
        authors=authors,
        publisher_or_organization=publisher_or_organization,
        standard_number=standard_number,
        language=language,
        source_id=source_id,
        asset_id=asset_id,
        document_id=document_id,
    )
    if response.ingestion_task_id:
        if settings.knowledge_ingestion_inline:
            knowledge_service.process_ingestion(response.ingestion_task_id)
        else:
            background_tasks.add_task(knowledge_service.process_ingestion, response.ingestion_task_id)
    return response


@router.get("/documents", response_model=KnowledgeDocumentList)
def list_pdf_documents(
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> KnowledgeDocumentList:
    return knowledge_service.list_documents(db, org_id=current_user.org_id)


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentPublic)
def get_pdf_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> KnowledgeDocumentPublic:
    return knowledge_service.get_document(db, document_id=document_id, org_id=current_user.org_id)


@router.get("/documents/{document_id}/status", response_model=KnowledgeIngestionStatusPublic)
@router.get("/documents/{document_id}/ingestion-status", response_model=KnowledgeIngestionStatusPublic)
def get_pdf_ingestion_status(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> KnowledgeIngestionStatusPublic:
    return knowledge_service.get_ingestion_status(db, document_id=document_id, org_id=current_user.org_id)


@router.get("/documents/{document_id}/file")
def download_original_pdf(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FileResponse:
    path, filename = knowledge_service.original_pdf_path(db, document_id=document_id, org_id=current_user.org_id)
    return FileResponse(path=path, media_type="application/pdf", filename=filename)


@router.post("/search", response_model=KnowledgeSearchResponse)
def search_pdf_knowledge(
    request: KnowledgeSearchRequest,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> KnowledgeSearchResponse:
    return knowledge_service.search_documents(db, org_id=current_user.org_id, request=request)


@router.get("/citations/{chunk_id}", response_model=CitationResolution)
def resolve_pdf_citation(
    chunk_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> CitationResolution:
    return knowledge_service.resolve_citation(db, chunk_id=chunk_id, org_id=current_user.org_id)
