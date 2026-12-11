from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_client, algorithm_registry_store
from app.core.config import settings
from app.db.models import Farm, FertilizerApplicationRecord, Field, GrowingSeason, Organization, User, UserFarmAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import algorithm_registry_service


SERVICE_API_KEY = "test-algorithm-service-key"


def _headers(user_id: str, role: str = "farm_admin", org_id: str = "org_a") -> dict[str, str]:
    return {
        "X-Org-Id": org_id,
        "X-User-Id": user_id,
        "X-Role": role,
        "X-API-Key": SERVICE_API_KEY,
    }


@pytest.fixture()
def algorithm_tool_db(tmp_path: Path, monkeypatch):
    registry_dir = tmp_path / "algorithm_registry"
    monkeypatch.setattr(settings, "algorithm_registry_services_path", str(registry_dir / "services.json"))
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(registry_dir / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(registry_dir / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(registry_dir / "result_files.json"))
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(tmp_path / "imagery" / "index.json"))
    monkeypatch.setattr(settings, "algorithm_api_key", SERVICE_API_KEY)

    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="base_user", org_id="org_a", username="base_user", role="farm_admin"),
                User(id="ordinary_user", org_id="org_a", username="ordinary_user", role="user"),
                User(id="platform_user", org_id="org_a", username="platform_user", role="platform_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(
                    id="field_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_code="O001",
                    name="Field Other",
                ),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2026,
                    season_name="2026 Rice",
                ),
                GrowingSeason(
                    id="season_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_id="field_other",
                    year=2026,
                    season_name="2026 Other",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_base_tool",
                    org_id="org_a",
                    user_id="base_user",
                    farm_id="farm_a",
                    role_on_farm="manager",
                ),
            ]
        )
        db.commit()
    try:
        yield SimpleNamespace(SessionLocal=SessionLocal)
    finally:
        reset_engine()


def _scope(**overrides):
    value = {"farm_id": "farm_a", "field_id": "field_a", "season_id": "season_a"}
    value.update(overrides)
    return value


def _recommend_payload(**overrides):
    payload = {
        "context_mode": "farm",
        "capability": "fertilizer_prescription_analysis",
        "scope": _scope(),
        "data_availability": {},
    }
    payload.update(overrides)
    return payload


def _create_payload(**overrides):
    payload = {
        "context_mode": "farm",
        "capability": "fertilizer_prescription_analysis",
        "scope": _scope(),
        "data_availability": {"has_multispectral_imagery": True},
    }
    payload.update(overrides)
    return payload


def _ingest_payload(task_id: str | None, **overrides):
    payload = {
        "registry_task_id": task_id,
        "algorithm_key": "multispectral_fertilization",
        "algorithm_version": "v-test",
        "runtime_source_identity": {
            "algorithm_repository_head": "a77ad66c1cd6f4444b5e83a77aa73fff552a5741"
        },
        "result_type": "fertilizer_prescription",
        "scope": {
            "org_id": "org_a",
            "farm_id": "farm_a",
            "field_id": "field_a",
            "season_id": "season_a",
        },
        "summary": {"headline": "result ready"},
        "numeric_result_allowed": True,
        "review_required": True,
        "confidence_level": "medium",
        "blocked_actions": ["test_blocked_action"],
        "limitations": ["test limitation"],
        "artifacts": [],
    }
    payload.update(overrides)
    return payload


def test_ordinary_user_cannot_create_private_farm_algorithm_task(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/create-task",
        json=_create_payload(),
        headers=_headers("ordinary_user", role="user"),
    )
    assert response.status_code == 403


