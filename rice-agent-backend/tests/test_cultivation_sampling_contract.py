from __future__ import annotations

from copy import deepcopy
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.db.models import (
    CultivationSamplingBinding,
    Farm,
    Field,
    GrowingSeason,
    Organization,
    SoilSamplePoint,
    User,
    UserFarmAssignment,
)
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import algorithm_registry_service, cultivation_contract_service


SERVICE_API_KEY = "test-algorithm-service-key"


def _headers(user_id: str = "manager", *, org_id: str = "org_a") -> dict[str, str]:
    return {
        "X-Org-Id": org_id,
        "X-User-Id": user_id,
        "X-Role": "farm_admin",
        "X-API-Key": SERVICE_API_KEY,
    }


def _point(
    point_id: str,
    field_id: str,
    *,
    farm_id: str = "farm_a",
    org_id: str = "org_a",
    base: float = 1.0,
    complete: bool = True,
) -> SoilSamplePoint:
    return SoilSamplePoint(
        id=point_id,
        org_id=org_id,
        farm_id=farm_id,
        field_id=field_id,
        season_id="season_a" if farm_id == "farm_a" else "season_other",
        sample_code=f"CODE-{point_id}",
        lon=120.0 + base,
        lat=31.0 + base,
        sampled_at=date(2026, 8, min(int(base) + 1, 28)),
        confidence_level="high",
        ph=6.0 + base,
        organic_matter_g_kg=20.0 + base,
        total_n_g_kg=1.0 + base,
        alkali_hydrolyzable_n_mg_kg=80.0 + base,
        available_p_mg_kg=15.0 + base,
        available_k_mg_kg=(120.0 + base) if complete else None,
    )


@pytest.fixture()
def cultivation_db(tmp_path: Path, monkeypatch):
    # Static contract fixture only: no credential value and no provider calls.
    from app.services import weather_credentials
    monkeypatch.setattr(weather_credentials, 'status', lambda: {
        'credential_ref':'env:VISUAL_CROSSING_API_KEY', 'credential_present':True,
        'credential_revision':'static-contract-v1', 'runtime_policy_matches':True})
    registry_dir = tmp_path / "algorithm_registry"
    monkeypatch.setattr(settings, "algorithm_registry_services_path", str(registry_dir / "services.json"))
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(registry_dir / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(registry_dir / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(registry_dir / "result_files.json"))
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(tmp_path / "imagery" / "index.json"))
    monkeypatch.setattr(settings, "algorithm_api_key", SERVICE_API_KEY)

    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    session_local = get_session_factory()
    with session_local() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="manager", org_id="org_a", username="manager", role="farm_admin"),
                User(id="manager_b", org_id="org_b", username="manager_b", role="farm_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A", province="Jiangsu"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(
                    id="field_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_code="A",
                    name="North Field",
                    centroid_lon=120.1,
                    centroid_lat=31.1,
                ),
                Field(
                    id="field_b",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_code="B",
                    name="South Field",
                    centroid_lon=120.2,
                    centroid_lat=31.2,
                ),
                Field(
                    id="field_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_code="O",
                    name="Other Field",
                    centroid_lon=121.0,
                    centroid_lat=32.0,
                ),
                Field(
                    id="field_foreign",
                    org_id="org_b",
                    farm_id="farm_b",
                    field_code="F",
                    name="Foreign Field",
                    centroid_lon=122.0,
                    centroid_lat=33.0,
                ),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id=None,
                    year=2026,
                    season_name="2026 Mid Rice",
                    variety_name="Nanjing 9108",
                    cultivation_method="mechanical_transplanting",
                    sowing_date=date(2026, 5, 10),
                    transplanting_date=date(2026, 6, 5),
                ),
                GrowingSeason(
                    id="season_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_id="field_other",
                    year=2026,
                    season_name="2026 Other",
                    variety_name="Other",
                    cultivation_method="direct_seeding",
                    sowing_date=date(2026, 5, 1),
                ),
                UserFarmAssignment(
                    assignment_id="assign_a",
                    org_id="org_a",
                    user_id="manager",
                    farm_id="farm_a",
                    role_on_farm="manager",
                ),
                UserFarmAssignment(
                    assignment_id="assign_b",
                    org_id="org_b",
                    user_id="manager_b",
                    farm_id="farm_b",
                    role_on_farm="manager",
                ),
                _point("sample_a_1", "field_a", base=1),
                _point("sample_a_2", "field_a", base=2),
                _point("sample_b_1", "field_b", base=3),
                _point("sample_b_invalid", "field_b", base=4, complete=False),
                _point("sample_other", "field_other", farm_id="farm_other", base=5),
                _point("sample_foreign", "field_foreign", farm_id="farm_b", org_id="org_b", base=6),
            ]
        )
        db.commit()
    try:
        yield SimpleNamespace(SessionLocal=session_local, client=TestClient(app))
    finally:
        reset_engine()


