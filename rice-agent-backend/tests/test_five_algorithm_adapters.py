from __future__ import annotations
from fastapi import HTTPException

import json
from types import SimpleNamespace

import pytest

from app.adapters import algorithm_registry_store
from app.adapters.algorithm_adapters import (
    CANONICAL_ALGORITHM_KEYS,
    CultivationAdapter,
    MultispectralFertilizationAdapter,
    PhenologyAdapter,
    RgbFertilizationAdapter,
    SatelliteFertilizationAdapter,
    _collect_artifacts,
    algorithm_adapter_registry,
)
from app.core.config import settings
from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from app.services import (
    algorithm_execution_service,
    algorithm_metadata_registry_service,
    algorithm_registry_service,
    algorithm_runtime_identity_service,
)
from app.services.auth_context_service import CurrentUserContext


PHENOLOGY_VALID = {
    "weather": {"dates": ["2026-06-01"], "tmax": [30], "tmin": [20]},
    "dates": {"sowing_date": "2026-06-01"},
    "variety_params": {"params": [1.0] * 11},
}

CULTIVATION_VALID = {
    "location": "江苏南京",
    "plantingVariety": "南粳46",
    "targetYield": 650,
    "actualSowingDate": "2026-05-20",
    "varietyParams": {"SP": 75, "GR": 35, "ER": 40, "GW": 25},
}


@pytest.fixture()
def registry_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "algorithm_registry_services_path", str(tmp_path / "services.json"))
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(tmp_path / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(tmp_path / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(tmp_path / "files.json"))
    monkeypatch.setattr(settings, "algorithm_runtime_identity_manifest_path", "")
    monkeypatch.setattr(settings, "algorithm_runtime_repository_path", "")
    return tmp_path


@pytest.fixture()
def platform_user():
    return CurrentUserContext(
        user_id="platform-test",
        org_id="org-test",
        role="platform_admin",
        is_platform_admin=True,
        source="test_default",
    )


def _manifest(*_args, **_kwargs):
    return {"ok": True, "raw": {"algorithm_id": "native", "version": "0.1.0"}}


def test_registry_contains_exactly_five_canonical_business_keys():
    response = algorithm_metadata_registry_service.list_algorithms(include_all=True)
    assert {item.algorithm_key for item in response.items} == set(CANONICAL_ALGORITHM_KEYS)
    assert response.total == 5
    assert len({item.native_algorithm_id for item in response.items}) == 5


@pytest.mark.parametrize(
    "adapter_type",
    [RgbFertilizationAdapter, MultispectralFertilizationAdapter, SatelliteFertilizationAdapter],
)
def test_v1_common_parser_consumes_result_artifact_warning_and_provenance(adapter_type):
    envelope = {
        "tool_contract_version": "1",
        "status": "SUCCEEDED",
        "summary": {"short_summary": "canonical"},
        "metrics": {"pixels": 12},
        "warnings": [{"warning_code": "LIMITED", "message": "需人工复核"}],
        "artifacts": [{
            "artifact_type": "PRESCRIPTION_GEOTIFF", "role": "PRIMARY_RESULT",
            "name": "rx.tif", "mime_type": "image/tiff", "reference": "/download/rx.tif",
            "checksum": "sha256:test", "size_bytes": 10, "validity": "VALID",
        }],
        "provenance": {"algorithm_commit": "abc123"},
        "scientific_context": {"implementation_status": "IMPLEMENTED"},
        "domain_result": {"statistics": {"mean_rate_kg_per_mu": 12.5}},
    }
    result = adapter_type().map_success(envelope, external_task_id="spatial-v1")
    assert result.tool_contract_version == "1"
    assert result.provenance["algorithm_commit"] == "abc123"
    assert result.artifacts[0]["artifact_type"] == "PRESCRIPTION_GEOTIFF"
    assert result.artifacts[0]["artifact_role"] == "PRIMARY_RESULT"
    assert "需人工复核" in result.warnings


def test_v1_common_error_parser_preserves_retry_semantics():
    result = RgbFertilizationAdapter().map_client_error({
        "ok": False,
        "raw": {
            "tool_contract_version": "1",
            "error": {
                "category": "TEMP_STORAGE_INSUFFICIENT", "code": "TEMP_TASK_BUDGET_TOO_LOW",
                "message": "temp cap too low", "retryable": False,
                "retry_after_resource_change": True, "detail": {"required": 10},
            },
        },
    })
    assert result.status == "failed"
    assert result.error["category"] == "TEMP_STORAGE_INSUFFICIENT"
    assert result.error["retryable"] is False
    assert result.error["retry_after_resource_change"] is True


def test_common_adapter_cancel_uses_manifest_route(monkeypatch):
    adapter = RgbFertilizationAdapter()
    monkeypatch.setattr(adapter, "_manifest", lambda: {
        "tool_contract_version": "1",
        "execution": {"canonical_routes": {"cancel": "POST /api/tasks/{task_id}/cancel"}},
    })
    calls = []
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda method, base, path, *_args, **_kwargs: calls.append((method, path)) or {
            "ok": True, "raw": {"code": 200, "data": {"task_id": "t1", "cancel_requested": True, "cancelled": True}}
        },
    )
    result = adapter.cancel("t1")
    assert result.status == "cancelled"
    assert calls == [("POST", "/api/tasks/t1/cancel")]


