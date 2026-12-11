from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db.models import Farm, Field, Organization, User, UserFarmAssignment, UserFieldAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.core.config import settings
from app.services.auth_context_service import _active_assignment_counts, resolve_current_user_context


@pytest.fixture()
def auth_context_db(tmp_path: Path):
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                User(id="admin_a", org_id="org_a", username="admin_a", role="org_admin"),
                User(id="platform_a", org_id="org_a", username="platform_a", role="platform_admin"),
                User(id="user_farm", org_id="org_a", username="user_farm", role="user"),
                User(id="user_field", org_id="org_a", username="user_field", role="user"),
                User(id="user_none", org_id="org_a", username="user_none", role="user"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                UserFarmAssignment(
                    assignment_id="ufa_auth_user_farm",
                    org_id="org_a",
                    user_id="user_farm",
                    farm_id="farm_a",
                    role_on_farm="viewer",
                ),
                UserFieldAssignment(
                    assignment_id="ufi_auth_user_field",
                    org_id="org_a",
                    user_id="user_field",
                    farm_id="farm_a",
                    field_id="field_a",
                    role_on_field="viewer",
                ),
            ]
        )
        db.commit()
    try:
        yield SessionLocal
    finally:
        reset_engine()


def test_header_auth_context_resolves_user_org_and_role(auth_context_db):
    with auth_context_db() as db:
        current_user = resolve_current_user_context(
            {
                "X-User-Id": "user_a",
                "X-Org-Id": "org_a",
                "X-Role": "platform_admin",
            },
            db,
        )

    assert current_user.user_id == "user_a"
    assert current_user.org_id == "org_a"
    assert current_user.role == "platform_admin"
    assert current_user.is_platform_admin is True
    assert current_user.is_org_admin is False
    assert current_user.source == "test_header"
    assert current_user.scope_summary.org_scope == "current_org"
    assert current_user.scope_summary.menu_profile == "platform_admin"
    assert current_user.ui_capabilities.can_view_cross_org is False
    assert current_user.ui_capabilities.can_create_farm is True


def test_missing_headers_use_explicit_test_default_fixture(auth_context_db):
    with auth_context_db() as db:
        current_user = resolve_current_user_context({}, db)

    assert current_user.user_id == "dev_user"
    assert current_user.org_id == "org_demo"
    assert current_user.role == "user"
    assert current_user.is_platform_admin is False
    assert current_user.is_org_admin is False
    assert current_user.source == "test_default"
    assert current_user.scope_summary.farm_scope == "all_in_org"
    assert current_user.scope_summary.algorithm_task_scope == "org_admin_all"
    assert current_user.scope_summary.assignment_state == "all_in_org"


def test_explicit_unknown_org_is_rejected(auth_context_db):
    with auth_context_db() as db, pytest.raises(HTTPException) as exc:
        resolve_current_user_context({"X-Org-Id": "org_missing"}, db)

    assert exc.value.status_code == 403
    assert "auth context" in str(exc.value.detail)


def test_auth_context_endpoint_returns_default_test_fixture(auth_context_db):
    response = TestClient(app).get("/api/auth/context")

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["user_id"] == "dev_user"
    assert data["org_id"] == "org_demo"
    assert data["role"] == "user"
    assert data["is_platform_admin"] is False
    assert data["is_org_admin"] is False
    assert data["source"] == "test_default"
    assert data["scope_summary"]["org_scope"] == "current_org"
    assert data["scope_summary"]["chat_context_scope"] == "all_in_org"
    assert data["ui_capabilities"]["can_view_cross_org"] is False
    assert data["ui_capabilities"]["can_use_general_chat"] is True
    assert data["warnings"] == ["test_identity_fixture"]


def test_auth_context_endpoint_returns_explicit_headers(auth_context_db):
    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "user_a",
            "X-Role": "org_admin",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["user_id"] == "user_a"
    assert data["org_id"] == "org_a"
    assert data["role"] == "org_admin"
    assert data["is_platform_admin"] is False
    assert data["is_org_admin"] is True
    assert data["source"] == "test_header"
    assert {
        key: data["scope_summary"][key]
        for key in [
            "org_scope",
            "farm_scope",
            "field_scope",
            "algorithm_task_scope",
            "result_file_scope",
        ]
    } == {
        "org_scope": "current_org",
        "farm_scope": "all_in_org",
        "field_scope": "all_in_org",
        "algorithm_task_scope": "org_admin_all",
        "result_file_scope": "inherits_task",
    }
    assert data["scope_summary"]["menu_profile"] == "org_admin"
    assert data["scope_summary"]["assignment_state"] == "all_in_org"
    assert data["ui_capabilities"]["can_view_fields"] is True
    assert data["ui_capabilities"]["can_view_cross_org"] is False
    assert data["ui_capabilities"]["can_create_farm"] is False
    assert data["ui_capabilities"]["can_request_new_farm"] is True
    assert data["ui_capabilities"]["can_create_algorithm_tasks"] is True


