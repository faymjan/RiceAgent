from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.db.models import Farm, FarmOperationRecord, Field, GrowingSeason, Organization, User, UserFarmAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app


def _headers(user_id: str, role: str = "user", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


def _payload(**overrides):
    data = {
        "farm_id": "farm_a",
        "field_id": "field_a",
        "season_id": "season_a",
        "operation_type": "irrigation",
        "operation_date": "2026-05-20",
        "title": "分蘖期灌溉",
        "description": "浅水灌溉，保持田面湿润。",
        "crop_stage": "分蘖期",
        "operation_method": "浅水灌溉",
        "materials_used": "泵站供水",
        "target_problem": "缓解阶段性干旱",
        "observed_condition": "田面轻微缺水",
        "weather_condition": "晴",
        "area_affected_mu": 12.5,
        "operator_name": "基地记录员",
        "attachments_summary": "现场照片 2 张，未接附件上传",
        "source_type": "algorithm_suggested",
        "related_algorithm_task_id": "alg_task_demo",
        "related_result_id": "alg_result_demo",
        "related_source_id": None,
        "confidence_level": "medium",
        "review_status": "pending",
    }
    data.update(overrides)
    return data


@pytest.fixture()
def farm_operation_db(tmp_path: Path, monkeypatch):
    registry_dir = tmp_path / "algorithm_registry"
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(registry_dir / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(registry_dir / "results.json"))
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="base_a", org_id="org_a", username="base_a", role="farm_admin"),
                User(id="user_assigned", org_id="org_a", username="user_assigned", role="user"),
                User(id="user_none", org_id="org_a", username="user_none", role="user"),
                User(id="platform_a", org_id="org_a", username="platform_a", role="platform_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(
                    id="field_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_code="O001",
                    name="Field Other",
                ),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B001", name="Field B"),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2026,
                    season_name="2026 水稻季",
                ),
                GrowingSeason(
                    id="season_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_id="field_other",
                    year=2026,
                    season_name="2026 其他农场水稻季",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_base_a",
                    org_id="org_a",
                    user_id="base_a",
                    farm_id="farm_a",
                    role_on_farm="manager",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_user_assigned",
                    org_id="org_a",
                    user_id="user_assigned",
                    farm_id="farm_a",
                    role_on_farm="viewer",
                ),
            ]
        )
        db.commit()
    now = "2026-05-20T00:00:00+00:00"
    tasks = {
        "alg_task_demo": {
            "task_id": "alg_task_demo",
            "algorithm_id": "cultivation",
            "status": "finished",
            "pct": 100,
            "message": "finished",
            "source_system": "test",
            "source_module": "farm operation test",
            "farm_id": "farm_a",
            "field_id": "field_a",
            "season_id": "season_a",
            "created_by": "base_a",
            "org_id": "org_a",
            "created_at": now,
        },
        "alg_task_other": {
            "task_id": "alg_task_other",
            "algorithm_id": "cultivation",
            "status": "finished",
            "pct": 100,
            "message": "finished",
            "source_system": "test",
            "source_module": "farm operation test",
            "farm_id": "farm_other",
            "field_id": "field_other",
            "season_id": "season_other",
            "created_by": "other_manager",
            "org_id": "org_a",
            "created_at": now,
        },
    }
    algorithm_registry_store.save_tasks({"tasks": tasks, "updated_at": now})
    algorithm_registry_store.save_results(
        {
            "results": {
                "alg_result_demo": {"id": "alg_result_demo", "task_id": "alg_task_demo"},
                "alg_result_other": {"id": "alg_result_other", "task_id": "alg_task_other"},
            },
            "updated_at": now,
        }
    )
    try:
        yield
    finally:
        reset_engine()


