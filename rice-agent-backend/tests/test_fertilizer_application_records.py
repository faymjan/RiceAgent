from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.db.models import (
    Farm,
    FarmOperationRecord,
    FertilizerApplicationRecord,
    Field,
    GrowingSeason,
    Organization,
    User,
    UserFarmAssignment,
)
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.schemas.fertilizer_application import FertilizerApplicationRecordCreate
from app.services import fertilizer_application_service
from app.services.auth_context_service import CurrentUserContext


def _headers(user_id: str, role: str = "user", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


def _payload(**overrides):
    data = {
        "farm_id": "farm_a",
        "field_id": "field_a",
        "season_id": "season_a",
        "crop": "rice",
        "crop_stage": "分蘖期",
        "application_date": "2026-06-01",
        "fertilizer_stage": "tillering_fertilizer",
        "title": "分蘖肥执行记录",
        "description": "实际完成分蘖肥追施。",
        "fertilizer_name": "尿素",
        "fertilizer_type": "nitrogen_fertilizer",
        "nutrient_type": "N",
        "application_method": "broadcast",
        "amount_value": 8.5,
        "amount_unit": "kg/亩",
        "area_applied_mu": 12.5,
        "total_amount": 106.25,
        "operator_name": "基地记录员",
        "weather_condition": "晴",
        "field_condition": "田面浅水",
        "notes": "人工记录的实际施肥量。",
        "related_algorithm_task_id": "alg_task_demo",
        "related_result_id": "alg_result_demo",
        "related_operation_id": "oprec_demo",
        "followed_recommendation": "partial",
        "deviation_reason": "结合现场苗情略有调整。",
        "source_type": "algorithm_referenced",
        "confidence_level": "medium",
        "review_status": "draft",
    }
    data.update(overrides)
    return data


@pytest.fixture()
def fertilizer_record_db(tmp_path: Path, monkeypatch):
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
                FarmOperationRecord(
                    operation_id="oprec_demo",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    season_id="season_a",
                    crop="rice",
                    operation_type="fertilizer_reference",
                    operation_date=date(2026, 5, 31),
                    title="Related operation",
                    created_by="base_a",
                    updated_by="base_a",
                ),
                FarmOperationRecord(
                    operation_id="oprec_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_id="field_other",
                    season_id="season_other",
                    crop="rice",
                    operation_type="fertilizer_reference",
                    operation_date=date(2026, 5, 31),
                    title="Other operation",
                    created_by="other_manager",
                    updated_by="other_manager",
                ),
            ]
        )
        db.commit()
    now = "2026-05-20T00:00:00+00:00"
    tasks = {
        "alg_task_demo": {
            "task_id": "alg_task_demo",
            "algorithm_id": "rgb_fertilization",
            "status": "finished",
            "pct": 100,
            "message": "finished",
            "source_system": "test",
            "source_module": "fertilizer record test",
            "farm_id": "farm_a",
            "field_id": "field_a",
            "season_id": "season_a",
            "created_by": "base_a",
            "org_id": "org_a",
            "created_at": now,
        },
        "alg_task_other": {
            "task_id": "alg_task_other",
            "algorithm_id": "rgb_fertilization",
            "status": "finished",
            "pct": 100,
            "message": "finished",
            "source_system": "test",
            "source_module": "fertilizer record test",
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
                "alg_result_numeric_blocked": {
                    "id": "alg_result_numeric_blocked",
                    "task_id": "alg_task_demo",
                },
                "alg_result_other": {"id": "alg_result_other", "task_id": "alg_task_other"},
            },
            "updated_at": now,
        }
    )
    try:
        yield
    finally:
        reset_engine()


def test_schema_accepts_related_result_without_amount_value():
    payload = FertilizerApplicationRecordCreate(
        **_payload(amount_value=None, total_amount=None, related_result_id="alg_result_numeric_blocked")
    )
    assert payload.related_result_id == "alg_result_numeric_blocked"
    assert payload.amount_value is None
    assert payload.total_amount is None


