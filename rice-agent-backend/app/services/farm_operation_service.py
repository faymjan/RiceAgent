from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import FarmOperationRecord, utc_now
from app.schemas.farm_operation import (
    FarmOperationRecordCreate,
    FarmOperationRecordListResponse,
    FarmOperationRecordOut,
    FarmOperationRecordUpdate,
)
from app.services import authorization_service, data_scope_service, user_assignment_scope_service
from app.services.auth_context_service import CurrentUserContext


def _new_operation_id() -> str:
    return f"oprec_{uuid.uuid4().hex[:12]}"


def _require_view_role(current_user: CurrentUserContext) -> None:
    authorization_service.require_roles(
        current_user,
        authorization_service.FARM_MANAGEMENT_ROLES,
        detail="farm operation records require base manager permission",
    )


def _require_mutate_role(current_user: CurrentUserContext) -> None:
    authorization_service.require_roles(
        current_user,
        authorization_service.FARM_RECORD_MUTATION_ROLES,
        detail="farm operation records can be maintained by base managers",
    )


def _record_to_out(record: FarmOperationRecord) -> FarmOperationRecordOut:
    return FarmOperationRecordOut(
        operation_id=record.operation_id,
        org_id=record.org_id,
        farm_id=record.farm_id,
        field_id=record.field_id,
        season_id=record.season_id,
        crop=record.crop,
        crop_stage=record.crop_stage,
        operation_type=record.operation_type,
        operation_date=record.operation_date,
        title=record.title,
        description=record.description,
        operation_method=record.operation_method,
        materials_used=record.materials_used,
        target_problem=record.target_problem,
        observed_condition=record.observed_condition,
        weather_condition=record.weather_condition,
        area_affected_mu=record.area_affected_mu,
        operator_name=record.operator_name,
        attachments_summary=record.attachments_summary,
        source_type=record.source_type,
        related_algorithm_task_id=record.related_algorithm_task_id,
        related_result_id=record.related_result_id,
        related_source_id=record.related_source_id,
        confidence_level=record.confidence_level,
        review_status=record.review_status,
        created_by=record.created_by,
        created_at=record.created_at.isoformat(),
        updated_by=record.updated_by,
        updated_at=record.updated_at.isoformat(),
    )


def _ensure_create_scope(
    db: Session,
    current_user: CurrentUserContext,
    payload: FarmOperationRecordCreate,
) -> None:
    data_scope_service.ensure_farm_access_for_user(db, current_user, payload.farm_id)
    field = data_scope_service.ensure_field_access_for_user(db, current_user, payload.field_id)
    data_scope_service.ensure_field_in_farm(field, payload.farm_id)
    if payload.season_id:
        data_scope_service.ensure_season_access_for_user(
            db,
            current_user,
            payload.season_id,
            farm_id=payload.farm_id,
            field_id=payload.field_id,
        )


def _ensure_related_references(
    db: Session,
    current_user: CurrentUserContext,
    *,
    farm_id: str,
    field_id: str,
    season_id: str | None,
    task_id: str | None,
    result_id: str | None,
    source_id: str | None,
) -> None:
    data_scope_service.ensure_related_algorithm_resources_in_context(
        db,
        current_user,
        task_id=task_id,
        result_id=result_id,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
    )
    data_scope_service.reject_unverifiable_related_source_id(source_id)


