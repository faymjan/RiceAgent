from __future__ import annotations

import argparse
import hashlib
import json
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.schemas.imagery import FarmCreate, FieldCreate, GrowingSeasonCreate
from app.services import algorithm_metadata_registry_service, algorithm_registry_service, imagery_service
from app.services.auth_context_service import CurrentUserContext


INPUT_SHA256 = "9cd887ae181e8fa9d7238bc2b89a5fb0e1cf2f5505a59518ef7a284b59708be6"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _headers() -> dict[str, str]:
    return {"X-Org-Id": "org_rgb_golden", "X-User-Id": "user_rgb_golden", "X-Role": "platform_admin"}


def _post_task(client: TestClient, *, asset_id: str | None, boundary_asset_id: str | None = None) -> dict:
    payload = {
        "algorithm_key": "rgb_fertilization",
        "farm_id": None,
        "field_id": None,
        "season_id": None,
        "asset_id": asset_id,
        "boundary_asset_id": boundary_asset_id,
        "execution_mode": "real",
        "inputs": {
            "fertilizer_type": "urea",
            "nitrogen_percent": 46.0,
            "levels": 3,
            "classification_mode": "equal",
            "Ns": 100.0,
            "DAT": 45,
            "x_mode": "r-b",
            "pnc_scale": 10.0,
            "veg_index_mode": "exg",
            "crop_variety": "general",
            "boundary_mode": "auto",
        },
    }
    response = client.post("/api/algorithms/tasks", json=payload, headers=_headers())
    response.raise_for_status()
    return response.json()


def _poll(client: TestClient, task_id: str, *, timeout_seconds: float = 300) -> dict:
    deadline = time.monotonic() + timeout_seconds
    last: dict = {}
    while time.monotonic() < deadline:
        response = client.get(f"/api/algorithms/tasks/{task_id}/envelope", headers=_headers())
        response.raise_for_status()
        last = response.json()
        if last.get("status") not in {"queued", "running", "waiting_for_algorithm", "registered"}:
            return last
        time.sleep(2)
    raise TimeoutError(f"business task did not finish within {timeout_seconds}s")


def _artifact_summary(items: list[dict]) -> list[dict]:
    return [
        {
            "artifact_type": item.get("artifact_type"),
            "file_name": Path(str(item.get("file_name") or "UNKNOWN")).name,
            "mime_type": item.get("mime_type"),
            "size_bytes": item.get("size_bytes"),
            "checksum_sha256": item.get("checksum_sha256"),
        }
        for item in items
    ]


def _safe_metrics(value):
    if isinstance(value, dict):
        result = {}
        for key, child in value.items():
            if key.endswith(("_png", "_rel", "_path")):
                continue
            result[key] = _safe_metrics(child)
        return result
    if isinstance(value, list):
        return [_safe_metrics(item) for item in value]
    if isinstance(value, str) and ("\\" in value or value.startswith("/")):
        return Path(value).name
    return value