def test_phenology_v1_result_keeps_common_metadata_without_confidence():
    result = PhenologyAdapter().map_success({
        "tool_contract_version": "1",
        "status": "SUCCEEDED",
        "summary": {"short_summary": "预测完成"},
        "warnings": [{"warning_code": "LIMITED", "message": "仅单站点验证"}],
        "artifacts": [],
        "provenance": {"algorithm_commit": "phenology-commit"},
        "scientific_context": {"implementation_status": "EXTERNAL_BLACK_BOX_TOOL"},
        "domain_result": {
            "phenology_dates": {"sowing": "2000-06-06", "maturity": "2000-10-20"},
            "elapsed_ms": 12,
        },
    }, external_task_id="phenology-task")

    assert result.tool_contract_version == "1"
    assert result.external_task_id == "phenology-task"
    assert result.summary["phenology_dates"]["maturity"] == "2000-10-20"
    assert result.provenance["algorithm_commit"] == "phenology-commit"
    assert result.confidence is None
    assert result.warnings == ["仅单站点验证"]


@pytest.mark.parametrize(
    ("downstream_status", "expected_status"),
    [("running", "running"), ("cancelled", "cancelled")],
)
def test_agent_cancel_forwards_to_existing_adapter_and_tracks_acknowledgement(
    registry_tmp,
    platform_user,
    monkeypatch,
    downstream_status,
    expected_status,
):
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb_fertilization",
        algorithm_key="rgb_fertilization",
        native_algorithm_id="rgb_fertilizer",
        algorithm_version="1.0.0",
        downstream_task_id="rgb-downstream-1",
        status="running",
        pct=25,
        message="running",
        source_module="test",
        created_by=platform_user.user_id,
        org_id=platform_user.org_id,
        input_snapshot={},
        integration_status="ACTIVE",
    )
    calls = []
    monkeypatch.setattr(
        algorithm_adapter_registry,
        "get",
        lambda _key: SimpleNamespace(
            cancel=lambda external_id: calls.append(external_id) or SimpleNamespace(
                status=downstream_status,
                error=None,
                raw_response={"cancel_requested": True},
                tool_contract_version="1",
            )
        ),
    )

    envelope = algorithm_execution_service.cancel_task(task.task_id, current_user=platform_user)

    assert calls == ["rgb-downstream-1"]
    assert envelope.status == expected_status
    assert envelope.raw_response["cancel_requested"] is True


@pytest.mark.parametrize(
    ("algorithm_key", "adapter_type"),
    [
        ("cultivation", CultivationAdapter),
        ("phenology", PhenologyAdapter),
        ("rgb_fertilization", RgbFertilizationAdapter),
        ("multispectral_fertilization", MultispectralFertilizationAdapter),
        ("satellite_fertilization", SatelliteFertilizationAdapter),
    ],
)
def test_five_adapters_are_constructible(algorithm_key, adapter_type):
    assert isinstance(algorithm_adapter_registry.get(algorithm_key), adapter_type)


@pytest.mark.parametrize(
    ("legacy_key", "canonical_key"),
    [
        ("rice_cultivation_plan", "cultivation"),
        ("rice_phenology_prediction", "phenology"),
        ("rgb_fertilizer_prescription", "rgb_fertilization"),
        ("uav_multispectral_fertilizer_prescription", "multispectral_fertilization"),
        ("satellite_fertilizer_prescription", "satellite_fertilization"),
    ],
)
def test_legacy_keys_resolve_without_duplicate_registration(legacy_key, canonical_key):
    assert algorithm_adapter_registry.get(legacy_key).algorithm_key == canonical_key
    assert algorithm_metadata_registry_service.get_algorithm(legacy_key, include_all=True).algorithm_key == canonical_key


def test_rgb_active_adapter_requires_traceable_asset_and_calls_downstream(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.post_multipart",
        lambda *_args, **_kwargs: {"ok": True, "raw": {"code": 200, "data": {"task_id": "rgb-1"}}},
    )
    rgb = RgbFertilizationAdapter().submit({
        "_upload_files": {"image": {"content": b"x"}},
        "_asset_metadata": {
            "asset_type": "UAV_RGB_ORTHOMOSAIC",
            "provenance_status": "PARTIALLY_CONFIRMED",
            "source_origin_status": "UNRESOLVED",
            "modality_confirmed": True,
            "multispectral_composite": False,
        },
    })
    assert rgb.status == "queued"
    assert rgb.external_task_id == "rgb-1"


def test_rgb_partial_provenance_requires_confirmed_modality(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.post_multipart",
        lambda *_args, **_kwargs: pytest.fail("unconfirmed modality must not reach RGB"),
    )
    result = RgbFertilizationAdapter().submit({
        "_upload_files": {"image": {"content": b"x"}},
        "_asset_metadata": {
            "asset_type": "UAV_RGB_ORTHOMOSAIC",
            "provenance_status": "PARTIALLY_CONFIRMED",
            "source_origin_status": "UNRESOLVED",
            "modality_confirmed": False,
            "multispectral_composite": False,
        },
    })
    assert result.status == "input_incomplete"
    assert "modality_confirmed=true" in result.error["message"]


