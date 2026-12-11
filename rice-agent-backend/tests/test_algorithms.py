from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_client, algorithm_registry_store
from app.core.config import Settings, settings
from app.main import app
from app.services import algorithm_registry_service, algorithm_service, imagery_service

client = TestClient(app)


@pytest.fixture()
def imagery_registry_tmp(tmp_path, monkeypatch):
    storage_root = tmp_path / "imagery"
    index_path = tmp_path / "imagery_registry" / "index.json"
    monkeypatch.setattr(settings, "imagery_storage_root", str(storage_root))
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(index_path))
    return storage_root, index_path


def _ok(raw: dict) -> dict:
    return {
        "ok": True,
        "status_code": 200,
        "raw": raw,
        "error_type": None,
        "message": None,
    }


def _down() -> dict:
    return {
        "ok": False,
        "status_code": None,
        "raw": None,
        "error_type": "service_unavailable",
        "message": "downstream service unavailable",
    }


def _combined_text(data: dict) -> str:
    return " ".join(str(value) for value in data.values())


def _register_legacy_task(downstream_task_id: str, algorithm_id: str) -> None:
    task = algorithm_registry_service.create_task(
        algorithm_id=algorithm_id,
        downstream_task_id=downstream_task_id,
        status="queued",
        pct=0,
        message="queued",
        source_module="test legacy gateway authorization",
        org_id="org_demo",
        created_by="user_demo",
    )
    data = algorithm_registry_store.load_tasks()
    stored = data["tasks"][task.task_id]
    stored.pop("lifecycle_events", None)
    stored.pop("current_status", None)
    stored.pop("lifecycle_history_status", None)
    algorithm_registry_store.save_tasks(data)


def _create_imagery_context():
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
            "season_name": "2026 单季稻",
            "year": 2026,
            "crop": "rice",
            "variety_name": "南粳9108",
        },
    )
    assert season_resp.status_code == 200, season_resp.text
    return farm, field, season_resp.json()


