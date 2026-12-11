from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.db.models import (
    Farm,
    Field,
    GrowingSeason,
    Organization,
    SoilSamplePoint,
    User,
    UserFarmAssignment,
    UserFieldAssignment,
)
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import agent_context_service, algorithm_registry_service


def _headers(user_id: str, role: str = "user", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


@pytest.fixture()
def assignment_scope_db(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        settings,
        "algorithm_registry_services_path",
        str(tmp_path / "algorithm_registry" / "services.json"),
    )
    monkeypatch.setattr(
        settings,
        "algorithm_registry_tasks_path",
        str(tmp_path / "algorithm_registry" / "tasks.json"),
    )
    monkeypatch.setattr(
        settings,
        "algorithm_registry_results_path",
        str(tmp_path / "algorithm_registry" / "results.json"),
    )
    monkeypatch.setattr(
        settings,
        "algorithm_registry_result_files_path",
        str(tmp_path / "algorithm_registry" / "result_files.json"),
    )
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="user_farm", org_id="org_a", username="user_farm", role="user"),
                User(id="user_field", org_id="org_a", username="user_field", role="user"),
                User(id="user_none", org_id="org_a", username="user_none", role="user"),
                User(id="admin_a", org_id="org_a", username="admin_a", role="org_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A", province="江苏", city="南京"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(id="field_other", org_id="org_a", farm_id="farm_other", field_code="O001", name="Field Other"),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B001", name="Field B"),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2024,
                    season_name="2024 水稻季",
                    variety_name="南粳9108",
                ),
                SoilSamplePoint(
                    id="soil_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    season_id="season_a",
                    sample_code="assign-S001",
                    lon=121.0,
                    lat=31.0,
                    ph=6.4,
                ),
                UserFarmAssignment(
                    assignment_id="ufa_user_farm_a",
                    org_id="org_a",
                    user_id="user_farm",
                    farm_id="farm_a",
                    role_on_farm="viewer",
                ),
                UserFieldAssignment(
                    assignment_id="ufi_user_field_a",
                    org_id="org_a",
                    user_id="user_field",
                    farm_id="farm_a",
                    field_id="field_a",
                    role_on_field="viewer",
                ),
            ]
        )
        db.commit()

    farm_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-farm",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="admin_a",
    )
    other_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-other",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_other",
        field_id="field_other",
        created_by="admin_a",
    )
    own_unscoped_task = algorithm_registry_service.create_task(
        algorithm_id="cultivation-plan",
        downstream_task_id="cult-own",
        status="queued",
        pct=0,
        message="queued",
        source_module="test",
        org_id="org_a",
        created_by="user_none",
    )
    cross_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-cross",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_b",
        farm_id="farm_b",
        field_id="field_b",
    )
    now = "2026-05-29T00:00:00+00:00"
    algorithm_registry_store.save_results(
        {
            "updated_at": now,
            "results": {
                "result-farm": {
                    "id": "result-farm",
                    "task_id": farm_task.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"diagnosis": "assigned result"},
                    "metrics_json": {"ndvi_mean": 0.61},
                    "quality_json": {},
                    "warnings_json": ["assigned warning"],
                    "risk_tags_json": ["assigned_tag"],
                    "numeric_result_allowed": False,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "created_at": now,
                    "updated_at": now,
                },
                "result-other": {
                    "id": "result-other",
                    "task_id": other_task.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"diagnosis": "unassigned result"},
                    "metrics_json": {"ndvi_mean": 0.72},
                    "quality_json": {},
                    "warnings_json": [],
                    "risk_tags_json": [],
                    "numeric_result_allowed": False,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "created_at": now,
                    "updated_at": now,
                },
            },
        }
    )
    try:
        yield SimpleNamespace(
            farm_task=farm_task,
            other_task=other_task,
            own_unscoped_task=own_unscoped_task,
            cross_task=cross_task,
        )
    finally:
        reset_engine()


def test_org_admin_can_access_current_org_farm_and_field(assignment_scope_db):
    client = TestClient(app)
    fields = client.get("/api/fields", params={"farm_id": "farm_a"}, headers=_headers("admin_a", "org_admin"))
    assert fields.status_code == 200, fields.text
    assert fields.json()["total"] == 1

    detail = client.get("/api/fields/field_other", headers=_headers("admin_a", "org_admin"))
    assert detail.status_code == 200, detail.text


def test_user_farm_assignment_allows_farm_and_field_access(assignment_scope_db):
    client = TestClient(app)
    fields = client.get("/api/fields", params={"farm_id": "farm_a"}, headers=_headers("user_farm"))
    assert fields.status_code == 200, fields.text
    assert fields.json()["items"][0]["id"] == "field_a"

    detail = client.get("/api/fields/field_a", headers=_headers("user_farm"))
    assert detail.status_code == 200, detail.text


def test_user_without_assignment_rejects_same_org_farm(assignment_scope_db):
    response = TestClient(app).get("/api/fields", params={"farm_id": "farm_a"}, headers=_headers("user_none"))
    assert response.status_code == 403


