from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import geopandas as gpd
import pandas as pd
from fastapi.testclient import TestClient
from shapely.geometry import Polygon
from sqlalchemy import select

from app.db.models import Field, Farm, GrowingSeason, Organization, SoilSamplePoint
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import agent_context_service
from app.services.field_boundary_import_service import dry_run_shapefile, import_field_boundaries, match_soil_points_to_fields


def _write_test_shp(path: Path) -> Path:
    gdf = gpd.GeoDataFrame(
        {
            "O_Name": pd.Series(["A田", "B田"], dtype=object),
            "Code": pd.Series(["A001", "B001"], dtype=object),
            "geometry": [
                Polygon([(121.0, 31.0), (121.01, 31.0), (121.01, 31.01), (121.0, 31.01), (121.0, 31.0)]),
                Polygon([(121.02, 31.0), (121.03, 31.0), (121.03, 31.01), (121.02, 31.01), (121.02, 31.0)]),
            ],
        },
        crs="EPSG:4326",
    )
    gdf.to_file(path, driver="ESRI Shapefile", encoding="utf-8")
    return path


def test_shapefile_dry_run_reads_fields_crs_and_features(tmp_path: Path):
    shp = _write_test_shp(tmp_path / "fields.shp")
    report = dry_run_shapefile(shp)
    assert report.feature_count == 2
    assert report.crs == "EPSG:4326"
    assert report.can_transform_to_epsg4326 is True
    assert report.file_group.shx_exists is True
    assert report.file_group.dbf_exists is True
    assert report.file_group.prj_exists is True
    assert "O_Name" in report.fields
    assert "O_Name" in report.name_field_candidates
    assert report.area_mu_range[0] is not None


def test_field_boundary_import_writes_geometry_and_is_idempotent(tmp_path: Path):
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    shp = _write_test_shp(tmp_path / "fields.shp")
    SessionLocal = get_session_factory()
    try:
        with SessionLocal() as db:
            first = import_field_boundaries(
                db,
                shp_path=shp,
                farm_id="farm_test",
                farm_name="上海光明农场",
                year=2024,
                name_field="O_Name",
                code_field="Code",
                match_soil=False,
            )
            assert first.inserted == 2
            fields = list(db.scalars(select(Field).order_by(Field.field_code)))
            assert len(fields) == 2
            assert fields[0].geom.startswith("SRID=4326;MULTIPOLYGON")
            assert fields[0].boundary_geojson
            assert fields[0].area_mu and fields[0].area_mu > 0
            assert fields[0].centroid_lon and fields[0].centroid_lat

        with SessionLocal() as db:
            second = import_field_boundaries(
                db,
                shp_path=shp,
                farm_id="farm_test",
                farm_name="上海光明农场",
                year=2024,
                name_field="O_Name",
                code_field="Code",
                match_soil=False,
            )
            assert second.inserted == 0
            assert second.updated == 2
            assert len(list(db.scalars(select(Field)))) == 2
    finally:
        reset_engine()