def test_base_manager_cross_scope_is_rejected(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(
            scope=_scope(farm_id="farm_other", field_id="field_other", season_id="season_other"),
            data_availability={"has_rgb_imagery": True},
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 403


def test_platform_admin_can_recommend_in_current_scope(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(
            scope=_scope(farm_id="farm_other", field_id="field_other", season_id="season_other"),
            data_availability={"has_rgb_imagery": True},
        ),
        headers=_headers("platform_user", role="platform_admin"),
    )
    assert response.status_code == 200, response.text
    assert response.json()["recommended_algorithm_key"] == "rgb_fertilization"
    assert response.json()["status"] == "ready_to_create_task"


def test_multispectral_imagery_recommends_uav_multispectral(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(data_availability={"has_multispectral_imagery": True, "has_rgb_imagery": True}),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    assert response.json()["recommended_algorithm_key"] == "multispectral_fertilization"


def test_rgb_imagery_recommends_rgb(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(data_availability={"has_rgb_imagery": True}),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    assert response.json()["recommended_algorithm_key"] == "rgb_fertilization"
    assert response.json()["status"] == "ready_to_create_task"
    assert response.json()["can_create_task"] is True


def test_aoi_or_satellite_condition_recommends_satellite(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(
            scope=_scope(field_id=None, aoi_scope={"type": "Polygon"}),
            data_availability={"has_aoi": True},
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    assert response.json()["recommended_algorithm_key"] == "satellite_fertilization"


def test_no_imagery_returns_data_insufficient(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(data_availability={}),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "data_insufficient"
    assert data["can_create_task"] is False
    assert data["recommended_algorithm_key"] == "rgb_fertilization"


def test_foreign_org_imagery_does_not_influence_recommendation(algorithm_tool_db):
    index_path = Path(settings.imagery_registry_index_path)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(
            {
                "assets": {
                    "asset_foreign_same_scope": {
                        "asset_id": "asset_foreign_same_scope",
                        "org_id": "org_b",
                        "farm_id": "farm_a",
                        "field_id": "field_a",
                        "season_id": "season_a",
                        "asset_name": "Foreign RGB asset",
                        "capture_date": "2026-08-10",
                        "sensor_type": "rgb_uav",
                        "file_size": 1,
                        "file_hash": "foreign-hash",
                        "storage_path": str(index_path.parent / "foreign.tif"),
                        "created_at": "2026-08-10T00:00:00Z",
                        "updated_at": "2026-08-10T00:00:00Z",
                    }
                }
            }
        ),
        encoding="utf-8",
    )

    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(data_availability={}),
        headers=_headers("base_user"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "data_insufficient"
    assert response.json()["can_create_task"] is False


def test_create_task_does_not_generate_result_id_or_fertilizer_record(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/create-task",
        json=_create_payload(
            source="rice_agent",
            metadata={
                "original_question": "生成 RGB 追肥处方图",
                "prefill_source": "rice_agent",
                "algorithm_key": "multispectral_fertilization",
            },
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["registry_task_id"].startswith("alg_task_")
    assert data["algorithm_id"] == "multispectral_fertilization"
    assert data["result_id"] is None
    assert data["numeric_result_allowed"] is False
    assert "create_fertilizer_record_directly" in data["blocked_actions"]

    results = algorithm_registry_store.load_results()["results"]
    assert results == {}
    stored_task = algorithm_registry_store.load_tasks()["tasks"][data["registry_task_id"]]
    assert stored_task["raw_request_json"]["source"] == "rice_agent"
    assert stored_task["raw_request_json"]["metadata"]["original_question"] == "生成 RGB 追肥处方图"
    assert stored_task["raw_request_json"]["metadata"]["prefill_source"] == "rice_agent"
    assert stored_task["raw_request_json"]["metadata"]["algorithm_key"] == "multispectral_fertilization"

    with algorithm_tool_db.SessionLocal() as db:
        assert db.query(FertilizerApplicationRecord).count() == 0


def test_legacy_cultivation_client_cannot_bypass_sampling_requirement(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/create-task",
        json={
            "context_mode": "farm",
            "capability": "cultivation_plan",
            "algorithm_key": "cultivation",
            "scope": _scope(),
        },
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "data_insufficient"
    assert data["registry_task_id"] is None
    assert data["algorithm_key"] == "cultivation"
    assert data["cultivation_preflight"]["can_submit"] is False
    assert algorithm_registry_store.load_tasks()["tasks"] == {}


def test_created_agent_task_is_waiting_without_trusted_result(algorithm_tool_db):
    client = TestClient(app)
    created = client.post(
        "/api/agent/algorithm-tools/create-task",
        json=_create_payload(),
        headers=_headers("base_user"),
    )
    assert created.status_code == 200, created.text
    task_id = created.json()["registry_task_id"]

    detail = client.get(
        f"/api/agent/algorithm-tools/tasks/{task_id}",
        headers=_headers("base_user"),
    )
    assert detail.status_code == 200, detail.text
    data = detail.json()
    assert data["status"] in {"queued", "waiting_for_algorithm"}
    assert data["display_status"] in {"分析任务已创建", "等待算法结果"}
    assert data["algorithm_key"] == "multispectral_fertilization"
    assert data["has_result"] is False
    assert data["has_trusted_result"] is False
    assert data["trusted_result_id"] is None
    assert data["result_id"] is None
    assert data["can_explain_result"] is False
    assert data["numeric_result_allowed"] is False
    assert data["source"] == "rice_agent"
    serialized = detail.text.lower()
    assert "storage_uri" not in serialized
    assert "internal_base_url" not in serialized
    assert "127.0.0.1" not in serialized


def test_get_agent_algorithm_task_missing_returns_404(algorithm_tool_db):
    response = TestClient(app).get(
        "/api/agent/algorithm-tools/tasks/alg_task_missing",
        headers=_headers("base_user"),
    )
    assert response.status_code == 404


def test_create_task_does_not_call_real_algorithm_service(algorithm_tool_db, monkeypatch):
    def _fail(*args, **kwargs):
        raise AssertionError("agent algorithm task creation must not call downstream algorithm service")

    monkeypatch.setattr(algorithm_client, "start_rgb_fertilizer", _fail)
    monkeypatch.setattr(algorithm_client, "get_rgb_progress", _fail)

    response = TestClient(app).post(
        "/api/agent/algorithm-tools/create-task",
        json=_create_payload(),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text


def test_ordinary_user_cannot_list_private_agent_algorithm_tasks(algorithm_tool_db):
    response = TestClient(app).get(
        "/api/agent/algorithm-tools/tasks",
        headers=_headers("ordinary_user", role="user"),
    )
    assert response.status_code == 403


def test_boundaries_are_preserved_in_recommendation(algorithm_tool_db):
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/recommend",
        json=_recommend_payload(data_availability={"has_rgb_imagery": True}),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["numeric_result_allowed"] is False
    assert "apply_fertilizer_directly" in data["blocked_actions"]
    assert "create_fertilizer_record_directly" in data["blocked_actions"]
    assert data["limitations"]


def test_existing_result_returns_explain_entry_without_duplicate_task(algorithm_tool_db):
    task = algorithm_registry_service.create_task(
        algorithm_id="multispectral_fertilization",
        algorithm_key="multispectral_fertilization",
        downstream_task_id="uav-existing",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="base_user",
    )
    now = "2026-06-05T00:00:00+00:00"
    algorithm_registry_store.save_results(
        {
            "updated_at": now,
            "results": {
                "alg_result_existing": {
                    "id": "alg_result_existing",
                    "task_id": task.task_id,
                    "algorithm_id": "multispectral_fertilization",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"summary": "ready"},
                    "metrics_json": {},
                    "quality_json": {},
                    "warnings_json": [],
                    "risk_tags_json": [],
                    "numeric_result_allowed": False,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "runtime_source_identity": {
                        "algorithm_repository_head": "a77ad66c1cd6f4444b5e83a77aa73fff552a5741"
                    },
                    "created_at": now,
                    "updated_at": now,
                }
            },
        }
    )
    before_tasks = len(algorithm_registry_store.load_tasks()["tasks"])
    response = TestClient(app).post(
        "/api/agent/algorithm-tools/create-task",
        json=_create_payload(),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "existing_result_available"
    assert data["result_id"] == "alg_result_existing"
    assert len(algorithm_registry_store.load_tasks()["tasks"]) == before_tasks


def test_ingested_result_links_back_to_agent_task_state(algorithm_tool_db):
    client = TestClient(app)
    created = client.post(
        "/api/agent/algorithm-tools/create-task",
        json=_create_payload(),
        headers=_headers("base_user"),
    )
    assert created.status_code == 200, created.text
    task_id = created.json()["registry_task_id"]

    algorithm_registry_service.update_task_status(
        task_id,
        status="running",
        event_source="ALGORITHM_ADAPTER",
    )
    algorithm_registry_service.update_task_status(
        task_id,
        status="success",
        event_source="ALGORITHM_ADAPTER",
    )

    ingested = client.post(
        "/api/algorithm-results/ingest-summary",
        json=_ingest_payload(task_id),
        headers=_headers("base_user"),
    )
    assert ingested.status_code == 200, ingested.text
    result_id = ingested.json()["result_id"]

    detail = client.get(
        f"/api/agent/algorithm-tools/tasks/{task_id}",
        headers=_headers("base_user"),
    )
    assert detail.status_code == 200, detail.text
    data = detail.json()
    assert data["status"] == "result_ingested"
    assert data["display_status"] == "分析结果已接收"
    assert data["result_id"] == result_id
    assert data["can_explain_result"] is True
    assert data["numeric_result_allowed"] is False
    assert "apply_fertilizer_directly" in data["blocked_actions"]
    assert "test limitation" in data["limitations"]
    assert data["has_trusted_result"] is True
    assert data["trusted_result_id"] == result_id
    assert data["result_detail_path"] == f"algorithm-tasks:{task_id}"
    assert data["result_detail_link"] == f"algorithm-tasks:{task_id}"


def test_finished_agent_task_with_summary_without_result_id_is_pending_review(algorithm_tool_db):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-finished-summary",
        status="finished",
        pct=100,
        message="finished with summary",
        source_module="agent_algorithm_tool",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="base_user",
        raw_progress_json={
            "result_summary": {
                "diagnosis": "NDVI 偏低区域待复核",
                "storage_uri": "s3://internal/path",
                "internal_base_url": "http://127.0.0.1:18001",
            }
        },
    )
    response = TestClient(app).get(
        f"/api/agent/algorithm-tools/tasks/{task.task_id}",
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "finished"
    assert data["has_result"] is True
    assert data["has_trusted_result"] is False
    assert data["trusted_result_id"] is None
    assert data["can_explain_result"] is True
    assert data["numeric_result_allowed"] is False
    assert data["review_required"] is True
    assert data["result_summary"] == {"diagnosis": "NDVI 偏低区域待复核"}
    assert "结果尚未登记为可信业务结果" in data["limitations"]
    serialized = response.text.lower()
    assert "storage_uri" not in serialized
    assert "127.0.0.1" not in serialized


def test_ingestion_without_registry_task_id_does_not_guess_agent_task(algorithm_tool_db):
    client = TestClient(app)
    created = client.post(
        "/api/agent/algorithm-tools/create-task",
        json=_create_payload(),
        headers=_headers("base_user"),
    )
    assert created.status_code == 200, created.text

    response = client.post(
        "/api/algorithm-results/ingest-summary",
        json=_ingest_payload(None),
        headers=_headers("base_user"),
    )
    assert response.status_code == 422
    assert algorithm_registry_store.load_results()["results"] == {}


def test_failed_agent_task_does_not_accept_trusted_result(algorithm_tool_db):
    task = algorithm_registry_service.create_task(
        algorithm_id="multispectral_fertilization",
        algorithm_key="multispectral_fertilization",
        downstream_task_id="uav-failed",
        status="error",
        pct=30,
        message="failed",
        source_module="agent_algorithm_tool",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="base_user",
        error_message="algorithm failed",
    )
    client = TestClient(app)
    detail = client.get(
        f"/api/agent/algorithm-tools/tasks/{task.task_id}",
        headers=_headers("base_user"),
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["status"] == "failed"
    assert detail.json()["can_explain_result"] is False

    response = client.post(
        "/api/algorithm-results/ingest-summary",
        json=_ingest_payload(task.task_id),
        headers=_headers("base_user"),
    )
    assert response.status_code == 409
    assert algorithm_registry_store.load_results()["results"] == {}


def test_base_manager_cannot_access_cross_scope_agent_task(algorithm_tool_db):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id=None,
        status="queued",
        pct=0,
        message="queued",
        source_module="agent_algorithm_tool",
        org_id="org_a",
        farm_id="farm_other",
        field_id="field_other",
        season_id="season_other",
        created_by="platform_user",
    )
    response = TestClient(app).get(
        f"/api/agent/algorithm-tools/tasks/{task.task_id}",
        headers=_headers("base_user"),
    )
    assert response.status_code == 403


def test_platform_admin_can_access_agent_task_in_current_scope(algorithm_tool_db):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id=None,
        status="queued",
        pct=0,
        message="queued",
        source_module="agent_algorithm_tool",
        org_id="org_a",
        farm_id="farm_other",
        field_id="field_other",
        season_id="season_other",
        created_by="platform_user",
    )
    response = TestClient(app).get(
        f"/api/agent/algorithm-tools/tasks/{task.task_id}",
        headers=_headers("platform_user", role="platform_admin"),
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] in {"queued", "waiting_for_algorithm"}
