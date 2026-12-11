from __future__ import annotations

from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.db.models import Farm, Field, Organization, SoilSamplePoint
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app


def _seed_scoped_platform_data(tmp_path: Path) -> None:
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B001", name="Field B"),
                SoilSamplePoint(
                    id="soil_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    sample_code="scope-S001",
                    lon=121.0,
                    lat=31.0,
                    ph=6.2,
                    organic_matter_g_kg=21.0,
                ),
                SoilSamplePoint(
                    id="soil_a_unmatched",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id=None,
                    sample_code="scope-S002",
                    lon=121.1,
                    lat=31.1,
                ),
                SoilSamplePoint(
                    id="soil_b",
                    org_id="org_b",
                    farm_id="farm_b",
                    field_id="field_b",
                    sample_code="scope-S003",
                    lon=122.0,
                    lat=32.0,
                    ph=7.1,
                ),
            ]
        )
        db.commit()


def _client() -> TestClient:
    return TestClient(app)


def _headers(org_id: str) -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-Role": "org_admin"}


def test_soil_farms_are_limited_to_current_org(tmp_path: Path):
    _seed_scoped_platform_data(tmp_path)
    try:
        response = _client().get("/api/soil/farms", headers=_headers("org_a"))
        assert response.status_code == 200, response.text
        assert response.json() == [{"farm_id": "farm_a", "farm_name": "Farm A", "sample_count": 2}]

        other = _client().get("/api/soil/farms", headers=_headers("org_b"))
        assert other.status_code == 200, other.text
        assert other.json() == [{"farm_id": "farm_b", "farm_name": "Farm B", "sample_count": 1}]
    finally:
        reset_engine()


def test_fields_require_farm_scope_and_reject_cross_org_access(tmp_path: Path):
    _seed_scoped_platform_data(tmp_path)
    try:
        own_list = _client().get("/api/fields", params={"farm_id": "farm_a"}, headers=_headers("org_a"))
        assert own_list.status_code == 200, own_list.text
        assert own_list.json()["total"] == 1
        assert own_list.json()["items"][0]["id"] == "field_a"

        missing_farm = _client().get("/api/fields", headers=_headers("org_a"))
        assert missing_farm.status_code == 400

        cross_farm = _client().get("/api/fields", params={"farm_id": "farm_b"}, headers=_headers("org_a"))
        assert cross_farm.status_code == 403

        own_detail = _client().get("/api/fields/field_a", headers=_headers("org_a"))
        assert own_detail.status_code == 200, own_detail.text
        assert own_detail.json()["id"] == "field_a"
        assert own_detail.json()["soil_summary"]["sample_count"] == 1

        cross_field = _client().get("/api/fields/field_b", headers=_headers("org_a"))
        assert cross_field.status_code == 403
    finally:
        reset_engine()


def test_soil_summary_and_points_reject_cross_scope_access(tmp_path: Path):
    _seed_scoped_platform_data(tmp_path)
    try:
        summary = _client().get("/api/soil/summary", params={"farm_id": "farm_a"}, headers=_headers("org_a"))
        assert summary.status_code == 200, summary.text
        assert summary.json()["sample_count"] == 2

        missing_summary_farm = _client().get("/api/soil/summary", headers=_headers("org_a"))
        assert missing_summary_farm.status_code == 400

        cross_summary_farm = _client().get("/api/soil/summary", params={"farm_id": "farm_b"}, headers=_headers("org_a"))
        assert cross_summary_farm.status_code == 403

        cross_summary_field = _client().get(
            "/api/soil/summary",
            params={"farm_id": "farm_a", "field_id": "field_b"},
            headers=_headers("org_a"),
        )
        assert cross_summary_field.status_code == 403

        points = _client().get("/api/soil/sample-points", params={"farm_id": "farm_a"}, headers=_headers("org_a"))
        assert points.status_code == 200, points.text
        assert points.json()["total"] == 2
        assert {item["id"] for item in points.json()["items"]} == {"soil_a", "soil_a_unmatched"}

        missing_points_farm = _client().get("/api/soil/sample-points", headers=_headers("org_a"))
        assert missing_points_farm.status_code == 400

        cross_points_farm = _client().get(
            "/api/soil/sample-points",
            params={"farm_id": "farm_b"},
            headers=_headers("org_a"),
        )
        assert cross_points_farm.status_code == 403

        cross_points_field = _client().get(
            "/api/soil/sample-points",
            params={"farm_id": "farm_a", "field_id": "field_b"},
            headers=_headers("org_a"),
        )
        assert cross_points_field.status_code == 403
    finally:
        reset_engine()


def test_soil_sample_points_return_real_timeline_fields_and_sort_by_sampled_at(tmp_path: Path):
    _seed_scoped_platform_data(tmp_path)
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                SoilSamplePoint(
                    id="soil_a_early",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    sample_code="scope-S000",
                    lon=121.2,
                    lat=31.2,
                    sampled_at=date(2023, 6, 1),
                    ph=6.1,
                    organic_matter_g_kg=20.0,
                    alkali_hydrolyzable_n_mg_kg=110.0,
                    available_p_mg_kg=22.0,
                    available_k_mg_kg=90.0,
                ),
                SoilSamplePoint(
                    id="soil_a_late",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    sample_code="scope-S004",
                    lon=121.3,
                    lat=31.3,
                    sampled_at=date(2025, 6, 1),
                    ph=6.5,
                    organic_matter_g_kg=23.0,
                    alkali_hydrolyzable_n_mg_kg=118.0,
                    available_p_mg_kg=25.0,
                    available_k_mg_kg=96.0,
                ),
            ]
        )
        db.commit()

    try:
        response = _client().get(
            "/api/soil/sample-points",
            params={"farm_id": "farm_a", "field_id": "field_a", "sort": "sampled_at_desc"},
            headers=_headers("org_a"),
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["sort"] == "sampled_at_desc"
        assert [item["id"] for item in data["items"]] == ["soil_a_late", "soil_a_early", "soil_a"]

        latest = data["items"][0]
        assert latest["sampled_at"] == "2025-06-01"
        assert latest["farm_id"] == "farm_a"
        assert latest["field_id"] == "field_a"
        assert latest["ph"] == 6.5
        assert latest["organic_matter"] == 23.0
        assert latest["available_n"] == 118.0
        assert latest["available_p"] == 25.0
        assert latest["available_k"] == 96.0
        assert data["items"][-1]["sampled_at"] is None
    finally:
        reset_engine()


def test_soil_sample_detail_rejects_cross_org_access(tmp_path: Path):
    _seed_scoped_platform_data(tmp_path)
    try:
        own = _client().get("/api/soil/sample-points/soil_a", headers=_headers("org_a"))
        assert own.status_code == 200, own.text
        assert own.json()["id"] == "soil_a"

        cross = _client().get("/api/soil/sample-points/soil_b", headers=_headers("org_a"))
        assert cross.status_code == 403
    finally:
        reset_engine()
