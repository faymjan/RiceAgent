from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.rice_variety_review import RiceVarietyReviewDecisionCreate
from app.services import (
    auth_context_service,
    authorization_service,
    rice_variety_evidence_batch_service,
    rice_variety_review_service,
    rice_variety_service,
)


router = APIRouter()


@router.get("/rice-variety-evidence-batches")
def list_rice_variety_evidence_batches(
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_evidence_batch_service.list_evidence_batches(db, org_id=current_user.org_id)


@router.get("/rice-variety-evidence-batches/{batch_id}")
def get_rice_variety_evidence_batch(
    batch_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_evidence_batch_service.get_evidence_batch(
        db,
        batch_id=batch_id,
        org_id=current_user.org_id,
    )


@router.get("/rice-variety-review-batches")
def list_rice_variety_review_batches(
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    result = rice_variety_review_service.list_review_batches(db, org_id=current_user.org_id)
    result["review_statistics"] = rice_variety_review_service.review_statistics(db, org_id=current_user.org_id)
    return result


@router.get("/rice-variety-review-batches/{batch_id}")
def get_rice_variety_review_batch(
    batch_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_review_service.get_review_batch(db, batch_id=batch_id, org_id=current_user.org_id)


@router.get("/rice-varieties")
def list_rice_varieties(
    name: str | None = None,
    normalized_name: str | None = None,
    raw_name: str | None = None,
    alias_candidate: str | None = None,
    approval_number: str | None = None,
    production_trial_year: int | None = None,
    region: str | None = None,
    review_status: str | None = None,
    issue_type: str | None = None,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_service.list_varieties(
        db,
        org_id=current_user.org_id,
        name=name,
        normalized_name=normalized_name,
        raw_name=raw_name,
        alias_candidate=alias_candidate,
        approval_number=approval_number,
        production_trial_year=production_trial_year,
        region=region,
        review_status=review_status,
        issue_type=issue_type,
    )

@router.get("/rice-varieties/{variety_id}")
def get_rice_variety(
    variety_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_service.get_variety_detail(db, variety_id=variety_id, org_id=current_user.org_id)


@router.get("/rice-varieties/{variety_id}/characteristics")
def get_rice_variety_characteristics(
    variety_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_service.get_characteristics(db, variety_id=variety_id, org_id=current_user.org_id)


@router.get("/rice-varieties/{variety_id}/cultivation-parameters")
def get_rice_variety_cultivation_parameters(
    variety_id: str,
    production_trial_year: int | None = None,
    region: str | None = None,
    review_status: str | None = None,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_service.get_cultivation_parameters(
        db,
        variety_id=variety_id,
        org_id=current_user.org_id,
        production_trial_year=production_trial_year,
        region=region,
        review_status=review_status,
    )


@router.get("/rice-varieties/{variety_id}/history")
def get_rice_variety_history(
    variety_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_service.get_variety_history(db, variety_id=variety_id, org_id=current_user.org_id)


@router.get("/rice-varieties/{variety_id}/review-status")
def get_rice_variety_review_status(
    variety_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_review_service.get_review_status(db, variety_id=variety_id, org_id=current_user.org_id)


@router.get("/rice-varieties/{variety_id}/evidence")
def get_rice_variety_evidence(
    variety_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_review_service.get_evidence(db, variety_id=variety_id, org_id=current_user.org_id)


@router.post("/rice-varieties/{variety_id}/review-decisions", status_code=201)
def create_rice_variety_review_decision(
    variety_id: str,
    payload: RiceVarietyReviewDecisionCreate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    authorization_service.require_governance_privilege(current_user)
    return rice_variety_review_service.create_review_decision(
        db,
        variety_id=variety_id,
        org_id=current_user.org_id,
        reviewer_id=current_user.user_id,
        reviewer_role=current_user.role,
        payload=payload,
    )


@router.get("/rice-variety-import-batches/{batch_id}")
def get_rice_variety_import_batch(
    batch_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_service.get_import_batch(db, batch_id=batch_id, org_id=current_user.org_id)


@router.get("/rice-variety-import-batches/{batch_id}/issues")
def get_rice_variety_import_batch_issues(
    batch_id: str,
    issue_type: str | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(auth_context_service.get_current_user_context),
) -> dict:
    return rice_variety_service.list_batch_issues(
        db,
        batch_id=batch_id,
        org_id=current_user.org_id,
        issue_type=issue_type,
        status=status,
    )