def test_auth_context_endpoint_rejects_unknown_org(auth_context_db):
    response = TestClient(app).get("/api/auth/context", headers={"X-Org-Id": "org_missing"})

    assert response.status_code == 403


def test_user_with_farm_assignment_permission_hints(auth_context_db):
    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "user_farm",
            "X-Role": "user",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope_summary"]["farm_scope"] == "assigned_only"
    assert data["scope_summary"]["field_scope"] == "assigned_only"
    assert data["scope_summary"]["algorithm_task_scope"] == "assigned_or_created"
    assert data["scope_summary"]["assignment_state"] == "assigned_farm"
    assert data["scope_summary"]["menu_profile"] == "user"
    assert data["scope_summary"]["assigned_farm_count"] == 1
    assert data["ui_capabilities"]["can_view_fields"] is True
    assert data["ui_capabilities"]["can_view_soil"] is True
    assert data["ui_capabilities"]["can_view_imagery"] is True
    assert data["ui_capabilities"]["can_view_farm_overview"] is True
    assert data["ui_capabilities"]["can_use_farm_chat"] is True
    assert data["ui_capabilities"]["can_manage_fields"] is False


def test_user_with_field_assignment_permission_hints(auth_context_db):
    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "user_field",
            "X-Role": "user",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope_summary"]["farm_scope"] == "none"
    assert data["scope_summary"]["field_scope"] == "assigned_only"
    assert data["scope_summary"]["algorithm_task_scope"] == "assigned_or_created"
    assert data["scope_summary"]["assignment_state"] == "assigned_field"
    assert data["scope_summary"]["assigned_field_count"] == 1
    assert data["ui_capabilities"]["can_view_fields"] is True
    assert data["ui_capabilities"]["can_use_field_chat"] is True


def test_unassigned_user_permission_hints(auth_context_db):
    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "user_none",
            "X-Role": "user",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope_summary"]["farm_scope"] == "none"
    assert data["scope_summary"]["field_scope"] == "none"
    assert data["scope_summary"]["algorithm_task_scope"] == "created_only"
    assert data["scope_summary"]["assignment_state"] == "none"
    assert data["scope_summary"]["menu_profile"] == "unassigned_user"
    assert data["scope_summary"]["chat_context_scope"] == "general_only"
    assert data["ui_capabilities"]["can_view_fields"] is False
    assert data["ui_capabilities"]["can_view_algorithm_tasks"] is True
    assert data["ui_capabilities"]["can_use_general_chat"] is True
    assert data["ui_capabilities"]["can_use_farm_chat"] is False
    assert data["ui_capabilities"]["can_request_permission"] is True
    assert "unassigned_user_scope" in data["warnings"]


def test_platform_admin_mvp_stays_in_current_org_scope(auth_context_db):
    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "platform_a",
            "X-Role": "platform_admin",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["is_platform_admin"] is True
    assert data["scope_summary"]["org_scope"] == "current_org"
    assert data["scope_summary"]["farm_scope"] == "all_in_org"
    assert data["scope_summary"]["menu_profile"] == "platform_admin"
    assert data["scope_summary"]["assignment_state"] == "all_in_org"
    assert data["ui_capabilities"]["can_view_cross_org"] is False
    assert data["ui_capabilities"]["can_create_farm"] is True
    assert data["ui_capabilities"]["can_manage_users"] is True
    assert data["ui_capabilities"]["can_assign_farms"] is True
    assert data["ui_capabilities"]["can_view_source_governance"] is True


@pytest.mark.parametrize("role", ["base_manager", "farm_admin", "base_admin"])
def test_farm_manager_role_aliases_use_assignment_scoped_capabilities(auth_context_db, role):
    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "user_farm",
            "X-Role": role,
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope_summary"]["menu_profile"] == "farm_admin"
    assert data["scope_summary"]["assignment_state"] == "assigned_farm"
    assert data["ui_capabilities"]["can_manage_farm_profile"] is True
    assert data["ui_capabilities"]["can_manage_fields"] is True
    assert data["ui_capabilities"]["can_upload_soil"] is True
    assert data["ui_capabilities"]["can_create_farm"] is False
    assert data["ui_capabilities"]["can_assign_farms"] is False


def test_auth_context_permission_hints_do_not_leak_assignment_details(auth_context_db):
    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "user_farm",
            "X-Role": "user",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert "assignments" not in data
    assert "assigned_farm_ids" not in data
    assert "assigned_field_ids" not in data
    assert "farm_a" not in response.text
    assert "field_a" not in response.text


