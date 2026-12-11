from __future__ import annotations

from collections.abc import Mapping

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Organization, User, UserFarmAssignment, UserFieldAssignment
from app.db.session import get_db

MVP_DEFAULT_ORG_ID = "org_demo"
MVP_DEFAULT_USER_ID = "dev_user"
MVP_DEFAULT_ROLE = "user"
PLATFORM_ROLES = {"platform_manager", "platform_admin"}
ORG_WIDE_ROLES = {"org_admin", *PLATFORM_ROLES}
FARM_MANAGER_ROLES = {"base_manager", "farm_admin", "base_admin"}


class AuthScopeSummary(BaseModel):
    org_scope: str = "current_org"
    farm_scope: str = "none"
    field_scope: str = "none"
    algorithm_task_scope: str = "created_only"
    result_file_scope: str = "inherits_task"
    chat_context_scope: str = "general_only"
    menu_profile: str = "unassigned_user"
    assignment_state: str = "none"
    assigned_farm_count: int = 0
    assigned_field_count: int = 0


class AuthUiCapabilities(BaseModel):
    can_use_general_chat: bool = True
    can_use_farm_chat: bool = False
    can_use_field_chat: bool = False
    can_view_farm_overview: bool = False
    can_manage_farm_profile: bool = False
    can_request_new_farm: bool = False
    can_create_farm: bool = False
    can_view_user_console: bool = True
    can_view_fields: bool = False
    can_manage_fields: bool = False
    can_view_soil: bool = False
    can_upload_soil: bool = False
    can_view_imagery: bool = False
    can_upload_imagery: bool = False
    can_view_cultivation_records: bool = False
    can_manage_cultivation_records: bool = False
    can_view_fertilizer_records: bool = False
    can_manage_fertilizer_records: bool = False
    can_view_algorithm_tasks: bool = True
    can_create_algorithm_tasks: bool = False
    can_view_algorithm_results: bool = True
    can_use_agent_chat: bool = True
    can_view_cross_org: bool = False
    can_download_result_files: bool = True
    can_manage_users: bool = False
    can_assign_farms: bool = False
    can_assign_fields: bool = False
    can_request_permission: bool = False
    can_view_source_governance: bool = False
    can_view_data_governance: bool = False
    can_view_system_settings: bool = False


class CurrentUserContext(BaseModel):
    """Trusted current user context consumed by authorization and data scope.

    Production identity establishment is intentionally unavailable until a
    trusted authentication provider is connected.  Test/development header
    sources are gated by explicit environment configuration.
    """

    user_id: str
    org_id: str
    role: str
    is_platform_admin: bool = False
    is_org_admin: bool = False
    source: str = "dev_header"
    scope_summary: AuthScopeSummary = Field(default_factory=AuthScopeSummary)
    ui_capabilities: AuthUiCapabilities = Field(default_factory=AuthUiCapabilities)
    warnings: list[str] = Field(default_factory=list)
    display_name: str = ""


def _read_header(headers: Mapping[str, str], name: str) -> str | None:
    value = headers.get(name)
    if value is not None:
        return value
    return headers.get(name.lower())


def _clean_header_value(value: str | None, default: str) -> str:
    cleaned = (value or default).strip()
    return cleaned or default


def _has_org_wide_access(role: str, source: str) -> bool:
    # Keep hints aligned with user_assignment_scope_service.has_org_wide_access().
    return source == "test_default" or role in ORG_WIDE_ROLES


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


def _active_assignment_counts(db: Session, *, org_id: str, user_id: str) -> tuple[int, int, list[str]]:
    try:
        farm_count = (
            db.query(UserFarmAssignment)
            .filter(
                UserFarmAssignment.org_id == org_id,
                UserFarmAssignment.user_id == user_id,
                UserFarmAssignment.is_active.is_(True),
            )
            .count()
        )
        field_count = (
            db.query(UserFieldAssignment)
            .filter(
                UserFieldAssignment.org_id == org_id,
                UserFieldAssignment.user_id == user_id,
                UserFieldAssignment.is_active.is_(True),
            )
            .count()
        )
    except (ProgrammingError, OperationalError) as exc:
        if not _is_missing_assignment_table_error(exc):
            raise
        db.rollback()
        return 0, 0, ["assignment_tables_missing"]
    return farm_count, field_count, []


def _assignment_state(farm_count: int, field_count: int) -> str:
    if farm_count > 0:
        return "assigned_farm"
    if field_count > 0:
        return "assigned_field"
    return "none"


def _menu_profile(role: str, assignment_state: str) -> str:
    if role in PLATFORM_ROLES:
        return "platform_admin"
    if role == "org_admin":
        return "org_admin"
    if role in FARM_MANAGER_ROLES:
        return "farm_admin"
    if role == "user" and assignment_state == "none":
        return "unassigned_user"
    return "user"


