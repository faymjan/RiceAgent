from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import agent_context_service, algorithm_registry_service


def _headers(org_id: str) -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-Role": "org_admin"}


@pytest.fixture()
def scoped_algorithm_registry(tmp_path: Path, monkeypatch):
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
                Farm(id="farm_a", org_id="org_a", name="Farm A", province="江苏", city="南京"),
                Farm(id="farm_a_other", org_id="org_a", name="Farm Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(
                    id="field_a_other",
                    org_id="org_a",
                    farm_id="farm_a_other",
                    field_code="A002",
                    name="Field Other",
                ),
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
                GrowingSeason(
                    id="season_b",
                    org_id="org_b",
                    farm_id="farm_b",
                    field_id="field_b",
                    year=2024,
                    season_name="2024 跨组织水稻季",
                ),
            ]
        )
        db.commit()

    own_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-own",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        asset_id="asset_a",
    )
    other_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-other",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_b",
        farm_id="farm_b",
        field_id="field_b",
        season_id="season_b",
        asset_id="asset_b",
    )
    now = "2026-05-28T00:00:00+00:00"
    algorithm_registry_store.save_results(
        {
            "updated_at": now,
            "results": {
                "result-own": {
                    "id": "result-own",
                    "task_id": own_task.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"diagnosis": "own result"},
                    "metrics_json": {"ndvi_mean": 0.61},
                    "quality_json": {},
                    "warnings_json": ["own warning"],
                    "risk_tags_json": ["own_tag"],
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
                    "result_summary_json": {"diagnosis": "other result"},
                    "metrics_json": {"ndvi_mean": 0.72},
                    "quality_json": {},
                    "warnings_json": ["other warning"],
                    "risk_tags_json": ["other_tag"],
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
        yield SimpleNamespace(own_task=own_task, other_task=other_task)
    finally:
        reset_engine()


def test_algorithm_tasks_list_is_limited_to_current_org(scoped_algorithm_registry):
    response = TestClient(app).get("/api/algorithms/tasks", headers=_headers("org_a"))
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["total"] == 1
    assert data["items"][0]["task_id"] == scoped_algorithm_registry.own_task.task_id


def test_algorithm_task_detail_rejects_cross_org(scoped_algorithm_registry):
    client = TestClient(app)
    own = client.get(
        f"/api/algorithms/tasks/{scoped_algorithm_registry.own_task.task_id}",
        headers=_headers("org_a"),
    )
    cross = client.get(
        f"/api/algorithms/tasks/{scoped_algorithm_registry.other_task.task_id}",
        headers=_headers("org_a"),
    )
    assert own.status_code == 200, own.text
    assert own.json()["task_id"] == scoped_algorithm_registry.own_task.task_id
    assert cross.status_code == 403


def test_algorithm_result_detail_rejects_cross_org(scoped_algorithm_registry):
    client = TestClient(app)
    own = client.get(
        f"/api/algorithms/tasks/{scoped_algorithm_registry.own_task.task_id}/result",
        headers=_headers("org_a"),
    )
    cross = client.get(
        f"/api/algorithms/tasks/{scoped_algorithm_registry.other_task.task_id}/result",
        headers=_headers("org_a"),
    )
    assert own.status_code == 200, own.text
    assert own.json()["result"]["id"] == "result-own"
    assert own.json()["numeric_result_allowed"] is False
    assert cross.status_code == 403
    assert "other result" not in cross.text


def test_algorithm_task_filters_reject_field_outside_farm(scoped_algorithm_registry):
    response = TestClient(app).get(
        "/api/algorithms/tasks",
        params={"farm_id": "farm_a", "field_id": "field_a_other"},
        headers=_headers("org_a"),
    )
    assert response.status_code == 403


def test_general_mode_does_not_inject_algorithm_summary(scoped_algorithm_registry):
    with patch(
        "app.services.algorithm_registry_service.get_task",
        side_effect=AssertionError("general mode must not read task detail"),
    ), patch(
        "app.services.algorithm_registry_service.list_tasks",
        side_effect=AssertionError("general mode must not read task list"),
    ), patch(
        "app.services.algorithm_results_service.get_task_result",
        side_effect=AssertionError("general mode must not read task result"),
    ):
        resolved = agent_context_service.resolve_answer_context(
            context_mode="general",
            context_focus=None,
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
            algorithm_task_id=scoped_algorithm_registry.own_task.task_id,
        )

    assert resolved.context_mode == "general"
    assert resolved.algorithm_context is None


def test_agent_field_algorithm_summary_uses_scoped_task(scoped_algorithm_registry):
    with patch("app.services.imagery_service.list_fields_for_user", return_value=[]), patch(
        "app.services.imagery_service.list_seasons_for_user",
        return_value=[],
    ), patch(
        "app.services.imagery_service.list_assets_for_user",
        return_value=[],
    ):
        resolved = agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="field",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
        )

    summary = resolved.algorithm_context["algorithm_result_summary"]
    assert summary["latest_task_id"] == scoped_algorithm_registry.own_task.task_id
    assert summary["result_id"] == "result-own"
    assert summary["result_summary"] == {"diagnosis": "own result"}
    assert summary["metrics"]["ndvi_mean"] == 0.61


def test_agent_direct_algorithm_task_id_rejects_cross_org(scoped_algorithm_registry):
    with pytest.raises(HTTPException) as exc:
        agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="field",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
            algorithm_task_id=scoped_algorithm_registry.other_task.task_id,
        )

    assert exc.value.status_code == 403
