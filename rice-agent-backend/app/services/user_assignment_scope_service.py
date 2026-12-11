from __future__ import annotations

from collections.abc import Iterable

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.db.models import Farm, Field, UserFarmAssignment, UserFieldAssignment
from app.db.session import get_session_factory
from app.services.auth_context_service import CurrentUserContext


ORG_WIDE_ROLES = {"org_admin", "platform_manager", "platform_admin"}


def has_org_wide_access(current_user: CurrentUserContext) -> bool:
    # Only the explicitly enabled isolated-test default bypasses assignments.
    return current_user.source == "test_default" or current_user.role in ORG_WIDE_ROLES


def _with_session(db: Session | None):
    if db is not None:
        return None, db
    SessionLocal = get_session_factory()
    session = SessionLocal()
    return session, session


def _close_session(owner: Session | None) -> None:
    if owner is not None:
        owner.close()


def _is_missing_assignment_table_error(exc: BaseException) -> bool:
    message = " ".join(str(part) for part in (exc, getattr(exc, "orig", ""))).lower()
    orig = getattr(exc, "orig", None)
    orig_class_name = orig.__class__.__name__ if orig is not None else ""
    mentions_assignment_table = "user_farm_assignments" in message or "user_field_assignments" in message
    mentions_missing_table = (
        "does not exist" in message
        or "no such table" in message
        or "undefinedtable" in message
        or "不存在" in message
        or orig_class_name == "UndefinedTable"
    )
    return mentions_assignment_table and mentions_missing_table


def list_assigned_farm_ids(current_user: CurrentUserContext, db: Session | None = None) -> list[str]:
    owner, session = _with_session(db)
    try:
        try:
            rows = session.scalars(
                select(UserFarmAssignment.farm_id).where(
                    UserFarmAssignment.org_id == current_user.org_id,
                    UserFarmAssignment.user_id == current_user.user_id,
                    UserFarmAssignment.is_active.is_(True),
                )
            )
            return sorted({str(farm_id) for farm_id in rows if farm_id})
        except (ProgrammingError, OperationalError) as exc:
            if not _is_missing_assignment_table_error(exc):
                raise
            session.rollback()
            return []
    finally:
        _close_session(owner)


def list_assigned_field_ids(
    current_user: CurrentUserContext,
    farm_id: str | None = None,
    db: Session | None = None,
) -> list[str]:
    owner, session = _with_session(db)
    try:
        try:
            query = select(UserFieldAssignment.field_id).where(
                UserFieldAssignment.org_id == current_user.org_id,
                UserFieldAssignment.user_id == current_user.user_id,
                UserFieldAssignment.is_active.is_(True),
            )
            if farm_id:
                query = query.where(UserFieldAssignment.farm_id == farm_id)
            rows = session.scalars(query)
            return sorted({str(field_id) for field_id in rows if field_id})
        except (ProgrammingError, OperationalError) as exc:
            if not _is_missing_assignment_table_error(exc):
                raise
            session.rollback()
            return []
    finally:
        _close_session(owner)


def list_assigned_field_farm_ids(current_user: CurrentUserContext, db: Session | None = None) -> list[str]:
    owner, session = _with_session(db)
    try:
        try:
            rows = session.scalars(
                select(UserFieldAssignment.farm_id).where(
                    UserFieldAssignment.org_id == current_user.org_id,
                    UserFieldAssignment.user_id == current_user.user_id,
                    UserFieldAssignment.is_active.is_(True),
                )
            )
            return sorted({str(farm_id) for farm_id in rows if farm_id})
        except (ProgrammingError, OperationalError) as exc:
            if not _is_missing_assignment_table_error(exc):
                raise
            session.rollback()
            return []
    finally:
        _close_session(owner)


def _assigned_farm_set(current_user: CurrentUserContext, db: Session) -> set[str]:
    return set(list_assigned_farm_ids(current_user, db=db))


def _assigned_field_set(
    current_user: CurrentUserContext,
    db: Session,
    *,
    farm_id: str | None = None,
) -> set[str]:
    return set(list_assigned_field_ids(current_user, farm_id=farm_id, db=db))


def ensure_farm_assigned_for_user(
    current_user: CurrentUserContext,
    farm_id: str,
    db: Session | None = None,
) -> None:
    if has_org_wide_access(current_user):
        return
    owner, session = _with_session(db)
    try:
        if farm_id in _assigned_farm_set(current_user, session):
            return
        raise HTTPException(status_code=403, detail="farm is not assigned to current user")
    finally:
        _close_session(owner)


def ensure_field_assigned_for_user(
    current_user: CurrentUserContext,
    farm_id: str,
    field_id: str,
    db: Session | None = None,
) -> None:
    if has_org_wide_access(current_user):
        return
    owner, session = _with_session(db)
    try:
        if farm_id in _assigned_farm_set(current_user, session):
            return
        if field_id in _assigned_field_set(current_user, session, farm_id=farm_id):
            return
        raise HTTPException(status_code=403, detail="field is not assigned to current user")
    finally:
        _close_session(owner)


def ensure_algorithm_task_assigned_for_user(
    current_user: CurrentUserContext,
    task: object,
    db: Session | None = None,
) -> None:
    if has_org_wide_access(current_user):
        return

    task_farm_id = _record_value(task, "farm_id")
    task_field_id = _record_value(task, "field_id")
    task_created_by = _record_value(task, "created_by")

    if task_farm_id and task_field_id:
        ensure_field_assigned_for_user(current_user, str(task_farm_id), str(task_field_id), db=db)
        return
    if task_farm_id:
        ensure_farm_assigned_for_user(current_user, str(task_farm_id), db=db)
        return
    if task_created_by and str(task_created_by) == current_user.user_id:
        return
    raise HTTPException(status_code=403, detail="algorithm task is not assigned to current user")


def task_is_assigned_to_user(
    current_user: CurrentUserContext,
    task: object,
    db: Session | None = None,
) -> bool:
    try:
        ensure_algorithm_task_assigned_for_user(current_user, task, db=db)
    except HTTPException:
        return False
    return True


def filter_fields_for_user(
    current_user: CurrentUserContext,
    fields: Iterable[Field],
    db: Session,
) -> list[Field]:
    field_list = list(fields)
    if has_org_wide_access(current_user):
        return field_list
    assigned_farms = _assigned_farm_set(current_user, db)
    assigned_fields = _assigned_field_set(current_user, db)
    return [
        field
        for field in field_list
        if field.farm_id in assigned_farms or field.id in assigned_fields
    ]


def filter_farms_for_user(
    current_user: CurrentUserContext,
    farms: Iterable[Farm],
    db: Session,
) -> list[Farm]:
    farm_list = list(farms)
    if has_org_wide_access(current_user):
        return farm_list
    assigned_farms = _assigned_farm_set(current_user, db)
    return [farm for farm in farm_list if farm.id in assigned_farms]


def _record_value(record: object, key: str) -> str | None:
    if isinstance(record, dict):
        value = record.get(key)
    else:
        value = getattr(record, key, None)
    if value in (None, ""):
        return None
    return str(value)
