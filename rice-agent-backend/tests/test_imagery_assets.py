from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


client = TestClient(app)


@pytest.fixture()
def imagery_registry_tmp(tmp_path, monkeypatch):
    storage_root = tmp_path / "imagery"
    index_path = tmp_path / "imagery_registry" / "index.json"
    monkeypatch.setattr(settings, "imagery_storage_root", str(storage_root))
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(index_path))
    return storage_root, index_path


def _create_farm_field_season():
    farm_resp = client.post(
        "/api/imagery/farms",
        json={"farm_name": "南京基地", "region_name": "江苏南京"},
    )
    assert farm_resp.status_code == 200, farm_resp.text
    farm = farm_resp.json()

    field_resp = client.post(
        "/api/imagery/fields",
        json={"farm_id": farm["farm_id"], "field_name": "1号田", "area_mu": 25.5},
    )
    assert field_resp.status_code == 200, field_resp.text
    field = field_resp.json()

    season_resp = client.post(
        "/api/imagery/seasons",
        json={
            "farm_id": farm["farm_id"],
            "field_id": field["field_id"],
            "season_name": "2023 单季稻",
            "year": 2023,
            "crop": "rice",
            "variety_name": "南粳9108",
        },
    )
    assert season_resp.status_code == 200, season_resp.text
    season = season_resp.json()
    return farm, field, season


def _upload_asset(
    farm,
    field,
    season,
    content: bytes = b"fake-rgb-geotiff",
    *,
    capture_date: str = "2023-08-02",
    sensor_type: str = "rgb_uav",
):
    return client.post(
        "/api/imagery/assets/upload",
        data={
            "farm_id": farm["farm_id"],
            "field_id": field["field_id"],
            "season_id": season["season_id"],
            "asset_name": f"{capture_date} RGB 无人机影像",
            "crop": "rice",
            "variety_name": "南粳9108",
            "growth_stage": "分蘖期",
            "capture_date": capture_date,
            "sensor_type": sensor_type,
            "file_type": "geotiff",
        },
        files={
            "image": ("field-rgb.tif", content, "image/tiff"),
            "boundary": ("field-boundary.zip", b"boundary-zip", "application/zip"),
        },
    )