def _inputs(**overrides) -> dict:
    values = {
        "target_yield_kg_per_mu": 650,
        "seed_purity_percent": 98,
        "germination_rate_percent": 92,
        "emergence_rate_percent": 88,
        "thousand_grain_weight_g": 27.5,
        "optimal_density_plants_m2": 24,
    }
    values.update(overrides)
    return values


def _payload(fields: list[tuple[str, str | None]], **overrides) -> dict:
    payload = {
        "context_mode": "farm",
        "capability": "cultivation_plan",
        "algorithm_key": "cultivation",
        "scope": {"farm_id": "farm_a", "season_id": "season_a"},
        "selected_fields": [
            {"field_id": field_id, "effective_sampling_point_id": point_id}
            for field_id, point_id in fields
        ],
        "cultivation_inputs": _inputs(),
    }
    payload.update(overrides)
    return payload


def _confirm_planting(client: TestClient):
    response = client.put('/api/agent/algorithm-tools/authority/planting/season_a',
        json={'business_value': '机插', 'source_ref': 'explicit synthetic business record',
              'source_version': 'fixture-v1', 'expected_version': None}, headers=_headers())
    assert response.status_code == 200, response.text
    return response.json()


def _confirm_weather(client: TestClient):
    for field_id, lat, lon in [('field_a',31.1,120.1),('field_b',31.2,120.2)]:
        response = client.put(f'/api/agent/algorithm-tools/weather-authority/season_a/{field_id}',
            headers=_headers(), json={
                'provider':'visualcrossing', 'credential_ref':'env:VISUAL_CROSSING_API_KEY',
                'coordinate_source':'fields.centroid_lat_lon', 'latitude':lat, 'longitude':lon,
                'timezone':'provider_location', 'unit_group':'metric',
                'date_policy':'sowing_growth_plus_12_days_v1', 'growth_days':160,
                'coverage_start':'2026-05-10', 'coverage_end':'2026-11-01',
                'source_ref':'source:static-weather-policy', 'source_version':'fixture-v1'})
        assert response.status_code == 200, response.text


def _bind(client: TestClient, field_id: str, point_id: str):
    return client.put(
        f"/api/agent/algorithm-tools/cultivation/sampling-bindings/{field_id}",
        json={
            "farm_id": "farm_a",
            "season_id": "season_a",
            "effective_sampling_point_id": point_id,
        },
        headers=_headers(),
    )