def test_rgb_success_exposes_area_definition_and_product_rate_units(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "data": {
                    "status": "success",
                    "result": {
                        "stats": {
                            "level_rates": [650.9024, 674.4279, 697.9535],
                            "mean_f": 674.989,
                            "average_rate_kg_per_mu": 44.9992666667,
                            "rate_basis": "fertilizer_product_mass_per_area",
                            "nutrient_or_product": "PRODUCT",
                            "unit": "kg/ha",
                            "conversion_source": "1 ha = 15 Chinese mu",
                            "raster_footprint_area_ha": 65.2322304356,
                            "valid_pixel_area_ha": 51.9674774100,
                            "requested_aoi_area_ha": None,
                            "processed_area_ha": 46.5793411292,
                            "prescription_area_ha": 46.5793411292,
                            "algorithm_reported_area_ha": 46.5793411292,
                            "area_definition": "AUTO_RGB_EXG_VALID_PRESCRIPTION_PIXELS_ON_OUTPUT_GRID_NO_SUBMITTED_AOI",
                            "area_consistency_status": "EXPLAINED_SUBSET",
                            "scientific_validation_status": "LIMITED",
                        }
                    },
                }
            },
        },
    )
    result = RgbFertilizationAdapter().poll("rgb-area-1")
    assert result.status == "success"
    assert result.summary["area"] == pytest.approx(46.5793411292)
    assert result.summary["area_consistency_status"] == "EXPLAINED_SUBSET"
    assert result.summary["requested_aoi_area_ha"] is None
    assert result.summary["nutrient_or_product"] == "PRODUCT"
    assert result.summary["average_rate"] == pytest.approx(44.9992666667)
    assert result.summary["average_rate_kg_per_ha"] == pytest.approx(674.989)
    assert result.summary["unit"] == "kg/mu"
    assert result.summary["average_rate_kg_per_mu"] == pytest.approx(44.9992666667)
    assert result.warnings == ["scientific_validation_status:LIMITED"]


def test_cultivation_submit_poll_result_and_artifact_mapping(monkeypatch):
    requests = []

    def request_json(method, base_url, path, payload=None):
        requests.append((method, path, payload))
        if path == "/api/full-plan/pdf/save":
            return {"ok": True, "raw": {"code": 200, "data": {"task_id": "cult-1"}, "msg": "queued"}}
        if path == "/api/progress/cult-1":
            return {
                "ok": True,
                "raw": {
                    "code": 200,
                    "data": {
                        "task_id": "cult-1",
                        "status": "SUCCESS",
                        "progress": 100,
                        "report_id": "report-1",
                    },
                    "msg": "done",
                },
            }
        if path == "/api/download/json/report-1":
            return {
                "ok": True,
                "raw": {
                    "plan": {
                        "summary": {"target_yield": 650},
                        "warnings": ["scientific validation not reassessed"],
                        "environment_metrics": {"weather_source": "input"},
                        "diagnostics": {"yield_risk": "LOW"},
                    }
                },
            }
        raise AssertionError(f"unexpected request: {method} {path}")

    monkeypatch.setattr(settings, "cultivation_algorithm_enabled", True)
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.request_json", request_json)
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)

    submitted = CultivationAdapter().submit(CULTIVATION_VALID)
    assert submitted.status == "queued"
    assert submitted.external_task_id == "cult-1"
    assert requests[0][1] == "/api/full-plan/pdf/save"
    assert requests[0][2] == CULTIVATION_VALID

    finished = CultivationAdapter().poll("cult-1")
    assert finished.status == "success"
    assert finished.summary["target_yield"] == 650
    assert finished.metrics["diagnostics"]["yield_risk"] == "LOW"
    assert {item["artifact_type"] for item in finished.artifacts} == {"result_json", "report_pdf"}


@pytest.mark.parametrize(
    ("native_code", "expected"),
    [("PARAM_INVALID", "input_incomplete"), ("WEATHER_ERROR", "external_dependency_unavailable")],
)
def test_cultivation_structured_failure_mapping(monkeypatch, native_code, expected):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "code": 200,
                "data": {"status": "FAILED", "error_code": native_code, "error": "structured failure"},
            },
        },
    )
    result = CultivationAdapter().poll("cult-failed")
    assert result.status == expected
    assert result.error["native_code"] == native_code


def test_phenology_request_and_response_mapping(monkeypatch):
    # Unit mapping test only; real source preflight is covered by the governed runtime.
    monkeypatch.setattr(PhenologyAdapter, 'runtime_preflight', lambda self: ({}, None))
    captured = {}

    def request_json(method, base_url, path, payload=None):
        captured.update({"method": method, "path": path, "payload": payload})
        return {
            "ok": True,
            "raw": {
                "code": 200,
                "data": {
                    "phenology_dates": {"sowing": "2026-06-01", "maturity": "2026-09-20"},
                    "elapsed_ms": 80,
                    "warnings": [],
                    "validation_status": "PROVIDER_OWNED",
                },
                "msg": "ok",
            },
        }

    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.request_json", request_json)
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    result = PhenologyAdapter().execute(PHENOLOGY_VALID)
    assert result.status == "success"
    assert captured["path"] == "/api/predict"
    assert captured["payload"] == PHENOLOGY_VALID
    assert result.summary["phenology_dates"]["maturity"] == "2026-09-20"
    assert result.raw_response["code"] == 200


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {
            "weather": {"dates": ["2026-06-01"], "tmax": [30, 31], "tmin": [20]},
            "dates": {"sowing_date": "2026-06-01"},
            "variety_params": {"params": [1.0] * 11},
        },
    ],
)
def test_phenology_missing_or_invalid_weather_is_input_incomplete(payload):
    result = PhenologyAdapter().execute(payload)
    assert result.status == "input_incomplete"


