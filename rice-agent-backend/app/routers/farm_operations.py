from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.farm_operation import (
    FarmOperationRecordCreate,
    FarmOperationRecordListResponse,
    FarmOperationRecordOut,
    FarmOperationRecordUpdate,
)
from app.services import auth_context_service, farm_operation_service

router = APIRouter(prefix="/farm-operations")


@router.get("", response_model=FarmOperationRecordListResponse)
def read_farm_operation_records(
    farm_id: str | None = Query(None, min_length=1),
    field_id: str | None = Query(None, min_length=1),
    season_id: str | None = Query(None, min_length=1),
    operation_type: str | None = Query(None, min_length=1),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FarmOperationRecordListResponse:
    return farm_operation_service.list_records(
        db,
        current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        operation_type=operation_type,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=FarmOperationRecordOut, status_code=201)
def create_farm_operation_record(
    payload: FarmOperationRecordCreate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FarmOperationRecordOut:
    return farm_operation_service.create_record(db, payload, current_user)


@router.get("/{operation_id}", response_model=FarmOperationRecordOut)
def read_farm_operation_record(
    operation_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FarmOperationRecordOut:
    return farm_operation_service.get_record(db, current_user, operation_id)


@router.patch("/{operation_id}", response_model=FarmOperationRecordOut)
def update_farm_operation_record(
    operation_id: str,
    payload: FarmOperationRecordUpdate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FarmOperationRecordOut:
    return farm_operation_service.update_record(db, current_user, operation_id, payload)


@router.delete("/{operation_id}", status_code=204)
def delete_farm_operation_record(
    operation_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> Response:
    farm_operation_service.delete_record(db, current_user, operation_id)
    return Response(status_code=204)
