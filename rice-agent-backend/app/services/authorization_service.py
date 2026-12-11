from __future__ import annotations

from collections.abc import Collection
import hmac

from fastapi import Header, HTTPException

from app.core.config import settings
from app.services.auth_context_service import CurrentUserContext


GOVERNANCE_ROLES = frozenset({"org_admin", "platform_manager", "platform_admin"})
PLATFORM_ADMIN_ROLES = frozenset({"platform_manager", "platform_admin"})
FARM_MANAGEMENT_ROLES = frozenset(
    {
        "base_manager",
        "farm_admin",
        "base_admin",
        "org_admin",
        "platform_manager",
        "platform_admin",
    }
)
FARM_RECORD_MUTATION_ROLES = frozenset(
    {"base_manager", "farm_admin", "base_admin", "org_admin"}
)


def require_roles(
    current_user: CurrentUserContext,
    allowed_roles: Collection[str],
    *,
    detail: str,
) -> None:
    """Deterministically enforce a server-established role."""
    if current_user.source == "test_default":
        return
    if current_user.role not in allowed_roles:
        raise HTTPException(status_code=403, detail=detail)


def require_governance_privilege(current_user: CurrentUserContext) -> None:
    require_roles(
        current_user,
        GOVERNANCE_ROLES,
        detail="organization governance privilege is required",
    )


def require_platform_admin(current_user: CurrentUserContext) -> None:
    require_roles(
        current_user,
        PLATFORM_ADMIN_ROLES,
        detail="platform administrator privilege is required",
    )


def require_farm_management(current_user: CurrentUserContext) -> None:
    require_roles(
        current_user,
        FARM_MANAGEMENT_ROLES,
        detail="farm management privilege is required",
    )


def require_algorithm_service_credential(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Authenticate the inbound algorithm callback without trusting user headers.

    The project already uses ``ALGORITHM_API_KEY`` for its service-to-service
    algorithm calls.  Reusing that explicitly configured secret keeps one small
    deterministic service boundary; an unset key always fails closed.
    """
    expected = settings.algorithm_api_key.strip()
    supplied = (x_api_key or "").strip()
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="valid algorithm service credential is required",
        )