@pytest.mark.parametrize("error_type", ["timeout", "service_unavailable"])
def test_phenology_transport_failure_maps_to_service_unavailable(monkeypatch, error_type):
    monkeypatch.setattr(PhenologyAdapter, 'runtime_preflight', lambda self: ({}, None))
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": False,
            "raw": None,
            "error_type": error_type,
            "message": "provider unavailable",
        },
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    result = PhenologyAdapter().execute(PHENOLOGY_VALID)
    assert result.status == "service_unavailable"
    assert "provider unavailable" in result.error["message"]


def test_upstream_gateway_unavailable_maps_to_service_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "cultivation_algorithm_enabled", True)
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": False,
            "status_code": 502,
            "raw": {"message": "bad gateway"},
            "error_type": "http_error",
            "message": "downstream returned HTTP 502",
        },
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    result = CultivationAdapter().submit(CULTIVATION_VALID)
    assert result.status == "service_unavailable"
    assert result.error["technical_error"] == "http_error"


def test_multispectral_submit_poll_and_artifact_mapping(monkeypatch):
    upload = {
        "_upload_files": {
            "image": {"filename": "one.tif", "content": b"tif", "content_type": "image/tiff"}
        },
        "_asset_metadata": {
            "band_mapping_status": "VERIFIED",
            "band_info": ["Red", "Green", "Blue", "NIR", "Rededge"],
        },
    }
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.post_multipart",
        lambda *_args, **_kwargs: {"ok": True, "raw": {"code": 200, "data": {"task_id": "uav-1"}, "msg": "queued"}},
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    submitted = MultispectralFertilizationAdapter().submit(upload)
    assert submitted.status == "queued"
    assert submitted.external_task_id == "uav-1"

    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "status": "finished",
                "result": {
                    "stats": {
                        "level_rates": [9.5, 10.0, 10.7],
                        "total_area_ha": 0.09,
                        "dose_control": {
                            "actual_execution": {
                                "mean_kg_per_mu": 10.0,
                                "level_rates_kg_per_mu": [9.5, 10.0, 10.7],
                            }
                        },
                        "execution_units": {"ui": "kg_product_per_mu"},
                        "dji_machine_export": {
                            "display_unit": "kg/mu",
                            "rate_semantics": "fertilizer_product",
                            "dji_import_mode": "AGRAS_MICROSD_THIRD_PARTY_PRESCRIPTION",
                        },
                    },
                    "outputs": {
                        "prescription": "rice_prescription_ms.tif",
                        "nitrogen": "rice_n_req_ms.tif",
                        "preview": "preview.png",
                        "report": "analysis_report_ms.pdf",
                        "bundle": "project_all.zip",
                        "metadata": "metadata.json",
                    },
                },
            },
        },
    )
    finished = MultispectralFertilizationAdapter().poll("uav-1")
    assert finished.status == "success"
    assert {item["artifact_type"] for item in finished.artifacts} >= {
        "prescription_geotiff",
        "nitrogen_requirement_geotiff",
        "preview_png",
        "report_pdf",
        "result_zip",
        "metadata",
    }
    assert finished.summary["average_rate_kg_per_mu"] == 10.0
    assert finished.summary["fertilization_levels_kg_per_mu"] == [9.5, 10.0, 10.7]
    assert finished.summary["unit"] == "kg/mu"
    assert finished.summary["rate_semantics"] == "fertilizer_product"


def test_artifact_mapping_does_not_register_provider_local_absolute_paths(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "code": 200,
                "data": {
                    "status": "finished",
                    "result": {
                        "local_abs": r"E:\\provider\\outputs\\prescription.tif",
                        "public_url": "/_out/prescription.tif",
                        "download_url": "/api/download-zip/task-1",
                    },
                },
            },
        },
    )
    finished = MultispectralFertilizationAdapter().poll("uav-1")
    references = {item["source_reference"] for item in finished.artifacts}
    assert r"E:\\provider\\outputs\\prescription.tif" not in references
    assert {item["artifact_type"] for item in finished.artifacts} == {
        "prescription_geotiff",
        "result_zip",
    }


def test_machine_artifact_contract_registers_sidecars_checksums_without_local_path_leak(tmp_path):
    machine_tif = tmp_path / "rice_prescription_rgb_dji.tif"
    machine_tif.write_bytes(b"machine-tif")
    machine_tif.with_suffix(".tfw").write_text("1\n0\n0\n-1\n0\n0\n", encoding="ascii")
    machine_tif.with_suffix(".prj").write_text("EPSG:4326", encoding="ascii")
    machine_zip = tmp_path / "prescription_machine.zip"
    machine_zip.write_bytes(b"machine-zip")
    raw = {
        "dji_machine_tif": str(machine_tif),
        "dji_machine_zip": str(machine_zip),
        "public_machine_tif": "/api/download/rice_prescription_rgb_dji.tif",
        "stats": {
            "prescription_unit": "kg/mu",
            "rate_semantics": "fertilizer_product",
            "dji_package_layout": "DJI/RX/<basename>.tif|tfw|prj",
            "dji_machine_tiff": {"unit": "kg/mu", "crs": "EPSG:4326", "nodata": -9999.0},
        },
    }
    artifacts = _collect_artifacts(raw)
    roles = {item["artifact_role"]: item for item in artifacts}
    assert roles["machine_execution"]["checksum_sha256"]
    assert roles["machine_execution"]["public_download_path"] == "/api/download/rice_prescription_rgb_dji.tif"
    assert roles["machine_execution"]["unit"] == "kg/mu"
    assert roles["machine_execution"]["crs"] == "EPSG:4326"
    assert roles["machine_execution"]["nodata"] == -9999.0
    assert roles["machine_delivery_bundle"]["checksum_sha256"]
    assert {item["artifact_type"] for item in artifacts} >= {
        "machine_prescription_geotiff",
        "machine_world_file",
        "machine_projection_file",
        "dji_prescription_package",
    }
    serialized = json.dumps(artifacts)
    assert str(tmp_path) not in serialized


