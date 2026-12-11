from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.adapters import algorithm_registry_store
from app.services import algorithm_registry_service


client = TestClient(app)


def _ok(raw: dict) -> dict:
    return {
        "ok": True,
        "status_code": 200,
        "raw": raw,
        "error_type": None,
        "message": None,
    }


def _down(message: str = "downstream unavailable") -> dict:
    return {
        "ok": False,
        "status_code": None,
        "raw": None,
        "error_type": "service_unavailable",
        "message": message,
    }


@pytest.fixture()
def registry_tmp(tmp_path, monkeypatch):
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
    monkeypatch.setattr(settings, "algorithm_result_artifact_root", str(tmp_path / "outputs"))
    monkeypatch.setattr(settings, "imagery_storage_root", str(tmp_path / "imagery"))
    monkeypatch.setattr(
        settings,
        "imagery_registry_index_path",
        str(tmp_path / "imagery_registry" / "index.json"),
    )
    return tmp_path


def _create_imagery_context():
    farm_resp = client.post("/api/imagery/farms", json={"farm_name": "Registry QA Farm"})
    assert farm_resp.status_code == 200, farm_resp.text
    farm = farm_resp.json()
    field_resp = client.post(
        "/api/imagery/fields",
        json={"farm_id": farm["farm_id"], "field_name": "Registry QA Field"},
    )
    assert field_resp.status_code == 200, field_resp.text
    field = field_resp.json()
    season_resp = client.post(
        "/api/imagery/seasons",
        json={
            "farm_id": farm["farm_id"],
            "field_id": field["field_id"],
            "season_name": "2026 Registry QA",
            "year": 2026,
            "crop": "rice",
        },
    )
    assert season_resp.status_code == 200, season_resp.text
    return farm, field, season_resp.json()