def _install_success_dispatch(monkeypatch, captured: list[dict]):
    def fake_dispatch(
        task_request,
        *,
        current_user,
        parent_task_id=None,
        batch_id=None,
        sampling_point_id=None,
        provenance_snapshot=None,
    ):
        captured.append(
            {
                "request": deepcopy(task_request.model_dump()),
                "parent_task_id": parent_task_id,
                "batch_id": batch_id,
                "sampling_point_id": sampling_point_id,
                "provenance": deepcopy(provenance_snapshot),
            }
        )
        task = algorithm_registry_service.create_task(
            algorithm_id="cultivation",
            algorithm_key="cultivation",
            native_algorithm_id="rice_cultivation_plan",
            algorithm_version="v-test",
            downstream_task_id=f"downstream-{task_request.field_id}",
            status="finished",
            pct=100,
            message="finished",
            source_module="cultivation_batch_orchestration_child",
            raw_request_json=deepcopy(task_request.inputs),
            farm_id=task_request.farm_id,
            field_id=task_request.field_id,
            season_id=task_request.season_id,
            parent_task_id=parent_task_id,
            batch_id=batch_id,
            sampling_point_id=sampling_point_id,
            created_by=current_user.user_id,
            org_id=current_user.org_id,
            integration_status="ACTIVE",
            input_snapshot={**deepcopy(task_request.inputs), **deepcopy(provenance_snapshot or {})},
        )
        result_id = f"result-{task_request.field_id}"
        data = algorithm_registry_store.load_results()
        data["results"][result_id] = {"id": result_id, "task_id": task.task_id}
        algorithm_registry_store.save_results(data)
        return SimpleNamespace(task_id=task.task_id, result_id=result_id, status="success")

    monkeypatch.setattr(
        cultivation_contract_service.algorithm_execution_service,
        "create_and_dispatch_task",
        fake_dispatch,
    )


def test_sampling_options_require_explicit_choice_and_report_ambiguous(cultivation_db):
    response = cultivation_db.client.get(
        "/api/agent/algorithm-tools/cultivation/sampling-options",
        params={"farm_id": "farm_a", "field_id": "field_a", "season_id": "season_a"},
        headers=_headers(),
    )
    assert response.status_code == 200, response.text
    assert response.json()["current_sampling_point_id"] is None
    assert {item["sampling_point_id"] for item in response.json()["candidates"]} == {
        "sample_a_1",
        "sample_a_2",
    }

    preflight = cultivation_db.client.post(
        "/api/agent/algorithm-tools/recommend",
        json=_payload([("field_a", "sample_a_1")]),
        headers=_headers(),
    )
    assert preflight.status_code == 200, preflight.text
    row = preflight.json()["cultivation_preflight"]["fields"][0]
    assert row["status"] == "AMBIGUOUS"
    assert row["eligible"] is False
    assert preflight.json()["can_create_task"] is False


def test_binding_enforces_field_and_authorization_ownership(cultivation_db):
    wrong_field = _bind(cultivation_db.client, "field_a", "sample_b_1")
    assert wrong_field.status_code == 422
    assert "SAMPLE_FIELD_MISMATCH" in wrong_field.json()["detail"]["blocker_codes"]

    invalid = _bind(cultivation_db.client, "field_b", "sample_b_invalid")
    assert invalid.status_code == 422
    assert "SAMPLE_VALUE_MISSING:available_k_mg_kg" in invalid.json()["detail"]["blocker_codes"]

    unauthorized = _bind(cultivation_db.client, "field_a", "sample_other")
    assert unauthorized.status_code == 403


