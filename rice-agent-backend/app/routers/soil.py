from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.soil import SoilFarmOption, SoilSamplePointListResponse, SoilSamplePointResponse, SoilSummaryResponse
from app.services import auth_context_service, data_scope_service, soil_service, user_assignment_scope_service

router = APIRouter(prefix="/soil")


@router.get("/farms", response_model=list[SoilFarmOption])
def read_soil_farms(
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> list[SoilFarmOption]:
    farm_ids = None
    if not user_assignment_scope_service.has_org_wide_access(current_user):
        farm_ids = user_assignment_scope_service.list_assigned_farm_ids(current_user, db=db)
    return soil_service.list_soil_farms(db, org_id=current_user.org_id, farm_ids=farm_ids)


@router.get("/summary", response_model=SoilSummaryResponse)
def read_soil_summary(
    farm_id: str | None = Query(None, min_length=1),
    field_id: str | None = Query(None),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> SoilSummaryResponse:
    if field_id:
        field = data_scope_service.ensure_field_access_for_user(db, current_user, field_id)
        if farm_id:
            farm = data_scope_service.ensure_farm_access(db, farm_id, current_user.org_id)
            data_scope_service.ensure_field_in_farm(field, farm.id)
        return soil_service.get_soil_summary(db, field.farm_id, field_id=field.id, org_id=current_user.org_id)
    farm = data_scope_service.ensure_farm_access_for_user(db, current_user, farm_id)
    return soil_service.get_soil_summary(db, farm.id, field_id=None, org_id=current_user.org_id)


@router.get("/sample-points", response_model=SoilSamplePointListResponse)
def read_soil_sample_points(
    farm_id: str | None = Query(None, min_length=1),
    field_id: str | None = Query(None),
    match_status: Literal["matched", "unmatched", "ambiguous"] | None = Query(None),
    sort: Literal["sample_code", "sampled_at_asc", "sampled_at_desc"] = Query("sample_code"),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> SoilSamplePointListResponse:
    if field_id:
        field = data_scope_service.ensure_field_access_for_user(db, current_user, field_id)
        if farm_id:
            farm = data_scope_service.ensure_farm_access(db, farm_id, current_user.org_id)
            data_scope_service.ensure_field_in_farm(field, farm.id)
        farm = data_scope_service.ensure_farm_access(db, field.farm_id, current_user.org_id)
        farm_id = farm.id
    else:
        farm = data_scope_service.ensure_farm_access_for_user(db, current_user, farm_id)
    return soil_service.list_sample_points(
        db,
        farm_id=farm.id,
        org_id=current_user.org_id,
        field_id=field_id,
        match_status=match_status,
        sort=sort,
        limit=limit,
        offset=offset,
    )


@router.get("/sample-points/{point_id}", response_model=SoilSamplePointResponse)
def read_soil_sample_point(
    point_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> SoilSamplePointResponse:
    point = data_scope_service.ensure_soil_sample_access_for_user(db, current_user, point_id)
    return soil_service.sample_point_to_response(point)
