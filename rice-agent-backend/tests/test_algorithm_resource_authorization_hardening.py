from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import (
    Farm,
    Field,
    GrowingSeason,
    Organization,
    User,
    UserFarmAssignment,
)
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.schemas.agricultural_routing import AgriculturalRoutingRequest
from app.services import agricultural_tool_routing_service as routing
from app.services import algorithm_registry_service
from app.services.auth_context_service import CurrentUserContext, get_current_user_context


def _headers(user_id: str, role: str = "user") -> dict[str, str]:
    return {"X-Org-Id": "org_a", "X-User-Id": user_id, "X-Role": role}


@pytest.fixture()
def authorization_scope(tmp_path: Path, monkeypatch):
    registry_root = tmp_path / "algorithm_registry"
    monkeypatch.setattr(settings, "algorithm_registry_services_path", str(registry_root / "services.json"))
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(registry_root / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(registry_root / "results.json"))
    monkeypatch.setattr(
        settings,
        "algorithm_registry_result_files_path",
        str(registry_root / "result_files.json"),
    )
    monkeypatch.setattr(settings, "algorithm_routing_traces_path", str(registry_root / "routing.json"))
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(tmp_path / "imagery" / "index.json"))
    monkeypatch.setattr(settings, "imagery_storage_root", str(tmp_path / "imagery" / "files"))

    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    with get_session_factory()() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                User(id="alice", org_id="org_a", username="alice", role="user"),
                User(id="bob", org_id="org_a", username="bob", role="user"),
                User(id="admin_a", org_id="org_a", username="admin_a", role="org_admin"),
                User(
                    id="platform_a",
                    org_id="org_a",
                    username="platform_a",
                    role="platform_admin",
                ),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Field(
                    id="field_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_code="A001",
                    name="Field A",
                ),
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
                    season_name="2026 rice",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_alice_a",
                    org_id="org_a",
                    user_id="alice",
                    farm_id="farm_a",
                    role_on_farm="viewer",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_bob_other",
                    org_id="org_a",
                    user_id="bob",
                    farm_id="farm_other",
                    role_on_farm="viewer",
                ),
            ]
        )
        db.commit()

    mixed_task = algorithm_registry_service.create_task(
        algorithm_id="rgb_fertilization",
        downstream_task_id="mixed-rgb",
        status="queued",
        pct=0,
        message="queued",
        source_module="authorization test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_other",
        season_id="season_a",
        created_by="alice",
    )
    alice_task = algorithm_registry_service.create_task(
        algorithm_id="rgb_fertilization",
        downstream_task_id="alice-rgb",
        status="queued",
        pct=0,
        message="queued",
        source_module="authorization test",
        org_id="org_a",
        created_by="alice",
    )
    bob_task = algorithm_registry_service.create_task(
        algorithm_id="rgb_fertilization",
        downstream_task_id="bob-rgb",
        status="queued",
        pct=0,
        message="queued",
        source_module="authorization test",
        org_id="org_a",
        created_by="bob",
    )
    try:
        yield SimpleNamespace(mixed_task=mixed_task, alice_task=alice_task, bob_task=bob_task)
    finally:
        reset_engine()


def test_mixed_farm_field_task_is_denied_and_filtered(authorization_scope):
    client = TestClient(app)
    detail = client.get(
        f"/api/algorithms/tasks/{authorization_scope.mixed_task.task_id}",
        headers=_headers("admin_a", "org_admin"),
    )
    listing = client.get("/api/algorithms/tasks", headers=_headers("admin_a", "org_admin"))

    assert detail.status_code == 403
    assert listing.status_code == 200, listing.text
    assert authorization_scope.mixed_task.task_id not in {
        item["task_id"] for item in listing.json()["items"]
    }


def test_legacy_downstream_id_is_not_a_bearer_secret(authorization_scope, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.get_rgb_progress",
        lambda _task_id: pytest.fail("unauthorized legacy lookup reached downstream"),
    )
    client = TestClient(app)

    foreign = client.get(
        "/api/algorithms/tasks/rgb/bob-rgb",
        headers=_headers("alice"),
    )
    unlinked = client.get(
        "/api/algorithms/tasks/rgb/not-registered",
        headers=_headers("alice"),
    )

    assert foreign.status_code == 404
    assert unlinked.status_code == 404
    assert "bob" not in foreign.text


