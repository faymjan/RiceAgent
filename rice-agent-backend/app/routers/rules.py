import uuid

from fastapi import APIRouter, Depends

from app.schemas.rules import RuleCheckRequest, RuleCheckResponse
from app.services import rule_service
from app.services.auth_context_service import CurrentUserContext, get_current_user_context

router = APIRouter()


@router.post("/rule-check", response_model=RuleCheckResponse)
def rule_check(
    req: RuleCheckRequest,
    _current_user: CurrentUserContext = Depends(get_current_user_context),
) -> RuleCheckResponse:
    return rule_service.query_rule_check(
        request_id=str(uuid.uuid4()),
        query=req.query,
        variety_id=req.variety_id,
        region=req.region,
        season=req.season,
        sowing_date=req.sowing_date,
    )
