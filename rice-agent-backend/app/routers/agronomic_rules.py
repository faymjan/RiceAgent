from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.knowledge import (
    AgronomicRuleCreate,
    AgronomicRuleList,
    AgronomicRuleReview,
    AgronomicRuleVersionPublic,
)
from app.services import agronomic_rule_service, auth_context_service, authorization_service

router = APIRouter(prefix="/agronomic-rules")


@router.post("", response_model=AgronomicRuleVersionPublic)
def create_agronomic_rule_candidate(
    payload: AgronomicRuleCreate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgronomicRuleVersionPublic:
    authorization_service.require_governance_privilege(current_user)
    return agronomic_rule_service.create_candidate_rule(
        db,
        payload=payload,
        org_id=current_user.org_id,
        user_id=current_user.user_id,
    )


@router.get("", response_model=AgronomicRuleList)
def list_agronomic_rules(
    crop: str | None = Query(default=None),
    region: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgronomicRuleList:
    return agronomic_rule_service.list_rules(
        db,
        org_id=current_user.org_id,
        crop=crop,
        region=region,
        review_status=review_status,
    )


@router.get("/{rule_id}", response_model=AgronomicRuleVersionPublic)
def get_agronomic_rule(
    rule_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgronomicRuleVersionPublic:
    return agronomic_rule_service.get_rule(db, rule_id=rule_id, org_id=current_user.org_id)


@router.post("/{rule_id}/review", response_model=AgronomicRuleVersionPublic)
def review_agronomic_rule(
    rule_id: str,
    payload: AgronomicRuleReview,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgronomicRuleVersionPublic:
    authorization_service.require_governance_privilege(current_user)
    return agronomic_rule_service.review_rule(
        db,
        rule_id=rule_id,
        review_status=payload.review_status,
        org_id=current_user.org_id,
        user_id=current_user.user_id,
        role=current_user.role,
    )