def test_auth_context_missing_assignment_tables_downgrades_user_scope(auth_context_db):
    with auth_context_db() as db:
        db.execute(text("DROP TABLE user_farm_assignments"))
        db.execute(text("DROP TABLE user_field_assignments"))
        db.commit()

    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "user_farm",
            "X-Role": "user",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope_summary"]["assigned_farm_count"] == 0
    assert data["scope_summary"]["assigned_field_count"] == 0
    assert data["scope_summary"]["assignment_state"] == "none"
    assert data["scope_summary"]["farm_scope"] == "none"
    assert data["scope_summary"]["field_scope"] == "none"
    assert data["ui_capabilities"]["can_use_general_chat"] is True
    assert data["ui_capabilities"]["can_use_farm_chat"] is False
    assert data["ui_capabilities"]["can_use_field_chat"] is False
    assert data["ui_capabilities"]["can_request_permission"] is True
    assert "assignment_tables_missing" in data["warnings"]


def test_auth_context_missing_assignment_tables_keeps_org_admin_org_wide(auth_context_db):
    with auth_context_db() as db:
        db.execute(text("DROP TABLE user_farm_assignments"))
        db.execute(text("DROP TABLE user_field_assignments"))
        db.commit()

    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "admin_a",
            "X-Role": "org_admin",
        },
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope_summary"]["farm_scope"] == "all_in_org"
    assert data["scope_summary"]["field_scope"] == "all_in_org"
    assert data["scope_summary"]["assignment_state"] == "all_in_org"
    assert data["ui_capabilities"]["can_view_fields"] is True
    assert "assignment_tables_missing" in data["warnings"]


def test_production_rejects_spoofed_development_identity_headers(auth_context_db, monkeypatch):
    monkeypatch.setattr(settings, "rice_agent_environment", "production")
    monkeypatch.setattr(settings, "dev_identity_override_enabled", True)

    response = TestClient(app).get(
        "/api/auth/context",
        headers={
            "X-Org-Id": "org_a",
            "X-User-Id": "platform_a",
            "X-Role": "platform_admin",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "trusted authentication is required"


def test_development_identity_override_is_disabled_by_default(auth_context_db, monkeypatch):
    monkeypatch.setattr(settings, "rice_agent_environment", "development")
    monkeypatch.setattr(settings, "dev_identity_override_enabled", False)

    response = TestClient(app).get(
        "/api/auth/context",
        headers={"X-User-Id": "user_none"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "development identity override is disabled"


def test_guarded_development_identity_comes_from_server_user_binding(auth_context_db, monkeypatch):
    monkeypatch.setattr(settings, "rice_agent_environment", "development")
    monkeypatch.setattr(settings, "dev_identity_override_enabled", True)

    response = TestClient(app).get(
        "/api/auth/context",
        headers={"X-User-Id": "user_none"},
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["user_id"] == "user_none"
    assert data["org_id"] == "org_a"
    assert data["role"] == "user"
    assert data["source"] == "dev_header_guarded"


@pytest.mark.parametrize(
    ("headers", "expected_status"),
    [
        ({"X-User-Id": "missing_user"}, 401),
        ({"X-User-Id": "user_none", "X-Org-Id": "org_other"}, 403),
        ({"X-User-Id": "user_none", "X-Role": "platform_admin"}, 403),
        ({}, 401),
    ],
)
def test_guarded_development_identity_rejects_invalid_or_spoofed_attributes(
    auth_context_db,
    monkeypatch,
    headers,
    expected_status,
):
    monkeypatch.setattr(settings, "rice_agent_environment", "development")
    monkeypatch.setattr(settings, "dev_identity_override_enabled", True)

    response = TestClient(app).get("/api/auth/context", headers=headers)

    assert response.status_code == expected_status


def test_test_identity_fixture_must_be_explicitly_enabled(auth_context_db, monkeypatch):
    monkeypatch.setattr(settings, "rice_agent_environment", "test")
    monkeypatch.setattr(settings, "test_identity_fixture_enabled", False)

    response = TestClient(app).get("/api/auth/context")

    assert response.status_code == 401
    assert response.json()["detail"] == "test identity fixture is disabled"


def test_active_assignment_counts_does_not_swallow_unrelated_programming_error():
    class BrokenSession:
        def query(self, _model):
            raise ProgrammingError("SELECT broken", {}, Exception("syntax error near broken"))

        def rollback(self):
            raise AssertionError("rollback should not be called for unrelated errors")

    with pytest.raises(ProgrammingError):
        _active_assignment_counts(BrokenSession(), org_id="org_a", user_id="user_a")  # type: ignore[arg-type]