def test_ordinary_user_cannot_query_or_create_farm_operations(farm_operation_db):
    client = TestClient(app)
    listed = client.get("/api/farm-operations", params={"farm_id": "farm_a"}, headers=_headers("user_none"))
    created = client.post("/api/farm-operations", json=_payload(), headers=_headers("user_none"))
    assigned_user = client.get(
        "/api/farm-operations",
        params={"farm_id": "farm_a"},
        headers=_headers("user_assigned"),
    )

    assert listed.status_code == 403
    assert created.status_code == 403
    assert assigned_user.status_code == 403


def test_role_aliases_share_the_farm_record_boundary(farm_operation_db):
    client = TestClient(app)
    created = client.post(
        "/api/farm-operations",
        json=_payload(),
        headers=_headers("base_a", "base_manager"),
    )
    assert created.status_code == 201, created.text

    platform_list = client.get(
        "/api/farm-operations",
        params={"farm_id": "farm_a"},
        headers=_headers("platform_a", "platform_manager"),
    )
    platform_create = client.post(
        "/api/farm-operations",
        json=_payload(),
        headers=_headers("platform_a", "platform_manager"),
    )
    assert platform_list.status_code == 200, platform_list.text
    assert platform_create.status_code == 403


def test_base_manager_crud_and_soft_delete(farm_operation_db):
    client = TestClient(app)
    created = client.post("/api/farm-operations", json=_payload(), headers=_headers("base_a", "farm_admin"))
    assert created.status_code == 201, created.text
    data = created.json()
    operation_id = data["operation_id"]
    assert operation_id.startswith("oprec_")
    assert data["related_result_id"] == "alg_result_demo"
    assert data["source_type"] == "algorithm_suggested"

    listed = client.get(
        "/api/farm-operations",
        params={"farm_id": "farm_a", "field_id": "field_a"},
        headers=_headers("base_a", "farm_admin"),
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["operation_id"] == operation_id

    detail = client.get(f"/api/farm-operations/{operation_id}", headers=_headers("base_a", "farm_admin"))
    assert detail.status_code == 200, detail.text
    assert detail.json()["title"] == "分蘖期灌溉"

    updated = client.patch(
        f"/api/farm-operations/{operation_id}",
        json={"title": "分蘖期补水", "description": "补充说明", "operation_type": "water_management"},
        headers=_headers("base_a", "farm_admin"),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "分蘖期补水"
    assert updated.json()["operation_type"] == "water_management"

    deleted = client.delete(f"/api/farm-operations/{operation_id}", headers=_headers("base_a", "farm_admin"))
    assert deleted.status_code == 204, deleted.text

    after_delete = client.get(
        "/api/farm-operations",
        params={"farm_id": "farm_a", "field_id": "field_a"},
        headers=_headers("base_a", "farm_admin"),
    )
    assert after_delete.status_code == 200, after_delete.text
    assert after_delete.json()["total"] == 0

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        record = db.get(FarmOperationRecord, operation_id)
        assert record is not None
        assert record.is_deleted is True
        assert record.deleted_at is not None


def test_unauthorized_farm_or_field_is_rejected(farm_operation_db):
    client = TestClient(app)
    unauthorized_create = client.post(
        "/api/farm-operations",
        json=_payload(farm_id="farm_other", field_id="field_other", season_id=None),
        headers=_headers("base_a", "farm_admin"),
    )
    assert unauthorized_create.status_code == 403

    created = client.post("/api/farm-operations", json=_payload(), headers=_headers("base_a", "farm_admin"))
    operation_id = created.json()["operation_id"]
    denied_detail = client.get(f"/api/farm-operations/{operation_id}", headers=_headers("user_none"))
    assert denied_detail.status_code == 403
    assert "分蘖期灌溉" not in denied_detail.text

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(
            FarmOperationRecord(
                operation_id="oprec_other_scope",
                org_id="org_a",
                farm_id="farm_other",
                field_id="field_other",
                crop="rice",
                operation_type="灌溉",
                operation_date=date(2026, 5, 21),
                title="其他农场灌溉",
                created_by="other_manager",
                updated_by="other_manager",
            )
        )
        db.commit()

    denied_other_scope = client.get(
        "/api/farm-operations/oprec_other_scope",
        headers=_headers("base_a", "farm_admin"),
    )
    assert denied_other_scope.status_code in {403, 404}
    assert "其他农场灌溉" not in denied_other_scope.text


def test_field_outside_farm_is_rejected(farm_operation_db):
    response = TestClient(app).post(
        "/api/farm-operations",
        json=_payload(farm_id="farm_a", field_id="field_other", season_id=None),
        headers=_headers("platform_a", "org_admin"),
    )
    assert response.status_code == 403


def test_season_outside_farm_or_field_is_rejected(farm_operation_db):
    response = TestClient(app).post(
        "/api/farm-operations",
        json=_payload(season_id="season_other"),
        headers=_headers("base_a", "farm_admin"),
    )
    assert response.status_code in {403, 404}


def test_platform_admin_can_view_but_not_maintain(farm_operation_db):
    client = TestClient(app)
    created = client.post("/api/farm-operations", json=_payload(), headers=_headers("base_a", "farm_admin"))
    operation_id = created.json()["operation_id"]

    detail = client.get(f"/api/farm-operations/{operation_id}", headers=_headers("platform_a", "platform_admin"))
    assert detail.status_code == 200, detail.text
    assert detail.json()["operation_id"] == operation_id

    update = client.patch(
        f"/api/farm-operations/{operation_id}",
        json={"title": "平台改写"},
        headers=_headers("platform_a", "platform_admin"),
    )
    assert update.status_code == 403


def test_related_result_reference_is_safe_response(farm_operation_db):
    response = TestClient(app).post(
        "/api/farm-operations",
        json=_payload(),
        headers=_headers("base_a", "farm_admin"),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    text = response.text
    assert body["related_result_id"] == "alg_result_demo"
    assert body["related_source_id"] is None
    assert "algorithm_auto_executed" not in body
    forbidden_terms = [
        "storage_path",
        "boundary_path",
        "raw_download_url",
        "internal_base_url",
        "127.0.0.1:18256",
        "127.0.0.1:18255",
        "127.0.0.1:24255",
        "127.0.0.1:18001",
        "127.0.0.1:19094",
        "rgb.rice.vin",
        "uav.rice.vin",
        "satellite.rice.vin",
        "cultivation.rice.vin",
        "phenology.rice.vin",
        "算法自动执行",
        "自动执行农事",
    ]
    assert not any(term in text for term in forbidden_terms)


def test_fertilizer_reference_is_not_formal_fertilizer_record(farm_operation_db):
    response = TestClient(app).post(
        "/api/farm-operations",
        json=_payload(
            operation_type="施肥事件引用",
            title="分蘖肥事件摘要",
            description="仅记录本次农事事件摘要，不包含施肥模块明细。",
        ),
        headers=_headers("base_a", "farm_admin"),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["operation_type"] == "施肥事件引用"
    assert "fertilizer_record_id" not in body
    assert "正式施肥记录" not in response.text


def test_related_algorithm_references_must_match_record_scope(farm_operation_db):
    client = TestClient(app)
    cross_scope = client.post(
        "/api/farm-operations",
        json=_payload(
            related_algorithm_task_id="alg_task_other",
            related_result_id="alg_result_other",
        ),
        headers=_headers("base_a", "farm_admin"),
    )
    mismatched_link = client.post(
        "/api/farm-operations",
        json=_payload(
            related_algorithm_task_id="alg_task_demo",
            related_result_id="alg_result_other",
        ),
        headers=_headers("base_a", "farm_admin"),
    )

    assert cross_scope.status_code == 403
    assert mismatched_link.status_code == 403


def test_unscoped_related_source_id_fails_closed(farm_operation_db):
    response = TestClient(app).post(
        "/api/farm-operations",
        json=_payload(related_source_id="source_file_demo"),
        headers=_headers("base_a", "farm_admin"),
    )

    assert response.status_code == 422
    assert "source_file_demo" not in response.text