def _upload_rgb_asset():
    farm, field, season = _create_imagery_context()
    resp = client.post(
        "/api/imagery/assets/upload",
        data={
            "farm_id": farm["farm_id"],
            "field_id": field["field_id"],
            "season_id": season["season_id"],
            "asset_name": "Registry RGB Asset",
            "crop": "rice",
            "capture_date": "2026-05-24",
            "sensor_type": "rgb",
            "file_type": "geotiff",
            "asset_type": "UAV_RGB_ORTHOMOSAIC",
            "source_type": "UAV",
            "processing_level": "ORTHOMOSAIC",
            "provenance_status": "CONFIRMED",
            "multispectral_composite": "false",
            "usage_rights": "USER_PROVIDED_FOR_RESEARCH",
        },
        files={"image": ("registry-rgb.tif", b"registry-rgb", "image/tiff")},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_algorithm_services_uses_hub_and_writes_store(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_registry_service.algorithm_client.get_algorithm_hub_services",
        lambda: _ok(
            {
                "services": [
                    {
                        "algorithm_id": "rgb-fertilizer",
                        "name": "RGB Hub",
                        "base_url": "http://hub-rgb",
                        "status": "online",
                    }
                ]
            }
        ),
    )

    resp = client.get("/api/algorithms/services")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "ok"
    assert data["source"] == "hub"
    assert data["services"][0]["algorithm_id"] == "rgb-fertilizer"

    stored = Path(settings.algorithm_registry_services_path).read_text(encoding="utf-8")
    assert "rgb-fertilizer" in stored
    assert "RGB Hub" in stored


def test_algorithm_services_accepts_online_hub_nested_services(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_registry_service.algorithm_client.get_algorithm_hub_services",
        lambda: _ok(
            {
                "code": 200,
                "data": {
                    "services": [
                        {
                            "id": "rgb",
                            "name": "RGB Hub",
                            "status": "online",
                            "public_url": "https://rgb.rice.vin",
                            "version": {"version": "0.1.0"},
                            "manifest": {"service_type": "rgb_fertilizer"},
                        }
                    ]
                },
                "msg": "success",
            }
        ),
    )

    resp = client.get("/api/algorithms/services")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "ok"
    assert data["source"] == "hub"
    service = data["services"][0]
    assert service["algorithm_id"] == "rgb-fertilizer"
    assert service["status"] == "online"
    assert service["base_url"] == "https://rgb.rice.vin"
    assert service["raw"]["version"]["version"] == "0.1.0"
    assert service["raw"]["manifest"]["service_type"] == "rgb_fertilizer"


def test_algorithm_services_fallback_when_hub_unavailable(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_registry_service.algorithm_client.get_algorithm_hub_services",
        lambda: _down("hub down"),
    )

    resp = client.get("/api/algorithms/services")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["source"] == "fallback"
    assert {item["algorithm_id"] for item in data["services"]} >= {
        "cultivation-plan",
        "rgb-fertilizer",
    }


def test_cultivation_plan_creates_algorithm_task(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_cultivation_plan",
        lambda payload: _ok({"data": {"task_id": "cultivation-1", "status": "queued"}}),
    )

    resp = client.post("/api/algorithms/cultivation-plan", json={"region": "江苏南京"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["task_id"] == "cultivation-1"
    assert data["status"] == "queued"
    assert data["registry_task_id"].startswith("alg_task_")

    task = client.get(f"/api/algorithms/tasks/{data['registry_task_id']}").json()
    assert task["algorithm_id"] == "cultivation"
    assert task["downstream_task_id"] == "cultivation-1"
    assert task["status"] == "queued"
    assert task["source_module"] == "POST /api/algorithms/cultivation-plan"


def test_rgb_multipart_creates_algorithm_task_without_asset_id(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda payload: _ok({"data": {"task_id": "rgb-upload-task", "status": "queued"}}),
    )

    resp = client.post(
        "/api/algorithms/rgb-fertilizer",
        data={"fertilizer_type": "urea", "Ns": "120", "DAT": "45", "crop_type": "rice"},
        files={"image": ("field-rgb.tif", b"rgb", "image/tiff")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    task = client.get(f"/api/algorithms/tasks/{data['registry_task_id']}").json()
    assert task["algorithm_id"] == "rgb_fertilization"
    assert task["downstream_task_id"] == "rgb-upload-task"
    assert task["status"] == "queued"
    assert task["asset_id"] is None
    assert task["numeric_result_allowed"] is False


def test_rgb_by_asset_creates_algorithm_task_with_context(registry_tmp, monkeypatch):
    asset = _upload_rgb_asset()
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda payload: _ok({"data": {"task_id": "rgb-asset-task", "status": "queued"}}),
    )

    resp = client.post(
        "/api/algorithms/rgb-fertilizer/by-asset",
        json={
            "asset_id": asset["asset_id"],
            "fertilizer_type": "urea",
            "nitrogen_percent": 46,
            "Ns": 120,
            "DAT": 45,
            "crop_type": "rice",
            "boundary_asset_id": None,
        },
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    task = client.get(f"/api/algorithms/tasks/{data['registry_task_id']}").json()
    assert task["algorithm_id"] == "rgb_fertilization"
    assert task["downstream_task_id"] == "rgb-asset-task"
    assert task["status"] == "queued"
    assert task["asset_id"] == asset["asset_id"]
    assert task["farm_id"] == asset["farm_id"]
    assert task["field_id"] == asset["field_id"]
    assert task["season_id"] == asset["season_id"]


def test_registry_task_refreshes_progress_to_unified_status(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_cultivation_plan",
        lambda payload: _ok({"data": {"task_id": "cult-progress-1", "status": "queued"}}),
    )
    monkeypatch.setattr(
        "app.services.algorithm_registry_service.algorithm_client.get_cultivation_progress",
        lambda task_id: _ok(
            {
                "data": {
                    "task_id": task_id,
                    "status": "SUCCESS",
                    "progress": 100,
                    "message": "done",
                }
            }
        ),
    )
    # Existing-task reads remain supported without resubmitting via the now
    # blocked legacy gateway or requiring a new weather confirmation.
    existing = algorithm_registry_service.create_task(algorithm_id='cultivation',
        downstream_task_id='cult-progress-1', status='queued', pct=0, message='queued',
        source_module='historical_fixture', raw_request_json={})

    resp = client.get(f"/api/algorithms/tasks/{existing.task_id}")
    assert resp.status_code == 200, resp.text
    task = resp.json()
    assert task["status"] == "success"
    assert task["pct"] == 100
    assert task["message"] == "done"


def test_registry_task_progress_unavailable_does_not_traceback(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda payload: _ok({"data": {"task_id": "rgb-progress-down", "status": "queued"}}),
    )
    monkeypatch.setattr(
        "app.services.algorithm_registry_service.algorithm_client.get_rgb_progress",
        lambda task_id: _down("progress down"),
    )
    created = client.post("/api/algorithms/rgb-fertilizer", json={"Ns": 120, "DAT": 45}).json()

    resp = client.get(f"/api/algorithms/tasks/{created['registry_task_id']}")
    assert resp.status_code == 200, resp.text
    task = resp.json()
    assert task["status"] == "queued"
    assert task["error_message"] is None
    assert task["numeric_result_allowed"] is False


def test_legacy_rgb_endpoint_response_shape_still_has_downstream_task_id(registry_tmp, monkeypatch):
    monkeypatch.setattr(
        "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
        lambda payload: _ok({"data": {"task_id": "rgb-legacy-downstream", "status": "queued"}}),
    )
    resp = client.post("/api/algorithms/rgb-fertilizer", json={"Ns": 100})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["algorithm"] == "rgb_fertilization"
    assert data["task_id"] == "rgb-legacy-downstream"
    assert data["status"] == "queued"
    assert data["registry_task_id"].startswith("alg_task_")
    assert data["numeric_result_allowed"] is False


def test_task_result_missing_task_returns_404(registry_tmp):
    resp = client.get("/api/algorithms/tasks/alg_task_missing/result")
    assert resp.status_code == 404
    assert "algorithm task not found" in resp.text


def test_task_result_unfinished_numeric_false(registry_tmp):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-pending",
        status="queued",
        pct=0,
        message="queued",
        source_module="test",
    )
    resp = client.get(f"/api/algorithms/tasks/{task.task_id}/result")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "queued"
    assert data["message"] == "task not finished"
    assert data["numeric_result_allowed"] is False


def test_task_result_error_numeric_false(registry_tmp):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-error",
        status="error",
        pct=0,
        message="failed",
        error_message="rgb failed",
        source_module="test",
    )
    resp = client.get(f"/api/algorithms/tasks/{task.task_id}/result")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "error"
    assert data["message"] == "rgb failed"
    assert data["numeric_result_allowed"] is False


def test_task_result_finished_without_metadata_does_not_fabricate_amounts(registry_tmp):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-finished-no-metadata",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        raw_progress_json={"data": {"status": "finished"}},
    )
    resp = client.get(f"/api/algorithms/tasks/{task.task_id}/result")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "metadata_missing"
    assert data["message"] == "result metadata not found"
    assert data["numeric_result_allowed"] is False
    assert "kg/亩" not in resp.text
    assert "kg/ha" not in resp.text


def test_task_result_finished_with_metadata_writes_result_and_files(registry_tmp):
    output_file = registry_tmp / "outputs" / "rgb-result.zip"
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_bytes(b"result-zip")
    metadata_path = registry_tmp / "outputs" / "metadata" / "result_metadata.json"
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(
        """
{
  "algorithm_version": "rgb-v1",
  "status": "finished",
  "result_summary": {"summary": "RGB result ready"},
  "metrics": {"ndvi_mean": 0.72},
  "quality": {"cloud": "none"},
  "warnings": ["metadata warning"],
  "risk_tags": ["metadata_tag"],
  "result_files": [
    {
      "file_type": "zip",
      "file_name": "rgb-result.zip",
      "storage_path": "%s",
      "download_url": "/download/rgb-result.zip"
    }
  ]
}
"""
        % str(output_file).replace("\\", "\\\\"),
        encoding="utf-8",
    )
    task = algorithm_registry_service.create_task(
        algorithm_id="cultivation-plan",
        downstream_task_id="cult-finished-metadata",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        raw_progress_json={"data": {"result_metadata_path": str(metadata_path)}},
    )

    resp = client.get(f"/api/algorithms/tasks/{task.task_id}/result")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "finished"
    assert data["cached"] is False
    assert data["numeric_result_allowed"] is True
    assert data["result"]["algorithm_version"] == "rgb-v1"
    assert data["result"]["result_summary_json"]["summary"] == "RGB result ready"
    assert data["result"]["metrics_json"]["ndvi_mean"] == 0.72
    assert data["result_files"][0]["file_name"] == "rgb-result.zip"
    assert data["result_files"][0]["file_size"] == len(b"result-zip")
    assert data["result_files"][0]["checksum"]
    assert Path(settings.algorithm_registry_results_path).exists()
    assert Path(settings.algorithm_registry_result_files_path).exists()

    second = client.get(f"/api/algorithms/tasks/{task.task_id}/result")
    assert second.status_code == 200, second.text
    second_data = second.json()
    assert second_data["cached"] is True
    assert second_data["result"]["id"] == data["result"]["id"]


def test_remote_sensing_metadata_keeps_numeric_false_and_risk_warnings(registry_tmp):
    metadata_path = registry_tmp / "outputs" / "metadata" / "rgb_metadata.json"
    metadata_path.parent.mkdir(parents=True, exist_ok=True)
    metadata_path.write_text(
        """
{
  "algorithm_version": "rgb-v1",
  "status": "finished",
  "result_summary": {"summary": "RGB complete"},
  "metrics": {"pnc_mean": 1.23},
  "numeric_result_allowed": true,
  "warnings": []
}
""",
        encoding="utf-8",
    )
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-finished-metadata",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        raw_progress_json={"data": {"metadata_path": str(metadata_path)}},
    )
    resp = client.get(f"/api/algorithms/tasks/{task.task_id}/result")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["numeric_result_allowed"] is False
    assert "remote_sensing_not_direct_prescription" in data["result"]["risk_tags_json"]
    warnings = " ".join(data["result"]["warnings_json"])
    assert "田间调查" in warnings
    assert "SPAD" in warnings
    assert "土壤检测" in warnings
    assert "历史施肥记录" in warnings
    assert "当地农技规程" in warnings


def test_rgb_finished_raw_progress_result_writes_result_and_files(registry_tmp):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-finished-raw-result",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        raw_progress_json={
            "data": {
                "result": {
                    "task_dir": "rgb_task_001",
                    "fertilizer_f_tif": "/app/resources/output/rgb_task_001/fertilizer_rgb.tif",
                    "metadata": "/app/resources/output/rgb_task_001/metadata.json",
                    "stats": {
                        "fertilizer_type": "urea",
                        "levels": 3,
                        "total_area_ha": 46.5793411292,
                        "raster_footprint_area_ha": 65.2322304356,
                        "valid_pixel_area_ha": 51.9674774100,
                        "requested_aoi_area_ha": None,
                        "processed_area_ha": 46.5793411292,
                        "prescription_area_ha": 46.5793411292,
                        "algorithm_reported_area_ha": 46.5793411292,
                        "area_definition": "AUTO_RGB_EXG_VALID_PRESCRIPTION_PIXELS_ON_OUTPUT_GRID_NO_SUBMITTED_AOI",
                        "area_consistency_status": "EXPLAINED_SUBSET",
                        "mean_f": 674.989,
                        "average_rate_kg_per_mu": 44.9992666667,
                        "rate_basis": "fertilizer_product_mass_per_area",
                        "nutrient_or_product": "PRODUCT",
                        "unit": "kg/ha",
                        "conversion_source": "1 ha = 15 Chinese mu",
                        "prescription_min": 473.2,
                        "prescription_max": 501.1,
                        "preview_png_rel": "resources/output/rgb_task_001/prescription_preview_rgb.png",
                    },
                    "zip_bundles": {
                        "project_all": "api/download-zip/rgb_task_001",
                    },
                    "download_readiness": {"ok": True},
                }
            }
        },
    )

    resp = client.get(f"/api/algorithms/tasks/{task.task_id}/result")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["status"] == "finished"
    assert data["numeric_result_allowed"] is False
    assert data["result"]["result_summary_json"]["task_dir"] == "rgb_task_001"
    assert data["result"]["result_summary_json"]["area"] == pytest.approx(46.5793411292)
    assert data["result"]["result_summary_json"]["area_consistency_status"] == "EXPLAINED_SUBSET"
    assert data["result"]["result_summary_json"]["requested_aoi_area_ha"] is None
    assert data["result"]["result_summary_json"]["nutrient_or_product"] == "PRODUCT"
    assert data["result"]["result_summary_json"]["average_rate"] == pytest.approx(44.9992666667)
    assert data["result"]["result_summary_json"]["average_rate_kg_per_ha"] == pytest.approx(674.989)
    assert data["result"]["result_summary_json"]["unit"] == "kg/mu"
    assert data["result"]["metrics_json"]["prescription_min"] == 473.2
    assert data["result"]["quality_json"]["download_readiness"]["ok"] is True
    file_names = {item["file_name"] for item in data["result_files"]}
    assert "fertilizer_rgb.tif" in file_names
    assert "metadata.json" in file_names
    assert "prescription_preview_rgb.png" in file_names
    assert "rgb_task_001" in file_names