def test_service_create_preserves_actual_amount(fertilizer_record_db):
    SessionLocal = get_session_factory()
    current_user = CurrentUserContext(user_id="base_a", org_id="org_a", role="farm_admin")
    with SessionLocal() as db:
        created = fertilizer_application_service.create_record(
            db,
            FertilizerApplicationRecordCreate(**_payload()),
            current_user,
        )
    assert created.fertilizer_record_id.startswith("fertrec_")
    assert created.amount_value == 8.5
    assert created.related_result_id == "alg_result_demo"


def test_ordinary_user_cannot_query_or_create_fertilizer_records(fertilizer_record_db):
    client = TestClient(app)
    listed = client.get("/api/fertilizer-records", params={"farm_id": "farm_a"}, headers=_headers("user_none"))
    created = client.post("/api/fertilizer-records", json=_payload(), headers=_headers("user_none"))
    assigned_user = client.get(
        "/api/fertilizer-records",
        params={"farm_id": "farm_a"},
        headers=_headers("user_assigned"),
    )

    assert listed.status_code == 403
    assert created.status_code == 403
    assert assigned_user.status_code == 403


def test_role_aliases_share_the_fertilizer_record_boundary(fertilizer_record_db):
    client = TestClient(app)
    created = client.post(
        "/api/fertilizer-records",
        json=_payload(),
        headers=_headers("base_a", "base_manager"),
    )
    assert created.status_code == 201, created.text

    platform_list = client.get(
        "/api/fertilizer-records",
        params={"farm_id": "farm_a"},
        headers=_headers("platform_a", "platform_manager"),
    )
    platform_create = client.post(
        "/api/fertilizer-records",
        json=_payload(),
        headers=_headers("platform_a", "platform_manager"),
    )
    assert platform_list.status_code == 200, platform_list.text
    assert platform_create.status_code == 403