def test_authorized_legacy_task_still_reaches_downstream(authorization_scope, monkeypatch):
    called: list[str] = []

    def progress(task_id: str) -> dict:
        called.append(task_id)
        return {
            "ok": True,
            "status_code": 200,
            "raw": {"data": {"task_id": task_id, "status": "running", "pct": 20}},
            "error_type": None,
            "message": None,
        }

    monkeypatch.setattr("app.services.algorithm_service.algorithm_client.get_rgb_progress", progress)
    response = TestClient(app).get(
        "/api/algorithms/tasks/rgb/alice-rgb",
        headers=_headers("alice"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["registry_task_id"] == authorization_scope.alice_task.task_id
    assert called == ["alice-rgb"]


@pytest.mark.parametrize(
    "path_payload",
    [
        {"image_path": "C:/sensitive/input.tif"},
        {"nested": {"_upload_files": {"image": {"path": "C:/sensitive/input.tif"}}}},
    ],
)
def test_client_local_paths_are_rejected_before_gateway_dispatch(
    authorization_scope,
    monkeypatch,
    path_payload,
):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda _payload: pytest.fail("local path payload reached downstream"),
    )
    response = TestClient(app).post(
        "/api/algorithms/rgb-fertilizer",
        headers=_headers("alice"),
        json=path_payload,
    )

    assert response.status_code == 409
    assert "C:/sensitive" not in response.text


def test_unified_task_rejects_nested_local_path_before_adapter(authorization_scope):
    response = TestClient(app).post(
        "/api/algorithms/tasks",
        headers=_headers("alice"),
        json={
            "algorithm_key": "cultivation",
            "execution_mode": "real",
            "inputs": {"parameters": {"source_path": "C:/sensitive/input.json"}},
        },
    )

    assert response.status_code == 409
    assert "C:/sensitive" not in response.text


def test_routing_algorithm_inputs_cannot_inject_local_path(authorization_scope):
    current_user = CurrentUserContext(user_id="alice", org_id="org_a", role="user", source="test_header")
    inputs = {
        "cultivation": {
            "location": "江苏南京",
            "plantingVariety": "南粳46",
            "targetYield": 650,
            "actualSowingDate": "2026-05-20",
            "varietyParams": {"SP": 75, "GR": 35, "ER": 40, "GW": 25},
            "nested": {"image_file_path": "C:/sensitive/input.tif"},
        }
    }
    request = AgriculturalRoutingRequest(
        user_query="生成栽培计划",
        requested_task_type="CULTIVATION_PLAN",
        execution_preference="PLAN_ONLY",
        planner_mode="DETERMINISTIC",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        context_snapshot={"algorithm_inputs": inputs},
    )
    planned = routing.prepare_route(
        request,
        current_user=current_user,
        validate_scope=False,
        persist_trace=False,
    )

    with pytest.raises(HTTPException) as exc:
        routing._validate_scope_and_assets(request, current_user)

    assert exc.value.status_code == 422
    assert "C:/sensitive" not in str(exc.value.detail)


def test_routing_traces_are_creator_scoped_with_org_admin_visibility(authorization_scope):
    alice = CurrentUserContext(user_id="alice", org_id="org_a", role="user", source="test_header")
    bob = CurrentUserContext(user_id="bob", org_id="org_a", role="user", source="test_header")
    admin = CurrentUserContext(
        user_id="admin_a",
        org_id="org_a",
        role="org_admin",
        is_org_admin=True,
        source="test_header",
    )
    routing.prepare_route(
        AgriculturalRoutingRequest(
            user_query="水稻分蘖期如何管水",
            requested_task_type="KNOWLEDGE_QA",
            planner_mode="DETERMINISTIC",
        ),
        current_user=alice,
        validate_scope=False,
    )

    alice_traces = routing.list_traces(current_user=alice)
    bob_traces = routing.list_traces(current_user=bob)
    admin_traces = routing.list_traces(current_user=admin)

    assert alice_traces.total == 1
    assert alice_traces.items[0].user_id == "alice"
    assert bob_traces.total == 0
    assert admin_traces.total == 1


def test_algorithm_diagnostics_require_platform_admin(authorization_scope, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_service.get_algorithms_health",
        lambda: {"status": "ok", "services": []},
    )
    monkeypatch.setattr(
        "app.services.algorithm_registry_service.get_services",
        lambda: {
            "status": "ok",
            "source": "test",
            "services": [],
            "updated_at": "2026-08-10T00:00:00+00:00",
            "message": "",
        },
    )
    client = TestClient(app)

    assert client.get("/api/algorithms/health", headers=_headers("alice")).status_code == 403
    assert client.get("/api/algorithms/services", headers=_headers("alice")).status_code == 403
    assert client.get(
        "/api/algorithms/health",
        headers=_headers("platform_a", "platform_admin"),
    ).status_code == 200
    assert client.get(
        "/api/algorithms/services",
        headers=_headers("platform_a", "platform_admin"),
    ).status_code == 200


def test_algorithm_stub_routes_still_allow_authenticated_user(authorization_scope):
    client = TestClient(app)
    fertilizer = client.post(
        "/api/algorithms/fertilizer-plan",
        headers=_headers("alice"),
        json={"region": "江苏南京", "growth_stage": "分蘖期"},
    )
    variety = client.post(
        "/api/algorithms/variety-suitability",
        headers=_headers("alice"),
        json={"region": "江苏南京", "variety_name": "南粳46"},
    )

    assert fertilizer.status_code == 200, fertilizer.text
    assert variety.status_code == 200, variety.text


def test_legacy_cultivation_rejects_mixed_extra_scope_before_downstream(
    authorization_scope,
    monkeypatch,
):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_cultivation_plan",
        lambda _payload: pytest.fail("mixed cultivation scope reached downstream"),
    )
    response = TestClient(app).post(
        "/api/algorithms/cultivation-plan",
        headers=_headers("alice"),
        json={
            "farm_id": "farm_a",
            "field_id": "field_other",
            "season_id": "season_a",
            "targetYield": 650,
        },
    )

    assert response.status_code == 409


def test_newly_protected_algorithm_routes_reject_missing_identity(authorization_scope):
    def missing_identity():
        raise HTTPException(status_code=401, detail="authenticated identity is required")

    app.dependency_overrides[get_current_user_context] = missing_identity
    try:
        client = TestClient(app)
        responses = [
            client.get("/api/algorithms/health"),
            client.get("/api/algorithms/services"),
            client.post("/api/algorithms/fertilizer-plan", json={}),
            client.post("/api/algorithms/variety-suitability", json={}),
        ]
    finally:
        app.dependency_overrides.pop(get_current_user_context, None)

    assert all(response.status_code == 401 for response in responses)