def test_algorithm_tasks_list_empty(registry_tmp):
    resp = client.get("/api/algorithms/tasks")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["items"] == []
    assert data["total"] == 0
    assert data["limit"] == 50
    assert data["offset"] == 0


def test_algorithm_tasks_list_filters_and_pagination(registry_tmp):
    first = algorithm_registry_service.create_task(
        algorithm_id="cultivation-plan",
        downstream_task_id="cult-list-1",
        status="finished",
        pct=100,
        message="finished",
        source_module="agent_system",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
    )
    second = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-list-1",
        status="queued",
        pct=0,
        message="queued",
        source_system="agent_system",
        source_module="imagery_asset_console",
        farm_id="farm_b",
        field_id="field_b",
        season_id="season_b",
        asset_id="img_rgb_list_001",
    )

    resp = client.get("/api/algorithms/tasks")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["total"] == 2
    assert {item["task_id"] for item in data["items"]} == {first.task_id, second.task_id}

    status_resp = client.get("/api/algorithms/tasks", params={"status": "queued"})
    assert status_resp.status_code == 200, status_resp.text
    status_data = status_resp.json()
    assert status_data["total"] == 1
    assert status_data["items"][0]["task_id"] == second.task_id

    algorithm_resp = client.get(
        "/api/algorithms/tasks",
        params={"algorithm_id": "cultivation-plan"},
    )
    assert algorithm_resp.status_code == 200, algorithm_resp.text
    algorithm_data = algorithm_resp.json()
    assert algorithm_data["total"] == 1
    assert algorithm_data["items"][0]["task_id"] == first.task_id

    asset_resp = client.get(
        "/api/algorithms/tasks",
        params={"asset_id": "img_rgb_list_001"},
    )
    assert asset_resp.status_code == 200, asset_resp.text
    asset_data = asset_resp.json()
    assert asset_data["total"] == 1
    assert asset_data["items"][0]["task_id"] == second.task_id

    page_resp = client.get("/api/algorithms/tasks", params={"limit": 1, "offset": 1})
    assert page_resp.status_code == 200, page_resp.text
    page_data = page_resp.json()
    assert page_data["total"] == 2
    assert page_data["limit"] == 1
    assert page_data["offset"] == 1
    assert len(page_data["items"]) == 1


def test_algorithm_tasks_list_has_result(registry_tmp):
    task = algorithm_registry_service.create_task(
        algorithm_id="cultivation-plan",
        downstream_task_id="cult-list-result",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
    )
    algorithm_registry_store.save_results(
        {
            "updated_at": "2026-05-25T00:00:00+00:00",
            "results": {
                "result-list-1": {
                    "id": "result-list-1",
                    "task_id": task.task_id,
                    "algorithm_id": "cultivation-plan",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"summary": "ready"},
                    "metrics_json": {},
                    "quality_json": {},
                    "warnings_json": [],
                    "risk_tags_json": [],
                    "numeric_result_allowed": True,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "created_at": "2026-05-25T00:00:00+00:00",
                    "updated_at": "2026-05-25T00:00:00+00:00",
                }
            },
        }
    )

    resp = client.get("/api/algorithms/tasks", params={"algorithm_id": "cultivation-plan"})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["task_id"] == task.task_id
    assert data["items"][0]["has_result"] is True
