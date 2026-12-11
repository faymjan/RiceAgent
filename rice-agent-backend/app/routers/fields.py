from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.fields import FieldDetailResponse, FieldListResponse
from app.services import auth_context_service, data_scope_service, field_service, soil_service

router = APIRouter(prefix="/fields")


@router.get("", response_model=FieldListResponse)
def read_fields(
    farm_id: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FieldListResponse:
    farm = data_scope_service.ensure_farm_access_for_user(db, current_user, farm_id)
    return field_service.list_fields(db, farm_id=farm.id, org_id=current_user.org_id, limit=limit, offset=offset)


@router.get("/{field_id}", response_model=FieldDetailResponse)
def read_field(
    field_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FieldDetailResponse:
    field = data_scope_service.ensure_field_access_for_user(db, current_user, field_id)
    soil_summary = soil_service.get_soil_summary(
        db,
        field.farm_id,
        field_id=field.id,
        org_id=current_user.org_id,
    )
    return field_service.field_to_detail(field, soil_summary)