def test_user_field_assignment_allows_only_assigned_field(assignment_scope_db):
    client = TestClient(app)
    assigned = client.get("/api/fields/field_a", headers=_headers("user_field"))
    assert assigned.status_code == 200, assigned.text

    unassigned = client.get("/api/fields/field_other", headers=_headers("user_field"))
    assert unassigned.status_code == 403


def test_agent_general_mode_still_does_not_read_private_context(assignment_scope_db):
    with patch(
        "app.services.agent_context_service._get_platform_farm",
        side_effect=AssertionError("general mode must not read farm"),
    ), patch(
        "app.services.agent_context_service._get_platform_field",
        side_effect=AssertionError("general mode must not read field"),
    ), patch(
        "app.services.soil_service.get_soil_summary",
        side_effect=AssertionError("general mode must not read soil"),
    ), patch(
        "app.services.soil_service.list_sample_points",
        side_effect=AssertionError("general mode must not read soil timeline"),
    ):
        resolved = agent_context_service.resolve_answer_context(
            context_mode="general",
            context_focus=None,
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
        )

    assert resolved.context_mode == "general"
    assert resolved.soil_summary is None


def test_soil_sample_timeline_keeps_user_assignment_scope(assignment_scope_db):
    client = TestClient(app)
    assigned = client.get(
        "/api/soil/sample-points",
        params={"farm_id": "farm_a", "field_id": "field_a", "sort": "sampled_at_desc"},
        headers=_headers("user_field"),
    )
    denied = client.get(
        "/api/soil/sample-points",
        params={"farm_id": "farm_a", "field_id": "field_a", "sort": "sampled_at_desc"},
        headers=_headers("user_none"),
    )

    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["items"][0]["id"] == "soil_a"
    assert "sampled_at" in assigned.json()["items"][0]
    assert denied.status_code == 403


def test_agent_field_focus_uses_field_assignment_for_soil_summary(assignment_scope_db):
    current_user_headers = _headers("user_field")
    client = TestClient(app)
    with patch("app.services.search_service.search", return_value=SimpleNamespace(results=[])), patch(
        "app.services.imagery_service.list_fields_for_user",
        return_value=[],
    ), patch(
        "app.services.imagery_service.list_seasons_for_user",
        return_value=[],
    ), patch(
        "app.services.imagery_service.list_assets_for_user",
        return_value=[],
    ):
        ok = client.post(
            "/api/rule-aware-answer",
            headers=current_user_headers,
            json={
                "question": "这个田块土壤如何？",
                "context_mode": "farm",
                "context_focus": "field",
                "farm_id": "farm_a",
                "field_id": "field_a",
                "season_id": "season_a",
            },
        )
        denied = client.post(
            "/api/rule-aware-answer",
            headers=_headers("user_none"),
            json={
                "question": "这个田块土壤如何？",
                "context_mode": "farm",
                "context_focus": "field",
                "farm_id": "farm_a",
                "field_id": "field_a",
                "season_id": "season_a",
            },
        )

    assert ok.status_code == 200, ok.text
    assert ok.json()["soil_summary"]["sample_count"] == 1
    assert denied.status_code == 403


def test_algorithm_registry_user_assignment_scope(assignment_scope_db):
    client = TestClient(app)
    admin = client.get("/api/algorithms/tasks", headers=_headers("admin_a", "org_admin"))
    assert admin.status_code == 200, admin.text
    assert admin.json()["total"] == 3

    user_farm = client.get("/api/algorithms/tasks", headers=_headers("user_farm"))
    assert user_farm.status_code == 200, user_farm.text
    assert {item["task_id"] for item in user_farm.json()["items"]} == {assignment_scope_db.farm_task.task_id}

    user_none = client.get("/api/algorithms/tasks", headers=_headers("user_none"))
    assert user_none.status_code == 200, user_none.text
    assert {item["task_id"] for item in user_none.json()["items"]} == {assignment_scope_db.own_unscoped_task.task_id}


def test_algorithm_task_detail_and_result_reject_unassigned_user(assignment_scope_db):
    client = TestClient(app)
    detail = client.get(
        f"/api/algorithms/tasks/{assignment_scope_db.farm_task.task_id}",
        headers=_headers("user_farm"),
    )
    assert detail.status_code == 200, detail.text

    unassigned_detail = client.get(
        f"/api/algorithms/tasks/{assignment_scope_db.other_task.task_id}",
        headers=_headers("user_farm"),
    )
    assert unassigned_detail.status_code == 403

    result = client.get(
        f"/api/algorithms/tasks/{assignment_scope_db.farm_task.task_id}/result",
        headers=_headers("user_farm"),
    )
    assert result.status_code == 200, result.text
    assert result.json()["result"]["id"] == "result-farm"

    unassigned_result = client.get(
        f"/api/algorithms/tasks/{assignment_scope_db.other_task.task_id}/result",
        headers=_headers("user_farm"),
    )
    assert unassigned_result.status_code == 403


def test_algorithm_task_cross_org_still_rejected(assignment_scope_db):
    response = TestClient(app).get(
        f"/api/algorithms/tasks/{assignment_scope_db.cross_task.task_id}",
        headers=_headers("admin_a", "org_admin", org_id="org_a"),
    )
    assert response.status_code == 403