def test_multispectral_invalid_aoi_mapping(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.post_multipart",
        lambda *_args, **_kwargs: {
            "ok": False,
            "status_code": 400,
            "raw": {"code": "AOI_OUTSIDE_RASTER", "message": "no intersection"},
            "error_type": "http_error",
            "message": "no intersection",
        },
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    request = {
        "_upload_files": {"image": {"filename": "one.tif", "content": b"tif"}},
        "_asset_metadata": {
            "band_mapping_status": "VERIFIED",
            "band_info": ["Red", "Green", "Blue", "NIR", "Rededge"],
        },
    }
    assert MultispectralFertilizationAdapter().submit(request).status == "invalid_geometry"


def test_local_service_artifact_url_does_not_expose_host(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "code": 200,
                "data": {
                    "status": "success",
                    "result": {
                        "download_url": "http://127.0.0.1:18255/api/download/task/prescription.tif"
                    },
                },
            },
        },
    )
    finished = MultispectralFertilizationAdapter().poll("task")
    serialized = str(finished.artifacts)
    assert "127.0.0.1" not in serialized
    assert "/api/download/task/prescription.tif" in serialized


def test_satellite_local_upload_request_and_response_mapping(monkeypatch):
    captured = {}

    def post_multipart(base_url, path, payload, file_aliases=None, **kwargs):
        captured.update({"path": path, "payload": payload, **kwargs})
        return {
            "ok": True,
            "raw": {
                "message": "ok",
                "statistics": {
                    "avg_fertilizer_per_mu": 8.2,
                    "prescription_unit": "kg/mu",
                    "rate_semantics": "fertilizer_product",
                    "machine_tiff_nodata": -9999.0,
                },
                "recommendation_summary": {"recommended_product_kg_mu": 8.2},
                "prescription_semantics": {
                    "prescription_unit": "kg/mu",
                    "rate_semantics": "fertilizer_product",
                    "dji_package_layout": "DJI/RX/<basename>.tif|tfw|prj",
                },
                "mode": "quantitative",
                "mode_decision": {"confidence": 0.8},
                "quality_trace": {"valid_pixel_ratio": 0.92},
                "download_assets": {"execution": "prescription.tif", "preview": "preview.png", "package": "result.zip"},
            },
        }

    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.post_multipart", post_multipart)
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    payload = {
        "source_mode": "uploaded_asset",
        "_upload_files": {"file": {"filename": "scene.tif", "content": b"sat", "content_type": "image/tiff"}},
    }
    result = SatelliteFertilizationAdapter().execute(payload)
    assert result.status == "success"
    assert captured["path"] == "/api/gen-rx-from-upload"
    assert captured["read_timeout_seconds"] == settings.satellite_algorithm_read_timeout_seconds
    assert result.source_mode == "uploaded_asset"
    assert result.summary["scene_id"] == "UNKNOWN"
    assert result.confidence == 0.8
    artifact_by_role = {item["artifact_role"]: item for item in result.artifacts}
    assert artifact_by_role["machine_execution"]["artifact_type"] == "machine_prescription_geotiff"
    assert artifact_by_role["machine_execution"]["unit"] == "kg/mu"
    assert artifact_by_role["machine_execution"]["rate_semantics"] == "fertilizer_product"
    assert artifact_by_role["machine_execution"]["nodata"] == -9999.0
    assert artifact_by_role["visual_preview"]["artifact_type"] == "preview_png"
    assert artifact_by_role["machine_delivery_bundle"]["artifact_type"] == "dji_prescription_package"
    assert artifact_by_role["machine_delivery_bundle"]["dji_package_layout"] == "DJI/RX/<basename>.tif|tfw|prj"


@pytest.mark.parametrize(
    ("native_code", "expected"),
    [
        ("STAC_SCENE_NOT_FOUND", "not_applicable"),
        ("STAC_TIMEOUT", "external_dependency_unavailable"),
        ("STAC_AUTH_FAILED", "external_dependency_unavailable"),
        ("STAC_UPSTREAM_FAILED", "external_dependency_unavailable"),
        ("STAC_NETWORK_ERROR", "external_dependency_unavailable"),
        ("SATELLITE_DATA_SOURCE_UNAVAILABLE", "external_dependency_unavailable"),
        ("SATELLITE_ASSET_UNAVAILABLE", "external_dependency_unavailable"),
        ("SATELLITE_DOWNLOAD_FAILED", "external_dependency_unavailable"),
        ("SATELLITE_CACHE_INVALID", "external_dependency_unavailable"),
        ("SATELLITE_INPUT_INVALID", "input_incomplete"),
        ("SATELLITE_ALGORITHM_FAILED", "failed"),
    ],
)
def test_satellite_auto_stac_error_mapping(monkeypatch, native_code, expected):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "status_code": 200,
            "raw": {"code": native_code, "message": native_code},
        },
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    result = SatelliteFertilizationAdapter().execute(
        {"source_mode": "auto_stac", "aoi_geojson": {"type": "Polygon"}, "date_start": "2026-05-01", "date_end": "2026-05-07"}
    )
    assert result.status == expected
    assert result.source_mode == "auto_stac"


