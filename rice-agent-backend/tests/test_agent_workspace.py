from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User, UserFarmAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app


def _headers(user_id: str, role: str = "user", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


@pytest.fixture()
def workspace_db(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(tmp_path / "imagery" / "index.json"))
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(tmp_path / "algorithm" / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(tmp_path / "algorithm" / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(tmp_path / "algorithm" / "result_files.json"))
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all([
            Organization(id="org_a", name="Org A"),
            User(id="assigned", org_id="org_a", username="assigned", role="user"),
            User(id="other", org_id="org_a", username="other", role="user"),
            Farm(id="farm_a", org_id="org_a", name="Farm A"),
            Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A", name="Field A"),
            GrowingSeason(id="season_a", org_id="org_a", farm_id="farm_a", field_id="field_a", year=2026, season_name="2026 Rice"),
            UserFarmAssignment(assignment_id="assignment_a", org_id="org_a", user_id="assigned", farm_id="farm_a", role_on_farm="viewer"),
        ])
        db.commit()
    index_path = Path(settings.imagery_registry_index_path)
    index_path.parent.mkdir(parents=True, exist_ok=True)
    now = "2026-08-13T00:00:00+00:00"
    index_path.write_text(json.dumps({
        "farms": {"farm_a": {"farm_id": "farm_a", "org_id": "org_a", "farm_name": "Farm A", "created_at": now, "updated_at": now}},
        "fields": {"field_a": {"field_id": "field_a", "org_id": "org_a", "farm_id": "farm_a", "field_name": "Field A", "created_at": now, "updated_at": now}},
        "seasons": {"season_a": {"season_id": "season_a", "org_id": "org_a", "farm_id": "farm_a", "field_id": "field_a", "year": 2026, "crop": "rice", "created_at": now, "updated_at": now}},
        "assets": {"m3m_unresolved": {"asset_id": "m3m_unresolved", "org_id": "org_a", "farm_id": "farm_a", "field_id": "field_a", "season_id": "season_a", "asset_name": "M3M candidate", "crop": "rice", "capture_date": "2026-08-12", "sensor_type": "uav_multispectral", "file_type": "geotiff", "file_size": 8, "file_hash": "m3m", "storage_backend": "local", "storage_path": "private/m3m.tif", "band_info": {"band_mapping_status": "UNRESOLVED"}, "quality_status": "verified", "analysis_status": "not_analyzed", "created_at": now, "updated_at": now}}
    }), encoding="utf-8")
    try:
        yield
    finally:
        reset_engine()


def test_workspace_returns_scoped_context_and_fail_closed_multispectral_asset(workspace_db):
    response = TestClient(app).get(
        "/api/agent/workspace/context?farm_id=farm_a&field_id=field_a&season_id=season_a",
        headers=_headers("assigned"),
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["current_field"]["field_id"] == "field_a"
    asset = payload["assets"][0]
    assert asset["asset_kind"] == "UAV Multispectral / M3M"
    assert asset["eligibility"] == "NOT_ELIGIBLE"
    assert "波段映射" in asset["eligibility_reason"]
    assert "storage_path" not in json.dumps(payload)


def test_workspace_rejects_unassigned_farm_scope(workspace_db):
    response = TestClient(app).get(
        "/api/agent/workspace/context?farm_id=farm_a&field_id=field_a&season_id=season_a",
        headers=_headers("other"),
    )
    assert response.status_code == 403


def test_workspace_org_admin_reads_real_database_scope_without_registry_context(workspace_db):
    index_path = Path(settings.imagery_registry_index_path)
    index_path.write_text(json.dumps({"farms": {}, "fields": {}, "seasons": {}, "assets": {}}), encoding="utf-8")
    response = TestClient(app).get(
        "/api/agent/workspace/context?farm_id=farm_a&field_id=field_a&season_id=season_a",
        headers=_headers("assigned", role="org_admin"),
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["farms"][0]["farm_id"] == "farm_a"
    assert payload["current_farm"]["farm_id"] == "farm_a"
    assert payload["current_field"]["field_id"] == "field_a"
    assert payload["current_season"]["season_id"] == "season_a"


def test_workspace_accepts_farm_wide_season_within_authorized_field(workspace_db):
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        season = db.get(GrowingSeason, "season_a")
        assert season is not None
        season.field_id = None
        db.commit()

    response = TestClient(app).get(
        "/api/agent/workspace/context?farm_id=farm_a&field_id=field_a&season_id=season_a",
        headers=_headers("assigned", role="org_admin"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["current_season"]["season_id"] == "season_a"