def _upload_imagery_asset(
    *,
    sensor_type: str = "rgb",
    content: bytes = b"fake-rgb-geotiff",
):
    farm, field, season = _create_imagery_context()
    resp = client.post(
        "/api/imagery/assets/upload",
        data={
            "farm_id": farm["farm_id"],
            "field_id": field["field_id"],
            "season_id": season["season_id"],
            "asset_name": "2026-05-24 RGB 无人机影像",
            "crop": "rice",
            "variety_name": "南粳9108",
            "growth_stage": "分蘖期",
            "capture_date": "2026-05-24",
            "sensor_type": sensor_type,
            "file_type": "geotiff",
            "asset_type": "UAV_RGB_ORTHOMOSAIC" if sensor_type == "rgb" else "UAV_MULTISPECTRAL_ORTHOMOSAIC",
            "source_type": "UAV",
            "processing_level": "ORTHOMOSAIC",
            "provenance_status": "CONFIRMED",
            "multispectral_composite": "false" if sensor_type == "rgb" else "true",
            "usage_rights": "USER_PROVIDED_FOR_RESEARCH",
        },
        files={
            "image": ("field-rgb.tif", content, "image/tiff"),
            "boundary": ("field-boundary.zip", b"boundary-zip", "application/zip"),
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_register_external_rgb_asset_verifies_hash_and_hides_source_path(imagery_registry_tmp):
    _, index_path = imagery_registry_tmp
    farm, field, season = _create_imagery_context()
    source = index_path.parent / "external-rgb.tif"
    source.write_bytes(b"external-rgb")
    import hashlib

    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
    asset = imagery_service.register_external_asset(
        source_path=str(source), expected_sha256=checksum,
        org_id="org_demo",
        farm_id=farm["farm_id"], field_id=field["field_id"], season_id=season["season_id"],
        asset_name=source.name, asset_type="UAV_RGB_ORTHOMOSAIC", source_type="UAV",
        sensor_type="RGB_CAMERA", processing_level="ORTHOMOSAIC", provenance_status="PARTIALLY_CONFIRMED",
        source_origin_status="UNRESOLVED", modality_confirmed=True, scientific_validation_status="LIMITED",
        multispectral_composite=False, usage_rights="USER_PROVIDED_FOR_RESEARCH",
    )
    assert asset.storage_backend == "external_local_readonly"
    assert asset.file_hash == checksum
    assert source.read_bytes() == b"external-rgb"
    public = client.get(f"/api/imagery/assets/{asset.asset_id}")
    assert public.status_code == 200
    assert "storage_path" not in public.json()
    assert public.json()["asset_type"] == "UAV_RGB_ORTHOMOSAIC"
    assert public.json()["provenance_status"] == "PARTIALLY_CONFIRMED"
    assert public.json()["source_origin_status"] == "UNRESOLVED"
    assert public.json()["modality_confirmed"] is True
    assert public.json()["scientific_validation_status"] == "LIMITED"


class TestAlgorithmGateway:
    def test_config_defaults_exist(self, monkeypatch):
        for key in (
            "CULTIVATION_ALGORITHM_BASE_URL",
            "RGB_FERTILIZER_BASE_URL",
            "UAV_MULTISPECTRAL_BASE_URL",
            "SATELLITE_FERTILIZER_BASE_URL",
            "ALGORITHM_TIMEOUT_SECONDS",
            "ALGORITHM_POLL_INTERVAL_SECONDS",
        ):
            monkeypatch.delenv(key, raising=False)

        default_settings = Settings(_env_file=None)
        assert default_settings.cultivation_algorithm_base_url == ""
        assert default_settings.phenology_algorithm_base_url == ""
        assert default_settings.rgb_algorithm_base_url == ""
        assert default_settings.multispectral_algorithm_base_url == ""
        assert default_settings.satellite_algorithm_base_url == ""
        assert default_settings.algorithm_connect_timeout_seconds == 5
        assert default_settings.algorithm_read_timeout_seconds == 180
        assert default_settings.satellite_algorithm_read_timeout_seconds == 900
        assert default_settings.algorithm_poll_interval_seconds == 2
        assert default_settings.algorithm_max_poll_seconds == 300

    def test_algorithms_health_all_online(self, monkeypatch):
        def fake_health(service_key, base_url):
            return {
                "ok": True,
                "status_code": 200,
                "raw": {"status": "ok", "service": service_key},
                "error_type": None,
                "message": None,
                "latency_ms": 12,
            }

        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.check_algorithm_health",
            fake_health,
        )
        resp = client.get("/api/algorithms/health")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "ok"
        assert len(data["services"]) == 5
        services = {svc["key"]: svc for svc in data["services"]}
        assert set(services) == {
            "cultivation", "phenology", "rgb_fertilization",
            "multispectral_fertilization", "satellite_fertilization",
        }
        assert services["cultivation"]["online"] is True
        assert services["rgb_fertilization"]["online"] is True
        assert services["phenology"]["online"] is True

    def test_algorithms_health_one_down_keeps_200(self, monkeypatch):
        def fake_health(service_key, base_url):
            if service_key == "phenology":
                return {
                    "ok": False,
                    "status_code": None,
                    "raw": None,
                    "error_type": "service_unavailable",
                    "message": "connection refused",
                    "latency_ms": None,
                }
            return {
                "ok": True,
                "status_code": 200,
                "raw": {"status": "ok"},
                "error_type": None,
                "message": None,
                "latency_ms": 8,
            }

        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.check_algorithm_health",
            fake_health,
        )
        resp = client.get("/api/algorithms/health")
        assert resp.status_code == 200, resp.text
        services = {svc["key"]: svc for svc in resp.json()["services"]}
        assert services["phenology"]["online"] is False
        assert services["phenology"]["latency_ms"] is None
        assert services["phenology"]["message"] == "服务不可用"
        assert services["cultivation"]["online"] is True
        assert services["cultivation"]["blocker_code"] is None

    def test_production_health_fails_closed_on_raster_runtime_commit_drift(self, monkeypatch):
        monkeypatch.setattr(settings, "rice_agent_environment", "production")
        monkeypatch.setattr(
            settings,
            "algorithm_repository_head",
            "a77ad66c1cd6f4444b5e83a77aa73fff552a5741",
        )
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.check_algorithm_health",
            lambda service_key, base_url: {
                "ok": True,
                "status_code": 200,
                "raw": {"status": "ok", "service": service_key},
                "error_type": None,
                "message": None,
                "latency_ms": 3,
            },
        )
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.get_runtime_manifest",
            lambda base_url: {
                "ok": True,
                "raw": {
                    "data": {
                        "source_commit": "0" * 40,
                        "source_worktree_dirty": False,
                    }
                },
            },
        )

        response = algorithm_service.get_algorithms_health()

        services = {item.key: item for item in response.services}
        assert services["rgb_fertilization"].online is False
        assert services["rgb_fertilization"].message == "算法运行版本与生产绑定不一致"
        assert services["multispectral_fertilization"].online is False
        assert services["satellite_fertilization"].online is False
        assert services["cultivation"].online is True
        assert services["phenology"].online is True

    def test_algorithm_health_uses_api_key_header(self, monkeypatch):
        captured = {}

        class FakeClient:
            def __init__(self, *, timeout, headers, trust_env):
                captured["timeout"] = timeout
                captured["headers"] = headers
                captured["trust_env"] = trust_env

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def get(self, url):
                captured["url"] = url
                return httpx.Response(200, json={"status": "ok"})

        monkeypatch.setattr(settings, "algorithm_api_key", "test-key")
        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)
        result = algorithm_client.check_algorithm_health("cultivation", "http://127.0.0.1:18001")
        assert result["ok"] is True
        assert captured["headers"] == {"X-API-Key": "test-key"}
        assert captured["trust_env"] is False
        assert captured["url"] == "http://127.0.0.1:18001/api/health"

    @pytest.mark.parametrize(
        ("payload", "expected_ok"),
        [
            ({"code": 200, "data": {"ok": True}, "msg": "服务正常"}, True),
            ({"status": "healthy"}, True),
            ({"message": "up but no contract"}, False),
            (["not", "a", "health", "object"], False),
        ],
    )
    def test_algorithm_health_validates_payload_contract(self, monkeypatch, payload, expected_ok):
        class FakeClient:
            def __init__(self, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def get(self, url):
                return httpx.Response(200, json=payload)

        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)

        result = algorithm_client.check_algorithm_health("cultivation", "http://127.0.0.1:18001")

        assert result["ok"] is expected_ok
        assert result["error_type"] == (None if expected_ok else "malformed_payload")

    def test_algorithm_health_non_200_fails_closed(self, monkeypatch):
        class FakeClient:
            def __init__(self, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def get(self, url):
                return httpx.Response(503, json={"status": "down"})

        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)

        result = algorithm_client.check_algorithm_health("cultivation", "http://127.0.0.1:18001")

        assert result["ok"] is False
        assert result["status_code"] == 503
        assert result["error_type"] == "http_error"

    def test_algorithm_health_timeout_fails_closed(self, monkeypatch):
        class TimeoutClient:
            def __init__(self, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def get(self, url):
                raise httpx.ReadTimeout("timed out")

        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", TimeoutClient)

        result = algorithm_client.check_algorithm_health("cultivation", "http://127.0.0.1:18001")

        assert result["ok"] is False
        assert result["status_code"] is None
        assert result["error_type"] == "timeout"

    def test_algorithm_health_canonicalizes_localhost_and_ignores_environment_proxy(self, monkeypatch):
        captured = {}

        class FakeClient:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def get(self, url):
                captured["url"] = url
                return httpx.Response(200, json={"data": {"ok": True}})

        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
        monkeypatch.delenv("NO_PROXY", raising=False)
        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)

        result = algorithm_client.check_algorithm_health("cultivation", "http://localhost:18001/")

        assert result["ok"] is True
        assert result["base_url"] == "http://127.0.0.1:18001"
        assert captured["url"] == "http://127.0.0.1:18001/api/health"
        assert captured["trust_env"] is False

    def test_rgb_adapter_forwards_upload_file_metadata_and_params(self, monkeypatch):
        captured = {}

        class FakeClient:
            def __init__(self, *, timeout, headers):
                captured["timeout"] = timeout
                captured["headers"] = headers

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def request(self, method, url, **kwargs):
                captured["method"] = method
                captured["url"] = url
                captured["data"] = kwargs.get("data")
                captured["files"] = kwargs.get("files")
                return httpx.Response(200, json={"code": 200, "data": {"task_id": "rgb-adapter-1"}})

        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)
        payload = {
            "_upload_files": {
                "image": {
                    "filename": "rgb-field.tif",
                    "content": b"fake-geotiff",
                    "content_type": "image/tiff",
                    "size_bytes": 12,
                },
                "boundary": {
                    "filename": "field-boundary.zip",
                    "content": b"fake-zip",
                    "content_type": "application/zip",
                    "size_bytes": 8,
                },
            },
            "fertilizer_type": "urea",
            "nitrogen_percent": "",
            "Ns": 100,
            "DAT": 30,
            "crop_type": "rice",
            "image_filename": "should-not-forward",
        }
        result = algorithm_client.start_rgb_fertilizer(payload)
        assert result["ok"] is True
        assert captured["url"].endswith("/api/start-prescription")
        assert captured["data"] == {
            "fertilizer_type": "urea",
            "Ns": "100",
            "DAT": "30",
            "levels": "3",
            "level_ranges": "",
            "x_mode": "r-b",
            "pnc_scale": "10.0",
            "veg_index_mode": "exg",
            "crop_variety": "general",
        }
        assert [field for field, _ in captured["files"]] == ["image", "boundary_file"]
        image_tuple = captured["files"][0][1]
        boundary_tuple = captured["files"][1][1]
        assert image_tuple == ("rgb-field.tif", b"fake-geotiff", "image/tiff")
        assert boundary_tuple == ("field-boundary.zip", b"fake-zip", "application/zip")
        assert result["request_summary"]["files"][0]["filename"] == "rgb-field.tif"

    def test_rgb_adapter_does_not_forward_empty_boundary_or_non_custom_nitrogen(self, monkeypatch):
        captured = {}

        class FakeClient:
            def __init__(self, *, timeout, headers):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def request(self, method, url, **kwargs):
                captured["data"] = kwargs.get("data")
                captured["files"] = kwargs.get("files")
                return httpx.Response(200, json={"code": 200, "data": {"task_id": "rgb-adapter-2"}})

        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)
        result = algorithm_client.start_rgb_fertilizer(
            {
                "_upload_files": {
                    "image": {
                        "filename": "rgb-field.tif",
                        "content": b"fake-geotiff",
                        "content_type": "image/tiff",
                    }
                },
                "fertilizer_type": "urea",
                "nitrogen_percent": "",
                "Ns": 100,
                "DAT": 30,
                "crop_type": "rice",
            }
        )
        assert result["ok"] is True
        assert "nitrogen_percent" not in captured["data"]
        assert "crop_type" not in captured["data"]
        assert captured["data"]["levels"] == "3"
        assert captured["data"]["x_mode"] == "r-b"
        assert captured["data"]["pnc_scale"] == "10.0"
        assert captured["data"]["veg_index_mode"] == "exg"
        assert captured["data"]["crop_variety"] == "general"
        assert [field for field, _ in captured["files"]] == ["image"]

    def test_rgb_adapter_path_upload_uses_tiff_mime_and_web_defaults(self, tmp_path, monkeypatch):
        captured = {}
        image_path = tmp_path / "rgb field with spaces.tif"
        image_path.write_bytes(b"real-ish-geotiff")

        class FakeClient:
            def __init__(self, *, timeout, headers):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def request(self, method, url, **kwargs):
                captured["data"] = kwargs.get("data")
                captured["files"] = kwargs.get("files")
                file_obj = captured["files"][0][1][1]
                captured["file_bytes"] = file_obj.read()
                file_obj.seek(0)
                return httpx.Response(200, json={"code": 200, "data": {"task_id": "rgb-path-1"}})

        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)
        result = algorithm_client.start_rgb_fertilizer(
            {
                "image_path": str(image_path),
                "fertilizer_type": "urea",
                "nitrogen_percent": 46,
                "Ns": 100,
                "DAT": 30,
                "crop_type": "rice",
            }
        )
        assert result["ok"] is True
        assert "nitrogen_percent" not in captured["data"]
        assert "crop_type" not in captured["data"]
        assert captured["data"]["levels"] == "3"
        assert captured["data"]["x_mode"] == "r-b"
        assert captured["data"]["pnc_scale"] == "10.0"
        assert captured["data"]["veg_index_mode"] == "exg"
        assert captured["data"]["crop_variety"] == "general"
        assert captured["data"]["level_ranges"] == ""
        assert captured["files"][0][0] == "image"
        assert captured["files"][0][1][0] == "rgb field with spaces.tif"
        assert captured["files"][0][1][2] == "image/tiff"
        assert captured["file_bytes"] == b"real-ish-geotiff"
        assert result["request_summary"]["files"][0]["size_bytes"] == len(b"real-ish-geotiff")

    def test_rgb_adapter_formats_sensitive_numeric_fields_like_web_form(self, tmp_path, monkeypatch):
        captured = {}
        image_path = tmp_path / "rgb.tif"
        image_path.write_bytes(b"fake")

        class FakeClient:
            def __init__(self, *, timeout, headers):
                pass

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def request(self, method, url, **kwargs):
                captured["data"] = kwargs.get("data")
                return httpx.Response(200, json={"code": 200, "data": {"task_id": "rgb-format-1"}})

        monkeypatch.setattr("app.adapters.algorithm_client.httpx.Client", FakeClient)
        algorithm_client.start_rgb_fertilizer(
            {
                "image_path": str(image_path),
                "fertilizer_type": "urea",
                "Ns": 100.0,
                "DAT": 30.0,
                "levels": 3.0,
                "pnc_scale": 10.0,
            }
        )
        assert captured["data"]["Ns"] == "100"
        assert captured["data"]["DAT"] == "30"
        assert captured["data"]["levels"] == "3"
        assert captured["data"]["pnc_scale"] == "10.0"

    def test_algorithms_health_fields_present(self, monkeypatch):
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.check_algorithm_health",
            lambda service_key, base_url: _ok({"status": "ok"}) | {"latency_ms": 5},
        )
        resp = client.get("/api/algorithms/health")
        assert resp.status_code == 200, resp.text
        service = resp.json()["services"][0]
        for key in ("key", "name", "online", "message", "latency_ms", "base_url"):
            assert key in service

    def test_cultivation_legacy_start_requires_governed_sources(self, monkeypatch):
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_cultivation_plan",
            lambda payload: pytest.fail('legacy source bypass reached native service'),
        )
        resp = client.post("/api/algorithms/cultivation-plan", json={"targetYield": 650})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["algorithm"] == "cultivation"
        assert data["status"] == "input_incomplete"
        assert data["task_id"] is None
        assert data["message"] == "CULTIVATION_GOVERNED_SUBMISSION_REQUIRED"
        assert data["real_algorithm_connected"] is True

    def test_cultivation_status_mapping(self, monkeypatch):
        _register_legacy_task("task-1", "cultivation")
        states = {
            "RUNNING": "running",
            "SUCCESS": "finished",
            "FAILED": "error",
        }
        for raw_status, expected in states.items():
            monkeypatch.setattr(
                "app.services.algorithm_service.algorithm_client.get_cultivation_progress",
                lambda task_id, raw_status=raw_status: _ok(
                    {
                        "code": 200,
                        "data": {
                            "task_id": task_id,
                            "status": raw_status,
                            "progress": 100 if raw_status != "RUNNING" else 35,
                            "message": raw_status,
                            "report_id": "r1",
                        },
                    }
                ),
            )
            resp = client.get("/api/algorithms/tasks/cultivation/task-1")
            assert resp.status_code == 200, resp.text
            assert resp.json()["status"] == expected

    def test_rgb_start_returns_unified_fields(self, monkeypatch):
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
            lambda payload: _ok({"code": 200, "data": {"task_id": "rgb-1"}, "msg": "ok"}),
        )
        resp = client.post("/api/algorithms/rgb-fertilizer", json={"Ns": 100, "DAT": 30})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["algorithm"] == "rgb_fertilization"
        assert data["status"] == "queued"
        assert data["task_id"] == "rgb-1"
        assert data["numeric_result_allowed"] is False
        assert data["warnings"]

    def test_rgb_start_supports_multipart_file_upload(self, monkeypatch):
        captured = {}

        def fake_start(payload):
            captured.update(payload)
            assert payload["_upload_files"]["image"]["content"] == b"fake-geotiff"
            assert payload["_upload_files"]["boundary"]["content"] == b"fake-zip"
            return _ok({"code": 200, "data": {"task_id": "rgb-upload-1"}, "msg": "ok"})

        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
            fake_start,
        )
        resp = client.post(
            "/api/algorithms/rgb-fertilizer",
            data={
                "fertilizer_type": "urea",
                "Ns": "100",
                "DAT": "30",
                "crop_type": "rice",
            },
            files={
                "image": ("rgb-field.tif", b"fake-geotiff", "image/tiff"),
                "boundary": ("field-boundary.zip", b"fake-zip", "application/zip"),
            },
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["algorithm"] == "rgb_fertilization"
        assert data["status"] == "queued"
        assert data["task_id"] == "rgb-upload-1"
        assert data["numeric_result_allowed"] is False
        assert data["warnings"]
        assert captured["_upload_files"]["image"]["filename"] == "rgb-field.tif"
        assert data["input_summary"]["upload_files"]["image"]["filename"] == "rgb-field.tif"
        assert data["input_summary"]["upload_files"]["boundary"]["filename"] == "field-boundary.zip"

    def test_rgb_start_multipart_requires_image(self):
        resp = client.post(
            "/api/algorithms/rgb-fertilizer",
            data={"Ns": "100", "DAT": "30"},
            files={"boundary": ("field-boundary.zip", b"fake-zip", "application/zip")},
        )
        assert resp.status_code == 422
        assert "image" in resp.text

    def test_rgb_start_multipart_downstream_error_is_unified(self, monkeypatch):
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
            lambda payload: _down(),
        )
        resp = client.post(
            "/api/algorithms/rgb-fertilizer",
            data={"Ns": "100", "DAT": "30"},
            files={"image": ("rgb-field.tiff", b"fake-geotiff", "image/tiff")},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "error"
        assert data["real_algorithm_connected"] is False
        assert data["numeric_result_allowed"] is False
        assert data["warnings"]

    def test_rgb_start_multipart_error_preserves_downstream_request_summary(self, monkeypatch):
        def fake_start(payload):
            return {
                "ok": False,
                "status_code": 422,
                "raw": {"code": "CALCULATION_FAILED", "message": "反演计算失败"},
                "error_type": "http_error",
                "message": "反演计算失败",
                "request_summary": {
                    "field_names": {"data": ["DAT", "Ns", "crop_type", "fertilizer_type"], "files": ["image"]},
                    "params": {"fertilizer_type": "urea", "Ns": "100", "DAT": "30", "crop_type": "rice"},
                    "files": [{"field_name": "image", "filename": "rgb-field.tif", "content_type": "image/tiff", "size_bytes": 12}],
                },
            }

        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
            fake_start,
        )
        resp = client.post(
            "/api/algorithms/rgb-fertilizer",
            data={"fertilizer_type": "urea", "Ns": "100", "DAT": "30", "crop_type": "rice"},
            files={"image": ("rgb-field.tif", b"fake-geotiff", "image/tiff")},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "error"
        assert data["raw"]["downstream_request"]["field_names"]["files"] == ["image"]

    def test_rgb_by_asset_missing_asset_returns_clear_error(self, imagery_registry_tmp):
        resp = client.post(
            "/api/algorithms/rgb-fertilizer/by-asset",
            json={"asset_id": "img_rgb_20260524_missing", "Ns": 120, "DAT": 45},
        )
        assert resp.status_code == 404
        assert "asset not found" in resp.text

    def test_rgb_by_asset_missing_raw_file_returns_clear_error(self, imagery_registry_tmp):
        asset = _upload_imagery_asset(sensor_type="rgb")
        internal_asset = imagery_service.get_asset(asset["asset_id"])
        Path(internal_asset.storage_path).unlink()

        resp = client.post(
            "/api/algorithms/rgb-fertilizer/by-asset",
            json={"asset_id": asset["asset_id"], "Ns": 120, "DAT": 45},
        )
        assert resp.status_code == 404
        assert "unavailable" in resp.text

    def test_rgb_by_asset_rejects_non_rgb_sensor_type(self, imagery_registry_tmp):
        asset = _upload_imagery_asset(sensor_type="uav_multispectral")

        resp = client.post(
            "/api/algorithms/rgb-fertilizer/by-asset",
            json={"asset_id": asset["asset_id"], "Ns": 120, "DAT": 45},
        )
        assert resp.status_code == 422
        assert "confirmed RGB modality" in resp.text

    def test_rgb_by_asset_calls_existing_rgb_gateway(self, imagery_registry_tmp, monkeypatch):
        captured = {}
        asset = _upload_imagery_asset(sensor_type="rgb")

        def fake_start(payload):
            captured.update(payload)
            assert Path(payload["image_file_path"]).read_bytes() == b"fake-rgb-geotiff"
            assert Path(payload["boundary_file_path"]).read_bytes() == b"boundary-zip"
            return _ok({"code": 200, "data": {"task_id": "rgb-by-asset-1"}, "msg": "ok"})

        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
            fake_start,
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
        assert data["algorithm"] == "rgb_fertilization"
        assert data["status"] == "queued"
        assert data["task_id"] == "rgb-by-asset-1"
        assert data["numeric_result_allowed"] is False
        assert Path(captured["image_file_path"]).name == "field-rgb.tif"

    def test_rgb_by_asset_does_not_affect_multipart_upload_entry(self, imagery_registry_tmp, monkeypatch):
        captured = {}

        def fake_start(payload):
            captured.update(payload)
            return _ok({"code": 200, "data": {"task_id": "rgb-upload-still-works"}, "msg": "ok"})

        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
            fake_start,
        )
        resp = client.post(
            "/api/algorithms/rgb-fertilizer",
            data={"fertilizer_type": "urea", "Ns": "100", "DAT": "30", "crop_type": "rice"},
            files={"image": ("rgb-field.tif", b"fresh-upload", "image/tiff")},
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["task_id"] == "rgb-upload-still-works"
        assert resp.json()["status"] == "queued"
        assert captured["_upload_files"]["image"]["filename"] == "rgb-field.tif"

    def test_uav_start_returns_unified_fields(self, monkeypatch):
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_uav_multispectral_fertilizer",
            lambda payload: _ok({"code": 200, "data": {"task_id": "uav-1"}, "msg": "ok"}),
        )
        resp = client.post("/api/algorithms/uav-multispectral-fertilizer", json={"Ns": 100, "DAT": 30})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["algorithm"] == "uav-multispectral-fertilizer"
        assert data["task_id"] == "uav-1"
        assert data["numeric_result_allowed"] is False
        assert data["risk_tags"]
        assert data["warnings"]

    def test_satellite_start_returns_unified_finished_when_sync_result(self, monkeypatch):
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_satellite_fertilizer",
            lambda payload: _ok(
                {
                    "code": 200,
                    "data": {
                        "message": "智能检索与处方生成成功",
                        "prescription_download_url": "/download/auto_rx/result.tif",
                    },
                }
            ),
        )
        resp = client.post(
            "/api/algorithms/satellite-fertilizer",
            json={"aoi_geojson": {"type": "FeatureCollection", "features": []}, "date_start": "2026-05-01", "date_end": "2026-05-10"},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["algorithm"] == "satellite-fertilizer"
        assert data["status"] == "finished"
        assert data["pct"] == 100
        assert data["numeric_result_allowed"] is False
        assert data["download_urls"]

    def test_task_progress_routes_by_algorithm(self, monkeypatch):
        _register_legacy_task("rgb-task", "rgb_fertilization")
        called = {}

        def fake_rgb(task_id):
            called["rgb"] = task_id
            return _ok({"data": {"task_id": task_id, "status": "running", "pct": 44, "msg": "running"}})

        monkeypatch.setattr("app.services.algorithm_service.algorithm_client.get_rgb_progress", fake_rgb)
        resp = client.get("/api/algorithms/tasks/rgb/rgb-task")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert called == {"rgb": "rgb-task"}
        assert data["algorithm"] == "rgb-fertilizer"
        assert data["status"] == "running"
        assert data["pct"] == 44

    def test_unknown_algorithm_returns_400(self):
        resp = client.get("/api/algorithms/tasks/unknown/task-1")
        assert resp.status_code == 400
        assert "unknown algorithm" in resp.text

    def test_downstream_unavailable_returns_unified_error(self, monkeypatch):
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.start_rgb_fertilizer",
            lambda payload: _down(),
        )
        resp = client.post("/api/algorithms/rgb-fertilizer", json={"Ns": 100})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "error"
        assert data["real_algorithm_connected"] is False
        assert "unavailable" in data["message"]

    def test_remote_sensing_progress_unfinished_numeric_false(self, monkeypatch):
        _register_legacy_task("uav-task", "uav-multispectral-fertilizer")
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.get_uav_progress",
            lambda task_id: _ok({"data": {"task_id": task_id, "status": "running", "pct": 55, "msg": "处理中"}}),
        )
        resp = client.get("/api/algorithms/tasks/uav/uav-task")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["numeric_result_allowed"] is False
        assert data["risk_tags"]
        assert data["warnings"]

    def test_rgb_finished_result_returns_download_url_not_amount_text(self, monkeypatch):
        _register_legacy_task("task_rgb_1", "rgb_fertilization")
        monkeypatch.setattr(
            "app.services.algorithm_service.algorithm_client.get_rgb_progress",
            lambda task_id: _ok(
                {
                    "data": {
                        "task_id": task_id,
                        "status": "finished",
                        "pct": 100,
                        "result": {"download": {"download_url": "/api/download-zip/task_rgb_1"}},
                    }
                }
            ),
        )
        resp = client.get("/api/algorithms/tasks/rgb/task_rgb_1/result")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["status"] == "finished"
        assert data["download_urls"]
        assert data["numeric_result_allowed"] is False
        assert "kg/亩" not in _combined_text(
            {
                "message": data["message"],
                "warnings": data["warnings"],
                "blocked_actions": data["blocked_actions"],
            }
        )

    def test_legacy_fertilizer_plan_stays_safe(self):
        resp = client.post(
            "/api/algorithms/fertilizer-plan",
            json={"region": "江苏南京", "growth_stage": "分蘖期", "ndvi_value": 0.56},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["algorithm"] == "fertilizer-plan"
        assert data["status"] == "deprecated"
        assert data["real_algorithm_connected"] is False
        assert data["numeric_result_allowed"] is False
        assert "remote_sensing_not_direct_prescription" in data["risk_tags"]
        assert "换算" in _combined_text(data)