def test_satellite_auto_stac_success_preserves_source_mode_and_entrypoint(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "recommendation_summary": {"recommended_product_kg_mu": 10.0},
                "statistics": {"mean_rate_kg_per_mu": 10.0},
                "prescription_semantics": {"prescription_unit": "kg/mu"},
                "download_assets": {},
            },
        },
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    result = SatelliteFertilizationAdapter().execute(
        {"source_mode": "auto_stac", "aoi_geojson": {"type": "Polygon"}, "date_start": "2026-05-01", "date_end": "2026-05-07"}
    )
    assert result.status == "success"
    assert result.source_mode == "auto_stac"
    assert result.entrypoint_used == "POST /api/gen-rx-from-auto"
    assert result.summary["source_mode"] == "auto_stac"
    assert result.summary["entrypoint_used"] == "POST /api/gen-rx-from-auto"


def test_runtime_identity_records_required_fields(registry_tmp, monkeypatch):
    snapshot = registry_tmp / "runtime_identity.json"
    snapshot.write_text(
        json.dumps(
            {
                "algorithm_repository_head": "abc123",
                "algorithm_worktree_dirty": True,
                "algorithms": {"phenology": {"key_source_file_sha256": {"main.py": "deadbeef"}}},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "algorithm_runtime_identity_manifest_path", str(snapshot))
    identity = algorithm_runtime_identity_service.capture_runtime_identity(
        algorithm_key="phenology",
        native_algorithm_id="rice-phenology",
        algorithm_version="0.1.0",
        adapter_version="adapter-test",
        runtime_manifest={"algorithm_id": "rice-phenology", "version": "0.1.0"},
    )
    assert identity["handoff_commit"] == "65557dcaffb86ed1596af77954f4318029c200e6"
    assert identity["delivery_manifest_sha256"]
    assert identity["algorithm_repository_head"] == "abc123"
    assert identity["algorithm_worktree_dirty"] is True
    assert identity["key_source_file_sha256"] == {"main.py": "deadbeef"}
    assert identity["runtime_manifest_sha256"] != "UNRESOLVED"
    assert identity["captured_at"]


def test_runtime_identity_prefers_actual_service_source_manifest(registry_tmp, monkeypatch):
    snapshot = registry_tmp / "runtime_identity.json"
    snapshot.write_text(
        json.dumps(
            {
                "algorithm_repository_head": "configured-old-head",
                "algorithm_worktree_dirty": True,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "algorithm_runtime_identity_manifest_path", str(snapshot))

    identity = algorithm_runtime_identity_service.capture_runtime_identity(
        algorithm_key="satellite_fertilization",
        native_algorithm_id="satellite_fertilizer",
        algorithm_version="0.1.0",
        adapter_version="adapter-test",
        runtime_manifest={
            "code": 200,
            "data": {
                "id": "satellite_fertilizer",
                "version": "0.1.0",
                "source_repo": "https://github.com/faymjan/rice-algorithms",
                "source_commit": "a77ad66c1cd6f4444b5e83a77aa73fff552a5741",
                "source_branch": "main",
                "source_worktree_dirty": False,
                "entrypoint": "satellite_fertilizer/web_app.py",
                "entrypoint_sha256": "entrypoint-sha",
                "contract_version": "fertilizer-dose-control/1.0",
                "manifest_contract_sha256": "manifest-contract-sha",
                "machine_rate_unit": "kg/mu",
                "rate_semantics": "fertilizer_product",
                "dose_control_modes": ["AUTO", "USER_RANGE"],
                "process_cwd": "E:/A-PL/rice-algorithms/satellite_fertilizer",
                "process_id": 1234,
            },
            "msg": "ok",
        },
    )

    assert identity["algorithm_repository_head"] == "a77ad66c1cd6f4444b5e83a77aa73fff552a5741"
    assert identity["algorithm_worktree_dirty"] is False
    assert identity["runtime_source_repo"] == "https://github.com/faymjan/rice-algorithms"
    assert identity["runtime_source_branch"] == "main"
    assert identity["runtime_entrypoint"] == "satellite_fertilizer/web_app.py"
    assert identity["runtime_entrypoint_sha256"] == "entrypoint-sha"
    assert identity["runtime_contract_version"] == "fertilizer-dose-control/1.0"
    assert identity["runtime_manifest_contract_sha256"] == "manifest-contract-sha"
    assert identity["runtime_machine_rate_unit"] == "kg/mu"
    assert identity["runtime_rate_semantics"] == "fertilizer_product"
    assert identity["runtime_dose_control_modes"] == ["AUTO", "USER_RANGE"]
    assert identity["runtime_process_id"] == 1234


def test_cultivation_runtime_identity_uses_frozen_activation_checkpoint(registry_tmp):
    identity = algorithm_runtime_identity_service.capture_runtime_identity(
        algorithm_key="cultivation",
        native_algorithm_id="cultivation_algorithm",
        algorithm_version="0.1.0",
        adapter_version="adapter-test",
        runtime_manifest={"algorithm_id": "cultivation_algorithm", "version": "0.1.0"},
    )
    assert identity["handoff_commit"] == "97f62999afd2cc119bb3f58fe873369bba560e26"
    assert identity["cultivation_checkpoint"] == identity["handoff_commit"]
    assert identity["cultivation_source_checkpoint"] == "a2027d62a994bab5c5199102cf3508ced6ba38ca"
    assert identity["cultivation_relevant_files_frozen"] is True


def test_rgb_runtime_identity_uses_frozen_activation_checkpoint(registry_tmp):
    identity = algorithm_runtime_identity_service.capture_runtime_identity(
        algorithm_key="rgb_fertilization",
        native_algorithm_id="rgb_fertilizer",
        algorithm_version="0.1.0",
        adapter_version="rice-agent-five-adapters/1.1.0",
    )
    assert identity["handoff_commit"] == "339a6d17d6e96674723e10c4972477d3e3b769c4"
    assert identity["rgb_source_checkpoint"] == "5f027395db1c76fe0bff0834a23e1d437e3f7581"
    assert identity["rgb_relevant_files_frozen"] is True
    assert identity["delivery_manifest_sha256"] == "0a276932ae487d1842d6bcd84541a341c57c9ee7cc1c37cf76e3219641f7f76f"
    assert identity["runtime_manifest_sha256"] == "7cc9a7ca274539477002c33eb449fd5b460ef4c5ae4f06c7eaccc6039f7f7a74"


def test_rgb_rejects_multispectral_asset_even_with_an_image(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.post_multipart",
        lambda *_args, **_kwargs: pytest.fail("M3M asset was silently sent to RGB"),
    )
    result = RgbFertilizationAdapter().submit({
        "_upload_files": {"image": {"content": b"m3m"}},
        "_asset_metadata": {
            "asset_type": "UAV_MULTISPECTRAL_ORTHOMOSAIC",
            "provenance_status": "CONFIRMED",
            "multispectral_composite": True,
        },
    })
    assert result.status == "input_incomplete"
    assert "UAV_RGB_ORTHOMOSAIC" in result.error["message"]


def test_rgb_corrupt_raster_failure_is_structured_without_internal_path(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "code": 200,
                "data": {
                    "status": "error",
                    "error": "internal-storage/corrupt.tif not recognized as a supported file format.",
                },
                "msg": "processing",
            },
        },
    )
    result = RgbFertilizationAdapter().poll("rgb-corrupt-1")
    assert result.status == "invalid_file"
    assert result.error == {
        "code": "invalid_file",
        "native_code": "IMAGE_DATA_INVALID",
        "message": "uploaded image is corrupt or not a supported raster file",
    }
    assert "internal-storage" not in result.error["message"]


def test_legacy_registered_band_info_cannot_authorize_multispectral_dispatch(
    registry_tmp, platform_user, monkeypatch,
):
    from app.db.session import configure_database_for_tests
    configure_database_for_tests('sqlite:///' + str(registry_tmp / 'authority.db'))
    image = registry_tmp / 'unconfirmed.tif'
    image.write_bytes(b'unconfirmed test input')
    asset = SimpleNamespace(asset_id='asset-ms-1', org_id='org-test', farm_id='farm-1',
        field_id='field-1', season_id='season-1', asset_name='unconfirmed.tif', file_type='geotiff',
        storage_path=str(image), boundary_path=None, file_hash='unverified', file_size=22,
        crs=None, band_info={'R': 1, 'G': 2, 'RE': 3, 'NIR': 4, 'status': 'VERIFIED'},
        capture_date='2026-08-01', sensor_type='multispectral_uav')
    monkeypatch.setattr('app.services.algorithm_execution_service.imagery_service.get_asset', lambda _: asset)
    monkeypatch.setattr('app.adapters.algorithm_adapters.algorithm_client.post_multipart',
        lambda *a, **k: pytest.fail('unconfirmed band_info must never reach native transport'))
    with pytest.raises(HTTPException) as error:
        algorithm_execution_service.create_and_dispatch_task(UnifiedAlgorithmTaskRequest(
            algorithm_key='multispectral_fertilization', farm_id='farm-1', field_id='field-1',
            season_id='season-1', asset_id='asset-ms-1', inputs={'band_order': 'R,G,RE,NIR'}),
            current_user=platform_user)
    assert error.value.detail == 'BAND_MAPPING_AUTHORITY_REQUIRED'
    assert not algorithm_registry_store.load_tasks()['tasks']


def test_phenology_legacy_task_wrapper_requires_governed_submission(
    registry_tmp,
    platform_user,
    monkeypatch,
):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "code": 200,
                "data": {
                    "phenology_dates": {"sowing": "2026-06-01", "maturity": "2026-09-20"},
                    "elapsed_ms": 80,
                    "warnings": [],
                    "validation_status": "PROVIDER_OWNED",
                },
                "msg": "ok",
            },
        },
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    with pytest.raises(HTTPException, match='PHENOLOGY_GOVERNED_SUBMISSION_REQUIRED'):
        algorithm_execution_service.create_and_dispatch_task(
            UnifiedAlgorithmTaskRequest(algorithm_key='phenology', inputs=PHENOLOGY_VALID),
            current_user=platform_user)
    assert not algorithm_registry_store.load_tasks()['tasks']