def _safe_error(value: dict | None) -> dict | None:
    if not isinstance(value, dict):
        return None
    message = str(value.get("message") or "")
    if "\\" in message or "/" in message:
        message = "downstream rejected the input without exposing internal paths"
    return {
        key: child
        for key, child in {
            "code": value.get("code"),
            "native_code": value.get("native_code"),
            "message": message,
        }.items()
        if child not in (None, "")
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the real RGB asset_id agent integration smoke.")
    parser.add_argument("--asset", required=True)
    parser.add_argument("--algorithm-base-url", required=True)
    parser.add_argument("--algorithm-repository", required=True)
    parser.add_argument("--runtime-root", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()

    source = Path(args.asset).resolve()
    runtime_root = Path(args.runtime_root).resolve()
    report_path = Path(args.report).resolve()
    runtime_root.mkdir(parents=True, exist_ok=True)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    if _sha256(source) != INPUT_SHA256:
        raise ValueError("real RGB source checksum does not match the frozen golden asset")

    settings.imagery_storage_root = str(runtime_root / "imagery")
    settings.imagery_registry_index_path = str(runtime_root / "imagery_registry.json")
    settings.algorithm_registry_services_path = str(runtime_root / "algorithm_services.json")
    settings.algorithm_registry_tasks_path = str(runtime_root / "algorithm_tasks.json")
    settings.algorithm_registry_results_path = str(runtime_root / "algorithm_results.json")
    settings.algorithm_registry_result_files_path = str(runtime_root / "algorithm_result_files.json")
    settings.rgb_algorithm_enabled = True
    settings.rgb_algorithm_base_url = args.algorithm_base_url
    settings.rgb_fertilizer_base_url = args.algorithm_base_url
    settings.algorithm_read_timeout_seconds = 300
    settings.algorithm_max_poll_seconds = 300
    settings.algorithm_runtime_repository_path = str(Path(args.algorithm_repository).resolve())

    configure_database_for_tests(f"sqlite:///{runtime_root / 'platform.db'}")
    current_user = CurrentUserContext(
        user_id="user_rgb_golden",
        org_id="org_rgb_golden",
        role="platform_admin",
        is_platform_admin=True,
        source="live_smoke_fixture",
    )
    farm = imagery_service.create_farm(
        FarmCreate(farm_name="RGB Golden Farm"),
        current_user=current_user,
    )
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        field = imagery_service.create_field(
            FieldCreate(farm_id=farm.farm_id, field_name="RGB Golden Raster Footprint"),
            current_user=current_user,
            db=db,
        )
        season = imagery_service.create_season(
            GrowingSeasonCreate(
                farm_id=farm.farm_id,
                field_id=field.field_id,
                season_name="RGB Golden Engineering Run",
                year=2026,
                crop="rice",
            ),
            current_user=current_user,
            db=db,
        )
        db.add_all([
            Organization(id="org_rgb_golden", name="RGB Golden Organization"),
            User(id="user_rgb_golden", org_id="org_rgb_golden", username="rgb_golden", role="platform_admin"),
            Farm(id=farm.farm_id, org_id="org_rgb_golden", name="RGB Golden Farm"),
            Field(id=field.field_id, org_id="org_rgb_golden", farm_id=farm.farm_id, field_code="RGB-GOLDEN", name="RGB Golden Raster Footprint"),
            GrowingSeason(id=season.season_id, org_id="org_rgb_golden", farm_id=farm.farm_id, field_id=field.field_id, year=2026, season_name="RGB Golden Engineering Run", crop="rice"),
        ])
        db.commit()

    asset = imagery_service.register_external_asset(
        source_path=str(source),
        expected_sha256=INPUT_SHA256,
        org_id="org_rgb_golden",
        farm_id=farm.farm_id,
        field_id=field.field_id,
        season_id=season.season_id,
        asset_name=source.name,
        capture_date="UNKNOWN",
        sensor_type="RGB_CAMERA",
        asset_type="UAV_RGB_ORTHOMOSAIC",
        source_type="UAV",
        sensor_model="UNKNOWN",
        processing_level="ORTHOMOSAIC",
        provenance_status="PARTIALLY_CONFIRMED",
        source_origin_status="UNRESOLVED",
        modality_confirmed=True,
        scientific_validation_status="LIMITED",
        multispectral_composite=False,
        usage_rights="USER_PROVIDED_FOR_RESEARCH",
        crs="EPSG:32650",
        bbox={"left": 768884.00661, "bottom": 3663767.61772, "right": 769678.1769300001, "top": 3664589.00614},
        resolution={"x": 0.02991, "y": 0.02991, "unit": "metre"},
        band_info={"1": "red", "2": "green", "3": "blue", "4": "alpha"},
        created_by="user_rgb_golden",
    )

    corrupt = runtime_root / "corrupt_rgb.tif"
    corrupt.write_bytes(b"not-a-raster")
    corrupt_asset = imagery_service.register_external_asset(
        source_path=str(corrupt), expected_sha256=_sha256(corrupt), org_id="org_rgb_golden", farm_id=farm.farm_id,
        field_id=field.field_id, season_id=season.season_id, asset_name=corrupt.name,
        sensor_type="RGB_CAMERA", asset_type="UAV_RGB_ORTHOMOSAIC", source_type="UAV",
        processing_level="ORTHOMOSAIC", provenance_status="CONFIRMED", modality_confirmed=True, multispectral_composite=False,
    )
    invalid_boundary = runtime_root / "invalid_boundary.zip"
    with zipfile.ZipFile(invalid_boundary, "w") as archive:
        archive.writestr("boundary.geojson", "{not valid geojson")
    boundary_asset = imagery_service.register_external_asset(
        source_path=str(invalid_boundary), expected_sha256=_sha256(invalid_boundary), org_id="org_rgb_golden", farm_id=farm.farm_id,
        field_id=field.field_id, season_id=season.season_id, asset_name=invalid_boundary.name,
        sensor_type="BOUNDARY", file_type="zip", asset_type="FIELD_BOUNDARY", source_type="USER",
        processing_level="SOURCE", provenance_status="CONFIRMED", multispectral_composite=False,
    )

    statuses_before = {
        item.algorithm_key: item.integration_status
        for item in algorithm_metadata_registry_service.list_algorithms(include_all=True).items
        if item.algorithm_key != "rgb_fertilization"
    }
    client = TestClient(app)
    started_at = datetime.now(timezone.utc).isoformat()
    created = _post_task(client, asset_id=asset.asset_id)
    successful = _poll(client, created["task_id"])
    if successful.get("status") != "success" or successful.get("execution_mode") != "real":
        raise RuntimeError(f"real RGB task did not succeed: {successful.get('error')}")

    missing = _post_task(client, asset_id=None)
    corrupted = _post_task(client, asset_id=corrupt_asset.asset_id)
    if corrupted.get("status") in {"queued", "running"}:
        corrupted = _poll(client, corrupted["task_id"], timeout_seconds=60)
    invalid_aoi = _post_task(client, asset_id=asset.asset_id, boundary_asset_id=boundary_asset.asset_id)
    if invalid_aoi.get("status") in {"queued", "running"}:
        invalid_aoi = _poll(client, invalid_aoi["task_id"], timeout_seconds=120)

    good_base = settings.rgb_algorithm_base_url
    settings.rgb_algorithm_base_url = "http://127.0.0.1:1"
    settings.rgb_fertilizer_base_url = "http://127.0.0.1:1"
    unavailable = _post_task(client, asset_id=asset.asset_id)
    settings.rgb_algorithm_base_url = good_base
    settings.rgb_fertilizer_base_url = good_base

    timeout_task = algorithm_registry_service.create_task(
        algorithm_id="rgb_fertilization", algorithm_key="rgb_fertilization", native_algorithm_id="rgb_fertilizer",
        algorithm_version=successful["algorithm_version"], downstream_task_id="timeout-controlled-external-task",
        status="queued", pct=5, message="controlled polling timeout case", source_module="live_smoke_timeout",
        farm_id=farm.farm_id, field_id=field.field_id, season_id=season.season_id, asset_id=asset.asset_id,
        created_by="user_rgb_golden", org_id="org_rgb_golden", execution_mode="real", integration_status="ACTIVE",
        input_snapshot={"input_asset_id": asset.asset_id, "input_asset_sha256": asset.file_hash},
    )
    old_max_poll = settings.algorithm_max_poll_seconds
    settings.algorithm_max_poll_seconds = -1
    timeout_response = client.get(f"/api/algorithms/tasks/{timeout_task.task_id}/envelope", headers=_headers())
    timeout_response.raise_for_status()
    timeout_case = timeout_response.json()
    settings.algorithm_max_poll_seconds = old_max_poll

    statuses_after = {
        item.algorithm_key: item.integration_status
        for item in algorithm_metadata_registry_service.list_algorithms(include_all=True).items
        if item.algorithm_key != "rgb_fertilization"
    }
    if statuses_before != statuses_after:
        raise RuntimeError("RGB failures changed another algorithm integration status")

    public_asset = client.get(f"/api/imagery/assets/{asset.asset_id}").json()
    if "storage_path" in public_asset:
        raise RuntimeError("public imagery response exposed an internal path")

    result = {
        "title": "RGB_AGENT_REAL_CLOSED_LOOP_VERIFIED",
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "started_at": started_at,
        "completed_at": successful.get("completed_at"),
        "asset": {
            "asset_id": asset.asset_id,
            "asset_type": asset.asset_type,
            "source_type": asset.source_type,
            "sensor_type": asset.sensor_type,
            "processing_level": asset.processing_level,
            "provenance_status": asset.provenance_status,
            "source_origin_status": asset.source_origin_status,
            "modality_confirmed": asset.modality_confirmed,
            "scientific_validation_status": asset.scientific_validation_status,
            "multispectral_composite": asset.multispectral_composite,
            "sha256": asset.file_hash,
            "file_size": asset.file_size,
            "public_path_exposure": False,
        },
        "success": {
            "business_task_id": successful.get("task_id"),
            "external_task_id": successful.get("external_task_id"),
            "result_id": successful.get("result_id"),
            "execution_mode": successful.get("execution_mode"),
            "algorithm_version": successful.get("algorithm_version"),
            "input_asset_id": successful.get("input_snapshot", {}).get("input_asset_id"),
            "input_asset_sha256": successful.get("input_snapshot", {}).get("input_asset_sha256"),
            "runtime_identity": successful.get("runtime_source_identity"),
            "summary": successful.get("summary"),
            "metrics": _safe_metrics(successful.get("metrics")),
            "warnings": successful.get("warnings"),
            "artifacts": _artifact_summary(successful.get("artifacts") or []),
        },
        "safety_cases": {
            "missing_image": {"task_id": missing.get("task_id"), "status": missing.get("status"), "error": _safe_error(missing.get("error"))},
            "corrupt_image": {"task_id": corrupted.get("task_id"), "external_task_id": corrupted.get("external_task_id"), "status": corrupted.get("status"), "error": _safe_error(corrupted.get("error"))},
            "invalid_aoi": {"task_id": invalid_aoi.get("task_id"), "external_task_id": invalid_aoi.get("external_task_id"), "status": invalid_aoi.get("status"), "error": _safe_error(invalid_aoi.get("error"))},
            "service_unavailable": {"task_id": unavailable.get("task_id"), "status": unavailable.get("status"), "error": _safe_error(unavailable.get("error"))},
            "poll_timeout": {"task_id": timeout_case.get("task_id"), "status": timeout_case.get("status"), "error": _safe_error(timeout_case.get("error"))},
            "single_algorithm_failure_isolation": {"passed": statuses_before == statuses_after, "other_algorithm_statuses": statuses_after},
        },
    }
    report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    reset_engine()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
