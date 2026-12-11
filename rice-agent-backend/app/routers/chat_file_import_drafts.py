from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.chat_file_import_drafts import ChatFileImportDraftRequest, ChatFileImportDraftResponse
from app.schemas.chat_file_import_drafts import (
    ChatFileImportDraftConfirmRequest,
    ChatFileImportDraftConfirmResponse,
)
from app.services import auth_context_service, chat_file_import_draft_service


router = APIRouter()


@router.post("/chat-files/{file_id}/import-draft", response_model=ChatFileImportDraftResponse)
def create_chat_file_import_draft(
    file_id: str,
    request: ChatFileImportDraftRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ChatFileImportDraftResponse:
    return chat_file_import_draft_service.create_import_draft(
        file_id,
        request,
        current_user=current_user,
    )


@router.get("/chat-file-import-drafts/{draft_id}", response_model=ChatFileImportDraftResponse)
def get_chat_file_import_draft(
    draft_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ChatFileImportDraftResponse:
    draft = chat_file_import_draft_service.get_import_draft(
        draft_id,
        current_user=current_user,
    )
    if not draft:
        raise HTTPException(status_code=404, detail="import draft not found")
    return draft


@router.post(
    "/chat-file-import-drafts/{draft_id}/confirm",
    response_model=ChatFileImportDraftConfirmResponse,
)
def confirm_chat_file_import_draft(
    draft_id: str,
    request: ChatFileImportDraftConfirmRequest,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ChatFileImportDraftConfirmResponse:
    return chat_file_import_draft_service.confirm_import_draft(db, current_user, draft_id, request)
