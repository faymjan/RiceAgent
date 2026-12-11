from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Farm, Organization, User, UserFarmAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services.session_auth_service import hash_password, session_store, verify_password_hash
from scripts.provision_local_login_accounts import provision


@pytest.fixture()
def database_auth_db(tmp_path, monkeypatch: pytest.MonkeyPatch):
    configure_database_for_tests(f"sqlite:///{(tmp_path / 'database-auth.sqlite3').as_posix()}")
    verifier = hash_password("123456")
    with get_session_factory()() as db:
        db.add(Organization(id="org_local_demo", name="Local demo organization"))
        db.add(Farm(id="farm_local_demo", org_id="org_local_demo", name="Local demo farm"))
        db.add_all(
            [
                User(id="user_riceadmin", org_id="org_local_demo", username="riceadmin", display_name="Rice admin", role="platform_admin", password_hash=verifier),
                User(id="user_farm", org_id="org_local_demo", username="farm", display_name="Farm admin", role="farm_admin", password_hash=verifier),
                User(id="user_fuser", org_id="org_local_demo", username="fuser", display_name="Farm user", role="user", password_hash=verifier),
            ]
        )
        db.add_all(
            [
                UserFarmAssignment(assignment_id="assignment_farm", org_id="org_local_demo", user_id="user_farm", farm_id="farm_local_demo", role_on_farm="manager", is_active=True),
                UserFarmAssignment(assignment_id="assignment_fuser", org_id="org_local_demo", user_id="user_fuser", farm_id="farm_local_demo", role_on_farm="viewer", is_active=True),
            ]
        )
        db.commit()
    monkeypatch.setattr(settings, "rice_agent_environment", "development")
    monkeypatch.setattr(settings, "v1_database_auth_enabled", True)
    monkeypatch.setattr(settings, "v1_controlled_auth_enabled", False)
    monkeypatch.setattr(settings, "auth_cookie_secure", False)
    session_store.clear()
    yield
    session_store.clear()
    reset_engine()


@pytest.mark.parametrize(
    ("identifier", "role", "menu_profile", "can_manage_users", "can_manage_farm_profile"),
    [
        ("riceadmin", "platform_admin", "platform_admin", True, True),
        ("farm", "farm_admin", "farm_admin", False, True),
        ("fuser", "user", "user", False, False),
    ],
)
def test_database_accounts_login_with_distinct_permissions(
    database_auth_db,
    identifier: str,
    role: str,
    menu_profile: str,
    can_manage_users: bool,
    can_manage_farm_profile: bool,
):
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"identifier": identifier, "password": "123456"})
        assert login.status_code == 200, login.text
        assert login.json()["role"] == role
        assert "123456" not in login.text and "pbkdf2" not in login.text

        context = client.get("/api/auth/context")
        assert context.status_code == 200, context.text
        payload = context.json()
        assert payload["scope_summary"]["menu_profile"] == menu_profile
        assert payload["ui_capabilities"]["can_manage_users"] is can_manage_users
        assert payload["ui_capabilities"]["can_manage_farm_profile"] is can_manage_farm_profile
        assert payload["scope_summary"]["assigned_farm_count"] == (0 if identifier == "riceadmin" else 1)


def test_database_auth_fails_closed_for_wrong_or_unconfigured_credentials(database_auth_db, monkeypatch: pytest.MonkeyPatch):
    with TestClient(app) as client:
        wrong_password = client.post("/api/auth/login", json={"identifier": "riceadmin", "password": "wrong"})
        missing_user = client.post("/api/auth/login", json={"identifier": "missing", "password": "123456"})
        assert wrong_password.status_code == 401
        assert missing_user.status_code == 401
        assert wrong_password.json() == missing_user.json() == {"detail": "invalid credentials"}

    monkeypatch.setattr(settings, "v1_database_auth_enabled", False)
    with TestClient(app) as client:
        disabled = client.post("/api/auth/login", json={"identifier": "riceadmin", "password": "123456"})
    assert disabled.status_code == 401


def test_local_account_provisioning_is_idempotent(tmp_path, monkeypatch: pytest.MonkeyPatch):
    configure_database_for_tests(f"sqlite:///{(tmp_path / 'provision.sqlite3').as_posix()}")
    monkeypatch.setattr(settings, "rice_agent_environment", "development")
    try:
        first = provision("123456")
        second = provision("123456")

        with get_session_factory()() as db:
            users = db.query(User).order_by(User.username).all()
            assignments = db.query(UserFarmAssignment).order_by(UserFarmAssignment.assignment_id).all()
            organizations = db.query(Organization).all()
            farms = db.query(Farm).all()

        assert first["status"] == second["status"] == "PROVISIONED"
        assert len(users) == 3
        assert len(assignments) == 2
        assert len(organizations) == 1
        assert len(farms) == 1
        assert {user.username for user in users} == {"riceadmin", "farm", "fuser"}
        assert all(user.password_hash != "123456" for user in users)
        assert all(user.password_hash and verify_password_hash("123456", user.password_hash) for user in users)
    finally:
        reset_engine()