def test_async_poll_timeout_is_a_single_task_failure(
    registry_tmp,
    platform_user,
    monkeypatch,
):
    task = algorithm_registry_service.create_task(
        algorithm_id="multispectral_fertilization",
        algorithm_key="multispectral_fertilization",
        native_algorithm_id="uav_multispectral_fertilizer",
        algorithm_version="0.1.0",
        downstream_task_id="uav-timeout",
        status="running",
        pct=10,
        message="running",
        source_module="test",
        created_by=platform_user.user_id,
        org_id=platform_user.org_id,
        input_snapshot={},
        integration_status="ACTIVE",
    )
    monkeypatch.setattr(settings, "algorithm_max_poll_seconds", -1)
    envelope = algorithm_execution_service.refresh_task(task.task_id, current_user=platform_user)
    assert envelope.status == "failed"
    assert envelope.error["message"] == "poll_timeout"
    metadata = algorithm_metadata_registry_service.get_algorithm("multispectral_fertilization", include_all=True)
    assert metadata.integration_status == "ACTIVE"


def test_single_algorithm_failure_does_not_change_other_registration(monkeypatch):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {"ok": False, "raw": None, "error_type": "service_unavailable", "message": "down"},
    )
    monkeypatch.setattr("app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest)
    assert PhenologyAdapter().execute(PHENOLOGY_VALID).status == "service_unavailable"
    satellite = algorithm_metadata_registry_service.get_algorithm("satellite_fertilization", include_all=True)
    assert satellite.integration_status == "ACTIVE_LOCAL_UPLOAD"
    assert satellite.enabled_for_real_tasks is True


@pytest.mark.parametrize(
    "native_code",
    [
        "INSUFFICIENT_MEMORY_BUDGET",
        "MEMORY_BUDGET_EXCEEDED",
        "INSUFFICIENT_TEMP_STORAGE",
        "HEAVY_WORKER_UNAVAILABLE",
        "HEAVY_JOB_TERMINATED",
    ],
)
def test_raster_resource_failures_map_to_existing_failed_state(native_code):
    result = RgbFertilizationAdapter().map_client_error(
        {
            "ok": False,
            "status_code": 503,
            "raw": {"code": 200, "data": {"error": f"[{native_code}] internal detail"}},
            "error_type": "http_error",
            "message": "provider failure",
        }
    )

    assert result.status == "failed"
    assert result.error["code"] == "failed"
    assert result.error["native_code"] == native_code
    assert "internal detail" not in result.error["message"]


def test_temp_resource_failure_message_distinguishes_task_cap_from_host_space():
    too_low = RgbFertilizationAdapter().map_client_error(
        {
            "ok": False,
            "status_code": 503,
            "raw": {"data": {"error": "INSUFFICIENT_TEMP_STORAGE[TEMP_TASK_BUDGET_TOO_LOW] required=2147483648 budget=1073741824"}},
            "error_type": "http_error",
            "message": "provider failure",
        }
    )
    assert "2.00 GiB" in too_low.error["message"]
    assert "1.00 GiB" in too_low.error["message"]
    host_low = RgbFertilizationAdapter().map_client_error(
        {
            "ok": False,
            "status_code": 503,
            "raw": {"data": {"error": "INSUFFICIENT_TEMP_STORAGE[HOST_TEMP_STORAGE_INSUFFICIENT]"}},
            "error_type": "http_error",
            "message": "provider failure",
        }
    )
    assert "临时磁盘可用空间不足" in host_low.error["message"]


def test_redis_required_maps_to_heavy_worker_unavailable():
    result = MultispectralFertilizationAdapter().map_client_error(
        {
            "ok": False,
            "status_code": 500,
            "raw": {"message": "[REDIS_REQUIRED] production queue unavailable"},
            "error_type": "http_error",
        }
    )

    assert result.status == "failed"
    assert result.error["native_code"] == "HEAVY_WORKER_UNAVAILABLE"


def test_production_raster_runtime_preflight_is_pinned_and_fail_closed(monkeypatch):
    monkeypatch.setattr(settings, "rice_agent_environment", "production")
    monkeypatch.setattr(
        settings,
        "algorithm_repository_head",
        algorithm_runtime_identity_service.CANONICAL_ALGORITHM_SOURCE_COMMIT,
    )
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {
                "data": {
                    "source_commit": "0" * 40,
                    "source_worktree_dirty": False,
                }
            },
        },
    )

    _manifest_payload, error = RgbFertilizationAdapter().runtime_preflight()

    assert error is not None
    assert error.status == "service_unavailable"
    assert error.error["native_code"] == "ALGORITHM_RUNTIME_IDENTITY_MISMATCH"
    assert "commit mismatch" in error.error["message"]


@pytest.mark.parametrize(
    "algorithm_key",
    ["rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"],
)
def test_canonical_clean_raster_manifest_passes_production_preflight(algorithm_key):
    issue = algorithm_runtime_identity_service.validate_production_runtime_manifest(
        algorithm_key=algorithm_key,
        runtime_manifest={
            "data": {
                "source_commit": algorithm_runtime_identity_service.CANONICAL_ALGORITHM_SOURCE_COMMIT,
                "source_worktree_dirty": False,
            }
        },
        required_source_commit=algorithm_runtime_identity_service.CANONICAL_ALGORITHM_SOURCE_COMMIT,
    )

    assert issue is None
