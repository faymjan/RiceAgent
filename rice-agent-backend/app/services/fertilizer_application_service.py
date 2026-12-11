from __future__ import annotations

import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.db.models import FertilizerApplicationRecord, utc_now
from app.schemas.fertilizer_application import (
    FertilizerApplicationRecordCreate,
    FertilizerApplicationRecordListResponse,
    FertilizerApplicationRecordOut,
    FertilizerApplicationRecordUpdate,
)
from app.services import authorization_service, data_scope_service, user_assignment_scope_service
from app.services.auth_context_service import CurrentUserContext


def _new_fertilizer_record_id() -> str:
    return f"fertrec_{uuid.uuid4().hex[:12]}"


def _require_view_role(current_user: CurrentUserContext) -> None:
    authorization_service.require_roles(
        current_user,
        authorization_service.FARM_MANAGEMENT_ROLES,
        detail="fertilizer records require base manager permission",
    )


def _require_mutate_role(current_user: CurrentUserContext) -> None:
    authorization_service.require_roles(
        current_user,
        authorization_service.FARM_RECORD_MUTATION_ROLES,
        detail="fertilizer records can be maintained by base managers",
    )


def _record_to_out(record: FertilizerApplicationRecord) -> FertilizerApplicationRecordOut:
    return FertilizerApplicationRecordOut(
        fertilizer_record_id=record.fertilizer_record_id,
        org_id=record.org_id,
        farm_id=record.farm_id,
        field_id=record.field_id,
        season_id=record.season_id,
        crop=record.crop,
        crop_stage=record.crop_stage,
        application_date=record.application_date,
        fertilizer_stage=record.fertilizer_stage,
        title=record.title,
        description=record.description,
        fertilizer_name=record.fertilizer_name,
        fertilizer_type=record.fertilizer_type,
        nutrient_type=record.nutrient_type,
        application_method=record.application_method,
        amount_value=record.amount_value,
        amount_unit=record.amount_unit,
        area_applied_mu=record.area_applied_mu,
        total_amount=record.total_amount,
        operator_name=record.operator_name,
        weather_condition=record.weather_condition,
        field_condition=record.field_condition,
        notes=record.notes,
        related_algorithm_task_id=record.related_algorithm_task_id,
        related_result_id=record.related_result_id,
        related_operation_id=record.related_operation_id,
        followed_recommendation=record.followed_recommendation,
        deviation_reason=record.deviation_reason,
        source_type=record.source_type,
        confidence_level=record.confidence_level,
        review_status=record.review_status,
        created_by=record.created_by,
        created_at=record.created_at.isoformat(),
        updated_by=record.updated_by,
        updated_at=record.updated_at.isoformat(),
        deleted_at=record.deleted_at.isoformat() if record.deleted_at else None,
    )