def _build_permission_hints(
    db: Session,
    *,
    user_id: str,
    org_id: str,
    role: str,
    source: str,
) -> tuple[AuthScopeSummary, AuthUiCapabilities, list[str]]:
    warnings = []
    if source.startswith("test_"):
        warnings.append("test_identity_fixture")
    elif source.startswith("dev_"):
        warnings.append("dev_identity_override_guarded")
    farm_count, field_count, assignment_warnings = _active_assignment_counts(db, org_id=org_id, user_id=user_id)
    warnings.extend(assignment_warnings)
    assignment_state = "all_in_org" if _has_org_wide_access(role, source) else _assignment_state(farm_count, field_count)
    menu_profile = _menu_profile(role, assignment_state)

    if _has_org_wide_access(role, source):
        can_platform_manage = role in PLATFORM_ROLES
        return (
            AuthScopeSummary(
                org_scope="current_org",
                farm_scope="all_in_org",
                field_scope="all_in_org",
                algorithm_task_scope="org_admin_all",
                result_file_scope="inherits_task",
                chat_context_scope="all_in_org",
                menu_profile=menu_profile,
                assignment_state=assignment_state,
                assigned_farm_count=farm_count,
                assigned_field_count=field_count,
            ),
            AuthUiCapabilities(
                can_use_general_chat=True,
                can_use_farm_chat=True,
                can_use_field_chat=True,
                can_view_farm_overview=True,
                can_manage_farm_profile=True,
                can_request_new_farm=not can_platform_manage,
                can_create_farm=can_platform_manage,
                can_view_user_console=True,
                can_view_fields=True,
                can_manage_fields=True,
                can_view_soil=True,
                can_upload_soil=True,
                can_view_imagery=True,
                can_upload_imagery=True,
                can_view_cultivation_records=True,
                can_manage_cultivation_records=True,
                can_view_fertilizer_records=True,
                can_manage_fertilizer_records=True,
                can_view_algorithm_tasks=True,
                can_create_algorithm_tasks=True,
                can_view_algorithm_results=True,
                can_use_agent_chat=True,
                can_view_cross_org=False,
                can_download_result_files=True,
                can_manage_users=can_platform_manage,
                can_assign_farms=can_platform_manage,
                can_assign_fields=can_platform_manage,
                can_request_permission=False,
                can_view_source_governance=can_platform_manage,
                can_view_data_governance=True,
                can_view_system_settings=can_platform_manage,
            ),
            warnings,
        )

    has_any_assignment = farm_count > 0 or field_count > 0
    if not has_any_assignment:
        warnings.append("unassigned_user_scope")

    is_farm_manager = role in FARM_MANAGER_ROLES

    return (
        AuthScopeSummary(
            org_scope="current_org",
            farm_scope="assigned_only" if farm_count > 0 else "none",
            field_scope="assigned_only" if has_any_assignment else "none",
            algorithm_task_scope="assigned_or_created" if has_any_assignment else "created_only",
            result_file_scope="inherits_task",
            chat_context_scope="assigned_context" if has_any_assignment else "general_only",
            menu_profile=menu_profile,
            assignment_state=assignment_state,
            assigned_farm_count=farm_count,
            assigned_field_count=field_count,
        ),
        AuthUiCapabilities(
            can_use_general_chat=True,
            can_use_farm_chat=has_any_assignment,
            can_use_field_chat=has_any_assignment,
            can_view_farm_overview=has_any_assignment,
            can_manage_farm_profile=is_farm_manager and has_any_assignment,
            can_request_new_farm=is_farm_manager or not has_any_assignment,
            can_create_farm=False,
            can_view_user_console=True,
            can_view_fields=has_any_assignment,
            can_manage_fields=is_farm_manager and has_any_assignment,
            can_view_soil=has_any_assignment,
            can_upload_soil=is_farm_manager and has_any_assignment,
            can_view_imagery=has_any_assignment,
            can_upload_imagery=is_farm_manager and has_any_assignment,
            can_view_cultivation_records=has_any_assignment,
            can_manage_cultivation_records=is_farm_manager and has_any_assignment,
            can_view_fertilizer_records=has_any_assignment,
            can_manage_fertilizer_records=is_farm_manager and has_any_assignment,
            can_view_algorithm_tasks=True,
            can_create_algorithm_tasks=has_any_assignment,
            can_view_algorithm_results=True,
            can_use_agent_chat=True,
            can_view_cross_org=False,
            can_download_result_files=True,
            can_manage_users=False,
            can_assign_farms=False,
            can_assign_fields=False,
            can_request_permission=not has_any_assignment,
            can_view_source_governance=False,
            can_view_data_governance=False,
            can_view_system_settings=False,
        ),
        warnings,
    )


