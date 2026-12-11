import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query

from app.schemas.eval import EvalSummaryResponse
from app.services import authorization_service, eval_service
from app.services.auth_context_service import CurrentUserContext, get_current_user_context

router = APIRouter()


@router.get("/eval-summary", response_model=EvalSummaryResponse)
def eval_summary(
    collection: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    current_user: CurrentUserContext = Depends(get_current_user_context),
) -> EvalSummaryResponse:
    authorization_service.require_platform_admin(current_user)
    return eval_service.eval_summary(
        request_id=str(uuid.uuid4()),
        collection=collection,
    )
