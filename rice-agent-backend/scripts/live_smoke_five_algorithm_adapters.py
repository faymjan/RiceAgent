"""Run the three enabled adapters against real local algorithm services.

Golden-case paths are accepted only through ``--algorithm-repository`` so the
application never depends on a developer workstation or on fixture paths.
Registry evidence is written to an optional external JSON path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.adapters.algorithm_adapters import algorithm_adapter_registry
from app.core.config import settings
from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from app.services import algorithm_execution_service
from app.services.auth_context_service import CurrentUserContext


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _asset(
    asset_id: str,
    image: Path,
    *,
    sensor_type: str,
    boundary: Path | None = None,
    band_info: dict | None = None,
):
    now = datetime.now(timezone.utc).isoformat()
    return SimpleNamespace(
        asset_id=asset_id,
        farm_id="smoke-farm",
        field_id="smoke-field",
        season_id="smoke-season",
        asset_name=image.name,
        capture_date="UNKNOWN",
        sensor_type=sensor_type,
        file_type="geotiff",
        file_size=image.stat().st_size,
        file_hash=hashlib.sha256(image.read_bytes()).hexdigest(),
        storage_path=str(image),
        boundary_path=str(boundary) if boundary else None,
        crs=None,
        band_info=band_info,
    )


def _terminal(envelope) -> bool:
    return envelope.status in {
        "success",
        "failed",
        "input_incomplete",
        "not_applicable",
        "service_unavailable",
        "external_dependency_unavailable",
        "registered_blocked",
        "cancelled",
    }


def _wait_for_task(task_id: str, user: CurrentUserContext):
    deadline = time.monotonic() + settings.algorithm_max_poll_seconds
    envelope = algorithm_execution_service.get_task_envelope(task_id, current_user=user)
    while not _terminal(envelope) and time.monotonic() < deadline:
        time.sleep(settings.algorithm_poll_interval_seconds)
        envelope = algorithm_execution_service.refresh_task(task_id, current_user=user)
    return envelope


def _wait_for_external(adapter, submitted):
    if not submitted.external_task_id:
        return submitted
    deadline = time.monotonic() + settings.algorithm_max_poll_seconds
    result = submitted
    while result.status in {"queued", "running"} and time.monotonic() < deadline:
        time.sleep(settings.algorithm_poll_interval_seconds)
        result = adapter.poll(submitted.external_task_id)
    return result


def _public(envelope) -> dict:
    payload = envelope.model_dump(mode="json")
    identity = payload.get("runtime_source_identity") or {}
    payload["runtime_identity_fields_present"] = sorted(identity)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--algorithm-repository", required=True, type=Path)
    parser.add_argument("--evidence-output", type=Path)
    args = parser.parse_args()
    repo = args.algorithm_repository.resolve()
    fixtures = repo / "fixtures" / "algorithm_golden_cases"

    phenology_request = _load_json(fixtures / "phenology" / "valid_request.json")
    multi_case = _load_json(fixtures / "multispectral_fertilization" / "valid_request.json")
    satellite_case = _load_json(fixtures / "satellite_fertilization" / "valid_request.json")
    multi_image = repo / multi_case["files"]["image"]
    multi_boundary = repo / multi_case["files"]["boundary_file"]
    satellite_image = repo / satellite_case["files"]["file"]

    settings.phenology_algorithm_base_url = "http://127.0.0.1:19094"
    settings.multispectral_algorithm_base_url = "http://127.0.0.1:18255"
    settings.satellite_algorithm_base_url = "http://127.0.0.1:24255"
    settings.phenology_algorithm_enabled = True
    settings.multispectral_algorithm_enabled = True
    settings.satellite_algorithm_enabled = True
    settings.algorithm_runtime_repository_path = str(repo)
    settings.algorithm_poll_interval_seconds = 1
    settings.algorithm_max_poll_seconds = 300
    settings.algorithm_connect_timeout_seconds = 5
    settings.algorithm_read_timeout_seconds = 180

    assets = {
        "smoke-multispectral": _asset(
            "smoke-multispectral",
            multi_image,
            sensor_type="multispectral_uav",
            boundary=multi_boundary,
            band_info={
                "band_mapping_status": "VERIFIED",
                "1": "Red",
                "2": "Green",
                "3": "Blue",
                "4": "NIR",
                "5": "Rededge",
            },
        ),
        "smoke-satellite": _asset("smoke-satellite", satellite_image, sensor_type="satellite"),
    }
    user = CurrentUserContext(
        user_id="live-smoke",
        org_id="live-smoke",
        role="platform_admin",
        is_platform_admin=True,
        source="dev_default",
    )

    with tempfile.TemporaryDirectory(prefix="rice-agent-algorithm-smoke-") as temp_dir:
        temp = Path(temp_dir)
        settings.algorithm_registry_services_path = str(temp / "services.json")
        settings.algorithm_registry_tasks_path = str(temp / "tasks.json")
        settings.algorithm_registry_results_path = str(temp / "results.json")
        settings.algorithm_registry_result_files_path = str(temp / "result_files.json")

        evidence: dict[str, object] = {"execution_mode": "real", "checks": {}}
        checks = evidence["checks"]
        assert isinstance(checks, dict)
        with patch("app.services.imagery_service.get_asset", side_effect=lambda asset_id: assets[asset_id]):
            phenology = algorithm_execution_service.create_and_dispatch_task(
                UnifiedAlgorithmTaskRequest(algorithm_key="phenology", inputs=phenology_request),
                current_user=user,
            )
            checks["phenology_success"] = _public(phenology)

            multispectral = algorithm_execution_service.create_and_dispatch_task(
                UnifiedAlgorithmTaskRequest(
                    algorithm_key="multispectral_fertilization",
                    farm_id="smoke-farm",
                    field_id="smoke-field",
                    season_id="smoke-season",
                    asset_id="smoke-multispectral",
                    inputs=multi_case["fields"],
                ),
                current_user=user,
            )
            checks["multispectral_success"] = _public(_wait_for_task(multispectral.task_id, user))

            satellite = algorithm_execution_service.create_and_dispatch_task(
                UnifiedAlgorithmTaskRequest(
                    algorithm_key="satellite_fertilization",
                    farm_id="smoke-farm",
                    field_id="smoke-field",
                    season_id="smoke-season",
                    asset_id="smoke-satellite",
                    source_mode="uploaded_asset",
                    inputs=satellite_case["fields"],
                ),
                current_user=user,
            )
            checks["satellite_upload_success"] = _public(satellite)

        phenology_adapter = algorithm_adapter_registry.get("phenology")
        checks["phenology_missing_parameter"] = _public_result(phenology_adapter.execute({}))
        bad_weather = dict(phenology_request)
        bad_weather["weather"] = {"dates": ["2026-06-01"], "tmax": [30, 31], "tmin": [20]}
        checks["phenology_bad_weather"] = _public_result(phenology_adapter.execute(bad_weather))
        checks["multispectral_missing_image"] = _public_result(
            algorithm_adapter_registry.get("multispectral_fertilization").submit({})
        )
        outside_boundary = json.dumps(
            {
                "type": "FeatureCollection",
                "features": [{
                    "type": "Feature",
                    "properties": {},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[0, 0], [0.01, 0], [0.01, 0.01], [0, 0.01], [0, 0]]],
                    },
                }],
            }
        ).encode("utf-8")
        multi_adapter = algorithm_adapter_registry.get("multispectral_fertilization")
        outside_request = dict(multi_case["fields"])
        outside_request["_upload_files"] = {
            "image": {
                "filename": multi_image.name,
                "content": multi_image.read_bytes(),
                "content_type": "image/tiff",
            },
            "boundary_file": {
                "filename": "outside.geojson",
                "content": outside_boundary,
                "content_type": "application/geo+json",
            },
        }
        checks["multispectral_non_intersecting_aoi"] = _public_result(
            _wait_for_external(multi_adapter, multi_adapter.submit(outside_request))
        )
        checks["satellite_missing_parameter"] = _public_result(
            algorithm_adapter_registry.get("satellite_fertilization").execute({"source_mode": "uploaded_asset"})
        )
        checks["cultivation_blocked"] = _public_result(
            algorithm_adapter_registry.get("cultivation").execute({})
        )
        checks["rgb_blocked"] = _public_result(
            algorithm_adapter_registry.get("rgb_fertilization").execute({})
        )

        required_successes = ("phenology_success", "multispectral_success", "satellite_upload_success")
        evidence["all_three_real_success"] = all(
            isinstance(checks[name], dict) and checks[name].get("status") == "success"
            for name in required_successes
        )
        evidence["captured_at"] = datetime.now(timezone.utc).isoformat()
        rendered = json.dumps(evidence, ensure_ascii=False, indent=2)
        print(json.dumps(evidence, ensure_ascii=True, indent=2))
        if args.evidence_output:
            args.evidence_output.parent.mkdir(parents=True, exist_ok=True)
            args.evidence_output.write_text(rendered + "\n", encoding="utf-8")
        return 0 if evidence["all_three_real_success"] else 2


def _public_result(result) -> dict:
    return {
        "status": result.status,
        "error": result.error,
        "external_task_id": result.external_task_id,
        "entrypoint_used": result.entrypoint_used,
        "source_mode": result.source_mode,
    }


if __name__ == "__main__":
    raise SystemExit(main())