def resolve_current_user_context(
    headers: Mapping[str, str],
    db: Session,
) -> CurrentUserContext:
    environment = settings.rice_agent_environment

    if environment == "production":
        raise HTTPException(
            status_code=401,
            detail="trusted authentication is required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if environment == "development":
        if not settings.dev_identity_override_enabled:
            raise HTTPException(
                status_code=401,
                detail="development identity override is disabled",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return _resolve_development_identity(headers, db)

    if not settings.test_identity_fixture_enabled:
        raise HTTPException(
            status_code=401,
            detail="test identity fixture is disabled",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _resolve_test_identity(headers, db)


def _build_context(
    db: Session,
    *,
    user_id: str,
    display_name: str | None = None,
    org_id: str,
    role: str,
    source: str,
) -> CurrentUserContext:
    scope_summary, ui_capabilities, warnings = _build_permission_hints(
        db,
        user_id=user_id,
        org_id=org_id,
        role=role,
        source=source,
    )
    return CurrentUserContext(
        user_id=user_id,
        display_name=display_name or user_id,
        org_id=org_id,
        role=role,
        is_platform_admin=role in PLATFORM_ROLES,
        is_org_admin=role == "org_admin",
        source=source,
        scope_summary=scope_summary,
        ui_capabilities=ui_capabilities,
        warnings=warnings,
    )


def _resolve_test_identity(headers: Mapping[str, str], db: Session) -> CurrentUserContext:
    """Resolve an explicitly enabled pytest identity fixture.

    Test fixtures may use synthetic users so legacy isolated tests do not need
    production-like account provisioning.  This path cannot be enabled in the
    development or production environment.
    """
    x_org_id = _read_header(headers, "X-Org-Id")
    org_id = (x_org_id if x_org_id is not None else MVP_DEFAULT_ORG_ID).strip()
    if not org_id:
        raise HTTPException(status_code=400, detail="X-Org-Id is required")

    # Explicit fixture organizations are checked when the isolated test has
    # provisioned organization data.  The no-header fixture stays synthetic.
    if x_org_id is not None and db.get(Organization, org_id) is None:
        raise HTTPException(status_code=403, detail="organization is outside current auth context")

    role = _clean_header_value(_read_header(headers, "X-Role"), MVP_DEFAULT_ROLE)
    has_identity_header = any(
        _read_header(headers, name) is not None
        for name in ("X-Org-Id", "X-User-Id", "X-Role")
    )
    source = "test_header" if has_identity_header else "test_default"
    user_id = _clean_header_value(_read_header(headers, "X-User-Id"), MVP_DEFAULT_USER_ID)
    return _build_context(
        db,
        user_id=user_id,
        org_id=org_id,
        role=role,
        source=source,
    )


def _resolve_development_identity(headers: Mapping[str, str], db: Session) -> CurrentUserContext:
    user_id = (_read_header(headers, "X-User-Id") or "").strip()
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="X-User-Id is required for the guarded development identity override",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="invalid development identity",
            headers={"WWW-Authenticate": "Bearer"},
        )
    organization = db.get(Organization, user.org_id)
    if organization is None:
        raise HTTPException(status_code=403, detail="user organization is unavailable")

    supplied_org_id = (_read_header(headers, "X-Org-Id") or "").strip()
    if supplied_org_id and supplied_org_id != user.org_id:
        raise HTTPException(status_code=403, detail="organization is outside current auth context")

    supplied_role = (_read_header(headers, "X-Role") or "").strip()
    if supplied_role and supplied_role != user.role:
        raise HTTPException(status_code=403, detail="role is outside current auth context")

    return _build_context(
        db,
        user_id=user.id,
        display_name=user.display_name or user.username,
        org_id=user.org_id,
        role=user.role,
        source="dev_header_guarded",
    )


def resolve_authenticated_session_user(user_id: str, db: Session) -> CurrentUserContext:
    """Resolve roles and organization only from the database-bound user."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="authenticated user is unavailable")
    organization = db.get(Organization, user.org_id)
    if organization is None:
        raise HTTPException(status_code=403, detail="user organization is unavailable")
    return _build_context(
        db,
        user_id=user.id,
        display_name=user.display_name or user.username,
        org_id=user.org_id,
        role=user.role,
        source="trusted_session",
    )


def get_current_user_context(
    request: Request,
    db: Session = Depends(get_db),
) -> CurrentUserContext:
    from app.services.session_auth_service import session_store

    session = session_store.resolve(request.cookies.get(settings.auth_session_cookie_name))
    if session is not None:
        return resolve_authenticated_session_user(session.user_id, db)
    if settings.rice_agent_environment == "production":
        raise HTTPException(
            status_code=401,
            detail="trusted authentication is required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return resolve_current_user_context(request.headers, db)
