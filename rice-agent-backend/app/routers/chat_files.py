from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from app.schemas.chat_files import ChatFileAnalyzeResponse, ChatFilePublic
from app.services import auth_context_service, chat_file_service


router = APIRouter()


@router.post("/chat-files/upload", response_model=ChatFilePublic)
async def upload_chat_file(
    file: UploadFile = File(...),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ChatFilePublic:
    return await chat_file_service.create_chat_file(file, current_user=current_user)


@router.get("/chat-files/{file_id}", response_model=ChatFilePublic)
def get_chat_file(
    file_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ChatFilePublic:
    record = chat_file_service.get_chat_file(file_id, current_user=current_user)
    if not record:
        raise HTTPException(status_code=404, detail="chat file not found")
    return record


@router.post("/chat-files/{file_id}/analyze", response_model=ChatFileAnalyzeResponse)
def analyze_chat_file(
    file_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ChatFileAnalyzeResponse:
    record = chat_file_service.analyze_chat_file(file_id, current_user=current_user)
    if not record:
        raise HTTPException(status_code=404, detail="chat file not found")
    return record
