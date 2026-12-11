from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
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


def _headers(user_id: str, role: str = "user", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


@pytest.fixture()
def rgb_asset_scope_tmp(tmp_path: Path, monkeypatch):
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
    monkeypatch.setattr(settings, "imagery_storage_root", str(tmp_path / "imagery"))
    index_path = tmp_path / "imagery_registry" / "index.json"
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(index_path))

    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A RGB Scope"),
                Organization(id="org_b", name="Org B RGB Scope"),
                User(id="user_farm", org_id="org_a", username="rgb_user_farm", role="user"),
                User(id="user_none", org_id="org_a", username="rgb_user_none", role="user"),
                User(id="admin_a", org_id="org_a", username="rgb_admin_a", role="org_admin"),
                User(id="admin_b", org_id="org_b", username="rgb_admin_b", role="org_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A-RGB", name="Field A"),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B-RGB", name="Field B"),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2026,
                    season_name="2026 RGB",
                    crop="rice",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_rgb_user_farm_a",
                    org_id="org_a",
                    user_id="user_farm",
                    farm_id="farm_a",
                    role_on_farm="viewer",
                ),
            ]
        )
        db.commit()

    raw_file = tmp_path / "imagery" / "farm_a" / "field_a" / "season_a" / "img_rgb_scope" / "raw" / "rgb.tif"
    raw_file.parent.mkdir(parents=True, exist_ok=True)
    raw_file.write_bytes(b"rgb-scope")
    now = "2026-05-30T00:00:00+00:00"
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(
            {
                "farms": {
                    "farm_a": {
                        "farm_id": "farm_a",
                        "org_id": "org_a",
                        "farm_name": "Farm A",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
                "fields": {
                    "field_a": {
                        "field_id": "field_a",
                        "farm_id": "farm_a",
                        "field_name": "Field A",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
                "seasons": {
                    "season_a": {
                        "season_id": "season_a",
                        "farm_id": "farm_a",
                        "field_id": "field_a",
                        "season_name": "2026 RGB",
                        "year": 2026,
                        "crop": "rice",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
                "assets": {
                    "img_rgb_scope": {
                        "asset_id": "img_rgb_scope",
                        "org_id": "org_a",
                        "farm_id": "farm_a",
                        "field_id": "field_a",
                        "season_id": "season_a",
                        "asset_name": "RGB Scope Asset",
                        "crop": "rice",
                        "variety_name": None,
                        "growth_stage": None,
                        "capture_date": "2026-05-30",
                        "sensor_type": "rgb_uav",
                        "asset_type": "UAV_RGB_ORTHOMOSAIC",
                        "source_type": "UAV",
                        "sensor_model": "UNKNOWN",
                        "processing_level": "ORTHOMOSAIC",
                        "provenance_status": "CONFIRMED",
                        "multispectral_composite": False,
                        "usage_rights": "USER_PROVIDED_FOR_RESEARCH",
                        "file_type": "geotiff",
                        "file_size": len(b"rgb-scope"),
                        "file_hash": "hash-rgb-scope",
                        "storage_backend": "local",
                        "storage_path": str(raw_file),
                        "boundary_path": None,
                        "bbox": None,
                        "crs": None,
                        "resolution": None,
                        "band_info": None,
                        "quality_status": "pending",
                        "quality_notes": None,
                        "analysis_status": "not_analyzed",
                        "duplicate_of_asset_id": None,
                        "is_duplicate": False,
                        "created_by": "admin_a",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    try:
        yield SimpleNamespace(asset_id="img_rgb_scope")
    finally:
        reset_engine()


def _rgb_payload(asset_id: str) -> dict[str, object]:
    return {
        "asset_id": asset_id,
        "fertilizer_type": "urea",
        "nitrogen_percent": 46,
        "Ns": 120,
        "DAT": 45,
        "crop_type": "rice",
        "boundary_asset_id": None,
    }


def test_rgb_by_asset_creates_trusted_registry_task_for_assigned_user(
    rgb_asset_scope_tmp,
    monkeypatch,
):
    downstream_payloads: list[dict[str, object]] = []

    def fake_start(payload: dict[str, object]) -> dict[str, object]:
        downstream_payloads.append(payload)
        return {
            "ok": True,
            "status_code": 200,
            "raw": {"data": {"task_id": "rgb-scope-downstream-1", "status": "queued"}},
            "error_type": None,
            "message": None,
        }

    monkeypatch.setattr("app.services.algorithm_service.algorithm_client.start_rgb_fertilizer", fake_start)
    client = TestClient(app)

    resp = client.post(
        "/api/algorithms/rgb-fertilizer/by-asset",
        json=_rgb_payload(rgb_asset_scope_tmp.asset_id),
        headers=_headers("user_farm"),
    )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["task_id"] == "rgb-scope-downstream-1"
    assert data["status"] == "queued"
    assert data["registry_task_id"].startswith("alg_task_")
    assert data["result_id"] is None
    assert data["has_result"] is False
    assert data["numeric_result_allowed"] is False
    assert len(downstream_payloads) == 1
    assert Path(str(downstream_payloads[0]["image_file_path"])).name == "rgb.tif"

    task_resp = client.get(
        f"/api/algorithms/tasks/{data['registry_task_id']}",
        headers=_headers("user_farm"),
    )
    assert task_resp.status_code == 200, task_resp.text
    task = task_resp.json()
    assert task["algorithm_id"] == "rgb_fertilization"
    assert task["downstream_task_id"] == "rgb-scope-downstream-1"
    assert task["status"] == "queued"
    assert task["asset_id"] == rgb_asset_scope_tmp.asset_id
    assert task["org_id"] == "org_a"
    assert task["created_by"] == "user_farm"


def test_rgb_by_asset_rejects_unassigned_user_before_downstream_call(
    rgb_asset_scope_tmp,
    monkeypatch,
):
    downstream_payloads: list[dict[str, object]] = []
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda payload: downstream_payloads.append(payload),
    )

    resp = TestClient(app).post(
        "/api/algorithms/rgb-fertilizer/by-asset",
        json=_rgb_payload(rgb_asset_scope_tmp.asset_id),
        headers=_headers("user_none"),
    )

    assert resp.status_code == 403, resp.text
    assert downstream_payloads == []


def test_rgb_by_asset_rejects_cross_org_before_downstream_call(
    rgb_asset_scope_tmp,
    monkeypatch,
):
    downstream_payloads: list[dict[str, object]] = []
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda payload: downstream_payloads.append(payload),
    )

    resp = TestClient(app).post(
        "/api/algorithms/rgb-fertilizer/by-asset",
        json=_rgb_payload(rgb_asset_scope_tmp.asset_id),
        headers=_headers("admin_b", "org_admin", "org_b"),
    )

    assert resp.status_code == 403, resp.text
    assert downstream_payloads == []


def test_rgb_by_asset_missing_asset_returns_404(rgb_asset_scope_tmp):
    resp = TestClient(app).post(
        "/api/algorithms/rgb-fertilizer/by-asset",
        json=_rgb_payload("img_missing"),
        headers=_headers("user_farm"),
    )

    assert resp.status_code == 404


def test_rgb_by_asset_downstream_failure_creates_error_task_without_result(
    rgb_asset_scope_tmp,
    monkeypatch,
):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda payload: {
            "ok": False,
            "status_code": 502,
            "raw": {"detail": "rgb calculation failed"},
            "error_type": "http_error",
            "message": "rgb calculation failed",
            "request_summary": {"field_names": {"data": [], "files": ["image"]}},
        },
    )
    client = TestClient(app)

    resp = client.post(
        "/api/algorithms/rgb-fertilizer/by-asset",
        json=_rgb_payload(rgb_asset_scope_tmp.asset_id),
        headers=_headers("user_farm"),
    )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "error"
    assert data["task_id"] is None
    assert data["registry_task_id"].startswith("alg_task_")
    assert data["result_id"] is None
    assert data["has_result"] is False
    assert data["numeric_result_allowed"] is False

    result_resp = client.get(
        f"/api/algorithms/tasks/{data['registry_task_id']}/result",
        headers=_headers("user_farm"),
    )
    assert result_resp.status_code == 200, result_resp.text
    result_data = result_resp.json()
    assert result_data["status"] == "error"
    assert result_data["result"] is None
    assert result_data["result_files"] == []
    assert result_data["numeric_result_allowed"] is False

    files_resp = client.get(
        f"/api/algorithms/tasks/{data['registry_task_id']}/result/files",
        headers=_headers("user_farm"),
    )
    assert files_resp.status_code == 409
    assert "not downloadable" in files_resp.text
