from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services.auth_context_service import CurrentUserContext, get_current_user_context, resolve_authenticated_session_user
from app.services.session_auth_service import session_store, verify_controlled_credential, verify_database_credential

router = APIRouter(prefix="/auth")


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=1024)


class AuthenticatedUserSummary(BaseModel):
    authenticated: bool = True
    user_id: str
    display_name: str
    org_id: str
    role: str


def _set_session_cookie(response: Response, session_id: str, max_age: int) -> None:
    response.set_cookie(
        key=settings.auth_session_cookie_name,
        value=session_id,
        max_age=max_age,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        path="/",
    )


@router.post("/login", response_model=AuthenticatedUserSummary)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)) -> AuthenticatedUserSummary:
    user_id = (
        verify_database_credential(db, payload.identifier, payload.password)
        if settings.v1_database_auth_enabled
        else verify_controlled_credential(payload.identifier, payload.password)
    )
    context = resolve_authenticated_session_user(user_id, db)
    session_id, _ = session_store.create(context.user_id, settings.auth_session_ttl_seconds)
    _set_session_cookie(response, session_id, settings.auth_session_ttl_seconds)
    from app.db.models import Organization, User

    user = db.get(User, context.user_id)
    organization = db.get(Organization, context.org_id)
    if user is None or organization is None:  # defensive, context has already checked both.
        raise RuntimeError("authenticated user disappeared during login")
    return AuthenticatedUserSummary(
        user_id=user.id,
        display_name=user.display_name or user.username,
        org_id=organization.id,
        role=context.role,
    )


@router.post("/logout", status_code=204, response_model=None)
def logout(request: Request, response: Response) -> None:
    session_store.revoke(request.cookies.get(settings.auth_session_cookie_name))
    response.delete_cookie(
        key=settings.auth_session_cookie_name,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite=settings.auth_cookie_samesite,
        path="/",
    )
    return None


@router.get("/context", response_model=CurrentUserContext)
def auth_context(
    current_user: CurrentUserContext = Depends(get_current_user_context),
) -> CurrentUserContext:
    return current_user