def _ensure_create_scope(
    db: Session,
    current_user: CurrentUserContext,
    payload: FertilizerApplicationRecordCreate,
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
    operation_id: str | None,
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
    if operation_id:
        operation = data_scope_service.ensure_farm_operation_access_for_user(
            db,
            current_user,
            operation_id,
        )
        data_scope_service.ensure_resource_record_in_context(
            operation,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            resource_name="related farm operation",
        )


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
        raise HTTPException(status_code=403, detail="fertilizer records require assigned farm or field")
    clauses = []
    if farm_ids:
        clauses.append(FertilizerApplicationRecord.farm_id.in_(farm_ids))
    if field_ids:
        clauses.append(FertilizerApplicationRecord.field_id.in_(field_ids))
    return query.where(or_(*clauses))


def _apply_filters(
    query: Select,
    *,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    crop_stage: str | None = None,
    fertilizer_stage: str | None = None,
    review_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Select:
    if farm_id:
        query = query.where(FertilizerApplicationRecord.farm_id == farm_id)
    if field_id:
        query = query.where(FertilizerApplicationRecord.field_id == field_id)
    if season_id:
        query = query.where(FertilizerApplicationRecord.season_id == season_id)
    if crop_stage:
        query = query.where(FertilizerApplicationRecord.crop_stage == crop_stage)
    if fertilizer_stage:
        query = query.where(FertilizerApplicationRecord.fertilizer_stage == fertilizer_stage)
    if review_status:
        query = query.where(FertilizerApplicationRecord.review_status == review_status)
    if date_from:
        query = query.where(FertilizerApplicationRecord.application_date >= date_from)
    if date_to:
        query = query.where(FertilizerApplicationRecord.application_date <= date_to)
    return query


def create_record(
    db: Session,
    payload: FertilizerApplicationRecordCreate,
    current_user: CurrentUserContext,
) -> FertilizerApplicationRecordOut:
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
        operation_id=payload.related_operation_id,
    )
    now = utc_now()
    record = FertilizerApplicationRecord(
        fertilizer_record_id=_new_fertilizer_record_id(),
        org_id=current_user.org_id,
        farm_id=payload.farm_id,
        field_id=payload.field_id,
        season_id=payload.season_id,
        crop=payload.crop or "rice",
        crop_stage=payload.crop_stage,
        application_date=payload.application_date,
        fertilizer_stage=payload.fertilizer_stage,
        title=payload.title,
        description=payload.description,
        fertilizer_name=payload.fertilizer_name,
        fertilizer_type=payload.fertilizer_type,
        nutrient_type=payload.nutrient_type,
        application_method=payload.application_method,
        amount_value=payload.amount_value,
        amount_unit=payload.amount_unit,
        area_applied_mu=payload.area_applied_mu,
        total_amount=payload.total_amount,
        operator_name=payload.operator_name,
        weather_condition=payload.weather_condition,
        field_condition=payload.field_condition,
        notes=payload.notes,
        related_algorithm_task_id=payload.related_algorithm_task_id,
        related_result_id=payload.related_result_id,
        related_operation_id=payload.related_operation_id,
        followed_recommendation=payload.followed_recommendation,
        deviation_reason=payload.deviation_reason,
        source_type=payload.source_type,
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
    crop_stage: str | None = None,
    fertilizer_stage: str | None = None,
    review_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 100,
    offset: int = 0,
) -> FertilizerApplicationRecordListResponse:
    _require_view_role(current_user)
    _ensure_filter_scope(db, current_user, farm_id=farm_id, field_id=field_id, season_id=season_id)
    base = data_scope_service.apply_fertilizer_application_scope(
        select(FertilizerApplicationRecord).where(FertilizerApplicationRecord.is_deleted.is_(False)),
        current_user.org_id,
    )
    base = _apply_user_assignment_filter(base, db, current_user)
    filtered = _apply_filters(
        base,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        crop_stage=crop_stage,
        fertilizer_stage=fertilizer_stage,
        review_status=review_status,
        date_from=date_from,
        date_to=date_to,
    )
    count_query = filtered.with_only_columns(func.count()).order_by(None)
    total = int(db.scalar(count_query) or 0)
    records = list(
        db.scalars(
            filtered.order_by(
                FertilizerApplicationRecord.application_date.desc(),
                FertilizerApplicationRecord.created_at.desc(),
            )
            .offset(offset)
            .limit(limit)
        )
    )
    return FertilizerApplicationRecordListResponse(
        items=[_record_to_out(record) for record in records],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_record(
    db: Session,
    current_user: CurrentUserContext,
    fertilizer_record_id: str,
) -> FertilizerApplicationRecordOut:
    _require_view_role(current_user)
    record = data_scope_service.ensure_fertilizer_application_access_for_user(
        db,
        current_user,
        fertilizer_record_id,
    )
    return _record_to_out(record)


def update_record(
    db: Session,
    current_user: CurrentUserContext,
    fertilizer_record_id: str,
    payload: FertilizerApplicationRecordUpdate,
) -> FertilizerApplicationRecordOut:
    _require_mutate_role(current_user)
    record = data_scope_service.ensure_fertilizer_application_access_for_user(
        db,
        current_user,
        fertilizer_record_id,
    )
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
        operation_id=updates.get("related_operation_id", record.related_operation_id),
    )
    for key, value in updates.items():
        setattr(record, key, value)
    record.updated_by = current_user.user_id
    record.updated_at = utc_now()
    db.commit()
    db.refresh(record)
    return _record_to_out(record)


def delete_record(db: Session, current_user: CurrentUserContext, fertilizer_record_id: str) -> None:
    _require_mutate_role(current_user)
    record = data_scope_service.ensure_fertilizer_application_access_for_user(
        db,
        current_user,
        fertilizer_record_id,
    )
    now = utc_now()
    record.is_deleted = True
    record.deleted_at = now
    record.updated_by = current_user.user_id
    record.updated_at = now
    db.commit()
