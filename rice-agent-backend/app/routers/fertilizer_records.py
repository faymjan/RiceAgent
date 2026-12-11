from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.fertilizer_application import (
    FertilizerApplicationRecordCreate,
    FertilizerApplicationRecordListResponse,
    FertilizerApplicationRecordOut,
    FertilizerApplicationRecordUpdate,
)
from app.services import auth_context_service, fertilizer_application_service

router = APIRouter(prefix="/fertilizer-records")


@router.get("", response_model=FertilizerApplicationRecordListResponse)
def read_fertilizer_records(
    farm_id: str | None = Query(None, min_length=1),
    field_id: str | None = Query(None, min_length=1),
    season_id: str | None = Query(None, min_length=1),
    crop_stage: str | None = Query(None, min_length=1),
    fertilizer_stage: str | None = Query(None, min_length=1),
    review_status: str | None = Query(None, min_length=1),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FertilizerApplicationRecordListResponse:
    return fertilizer_application_service.list_records(
        db,
        current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        crop_stage=crop_stage,
        fertilizer_stage=fertilizer_stage,
        review_status=review_status,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=FertilizerApplicationRecordOut, status_code=201)
def create_fertilizer_record(
    payload: FertilizerApplicationRecordCreate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FertilizerApplicationRecordOut:
    return fertilizer_application_service.create_record(db, payload, current_user)


@router.get("/{fertilizer_record_id}", response_model=FertilizerApplicationRecordOut)
def read_fertilizer_record(
    fertilizer_record_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FertilizerApplicationRecordOut:
    return fertilizer_application_service.get_record(db, current_user, fertilizer_record_id)


@router.patch("/{fertilizer_record_id}", response_model=FertilizerApplicationRecordOut)
def update_fertilizer_record(
    fertilizer_record_id: str,
    payload: FertilizerApplicationRecordUpdate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FertilizerApplicationRecordOut:
    return fertilizer_application_service.update_record(db, current_user, fertilizer_record_id, payload)


@router.delete("/{fertilizer_record_id}", status_code=204)
def delete_fertilizer_record(
    fertilizer_record_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> Response:
    fertilizer_application_service.delete_record(db, current_user, fertilizer_record_id)
    return Response(status_code=204)