def _apply_filters(
    query: Select,
    *,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    operation_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Select:
    if farm_id:
        query = query.where(FarmOperationRecord.farm_id == farm_id)
    if field_id:
        query = query.where(FarmOperationRecord.field_id == field_id)
    if season_id:
        query = query.where(FarmOperationRecord.season_id == season_id)
    if operation_type:
        query = query.where(FarmOperationRecord.operation_type == operation_type)
    if date_from:
        query = query.where(FarmOperationRecord.operation_date >= date_from)
    if date_to:
        query = query.where(FarmOperationRecord.operation_date <= date_to)
    return query


def _ensure_filter_scope(
    db: Session,
    current_user: CurrentUserContext,
    *,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
) -> None:
    if farm_id:
        data_scope_service.ensure_farm_access_for_user(db, current_user, farm_id)
    field = None
    if field_id:
        field = data_scope_service.ensure_field_access_for_user(db, current_user, field_id)
        if farm_id:
            data_scope_service.ensure_field_in_farm(field, farm_id)
    if season_id:
        data_scope_service.ensure_season_access_for_user(
            db,
            current_user,
            season_id,
            farm_id=farm_id,
            field_id=field_id,
        )
        if field and farm_id and field.farm_id != farm_id:
            raise HTTPException(status_code=403, detail="field is outside requested farm scope")


def _apply_user_assignment_filter(query: Select, db: Session, current_user: CurrentUserContext) -> Select:
    if user_assignment_scope_service.has_org_wide_access(current_user):
        return query
    farm_ids = user_assignment_scope_service.list_assigned_farm_ids(current_user, db=db)
    field_ids = user_assignment_scope_service.list_assigned_field_ids(current_user, db=db)
    if not farm_ids and not field_ids:
        raise HTTPException(status_code=403, detail="farm operation records require assigned farm or field")
    clauses = []
    if farm_ids:
        clauses.append(FarmOperationRecord.farm_id.in_(farm_ids))
    if field_ids:
        clauses.append(FarmOperationRecord.field_id.in_(field_ids))
    return query.where(or_(*clauses))


def create_record(
    db: Session,
    payload: FarmOperationRecordCreate,
    current_user: CurrentUserContext,
) -> FarmOperationRecordOut:
    _require_mutate_role(current_user)
    _ensure_create_scope(db, current_user, payload)
    _ensure_related_references(
        db,
        current_user,
        farm_id=payload.farm_id,
        field_id=payload.field_id,
        season_id=payload.season_id,
        task_id=payload.related_algorithm_task_id,
        result_id=payload.related_result_id,
        source_id=payload.related_source_id,
    )
    now = utc_now()
    record = FarmOperationRecord(
        operation_id=_new_operation_id(),
        org_id=current_user.org_id,
        farm_id=payload.farm_id,
        field_id=payload.field_id,
        season_id=payload.season_id,
        crop=payload.crop or "rice",
        crop_stage=payload.crop_stage,
        operation_type=payload.operation_type,
        operation_date=payload.operation_date,
        title=payload.title,
        description=payload.description,
        operation_method=payload.operation_method,
        materials_used=payload.materials_used,
        target_problem=payload.target_problem,
        observed_condition=payload.observed_condition,
        weather_condition=payload.weather_condition,
        area_affected_mu=payload.area_affected_mu,
        operator_name=payload.operator_name,
        attachments_summary=payload.attachments_summary,
        source_type=payload.source_type,
        related_algorithm_task_id=payload.related_algorithm_task_id,
        related_result_id=payload.related_result_id,
        related_source_id=payload.related_source_id,
        confidence_level=payload.confidence_level,
        review_status=payload.review_status,
        created_by=current_user.user_id,
        updated_by=current_user.user_id,
        created_at=now,
        updated_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _record_to_out(record)


def list_records(
    db: Session,
    current_user: CurrentUserContext,
    *,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    operation_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 100,
    offset: int = 0,
) -> FarmOperationRecordListResponse:
    _require_view_role(current_user)
    _ensure_filter_scope(db, current_user, farm_id=farm_id, field_id=field_id, season_id=season_id)
    base = data_scope_service.apply_farm_operation_scope(
        select(FarmOperationRecord).where(FarmOperationRecord.is_deleted.is_(False)),
        current_user.org_id,
    )
    base = _apply_user_assignment_filter(base, db, current_user)
    filtered = _apply_filters(
        base,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        operation_type=operation_type,
        date_from=date_from,
        date_to=date_to,
    )
    count_query = filtered.with_only_columns(func.count()).order_by(None)
    total = int(db.scalar(count_query) or 0)
    records = list(
        db.scalars(
            filtered.order_by(FarmOperationRecord.operation_date.desc(), FarmOperationRecord.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    )
    return FarmOperationRecordListResponse(
        items=[_record_to_out(record) for record in records],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_record(db: Session, current_user: CurrentUserContext, operation_id: str) -> FarmOperationRecordOut:
    _require_view_role(current_user)
    record = data_scope_service.ensure_farm_operation_access_for_user(db, current_user, operation_id)
    return _record_to_out(record)


def update_record(
    db: Session,
    current_user: CurrentUserContext,
    operation_id: str,
    payload: FarmOperationRecordUpdate,
) -> FarmOperationRecordOut:
    _require_mutate_role(current_user)
    record = data_scope_service.ensure_farm_operation_access_for_user(db, current_user, operation_id)
    updates = payload.model_dump(exclude_unset=True)
    season_id = updates.get("season_id")
    if season_id:
        data_scope_service.ensure_season_access_for_user(
            db,
            current_user,
            str(season_id),
            farm_id=record.farm_id,
            field_id=record.field_id,
        )
    effective_season_id = updates.get("season_id", record.season_id)
    _ensure_related_references(
        db,
        current_user,
        farm_id=record.farm_id,
        field_id=record.field_id,
        season_id=str(effective_season_id) if effective_season_id else None,
        task_id=updates.get("related_algorithm_task_id", record.related_algorithm_task_id),
        result_id=updates.get("related_result_id", record.related_result_id),
        source_id=updates.get("related_source_id", record.related_source_id),
    )
    for key, value in updates.items():
        setattr(record, key, value)
    record.updated_by = current_user.user_id
    record.updated_at = utc_now()
    db.commit()
    db.refresh(record)
    return _record_to_out(record)


def delete_record(db: Session, current_user: CurrentUserContext, operation_id: str) -> None:
    _require_mutate_role(current_user)
    record = data_scope_service.ensure_farm_operation_access_for_user(db, current_user, operation_id)
    now = utc_now()
    record.is_deleted = True
    record.deleted_at = now
    record.updated_by = current_user.user_id
    record.updated_at = now
    db.commit()
