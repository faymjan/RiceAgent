"""Minimal trusted System V1 browser-session authentication."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import User

_PBKDF2_ALGORITHM = "sha256"
_PBKDF2_MIN_ITERATIONS = 600_000
_DUMMY_PASSWORD_HASH = (
    "pbkdf2_sha256$600000$cmljZS1hZ2VudC1kdW1teS1hdXRo$"
    "bwquLva9f0-qQ3j5CiDH-oVD0F6_go0g3qMJ23KRFFk"
)


@dataclass(frozen=True)
class TrustedSession:
    user_id: str
    expires_at: datetime


class InMemoryTrustedSessionStore:
    """Process-local server-side sessions for the controlled V1 deployment."""

    def __init__(self) -> None:
        self._sessions: dict[str, TrustedSession] = {}
        self._lock = threading.Lock()

    def create(self, user_id: str, ttl_seconds: int) -> tuple[str, TrustedSession]:
        session_id = secrets.token_urlsafe(32)
        session = TrustedSession(user_id, datetime.now(UTC) + timedelta(seconds=ttl_seconds))
        with self._lock:
            self._sessions[session_id] = session
        return session_id, session

    def resolve(self, session_id: str | None) -> TrustedSession | None:
        if not session_id:
            return None
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            if session.expires_at <= datetime.now(UTC):
                self._sessions.pop(session_id, None)
                return None
            return session

    def revoke(self, session_id: str | None) -> None:
        if session_id:
            with self._lock:
                self._sessions.pop(session_id, None)

    def clear(self) -> None:
        with self._lock:
            self._sessions.clear()


session_store = InMemoryTrustedSessionStore()


def _invalid_credential() -> HTTPException:
    return HTTPException(status_code=401, detail="invalid credentials")


def _decode_hash_part(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str, *, iterations: int = _PBKDF2_MIN_ITERATIONS) -> str:
    """Create a random-salt PBKDF2 verifier; plaintext is never persisted."""
    if not password or iterations < _PBKDF2_MIN_ITERATIONS:
        raise ValueError("password and at least 600000 PBKDF2 iterations are required")
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac(_PBKDF2_ALGORITHM, password.encode("utf-8"), salt, iterations)
    encoded = lambda value: base64.urlsafe_b64encode(value).decode().rstrip("=")
    return f"pbkdf2_sha256${iterations}${encoded(salt)}${encoded(derived)}"


def verify_password_hash(password: str, password_hash: str | None) -> bool:
    """Verify ``pbkdf2_sha256$iterations$salt_b64$hash_b64`` safely."""
    try:
        scheme, iterations_text, salt_text, expected_text = (password_hash or "").strip().split("$", 3)
        iterations = int(iterations_text)
        if scheme != "pbkdf2_sha256" or iterations < _PBKDF2_MIN_ITERATIONS:
            return False
        derived = hashlib.pbkdf2_hmac(_PBKDF2_ALGORITHM, password.encode("utf-8"), _decode_hash_part(salt_text), iterations)
        return hmac.compare_digest(derived, _decode_hash_part(expected_text))
    except (TypeError, ValueError, UnicodeError):
        return False


def verify_controlled_password(password: str) -> bool:
    return verify_password_hash(password, settings.v1_controlled_auth_password_hash)


def verify_controlled_credential(identifier: str, password: str) -> str:
    """Return the bound real database user id or raise a non-enumerating 401."""
    expected_identifier = settings.v1_controlled_auth_identifier.strip()
    user_id = settings.v1_controlled_auth_user_id.strip()
    if (
        not settings.v1_controlled_auth_enabled
        or not expected_identifier
        or not user_id
        or not password
        or not hmac.compare_digest(identifier.strip(), expected_identifier)
        or not verify_controlled_password(password)
    ):
        raise _invalid_credential()
    return user_id


def verify_database_credential(db: Session, identifier: str, password: str) -> str:
    """Resolve one enabled database-backed login without exposing user existence."""
    normalized_identifier = identifier.strip()
    if not settings.v1_database_auth_enabled or not normalized_identifier or not password:
        raise _invalid_credential()
    user = db.query(User).filter(User.username == normalized_identifier).one_or_none()
    password_matches = verify_password_hash(password, user.password_hash if user is not None else _DUMMY_PASSWORD_HASH)
    if user is None or not password_matches:
        raise _invalid_credential()
    return user.id
