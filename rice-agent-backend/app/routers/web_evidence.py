from __future__ import annotations

from fastapi import APIRouter, Depends

from app.schemas.web_evidence import WebEvidenceSearchRequest, WebEvidenceSearchResponse
from app.services import web_evidence_service
from app.services.auth_context_service import CurrentUserContext, get_current_user_context


router = APIRouter(prefix="/web-evidence")


@router.post("/search", response_model=WebEvidenceSearchResponse)
def search_web_evidence(
    payload: WebEvidenceSearchRequest,
    _current_user: CurrentUserContext = Depends(get_current_user_context),
) -> WebEvidenceSearchResponse:
    return web_evidence_service.search_web_evidence(payload)