def test_soil_points_match_imported_field_geometry(tmp_path: Path):
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    shp = _write_test_shp(tmp_path / "fields.shp")
    SessionLocal = get_session_factory()
    try:
        with SessionLocal() as db:
            import_field_boundaries(
                db,
                shp_path=shp,
                farm_id="farm_test",
                farm_name="上海光明农场",
                year=2024,
                name_field="O_Name",
                code_field="Code",
                match_soil=False,
            )
            org = db.get(Organization, "org_demo")
            farm = db.get(Farm, "farm_test")
            season = db.scalar(select(GrowingSeason).where(GrowingSeason.farm_id == "farm_test"))
            assert org and farm and season
            db.add_all(
                [
                    SoilSamplePoint(
                        id="soil_inside",
                        org_id=org.id,
                        farm_id=farm.id,
                        season_id=season.id,
                        sample_code="S001",
                        lon=121.005,
                        lat=31.005,
                        geom_wkt="POINT(121.005 31.005)",
                        ph=6.5,
                        organic_matter_g_kg=22.0,
                        alkali_hydrolyzable_n_mg_kg=118.0,
                        available_p_mg_kg=24.0,
                        available_k_mg_kg=96.0,
                    ),
                    SoilSamplePoint(
                        id="soil_outside",
                        org_id=org.id,
                        farm_id=farm.id,
                        season_id=season.id,
                        sample_code="S002",
                        lon=121.5,
                        lat=31.5,
                        geom_wkt="POINT(121.5 31.5)",
                    ),
                    SoilSamplePoint(
                        id="soil_review",
                        org_id=org.id,
                        farm_id=farm.id,
                        season_id=season.id,
                        sample_code="S003",
                        lon=121.006,
                        lat=31.006,
                        geom_wkt="POINT(121.006 31.006)",
                        need_manual_review=True,
                    ),
                ]
            )
            db.commit()
            result = match_soil_points_to_fields(db, farm_id="farm_test", dry_run=False)
            assert result == {"matched_count": 2, "unmatched_count": 1, "ambiguous_count": 0}
            inside = db.get(SoilSamplePoint, "soil_inside")
            outside = db.get(SoilSamplePoint, "soil_outside")
            assert inside and inside.field_id is not None
            assert outside and outside.field_id is None

            # Force one point into review status to test filtered review queries.
            review = db.get(SoilSamplePoint, "soil_review")
            assert review
            review.field_id = None
            review.need_manual_review = True
            db.commit()

            ambiguous = client_get("/api/soil/sample-points", {"farm_id": "farm_test", "match_status": "ambiguous"})
            assert ambiguous["total"] == 1
            assert ambiguous["items"][0]["sample_id"] == "S003"
            assert ambiguous["items"][0]["match_status"] == "ambiguous"
            assert ambiguous["items"][0]["match_note"]

            unmatched = client_get("/api/soil/sample-points", {"farm_id": "farm_test", "match_status": "unmatched"})
            assert unmatched["total"] == 1
            assert unmatched["items"][0]["sample_id"] == "S002"

            matched_field_id = inside.field_id
            field_points = client_get("/api/soil/sample-points", {"farm_id": "farm_test", "field_id": matched_field_id})
            assert field_points["total"] == 1
            assert field_points["items"][0]["match_status"] == "matched"
            assert field_points["items"][0]["ph"] == 6.5
            assert field_points["items"][0]["organic_matter_g_kg"] == 22.0

            detail = client_get(f"/api/fields/{matched_field_id}", {})
            assert detail["soil_summary"]["sample_count"] == 1
            assert detail["soil_summary"]["metrics_summary"]["ph"]["mean"] == 6.5
            assert detail["soil_summary"]["metrics_summary"]["organic_matter_g_kg"]["mean"] == 22.0
            assert detail["soil_summary"]["metrics_summary"]["alkali_hydrolyzable_n_mg_kg"]["mean"] == 118.0
            assert detail["soil_summary"]["metrics_summary"]["available_p_mg_kg"]["mean"] == 24.0
            assert detail["soil_summary"]["metrics_summary"]["available_k_mg_kg"]["mean"] == 96.0

            empty_field = db.scalar(select(Field).where(Field.field_code == "B001"))
            assert empty_field
            empty_detail = client_get(f"/api/fields/{empty_field.id}", {})
            assert empty_detail["soil_summary"]["sample_count"] == 0
    finally:
        reset_engine()


def client_get(path: str, params: dict[str, str | None]):
    client = TestClient(app)
    response = client.get(path, params={key: value for key, value in params.items() if value is not None})
    assert response.status_code == 200, response.text
    return response.json()


def test_general_mode_does_not_query_platform_field_data(tmp_path: Path):
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    try:
        with patch("app.services.field_service.get_field", side_effect=AssertionError("must not query field")):
            resolved = agent_context_service.resolve_answer_context(
                context_mode="general",
                context_focus=None,
                answer_mode="intelligent_qa",
                region=None,
                season=None,
                variety_id=None,
            )
        assert resolved.context_mode == "general"
        assert resolved.soil_summary is None
        assert "田块级上下文" not in resolved.prompt_context
    finally:
        reset_engine()
