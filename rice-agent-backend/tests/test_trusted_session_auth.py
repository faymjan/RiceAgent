from __future__ import annotations

import base64
import hashlib

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Organization, User
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services.session_auth_service import session_store


def _encoded(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _password_hash(password: str) -> str:
    salt = b"trusted-session-test-salt"
    iterations = 600_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_encoded(salt)}${_encoded(digest)}"


@pytest.fixture()
def trusted_auth_db(tmp_path, monkeypatch: pytest.MonkeyPatch):
    configure_database_for_tests(f"sqlite:///{(tmp_path / 'trusted_auth.sqlite3').as_posix()}")
    with get_session_factory()() as db:
        db.add(Organization(id="org_session", name="Session organization"))
        db.add(User(id="user_session", org_id="org_session", username="qa.session", display_name="QA Session", role="org_admin"))
        db.commit()
    monkeypatch.setattr(settings, "rice_agent_environment", "production")
    monkeypatch.setattr(settings, "dev_identity_override_enabled", False)
    monkeypatch.setattr(settings, "v1_controlled_auth_enabled", True)
    monkeypatch.setattr(settings, "v1_controlled_auth_identifier", "qa.session")
    monkeypatch.setattr(settings, "v1_controlled_auth_user_id", "user_session")
    monkeypatch.setattr(settings, "v1_controlled_auth_password_hash", _password_hash("correct horse battery staple"))
    monkeypatch.setattr(settings, "auth_cookie_secure", False)
    monkeypatch.setattr(settings, "auth_session_ttl_seconds", 120)
    session_store.clear()
    yield
    session_store.clear()
    reset_engine()


def test_login_session_context_logout_and_header_spoofing(trusted_auth_db):
    with TestClient(app) as client:
        forged = client.get("/api/auth/context", headers={"X-User-Id": "user_session", "X-Org-Id": "org_session", "X-Role": "platform_admin"})
        assert forged.status_code == 401

        invalid = client.post("/api/auth/login", json={"identifier": "qa.session", "password": "wrong"})
        assert invalid.status_code == 401
        assert invalid.json() == {"detail": "invalid credentials"}

        login = client.post("/api/auth/login", json={"identifier": "qa.session", "password": "correct horse battery staple"})
        assert login.status_code == 200, login.text
        assert login.json() == {
            "authenticated": True,
            "user_id": "user_session",
            "display_name": "QA Session",
            "org_id": "org_session",
            "role": "org_admin",
        }
        cookie = login.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
        assert "correct horse" not in login.text and "pbkdf2" not in login.text

        context = client.get("/api/auth/context", headers={"X-Role": "platform_admin"})
        assert context.status_code == 200, context.text
        payload = context.json()
        assert payload["user_id"] == "user_session"
        assert payload["org_id"] == "org_session"
        assert payload["role"] == "org_admin"
        assert payload["source"] == "trusted_session"
        assert payload["is_platform_admin"] is False

        workspace = client.get("/api/agent/workspace/context")
        assert workspace.status_code == 200, workspace.text

        # A second tab has its own client-side state but receives the same
        # HttpOnly browser cookie. The backend must resolve that one server-side
        # session without any tab-local authentication marker.
        with TestClient(app) as second_tab:
            second_tab.cookies.update(client.cookies)
            second_context = second_tab.get("/api/auth/context")
            assert second_context.status_code == 200, second_context.text
            assert second_context.json()["user_id"] == "user_session"

            logout = client.post("/api/auth/logout")
            assert logout.status_code == 204
            assert client.get("/api/auth/context").status_code == 401
            assert client.get("/api/agent/workspace/context").status_code == 401
            assert second_tab.get("/api/auth/context").status_code == 401


def test_secure_cookie_policy_and_invalid_bound_user(trusted_auth_db, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "auth_cookie_secure", True)
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"identifier": "qa.session", "password": "correct horse battery staple"})
        assert login.status_code == 200
        cookie = login.headers["set-cookie"].lower()
        assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie

    monkeypatch.setattr(settings, "v1_controlled_auth_user_id", "missing-user")
    with TestClient(app) as client:
        response = client.post("/api/auth/login", json={"identifier": "qa.session", "password": "correct horse battery staple"})
    assert response.status_code == 401