class TestImageryAssetRegistry:
    def test_create_farm_field_and_season(self, imagery_registry_tmp):
        farm, field, season = _create_farm_field_season()
        assert farm["farm_id"].startswith("farm_")
        assert field["field_id"].startswith("field_")
        assert season["season_id"].startswith("season_")

        farms = client.get("/api/imagery/farms")
        assert farms.status_code == 200, farms.text
        assert len(farms.json()) == 1

        fields = client.get(f"/api/imagery/fields?farm_id={farm['farm_id']}")
        assert fields.status_code == 200, fields.text
        assert fields.json()[0]["field_id"] == field["field_id"]

        seasons = client.get(f"/api/imagery/seasons?field_id={field['field_id']}")
        assert seasons.status_code == 200, seasons.text
        assert seasons.json()[0]["season_id"] == season["season_id"]

    def test_upload_asset_generates_id_hash_and_paths(self, imagery_registry_tmp):
        storage_root, _ = imagery_registry_tmp
        farm, field, season = _create_farm_field_season()
        content = b"fake-rgb-geotiff"

        resp = _upload_asset(farm, field, season, content)
        assert resp.status_code == 200, resp.text
        asset = resp.json()

        assert asset["asset_id"].startswith("img_rgb_uav_20230802_")
        assert asset["farm_id"] == farm["farm_id"]
        assert asset["field_id"] == field["field_id"]
        assert asset["season_id"] == season["season_id"]
        assert asset["file_size"] == len(content)
        assert asset["file_hash"] == hashlib.sha256(content).hexdigest()
        assert asset["quality_status"] == "pending"
        assert asset["analysis_status"] == "not_analyzed"
        assert asset["is_duplicate"] is False
        assert "storage_path" not in asset
        assert "boundary_path" not in asset
        assert "created_by" not in asset

        asset_root = (
            storage_root
            / farm["farm_id"]
            / field["field_id"]
            / season["season_id"]
            / asset["asset_id"]
        )
        storage_path = asset_root / "raw" / "field-rgb.tif"
        boundary_path = asset_root / "boundary" / "field-boundary.zip"
        assert storage_path.exists()
        assert boundary_path.exists()
        assert storage_path.read_bytes() == content
        assert storage_root in storage_path.parents
        expected_parts = [
            farm["farm_id"],
            field["field_id"],
            season["season_id"],
            asset["asset_id"],
            "raw",
            "field-rgb.tif",
        ]
        assert list(storage_path.parts[-6:]) == expected_parts

    def test_duplicate_upload_reuses_existing_asset(self, imagery_registry_tmp):
        farm, field, season = _create_farm_field_season()
        content = b"same-rgb-geotiff"

        first_resp = _upload_asset(farm, field, season, content)
        assert first_resp.status_code == 200, first_resp.text
        first = first_resp.json()

        second_resp = _upload_asset(farm, field, season, content)
        assert second_resp.status_code == 200, second_resp.text
        second = second_resp.json()

        assert second["asset_id"] == first["asset_id"]
        assert second["file_hash"] == first["file_hash"]
        assert second["is_duplicate"] is True
        assert second["duplicate_of_asset_id"] == first["asset_id"]
        assert "storage_path" not in first
        assert "storage_path" not in second

    def test_list_assets_and_asset_detail(self, imagery_registry_tmp):
        farm, field, season = _create_farm_field_season()
        upload_resp = _upload_asset(farm, field, season)
        assert upload_resp.status_code == 200, upload_resp.text
        asset = upload_resp.json()

        list_resp = client.get(f"/api/imagery/assets?field_id={field['field_id']}")
        assert list_resp.status_code == 200, list_resp.text
        listed = list_resp.json()
        assert listed["total"] == 1
        assert listed["assets"][0]["asset_id"] == asset["asset_id"]
        assert listed["assets"][0]["capture_date"] == "2023-08-02"
        assert listed["assets"][0]["sensor_type"] == "rgb_uav"
        assert listed["assets"][0]["analysis_status"] == "not_analyzed"
        assert listed["assets"][0]["has_algorithm_task"] is False
        assert listed["assets"][0]["has_result"] is False
        assert "storage_path" not in listed["assets"][0]
        assert "boundary_path" not in listed["assets"][0]

        detail_resp = client.get(f"/api/imagery/assets/{asset['asset_id']}")
        assert detail_resp.status_code == 200, detail_resp.text
        detail = detail_resp.json()
        assert detail["asset_id"] == asset["asset_id"]
        assert detail["farm_id"] == farm["farm_id"]
        assert detail["field_id"] == field["field_id"]
        assert detail["season_id"] == season["season_id"]
        assert detail["capture_date"] == "2023-08-02"
        assert "storage_path" not in detail
        assert "boundary_path" not in detail

    def test_list_assets_supports_capture_date_sort(self, imagery_registry_tmp):
        farm, field, season = _create_farm_field_season()
        first_resp = _upload_asset(
            farm,
            field,
            season,
            b"first-rgb-geotiff",
            capture_date="2023-07-20",
        )
        second_resp = _upload_asset(
            farm,
            field,
            season,
            b"second-rgb-geotiff",
            capture_date="2023-08-15",
        )
        assert first_resp.status_code == 200, first_resp.text
        assert second_resp.status_code == 200, second_resp.text

        desc_resp = client.get(f"/api/imagery/assets?field_id={field['field_id']}&sort=capture_date_desc")
        assert desc_resp.status_code == 200, desc_resp.text
        assert [item["capture_date"] for item in desc_resp.json()["assets"]] == ["2023-08-15", "2023-07-20"]

        asc_resp = client.get(f"/api/imagery/assets?field_id={field['field_id']}&sort=capture_date_asc")
        assert asc_resp.status_code == 200, asc_resp.text
        assert [item["capture_date"] for item in asc_resp.json()["assets"]] == ["2023-07-20", "2023-08-15"]

    def test_missing_asset_returns_404(self, imagery_registry_tmp):
        resp = client.get("/api/imagery/assets/not-exist")
        assert resp.status_code == 404