def test_single_field_ready_and_exact_algorithm_input(cultivation_db):
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    assert _bind(cultivation_db.client, "field_a", "sample_a_1").status_code == 200
    response = cultivation_db.client.post(
        "/api/agent/algorithm-tools/recommend",
        json=_payload([("field_a", "sample_a_1")]),
        headers=_headers(),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    preflight = data["cultivation_preflight"]
    assert data["can_create_task"] is True
    assert (preflight["selected_count"], preflight["ready_count"], preflight["blocked_count"]) == (1, 1, 0)
    snapshot = preflight["fields"][0]["algorithm_input_snapshot"]
    assert snapshot["plantingSystem"] == "transplant"
    assert snapshot["plantingMethod"] == "机插"
    assert snapshot["planting_authority"]["confirmed_by"] == "manager"
    assert snapshot["field_id"] == "field_a"
    assert snapshot["effective_sampling_point_id"] == "sample_a_1"
    assert snapshot["externalSoil"]["organic_matter_g_per_kg"] == 21.0
    assert snapshot["externalSoilTest"]["available_k_mg_per_kg"] == 121.0
    assert snapshot["options"] == {"strict_weather": True, "allow_non_weather_defaults": False}


def test_missing_explicit_sample_id_blocks_even_with_persisted_binding(cultivation_db):
    assert _bind(cultivation_db.client, "field_a", "sample_a_1").status_code == 200
    response = cultivation_db.client.post(
        "/api/agent/algorithm-tools/recommend",
        json=_payload([("field_a", None)]),
        headers=_headers(),
    )
    row = response.json()["cultivation_preflight"]["fields"][0]
    assert "SAMPLING_SELECTION_REQUIRED" in row["blocker_codes"]
    assert response.json()["can_create_task"] is False


def test_multi_field_one_blocked_is_whole_batch_blocked_and_creates_zero_tasks(cultivation_db):
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    assert _bind(cultivation_db.client, "field_a", "sample_a_1").status_code == 200
    request = _payload([("field_a", "sample_a_1"), ("field_b", "sample_b_1")])
    preflight = cultivation_db.client.post(
        "/api/agent/algorithm-tools/recommend", json=request, headers=_headers()
    )
    state = preflight.json()["cultivation_preflight"]
    assert (state["selected_count"], state["ready_count"], state["blocked_count"]) == (2, 1, 1)
    assert state["blocked_fields"] == ["field_b"]
    assert state["can_submit"] is False

    created = cultivation_db.client.post(
        "/api/agent/algorithm-tools/create-task", json=request, headers=_headers()
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "data_insufficient"
    assert created.json()["registry_task_id"] is None
    assert algorithm_registry_store.load_tasks()["tasks"] == {}


def test_two_ready_fields_create_isolated_children_with_provenance_and_results(
    cultivation_db, monkeypatch
):
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    assert _bind(cultivation_db.client, "field_a", "sample_a_1").status_code == 200
    assert _bind(cultivation_db.client, "field_b", "sample_b_1").status_code == 200
    captured: list[dict] = []
    _install_success_dispatch(monkeypatch, captured)

    request = _payload([("field_a", "sample_a_1"), ("field_b", "sample_b_1")])
    request["idempotency_key"] = "batch-001"
    response = cultivation_db.client.post(
        "/api/agent/algorithm-tools/create-task", json=request, headers=_headers()
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["batch_id"] == data["registry_task_id"]
    assert data["status"] == "success"
    assert len(data["child_tasks"]) == 2
    assert {item["field_id"] for item in data["child_tasks"]} == {"field_a", "field_b"}
    assert len({item["registry_task_id"] for item in data["child_tasks"]}) == 2
    assert len({item["result_id"] for item in data["child_tasks"]}) == 2

    by_field = {item["request"]["field_id"]: item for item in captured}
    assert by_field["field_a"]["request"]["inputs"]["externalSoil"]["organic_matter_g_per_kg"] == 21.0
    assert by_field["field_b"]["request"]["inputs"]["externalSoil"]["organic_matter_g_per_kg"] == 23.0
    assert by_field["field_a"]["sampling_point_id"] == "sample_a_1"
    assert by_field["field_b"]["sampling_point_id"] == "sample_b_1"
    assert by_field["field_a"]["provenance"]["sampling_binding"]["effective_sampling_point_id"] == "sample_a_1"
    assert by_field["field_b"]["provenance"]["sampling_binding"]["effective_sampling_point_id"] == "sample_b_1"
    assert all(item["parent_task_id"] == data["batch_id"] for item in captured)

    tasks = algorithm_registry_store.load_tasks()["tasks"]
    child_rows = [row for row in tasks.values() if row.get("parent_task_id") == data["batch_id"]]
    assert len(child_rows) == 2
    for row in child_rows:
        binding = row["input_snapshot"]["sampling_binding"]
        assert row["field_id"] == row["input_snapshot"]["field_id"]
        assert row["sampling_point_id"] == binding["effective_sampling_point_id"]

    repeat = cultivation_db.client.post(
        "/api/agent/algorithm-tools/create-task", json=request, headers=_headers()
    )
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["batch_id"] == data["batch_id"]
    assert len(captured) == 2

    conflict_request = deepcopy(request)
    conflict_request["cultivation_inputs"]["target_yield_kg_per_mu"] = 700
    conflict = cultivation_db.client.post(
        "/api/agent/algorithm-tools/create-task", json=conflict_request, headers=_headers()
    )
    assert conflict.status_code == 409


def test_changed_binding_fails_before_parent_or_child_identity(cultivation_db):
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    assert _bind(cultivation_db.client, "field_a", "sample_a_1").status_code == 200
    preflight_response = cultivation_db.client.post(
        "/api/agent/algorithm-tools/recommend",
        json=_payload([("field_a", "sample_a_1")]),
        headers=_headers(),
    )
    preflight = preflight_response.json()["cultivation_preflight"]
    assert _bind(cultivation_db.client, "field_a", "sample_a_2").status_code == 200

    from app.schemas.cultivation_contract import CultivationBatchPreflight, CultivationExecutionInputs
    from app.services.auth_context_service import CurrentUserContext

    with pytest.raises(Exception) as exc_info:
        cultivation_contract_service.create_cultivation_batch(
            farm_id="farm_a",
            season_id="season_a",
            preflight=CultivationBatchPreflight.model_validate(preflight),
            cultivation_inputs=CultivationExecutionInputs.model_validate(_inputs()),
            idempotency_key=None,
            current_user=CurrentUserContext(
                org_id="org_a",
                user_id="manager",
                role="farm_admin",
                source="headers",
            ),
        )
    assert getattr(exc_info.value, "status_code", None) == 409
    assert algorithm_registry_store.load_tasks()["tasks"] == {}


def test_execution_failure_is_kept_on_its_own_child(cultivation_db, monkeypatch):
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    assert _bind(cultivation_db.client, "field_a", "sample_a_1").status_code == 200
    assert _bind(cultivation_db.client, "field_b", "sample_b_1").status_code == 200
    captured: list[dict] = []
    _install_success_dispatch(monkeypatch, captured)
    success = cultivation_contract_service.algorithm_execution_service.create_and_dispatch_task

    def fail_second(task_request, **kwargs):
        if task_request.field_id == "field_b":
            raise RuntimeError("field B downstream failure")
        return success(task_request, **kwargs)

    monkeypatch.setattr(
        cultivation_contract_service.algorithm_execution_service,
        "create_and_dispatch_task",
        fail_second,
    )
    response = cultivation_db.client.post(
        "/api/agent/algorithm-tools/create-task",
        json=_payload([("field_a", "sample_a_1"), ("field_b", "sample_b_1")]),
        headers=_headers(),
    )
    assert response.status_code == 200, response.text
    children = {item["field_id"]: item for item in response.json()["child_tasks"]}
    assert children["field_a"]["status"] == "finished"
    assert children["field_a"]["result_id"] == "result-field_a"
    assert children["field_b"]["status"] == "failed"
    assert children["field_b"]["result_id"] is None
    assert "field B downstream failure" in children["field_b"]["error_message"]


def test_duplicate_fields_and_cross_scope_are_rejected(cultivation_db):
    duplicate = cultivation_db.client.post(
        "/api/agent/algorithm-tools/recommend",
        json=_payload([("field_a", "sample_a_1"), ("field_a", "sample_a_1")]),
        headers=_headers(),
    )
    assert duplicate.status_code == 422

    foreign = cultivation_db.client.post(
        "/api/agent/algorithm-tools/recommend",
        json=_payload([("field_foreign", "sample_foreign")]),
        headers=_headers(),
    )
    assert foreign.status_code == 403


def test_persistence_binding_is_unique_per_field_and_season(cultivation_db):
    first = _bind(cultivation_db.client, "field_a", "sample_a_1")
    second = _bind(cultivation_db.client, "field_a", "sample_a_2")
    assert first.status_code == second.status_code == 200
    assert first.json()["binding_id"] == second.json()["binding_id"]
    with cultivation_db.SessionLocal() as db:
        rows = db.query(CultivationSamplingBinding).all()
        assert len(rows) == 1
        assert rows[0].sampling_point_id == "sample_a_2"