def test_base_manager_crud_filters_and_soft_delete(fertilizer_record_db):
    client = TestClient(app)
    created = client.post("/api/fertilizer-records", json=_payload(), headers=_headers("base_a", "farm_admin"))
    assert created.status_code == 201, created.text
    data = created.json()
    fertilizer_record_id = data["fertilizer_record_id"]
    assert fertilizer_record_id.startswith("fertrec_")
    assert data["amount_value"] == 8.5
    assert data["source_type"] == "algorithm_referenced"
    assert data["related_result_id"] == "alg_result_demo"

    listed = client.get(
        "/api/fertilizer-records",
        params={
            "farm_id": "farm_a",
            "field_id": "field_a",
            "crop_stage": "分蘖期",
            "fertilizer_stage": "tillering_fertilizer",
            "review_status": "draft",
        },
        headers=_headers("base_a", "farm_admin"),
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["fertilizer_record_id"] == fertilizer_record_id

    detail = client.get(f"/api/fertilizer-records/{fertilizer_record_id}", headers=_headers("base_a", "farm_admin"))
    assert detail.status_code == 200, detail.text
    assert detail.json()["fertilizer_name"] == "尿素"

    updated = client.patch(
        f"/api/fertilizer-records/{fertilizer_record_id}",
        json={"review_status": "submitted", "amount_value": 9.0, "deviation_reason": "现场复核后修正。"},
        headers=_headers("base_a", "farm_admin"),
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["review_status"] == "submitted"
    assert updated.json()["amount_value"] == 9.0

    deleted = client.delete(f"/api/fertilizer-records/{fertilizer_record_id}", headers=_headers("base_a", "farm_admin"))
    assert deleted.status_code == 204, deleted.text

    after_delete = client.get(
        "/api/fertilizer-records",
        params={"farm_id": "farm_a", "field_id": "field_a"},
        headers=_headers("base_a", "farm_admin"),
    )
    assert after_delete.status_code == 200, after_delete.text
    assert after_delete.json()["total"] == 0

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        record = db.get(FertilizerApplicationRecord, fertilizer_record_id)
        assert record is not None
        assert record.is_deleted is True
        assert record.deleted_at is not None


def test_unauthorized_farm_or_field_is_rejected(fertilizer_record_db):
    client = TestClient(app)
    unauthorized_create = client.post(
        "/api/fertilizer-records",
        json=_payload(farm_id="farm_other", field_id="field_other", season_id=None),
        headers=_headers("base_a", "farm_admin"),
    )
    assert unauthorized_create.status_code == 403

    created = client.post("/api/fertilizer-records", json=_payload(), headers=_headers("base_a", "farm_admin"))
    fertilizer_record_id = created.json()["fertilizer_record_id"]
    denied_detail = client.get(f"/api/fertilizer-records/{fertilizer_record_id}", headers=_headers("user_none"))
    assert denied_detail.status_code == 403
    assert "分蘖肥执行记录" not in denied_detail.text

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(
            FertilizerApplicationRecord(
                fertilizer_record_id="fertrec_other_scope",
                org_id="org_a",
                farm_id="farm_other",
                field_id="field_other",
                crop="rice",
                application_date=date(2026, 6, 2),
                fertilizer_stage="tillering_fertilizer",
                fertilizer_name="尿素",
                amount_value=6.0,
                created_by="other_manager",
                updated_by="other_manager",
            )
        )
        db.commit()

    denied_other_scope = client.get(
        "/api/fertilizer-records/fertrec_other_scope",
        headers=_headers("base_a", "farm_admin"),
    )
    assert denied_other_scope.status_code in {403, 404}
    assert "fertrec_other_scope" not in denied_other_scope.text


def test_field_outside_farm_is_rejected(fertilizer_record_db):
    response = TestClient(app).post(
        "/api/fertilizer-records",
        json=_payload(farm_id="farm_a", field_id="field_other", season_id=None),
        headers=_headers("platform_a", "org_admin"),
    )
    assert response.status_code == 403


def test_season_outside_farm_or_field_is_rejected(fertilizer_record_db):
    response = TestClient(app).post(
        "/api/fertilizer-records",
        json=_payload(season_id="season_other"),
        headers=_headers("base_a", "farm_admin"),
    )
    assert response.status_code in {403, 404}


def test_platform_admin_can_view_but_not_maintain(fertilizer_record_db):
    client = TestClient(app)
    created = client.post("/api/fertilizer-records", json=_payload(), headers=_headers("base_a", "farm_admin"))
    fertilizer_record_id = created.json()["fertilizer_record_id"]

    detail = client.get(
        f"/api/fertilizer-records/{fertilizer_record_id}",
        headers=_headers("platform_a", "platform_admin"),
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["fertilizer_record_id"] == fertilizer_record_id

    update = client.patch(
        f"/api/fertilizer-records/{fertilizer_record_id}",
        json={"amount_value": 10.0},
        headers=_headers("platform_a", "platform_admin"),
    )
    assert update.status_code == 403


def test_related_result_id_does_not_auto_generate_amount(fertilizer_record_db):
    response = TestClient(app).post(
        "/api/fertilizer-records",
        json=_payload(
            amount_value=None,
            total_amount=None,
            amount_unit=None,
            related_result_id="alg_result_numeric_blocked",
            source_type="algorithm_referenced",
        ),
        headers=_headers("base_a", "farm_admin"),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    text = response.text
    assert body["related_result_id"] == "alg_result_numeric_blocked"
    assert body["amount_value"] is None
    assert body["total_amount"] is None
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
        "自动施肥",
    ]
    assert not any(term in text for term in forbidden_terms)


def test_fertilizer_related_resources_must_match_record_scope(fertilizer_record_db):
    client = TestClient(app)
    cross_task = client.post(
        "/api/fertilizer-records",
        json=_payload(
            related_algorithm_task_id="alg_task_other",
            related_result_id="alg_result_other",
            related_operation_id="oprec_demo",
        ),
        headers=_headers("base_a", "farm_admin"),
    )
    mismatched_result = client.post(
        "/api/fertilizer-records",
        json=_payload(
            related_algorithm_task_id="alg_task_demo",
            related_result_id="alg_result_other",
        ),
        headers=_headers("base_a", "farm_admin"),
    )
    cross_operation = client.post(
        "/api/fertilizer-records",
        json=_payload(related_operation_id="oprec_other"),
        headers=_headers("base_a", "farm_admin"),
    )

    assert cross_task.status_code == 403
    assert mismatched_result.status_code == 403
    assert cross_operation.status_code == 403
