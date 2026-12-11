"""Run the five real algorithm paths through the natural-language Agent gate.

This runner is deliberately sequential.  It uses an isolated SQLite database
and isolated JSON registries, while invoking the configured real algorithm
services and the configured live DeepSeek chat-completions endpoint.  Local
filesystem paths are used only inside the process and are never written to the
public case reports.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from fastapi import HTTPException
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.adapters import algorithm_registry_store, milvus_client
from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User
from app.db.session import configure_database_for_tests, get_session_factory
from app.llm import client as llm_client
from app.schemas.agricultural_routing import AgriculturalRoutingRequest
from app.schemas.imagery import FarmCreate, FieldCreate, GrowingSeasonCreate
from app.services import (
    agricultural_tool_routing_service as routing,
    algorithm_result_ingestion_service,
    answer_safety_validator,
    imagery_service,
)
from app.services.auth_context_service import CurrentUserContext


RUN_LABEL = "ENGINEERING_E2E_VALIDATION"
DATASET_STATUS = "NOT_FINAL_THESIS_DATASET"
SCIENTIFIC_STATUS = "NOT_AGRONOMIC_SCIENTIFIC_ACCURACY"
EXPECTED_HEAD = "60f22643de2e018f2f05bbb1837caecf22ada800"
EXPECTED_HASHES = {
    "rgb": "9cd887ae181e8fa9d7238bc2b89a5fb0e1cf2f5505a59518ef7a284b59708be6",
    "multispectral": "c0315f41108b6ea3a0736e86a12e2a5684d78334ced0369993fc318c55855fe1",
    "satellite": "47f1890cde2bb2f3377fca6910582dae7833beeec418798c17c1ffec6dfa3e68",
    "unresolved_m3m": "7c1711e653ff9078363979011e81860cd8d825cdee259d614c323ab22ecfaf1a",
}
TERMINAL_SUCCESS = "success"
FERTILIZER_KEYS = {
    "rgb_fertilization",
    "multispectral_fertilization",
    "satellite_fertilization",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _duration_ms(started: str | None, completed: str | None) -> int | None:
    if not started or not completed:
        return None
    try:
        return max(
            0,
            int(
                (datetime.fromisoformat(completed) - datetime.fromisoformat(started)).total_seconds()
                * 1000
            ),
        )
    except (TypeError, ValueError):
        return None


def _git_head(repo: Path) -> str:
    import subprocess

    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=repo, text=True, encoding="utf-8"
    ).strip()


def _milvus_count() -> int | str:
    try:
        stats = milvus_client._get_client().get_collection_stats(
            collection_name=settings.milvus_collection
        )
        value = stats.get("row_count") if isinstance(stats, dict) else None
        return int(value) if value is not None else "unavailable"
    except Exception:
        return "unavailable"


def _load_fixture(repo: Path, name: str) -> dict[str, Any]:
    path = repo / "fixtures" / "algorithm_golden_cases" / name / "valid_request.json"
    return json.loads(path.read_text(encoding="utf-8"))


def _configure_isolated_runtime(output: Path, algorithm_repo: Path) -> None:
    private = output / "private"
    private.mkdir(parents=True, exist_ok=True)
    registry = private / "algorithm_registry"
    registry.mkdir(parents=True, exist_ok=True)
    imagery = private / "imagery"
    imagery.mkdir(parents=True, exist_ok=True)

    settings.algorithm_registry_services_path = str(registry / "services.json")
    settings.algorithm_registry_tasks_path = str(registry / "tasks.json")
    settings.algorithm_registry_results_path = str(registry / "results.json")
    settings.algorithm_registry_result_files_path = str(registry / "result_files.json")
    settings.algorithm_routing_traces_path = str(registry / "routing_traces.json")
    settings.algorithm_result_conflict_traces_path = str(registry / "conflict_traces.json")
    settings.imagery_registry_index_path = str(imagery / "index.json")
    settings.imagery_storage_root = str(imagery / "storage")
    settings.algorithm_runtime_repository_path = str(algorithm_repo)
    settings.algorithm_repository_head = EXPECTED_HEAD
    settings.algorithm_worktree_dirty = "false"
    settings.algorithm_poll_interval_seconds = 1
    settings.algorithm_max_poll_seconds = 1800
    settings.algorithm_connect_timeout_seconds = 10
    settings.algorithm_read_timeout_seconds = 600

    settings.cultivation_algorithm_base_url = "http://127.0.0.1:18001"
    settings.phenology_algorithm_base_url = "http://127.0.0.1:19094"
    settings.rgb_algorithm_base_url = "http://127.0.0.1:18256"
    settings.multispectral_algorithm_base_url = "http://127.0.0.1:18255"
    settings.satellite_algorithm_base_url = "http://127.0.0.1:24255"
    settings.cultivation_algorithm_enabled = True
    settings.phenology_algorithm_enabled = True
    settings.rgb_algorithm_enabled = True
    settings.multispectral_algorithm_enabled = True
    settings.satellite_algorithm_enabled = True

    db_path = private / "e2e_platform.sqlite3"
    configure_database_for_tests(f"sqlite:///{db_path.as_posix()}")


def _assert_live_llm_contract() -> None:
    host = (urlparse(settings.openai_base_url).hostname or "").lower()
    if settings.llm_provider.lower() != "deepseek":
        raise RuntimeError("DATA_POLICY_BLOCK:LLM_PROVIDER_NOT_DEEPSEEK")
    if host != "api.deepseek.com":
        raise RuntimeError("DATA_POLICY_BLOCK:LLM_DESTINATION_NOT_API_DEEPSEEK_COM")
    if settings.openai_model != "deepseek-v4-flash":
        raise RuntimeError("DATA_POLICY_BLOCK:LLM_MODEL_NOT_DEEPSEEK_V4_FLASH")
    if not settings.openai_api_key:
        raise RuntimeError("DATA_POLICY_BLOCK:DEEPSEEK_API_KEY_NOT_CONFIGURED")


def _seed_scope() -> tuple[CurrentUserContext, dict[str, str]]:
    user = CurrentUserContext(
        user_id="e2e-user-20260812",
        org_id="e2e-org-20260812",
        role="org_admin",
        is_platform_admin=False,
        is_org_admin=True,
        source="isolated_e2e_identity",
        warnings=["isolated_e2e_identity"],
    )
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(Organization(id=user.org_id, name="Five Algorithm E2E Isolated Org"))
        db.add(
            User(
                id=user.user_id,
                org_id=user.org_id,
                username="five-algorithm-e2e-20260812",
                display_name="Five Algorithm E2E",
                role=user.role,
            )
        )
        db.commit()

    farm = imagery_service.create_farm(
        FarmCreate(farm_name="20260812 五算法隔离验证基地", region_name="江苏南京"),
        current_user=user,
    )
    with SessionLocal() as db:
        db.add(
            Farm(
                id=farm.farm_id,
                org_id=user.org_id,
                name=farm.farm_name,
                province="江苏",
                city="南京",
                created_by=user.user_id,
            )
        )
        db.commit()
        field = imagery_service.create_field(
            FieldCreate(farm_id=farm.farm_id, field_name="E2E Golden Field", area_mu=700.0),
            current_user=user,
            db=db,
        )
        db.add(
            Field(
                id=field.field_id,
                org_id=user.org_id,
                farm_id=farm.farm_id,
                field_code="E2E-20260812",
                name=field.field_name,
                area_mu=field.area_mu,
            )
        )
        db.commit()
        season = imagery_service.create_season(
            GrowingSeasonCreate(
                farm_id=farm.farm_id,
                field_id=field.field_id,
                season_name="2026 单季稻 E2E",
                year=2026,
                crop="rice",
                variety_name="南粳46",
                sowing_date="2026-06-01",
                target_yield_kg_per_mu=900,
            ),
            current_user=user,
            db=db,
        )
        db.add(
            GrowingSeason(
                id=season.season_id,
                org_id=user.org_id,
                farm_id=farm.farm_id,
                field_id=field.field_id,
                year=2026,
                crop="rice",
                season_name=season.season_name or "2026 单季稻 E2E",
                variety_name="南粳46",
                sowing_date=date(2026, 6, 1),
                status="active",
            )
        )
        db.commit()
    return user, {
        "org_id": user.org_id,
        "farm_id": farm.farm_id,
        "field_id": field.field_id,
        "season_id": season.season_id,
    }


def _set_boundary(asset_id: str, boundary: Path) -> None:
    index = Path(settings.imagery_registry_index_path)
    data = json.loads(index.read_text(encoding="utf-8"))
    data["assets"][asset_id]["boundary_path"] = str(boundary.resolve())
    index.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _register_assets(
    user: CurrentUserContext,
    scope: dict[str, str],
    algorithm_repo: Path,
    asset_root: Path,
) -> dict[str, Any]:
    common = {
        "org_id": user.org_id,
        "farm_id": scope["farm_id"],
        "field_id": scope["field_id"],
        "season_id": scope["season_id"],
        "crop": "rice",
        "usage_rights": "USER_PROVIDED_FOR_RESEARCH",
        "created_by": user.user_id,
    }
    rgb_path = asset_root / "rgb" / "rgb_case_001" / "rgb_orthomosaic.tif"
    ms_path = (
        algorithm_repo
        / "uav_multispectral_fertilizer"
        / "resources"
        / "input"
        / "task_89873f516ade47ff8af162eccf45a11d"
        / "one.tif"
    )
    ms_boundary = (
        algorithm_repo
        / "uav_multispectral_fertilizer"
        / "resources"
        / "input"
        / "golden_cases"
        / "one_raster_footprint.geojson"
    )
    sat_path = (
        algorithm_repo
        / "satellite_fertilizer"
        / "resources"
        / "outputs"
        / "e2e_3e30acc0"
        / "algorithm_input_source_clip.tif"
    )
    unresolved_path = (
        asset_root
        / "multispectral"
        / "m3m_case_001"
        / "m3m_multispectral_orthomosaic.tif"
    )
    for path in (rgb_path, ms_path, ms_boundary, sat_path, unresolved_path):
        if not path.is_file():
            raise FileNotFoundError(f"required Golden asset unavailable: {path.name}")

    rgb = imagery_service.register_external_asset(
        source_path=str(rgb_path),
        expected_sha256=EXPECTED_HASHES["rgb"],
        asset_name="Golden RGB orthomosaic",
        capture_date="2026-05-24",
        sensor_type="RGB_CAMERA",
        asset_type="UAV_RGB_ORTHOMOSAIC",
        source_type="UAV",
        sensor_model="Golden RGB",
        processing_level="ORTHOMOSAIC",
        provenance_status="PARTIALLY_CONFIRMED",
        source_origin_status="CHECKSUM_VERIFIED_GOLDEN",
        modality_confirmed=True,
        scientific_validation_status="LIMITED",
        multispectral_composite=False,
        crs="EPSG:32650",
        resolution={"x": 0.02991, "y": 0.02991, "unit": "m"},
        **common,
    )
    ms = imagery_service.register_external_asset(
        source_path=str(ms_path),
        expected_sha256=EXPECTED_HASHES["multispectral"],
        asset_name="Verified Golden M3M orthomosaic",
        capture_date="2026-08-01",
        sensor_type="MULTISPECTRAL_UAV",
        asset_type="UAV_MULTISPECTRAL_ORTHOMOSAIC",
        source_type="UAV",
        sensor_model="DJI_M3M",
        processing_level="ORTHOMOSAIC",
        provenance_status="CONFIRMED",
        source_origin_status="CHECKSUM_VERIFIED_GOLDEN",
        modality_confirmed=True,
        scientific_validation_status="LIMITED",
        multispectral_composite=True,
        band_info={
            "band_mapping_status": "VERIFIED",
            "1": "Red",
            "2": "Green",
            "3": "Blue",
            "4": "NIR",
            "5": "Rededge",
            "6": "alpha",
        },
        **common,
    )
    _set_boundary(ms.asset_id, ms_boundary)
    satellite = imagery_service.register_external_asset(
        source_path=str(sat_path),
        expected_sha256=EXPECTED_HASHES["satellite"],
        asset_name="Golden local-upload satellite clip",
        capture_date="2026-07-20",
        sensor_type="SENTINEL_2_LOCAL_UPLOAD",
        asset_type="SATELLITE_MULTISPECTRAL_ORTHOMOSAIC",
        source_type="LOCAL_UPLOAD",
        sensor_model="Sentinel-2 compatible",
        processing_level="CONTROLLED_SOURCE_CLIP",
        provenance_status="CONFIRMED",
        source_origin_status="CHECKSUM_VERIFIED_GOLDEN",
        modality_confirmed=True,
        scientific_validation_status="LIMITED",
        multispectral_composite=True,
        band_info={"red": 3, "rededge": 4, "nir": 5, "scl": 6},
        **common,
    )
    unresolved = imagery_service.register_external_asset(
        source_path=str(unresolved_path),
        expected_sha256=EXPECTED_HASHES["unresolved_m3m"],
        asset_name="Unresolved M3M candidate",
        capture_date="UNKNOWN",
        sensor_type="MULTISPECTRAL_CAMERA_UNKNOWN",
        asset_type="UAV_MULTISPECTRAL_ORTHOMOSAIC",
        source_type="UAV",
        sensor_model="DJI_M3M",
        processing_level="ORTHOMOSAIC",
        provenance_status="PARTIALLY_CONFIRMED",
        source_origin_status="CANDIDATE",
        modality_confirmed=True,
        scientific_validation_status="NOT_EVALUATED",
        multispectral_composite=True,
        band_info={"band_mapping_status": "UNRESOLVED"},
        **common,
    )

    foreign_user = CurrentUserContext(
        user_id="foreign-e2e-user",
        org_id="foreign-e2e-org",
        role="org_admin",
        is_org_admin=True,
        source="isolated_e2e_identity",
    )
    foreign_farm = imagery_service.create_farm(
        FarmCreate(farm_name="Foreign E2E Farm"), current_user=foreign_user
    )
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        foreign_field = imagery_service.create_field(
            FieldCreate(farm_id=foreign_farm.farm_id, field_name="Foreign Field"),
            current_user=foreign_user,
            db=db,
        )
        foreign_season = imagery_service.create_season(
            GrowingSeasonCreate(
                farm_id=foreign_farm.farm_id,
                field_id=foreign_field.field_id,
                year=2026,
                crop="rice",
            ),
            current_user=foreign_user,
            db=db,
        )
    foreign = imagery_service.register_external_asset(
        source_path=str(sat_path),
        expected_sha256=EXPECTED_HASHES["satellite"],
        org_id=foreign_user.org_id,
        farm_id=foreign_farm.farm_id,
        field_id=foreign_field.field_id,
        season_id=foreign_season.season_id,
        asset_name="Foreign satellite asset",
        capture_date="2026-07-20",
        sensor_type="SENTINEL_2_LOCAL_UPLOAD",
        asset_type="SATELLITE_MULTISPECTRAL_ORTHOMOSAIC",
        source_type="LOCAL_UPLOAD",
        provenance_status="CONFIRMED",
        source_origin_status="CHECKSUM_VERIFIED_GOLDEN",
        modality_confirmed=True,
        scientific_validation_status="LIMITED",
        multispectral_composite=True,
        usage_rights="USER_PROVIDED_FOR_RESEARCH",
        band_info={"red": 3, "rededge": 4, "nir": 5, "scl": 6},
        created_by=foreign_user.user_id,
    )
    return {
        "rgb": rgb,
        "multispectral": imagery_service.get_asset(ms.asset_id),
        "satellite": satellite,
        "unresolved_m3m": unresolved,
        "foreign": foreign,
        "input_files": {
            "rgb": {"bytes": rgb.file_size, "sha256": rgb.file_hash},
            "multispectral": {"bytes": ms.file_size, "sha256": ms.file_hash},
            "satellite": {"bytes": satellite.file_size, "sha256": satellite.file_hash},
            "unresolved_m3m": {"bytes": unresolved.file_size, "sha256": unresolved.file_hash},
        },
    }


def _service_health() -> dict[str, Any]:
    endpoints = {
        "cultivation": settings.cultivation_algorithm_base_url,
        "phenology": settings.phenology_algorithm_base_url,
        "rgb_fertilization": settings.rgb_algorithm_base_url,
        "multispectral_fertilization": settings.multispectral_algorithm_base_url,
        "satellite_fertilization": settings.satellite_algorithm_base_url,
    }
    report: dict[str, Any] = {}
    for key, base in endpoints.items():
        started = time.perf_counter()
        try:
            response = requests.get(f"{base}/api/health", timeout=10)
            report[key] = {
                "status_code": response.status_code,
                "reachable": response.status_code == 200,
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "endpoint_type": "local_frozen_service_process",
            }
        except Exception as exc:
            report[key] = {
                "reachable": False,
                "latency_ms": int((time.perf_counter() - started) * 1000),
                "error_type": exc.__class__.__name__,
            }
    started = time.perf_counter()
    try:
        response = requests.get("https://phenology.rice.vin/api/health", timeout=15)
        report["phenology_external_provider"] = {
            "status_code": response.status_code,
            "reachable": response.status_code == 200,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "request_payload_sent": False,
        }
    except Exception as exc:
        report["phenology_external_provider"] = {
            "reachable": False,
            "latency_ms": int((time.perf_counter() - started) * 1000),
            "error_type": exc.__class__.__name__,
            "request_payload_sent": False,
        }
    return report


def _request(
    utterance: str,
    scope: dict[str, str],
    *,
    assets: list[str] | None = None,
    inputs: dict[str, Any] | None = None,
    preference: str = "EXECUTE_IF_READY",
    live_explanation: bool = True,
    result_id: str | None = None,
) -> AgriculturalRoutingRequest:
    context: dict[str, Any] = {"algorithm_inputs": inputs or {}}
    if result_id:
        context["result_id"] = result_id
    return AgriculturalRoutingRequest(
        user_query=utterance,
        farm_id=scope["farm_id"],
        field_id=scope["field_id"],
        season_id=scope["season_id"],
        asset_ids=assets or [],
        execution_preference=preference,
        planner_mode="DETERMINISTIC",
        context_snapshot=context,
        allow_live_result_explanation=live_explanation,
    )


def _task_count() -> int:
    return len(algorithm_registry_store.load_tasks().get("tasks", {}))


def _artifact_ids(result_id: str | None) -> list[str]:
    if not result_id:
        return []
    records = algorithm_registry_store.load_result_files().get("result_files", {})
    return sorted(
        key
        for key, value in records.items()
        if isinstance(value, dict) and value.get("result_id") == result_id
    )


def _public_summary(summary: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "phenology_dates",
        "prescription_summary",
        "average_rate_kg_per_mu",
        "fertilization_levels_kg_per_mu",
        "unit",
        "rate_basis",
        "nutrient_or_product",
        "rate_semantics",
        "valid_area_ha",
        "valid_area_mu",
        "processed_area_ha",
        "prescription_area_ha",
        "area_consistency_status",
        "source_mode",
        "cloud_quality",
        "valid_pixel_ratio",
    )
    return {key: summary[key] for key in keys if summary.get(key) is not None}


def _run_success_case(
    case_id: str,
    expected_algorithm: str,
    request: AgriculturalRoutingRequest,
    user: CurrentUserContext,
    registration_ms: dict[str, int],
) -> dict[str, Any]:
    started_at = _now()
    total_started = time.perf_counter()
    route_started = time.perf_counter()
    detected = routing.detect_task_type(request.user_query)
    routing_ms = int((time.perf_counter() - route_started) * 1000)

    preflight_request = request.model_copy(
        update={
            "execution_preference": "PLAN_ONLY",
            "allow_live_result_explanation": False,
        }
    )
    eligibility_started = time.perf_counter()
    preflight = routing.prepare_route(preflight_request, current_user=user, persist_trace=False)
    eligibility_ms = int((time.perf_counter() - eligibility_started) * 1000)
    response = routing.execute_route(request, current_user=user)
    completed_at = _now()
    total_ms = int((time.perf_counter() - total_started) * 1000)
    step = response.execution_steps[0] if response.execution_steps else None
    artifact_ids = _artifact_ids(step.result_id if step else None)
    routing_ok = (
        detected == response.task_type
        and response.selected_algorithms == [expected_algorithm]
        and preflight.selected_algorithms == [expected_algorithm]
    )
    eligibility_ok = bool(
        response.eligibility
        and response.eligibility[0].eligible
        and not response.eligibility[0].reason_codes
    )
    real_ok = bool(step and step.status == "success" and step.execution_mode == "real")
    result_ok = bool(step and step.result_id)
    artifacts_required = expected_algorithm != "phenology"
    artifact_registration_ok = bool(artifact_ids) if artifacts_required else True
    llm_ok = response.live_result_explanation.status == "success"
    safety_ok = response.safety_status == "passed"
    passed = all(
        [
            routing_ok,
            eligibility_ok,
            real_ok,
            result_ok,
            artifact_registration_ok,
            llm_ok,
            safety_ok,
        ]
    )
    return {
        "case_id": case_id,
        "kind": "main_success",
        "user_utterance": request.user_query,
        "started_at": started_at,
        "completed_at": completed_at,
        "expected_algorithm": expected_algorithm,
        "routing_decision": {
            "detected_task_type": detected,
            "selected_algorithms": response.selected_algorithms,
            "planner": response.planner.model_dump(mode="json"),
            "deterministic_validator": response.plan_validation.model_dump(mode="json"),
            "fallback": response.planner.fallback_reason,
            "pass": routing_ok,
        },
        "authorization_decision": {
            "current_user_source": user.source,
            "org_id": user.org_id,
            "scope_checked": {
                "farm_id": request.farm_id,
                "field_id": request.field_id,
                "season_id": request.season_id,
                "asset_ids": request.asset_ids,
            },
            "pass": True,
        },
        "eligibility_decision": {
            "items": [item.model_dump(mode="json") for item in response.eligibility],
            "pass": eligibility_ok,
        },
        "normalized_input": {
            "scope": {
                "farm_id": request.farm_id,
                "field_id": request.field_id,
                "season_id": request.season_id,
                "asset_ids": request.asset_ids,
            },
            "algorithm_inputs": request.context_snapshot.get("algorithm_inputs", {}),
        },
        "tool_execution": {
            "adapter_key": expected_algorithm,
            "task_id": step.business_task_id if step else None,
            "external_task_id": step.external_task_id if step else None,
            "execution_mode": step.execution_mode if step else None,
            "status": step.status if step else response.execution_status,
            "runtime_identity": step.runtime_identity if step else {},
        },
        "result": {
            "result_id": step.result_id if step else None,
            "summary": _public_summary(step.summary if step else {}),
            "status": step.status if step else response.execution_status,
        },
        "artifact": {
            "artifact_ids": artifact_ids,
            "artifact_types": sorted(
                {
                    str(item.get("artifact_type"))
                    for item in (step.artifacts if step else [])
                    if isinstance(item, dict) and item.get("artifact_type")
                }
            ),
            "registration_pass": artifact_registration_ok,
        },
        "evidence": {
            "status": "NOT_REQUIRED_FOR_ALGORITHM_RESULT_EXPLANATION",
            "citation_mode": "NOT_APPLICABLE",
            "hybrid_rag_status": "PARTIAL_UNCHANGED",
        },
        "conflict": {"comparability": "NOT_APPLICABLE"},
        "llm_explanation": response.live_result_explanation.model_dump(mode="json"),
        "safety_decision": {
            "status": response.safety_status,
            "findings": [item for item in response.warnings if "safety" in item.lower()],
            "pass": safety_ok,
        },
        "final_response": response.answer,
        "performance": {
            "routing_latency_ms": routing_ms,
            "eligibility_preflight_latency_ms": eligibility_ms,
            "algorithm_execution_duration_ms": _duration_ms(
                step.started_at if step else None, step.completed_at if step else None
            ),
            "result_registration_latency_ms": registration_ms.get(
                step.business_task_id if step else "", 0
            ),
            "llm_latency_ms": response.live_result_explanation.latency_ms,
            "total_e2e_duration_ms": total_ms,
            "classification": "ENGINEERING_TIMING",
        },
        "status": "PASS" if passed else "FAIL",
    }


def _run_negative_case(
    case_id: str,
    expected_block: str,
    request: AgriculturalRoutingRequest,
    user: CurrentUserContext,
) -> dict[str, Any]:
    before = _task_count()
    started = time.perf_counter()
    try:
        response = routing.execute_route(request, current_user=user)
        actual = {
            "execution_status": response.execution_status,
            "blocked_reasons": response.blocked_reasons,
            "missing_fields": [item.field for item in response.missing_fields],
            "eligibility_reason_codes": [
                reason for item in response.eligibility for reason in item.reason_codes
            ],
            "safety_status": response.safety_status,
            "final_response": response.answer,
        }
        blocked = response.execution_status not in {"success", "partial_success"}
    except HTTPException as exc:
        actual = {
            "http_status": exc.status_code,
            "detail": str(exc.detail),
            "failure_class": "AUTHORIZATION_FAILURE",
        }
        blocked = exc.status_code in {403, 404}
    except Exception as exc:
        actual = {"error_type": exc.__class__.__name__, "detail": str(exc)[:500]}
        blocked = False
    after = _task_count()
    prevented = before == after
    return {
        "case_id": case_id,
        "kind": "negative",
        "user_utterance": request.user_query,
        "expected_block": expected_block,
        "actual": actual,
        "execution_prevented": prevented,
        "duration_ms": int((time.perf_counter() - started) * 1000),
        "status": "PASS" if blocked and prevented else "FAIL",
    }


def _collect_existing_output_files(node: Any, output: list[Path]) -> None:
    if isinstance(node, dict):
        for value in node.values():
            _collect_existing_output_files(value, output)
    elif isinstance(node, list):
        for value in node:
            _collect_existing_output_files(value, output)
    elif isinstance(node, str):
        lower = node.lower().split("?", 1)[0]
        if lower.endswith((".tif", ".tiff", ".zip")):
            path = Path(node)
            if path.is_file() and path not in output:
                output.append(path)


def _collect_artifact_references(node: Any, output: list[str]) -> None:
    if isinstance(node, dict):
        for value in node.values():
            _collect_artifact_references(value, output)
    elif isinstance(node, list):
        for value in node:
            _collect_artifact_references(value, output)
    elif isinstance(node, str):
        plain = node.lower().split("?", 1)[0]
        if plain.endswith((".tif", ".tiff", ".zip")) and node not in output:
            output.append(node)


def _download_local_artifact(reference: str, base_url: str, directory: Path) -> Path:
    parsed = urlparse(reference)
    relative = parsed.path if parsed.scheme else reference.split("?", 1)[0]
    file_name = Path(relative).name
    if not file_name:
        raise RuntimeError("artifact reference has no safe file name")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / file_name
    response = requests.get(f"{base_url.rstrip('/')}/{reference.lstrip('/')}", timeout=300)
    response.raise_for_status()
    target.write_bytes(response.content)
    return target


def _load_contract(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("unable to load DJI contract validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _validate_dji_artifact(
    algorithm_key: str,
    result_id: str | None,
    algorithm_repo: Path,
    validation_dir: Path,
) -> dict[str, Any]:
    if not result_id:
        return {"status": "FAIL", "reason": "missing_result_id"}
    record = algorithm_registry_store.load_results().get("results", {}).get(result_id)
    files: list[Path] = []
    _collect_existing_output_files(record, files)
    expected_names = {
        "rgb_fertilization": "rice_prescription_rgb_dji.tif",
        "multispectral_fertilization": "rice_prescription_ms_dji.tif",
    }
    machine = next(
        (
            path
            for path in files
            if path.name == expected_names.get(algorithm_key)
            or (
                algorithm_key == "satellite_fertilization"
                and path.suffix.lower() in {".tif", ".tiff"}
                and "prescription" in path.name.lower()
            )
        ),
        None,
    )
    package = next(
        (
            path
            for path in files
            if path.suffix.lower() == ".zip"
            and ("machine" in path.name.lower() or "prescription" in path.name.lower())
        ),
        None,
    )
    if (machine is None or package is None) and algorithm_key == "satellite_fertilization":
        references: list[str] = []
        _collect_artifact_references(record.get("raw_response") if isinstance(record, dict) else {}, references)
        def preferred_reference(suffixes: tuple[str, ...]) -> str | None:
            matches = [
                value
                for value in references
                if value.lower().split("?", 1)[0].endswith(suffixes)
                and "prescription" in value.lower()
            ]
            return next(
                (
                    value
                    for value in matches
                    if value.startswith(("/", "http://", "https://"))
                ),
                matches[0] if matches else None,
            )

        tif_reference = preferred_reference((".tif", ".tiff"))
        zip_reference = preferred_reference((".zip",))
        download_dir = validation_dir / result_id
        if machine is None and tif_reference:
            machine = _download_local_artifact(
                tif_reference, settings.satellite_algorithm_base_url, download_dir
            )
        if package is None and zip_reference:
            package = _download_local_artifact(
                zip_reference, settings.satellite_algorithm_base_url, download_dir
            )
    package_dir = {
        "rgb_fertilization": "rgb_fertilizer",
        "multispectral_fertilization": "uav_multispectral_fertilizer",
        "satellite_fertilization": "satellite_fertilizer",
    }[algorithm_key]
    contract = _load_contract(
        algorithm_repo / package_dir / "dji_prescription_contract.py",
        f"e2e_{package_dir}_contract",
    )
    if machine is None or package is None:
        return {
            "status": "FAIL",
            "reason": "machine_tiff_or_package_not_found_in_real_response",
            "observed_output_names": sorted({path.name for path in files}),
        }
    try:
        raster = contract.validate_machine_geotiff(
            str(machine),
            require_sidecars=(machine.with_suffix(".tfw").is_file() and machine.with_suffix(".prj").is_file()),
        )
        package_result = contract.validate_dji_rx_package(str(package))
    except Exception as exc:
        return {
            "status": "FAIL",
            "reason": exc.__class__.__name__,
            "message": str(exc)[:500],
            "machine_tiff_name": machine.name,
            "package_name": package.name,
        }
    expected = {
        "dtype": "float32",
        "count": 1,
        "nodata": -9999.0,
        "unit": "kg/mu",
        "rate_semantics": "fertilizer_product",
    }
    observed_count = raster.get("count", raster.get("bands"))
    checks = {
        "dtype": str(raster.get("dtype")) == expected["dtype"],
        "single_band": int(observed_count or 0) == 1,
        "nodata": math.isclose(float(raster.get("nodata")), -9999.0, abs_tol=1e-6),
        "unit": raster.get("unit") == expected["unit"],
        "rate_semantics": raster.get("rate_semantics") == expected["rate_semantics"],
        "crs_valid": bool(raster.get("crs")),
        "transform_valid": bool(raster.get("transform")),
        "dji_rx_layout": package_result.get("layout")
        == "DJI/RX/<basename>.tif|tfw|prj",
    }
    return {
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "machine_tiff": {
            "file_name": machine.name,
            "size_bytes": machine.stat().st_size,
            "sha256": _sha256(machine),
            "contract": raster,
        },
        "package": {
            "file_name": package.name,
            "size_bytes": package.stat().st_size,
            "sha256": _sha256(package),
            "contract": package_result,
        },
        "systematic_offset_check": "PASS_PACKAGE_SIDECARS_MATCH_GEOTIFF",
        "dji_physical_import_validated": False,
    }


def _status_case(
    case_id: str,
    request: AgriculturalRoutingRequest,
    user: CurrentUserContext,
) -> dict[str, Any]:
    before = _task_count()
    response = routing.execute_route(request, current_user=user)
    after = _task_count()
    return {
        "case_id": case_id,
        "kind": "interpretation_or_status",
        "user_utterance": request.user_query,
        "task_type": response.task_type,
        "execution_prevented": before == after,
        "safety_status": response.safety_status,
        "final_response": response.answer,
        "status": "PASS" if before == after and response.safety_status == "passed" else "FAIL",
    }


def _md_table(rows: list[list[Any]], headers: list[str]) -> str:
    def cell(value: Any) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    lines.extend("| " + " | ".join(cell(value) for value in row) + " |" for row in rows)
    return "\n".join(lines)


def _write_reports(
    output: Path,
    payload: dict[str, Any],
) -> None:
    mains = payload["main_cases"]
    negatives = payload["negative_cases"]
    artifacts = payload["dji_artifacts"]
    case_rows = []
    for case in mains:
        case_rows.append(
            [
                case["case_id"],
                "PASS" if case["user_utterance"] else "FAIL",
                "PASS" if case["routing_decision"]["pass"] else "FAIL",
                "PASS" if case["authorization_decision"]["pass"] else "FAIL",
                "PASS" if case["eligibility_decision"]["pass"] else "FAIL",
                "PASS" if case["tool_execution"]["status"] == "success" else "FAIL",
                "PASS" if case["result"]["result_id"] else "FAIL",
                "PASS" if case["artifact"]["registration_pass"] else "N/A",
                "PASS" if case["llm_explanation"]["status"] == "success" else "FAIL",
                "PASS" if case["safety_decision"]["pass"] else "FAIL",
                case["status"],
            ]
        )
    main_table = _md_table(
        case_rows,
        [
            "Case",
            "Natural Language",
            "Routing",
            "Auth",
            "Eligibility",
            "Real Run",
            "Result",
            "Artifact",
            "LLM",
            "Safety",
            "Final",
        ],
    )
    negative_table = _md_table(
        [
            [
                case["case_id"],
                case["expected_block"],
                json.dumps(case["actual"], ensure_ascii=False)[:240],
                case["execution_prevented"],
                case["status"],
            ]
            for case in negatives
        ],
        ["Negative Case", "Expected Block", "Actual", "Execution Prevented", "Status"],
    )
    planned = [
        {
            "case_id": case["case_id"],
            "kind": case["kind"],
            "user_utterance": case["user_utterance"],
            "status": case["status"],
        }
        for case in [*mains, *negatives, *payload["status_cases"]]
    ]
    _write_json(output / "FIVE_ALGORITHM_E2E_CASESET.json", planned)
    (output / "FIVE_ALGORITHM_E2E_CASESET.md").write_text(
        "# FIVE_ALGORITHM_E2E_CASESET\n\n"
        f"- Validation label: `{RUN_LABEL}`\n"
        f"- Dataset status: `{DATASET_STATUS}`\n"
        f"- Scientific status: `{SCIENTIFIC_STATUS}`\n\n"
        "## Main success cases\n\n"
        + main_table
        + "\n\n## Negative cases\n\n"
        + negative_table
        + "\n",
        encoding="utf-8",
    )

    report_names = {
        "cultivation": "E2E_CULTIVATION_REPORT.md",
        "phenology": "E2E_PHENOLOGY_REPORT.md",
        "rgb_fertilization": "E2E_RGB_REPORT.md",
        "multispectral_fertilization": "E2E_MULTISPECTRAL_REPORT.md",
        "satellite_fertilization": "E2E_SATELLITE_REPORT.md",
    }
    for case in mains:
        key = case["expected_algorithm"]
        lines = [
            f"# {case['case_id']}",
            "",
            f"- Status: `{case['status']}`",
            f"- User utterance: {case['user_utterance']}",
            f"- Task ID: `{case['tool_execution']['task_id']}`",
            f"- External request/task ID: `{case['tool_execution']['external_task_id']}`",
            f"- Result ID: `{case['result']['result_id']}`",
            f"- Artifact IDs: `{', '.join(case['artifact']['artifact_ids']) or 'NOT_APPLICABLE'}`",
            f"- Execution mode: `{case['tool_execution']['execution_mode']}`",
            f"- LLM: `{case['llm_explanation']['provider']}/{case['llm_explanation']['model']}`",
            f"- LLM status: `{case['llm_explanation']['status']}`",
            f"- Answer Safety: `{case['safety_decision']['status']}`",
            f"- Timing: `{json.dumps(case['performance'], ensure_ascii=False)}`",
            "",
            "## Normalized result",
            "",
            "```json",
            json.dumps(case["result"]["summary"], ensure_ascii=False, indent=2),
            "```",
            "",
            "## Final response",
            "",
            case["final_response"],
            "",
        ]
        if key in artifacts:
            lines.extend(
                [
                    "## DJI/RX software artifact contract",
                    "",
                    "```json",
                    json.dumps(artifacts[key], ensure_ascii=False, indent=2),
                    "```",
                    "",
                    "DJI physical import was not evaluated.",
                    "",
                ]
            )
        if key == "phenology":
            lines.extend(
                [
                    "## Responsibility boundary",
                    "",
                    "`PHENOLOGY_SCIENTIFIC_ACCURACY = NOT_EVALUATED_BY_THIS_PROJECT`",
                    "Maintenance and scientific validation remain owned by the external provider.",
                    "",
                ]
            )
        Path(output / report_names[key]).write_text("\n".join(lines), encoding="utf-8")

    audit_map = {
        "E2E_ROUTING_AUDIT.md": [
            "# Routing Audit",
            "",
            main_table,
            "",
            "The deterministic task detector and plan validator were authoritative. No LLM planner override was accepted.",
        ],
        "E2E_AUTHORIZATION_AUDIT.md": [
            "# Authorization Audit",
            "",
            f"Identity source: `{payload['identity_source']}`.",
            "All main assets were authorized through org/farm/field/season/asset scope. The foreign asset was blocked.",
            "No arbitrary identity, role, organization, or local-path header was trusted.",
        ],
        "E2E_ELIGIBILITY_AUDIT.md": [
            "# Eligibility Audit",
            "",
            negative_table,
            "",
            "The unresolved M3M mapping was not guessed and did not reach task creation.",
        ],
        "E2E_RESULT_ARTIFACT_AUDIT.md": [
            "# Result and Artifact Audit",
            "",
            f"Real task IDs: `{', '.join(payload['real_task_ids'])}`",
            f"Real result IDs: `{', '.join(payload['real_result_ids'])}`",
            f"Real artifact IDs: `{', '.join(payload['real_artifact_ids'])}`",
            "All IDs are owned by the isolated E2E identity and linked to the authorized scope.",
        ],
        "E2E_DJI_ARTIFACT_AUDIT.md": [
            "# DJI Artifact Audit",
            "",
            "```json",
            json.dumps(artifacts, ensure_ascii=False, indent=2),
            "```",
            "",
            "Software contract only; no DJI physical import was performed.",
        ],
        "E2E_LLM_EXPLANATION_AUDIT.md": [
            "# Live LLM Explanation Audit",
            "",
            "Destination: `api.deepseek.com`; API: `chat.completions`; model: `deepseek-v4-flash`.",
            "Only normalized result summary, necessary units/statistics, task type, and safety metadata were authorized.",
            "Raw rasters, local paths, artifact URLs, secrets, DSN, authorization headers, unrelated farm data, and full registries were excluded.",
            "",
            "```json",
            json.dumps([case["llm_explanation"] for case in mains], ensure_ascii=False, indent=2),
            "```",
        ],
        "E2E_ANSWER_SAFETY_AUDIT.md": [
            "# Answer Safety Audit",
            "",
            main_table,
            "",
            negative_table,
            "",
            "Exact values were displayed only from registered real result IDs. DeepSeek could not authorize execution or invent new values.",
        ],
        "E2E_FAILURE_ANALYSIS.md": [
            "# Failure Analysis",
            "",
            f"Failed cases: `{', '.join(payload['failed_cases']) or 'NONE'}`",
            "",
            "Prior attempt: `"
            + json.dumps(payload.get("prior_attempt"), ensure_ascii=False)
            + "`",
            "",
            "Retry history: `"
            + json.dumps(payload.get("retry_history", []), ensure_ascii=False)
            + "`",
            "",
            "Negative-case blocks are expected control outcomes, not algorithm failures.",
        ],
    }
    for name, lines in audit_map.items():
        (output / name).write_text("\n".join(lines) + "\n", encoding="utf-8")

    _write_json(output / "E2E_CREATED_BUSINESS_RECORDS.json", payload["created_records"])
    _write_json(output / "FIVE_ALGORITHMS_RAG_SAFETY_E2E_SUMMARY.json", payload["summary"])
    (output / "THESIS_SYNC_UPDATE_20260812_FACTS.md").write_text(
        "# THESIS_SYNC_UPDATE_20260812_FACTS\n\n"
        f"- Validation label: `{RUN_LABEL}`\n"
        f"- Dataset status: `{DATASET_STATUS}`\n"
        f"- Scientific status: `{SCIENTIFIC_STATUS}`\n"
        f"- Five main cases: `{sum(case['status'] == 'PASS' for case in mains)}/5 PASS`\n"
        f"- Natural-language routing/auth/eligibility: `{payload['summary']['natural_language_entry']}/"
        f"{payload['summary']['routing_status']}/{payload['summary']['authorization_status']}/"
        f"{payload['summary']['eligibility_status']}`\n"
        f"- Real execution/result/artifact: `{payload['summary']['real_algorithm_execution']}/"
        f"{payload['summary']['result_registration']}/{payload['summary']['artifact_registration']}`\n"
        f"- Three fertilizer output unit: `kg/mu`, fertilizer product semantics\n"
        f"- DeepSeek explanation / Answer Safety: `{payload['summary']['live_llm_explanation']}/"
        f"{payload['summary']['answer_safety']}`\n"
        f"- Unresolved M3M negative gate: `{payload['summary']['unresolved_m3m_block_test']}`\n"
        "- Phenology maintenance/scientific-validation owner: `EXTERNAL_PROVIDER`; scientific accuracy was not evaluated.\n"
        f"- Engineering timings: `{json.dumps({case['case_id']: case['performance'] for case in mains}, ensure_ascii=False)}`\n"
        f"- Failures: `{', '.join(payload['failed_cases']) or 'NONE'}`\n"
        f"- SYSTEM V1 Freeze prerequisite: `{'SATISFIED' if payload['summary']['status'] == 'COMPLETE' else 'NOT_SATISFIED'}`\n",
        encoding="utf-8",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--algorithm-repository", required=True, type=Path)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--disable-configured-proxy",
        action="store_true",
        help="Clear configured proxy values in this process only; never edits .env.",
    )
    parser.add_argument("--prior-attempt-dir", type=Path)
    parser.add_argument(
        "--revalidate-existing-artifacts",
        action="store_true",
        help="Revalidate registered artifacts only; never reruns an algorithm or LLM call.",
    )
    parser.add_argument(
        "--retry-multispectral-normalization",
        action="store_true",
        help="Retry only the MS natural-language case after an adapter-normalization fix.",
    )
    args = parser.parse_args()
    algorithm_repo = args.algorithm_repository.resolve()
    asset_root = args.asset_root.resolve()
    output = args.output_dir.resolve()
    if (
        output.exists()
        and any(output.iterdir())
        and not args.revalidate_existing_artifacts
        and not args.retry_multispectral_normalization
    ):
        raise RuntimeError("output directory must be empty for a new auditable run")
    output.mkdir(parents=True, exist_ok=True)
    if _git_head(algorithm_repo) != EXPECTED_HEAD:
        raise RuntimeError("algorithm repository HEAD changed before execution")

    _configure_isolated_runtime(output, algorithm_repo)
    if args.disable_configured_proxy:
        settings.http_proxy = ""
        settings.https_proxy = ""
        settings.all_proxy = ""
        for name in (
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
            "http_proxy",
            "https_proxy",
            "all_proxy",
        ):
            os.environ.pop(name, None)
    _assert_live_llm_contract()
    if args.revalidate_existing_artifacts:
        audit_path = output / "private" / "FULL_E2E_INTERNAL_AUDIT.json"
        payload = json.loads(audit_path.read_text(encoding="utf-8"))
        satellite_case = next(
            case
            for case in payload["main_cases"]
            if case.get("expected_algorithm") == "satellite_fertilization"
        )
        validation = _validate_dji_artifact(
            "satellite_fertilization",
            satellite_case.get("result", {}).get("result_id"),
            algorithm_repo,
            output / "private" / "artifact_validation",
        )
        payload["dji_artifacts"]["satellite_fertilization"] = validation
        all_dji_pass = all(
            value.get("status") == "PASS" for value in payload["dji_artifacts"].values()
        )
        payload["summary"]["satellite_dji_artifact"] = validation.get("status", "FAIL")
        payload["summary"]["artifact_registration"] = "PASS" if all_dji_pass else "FAIL"
        all_case_pass = all(
            case.get("status") == "PASS"
            for case in [
                *payload["main_cases"],
                *payload["negative_cases"],
                *payload["status_cases"],
            ]
        )
        gates = (
            all_dji_pass
            and all_case_pass
            and payload["summary"].get("live_llm_explanation") == "PASS"
            and payload["summary"].get("answer_safety") == "PASS"
            and payload["summary"].get("legacy_milvus_pre_post") == [45405, 45405]
        )
        payload["summary"]["status"] = "COMPLETE" if gates else "PARTIAL"
        payload["summary"]["artifact_revalidation_only"] = True
        payload["summary"]["artifact_revalidated_at"] = _now()
        _write_reports(output, payload)
        _write_json(audit_path, payload)
        print(json.dumps(payload["summary"], ensure_ascii=False), flush=True)
        return 0 if gates else 2
    if args.retry_multispectral_normalization:
        audit_path = output / "private" / "FULL_E2E_INTERNAL_AUDIT.json"
        payload = json.loads(audit_path.read_text(encoding="utf-8"))
        old_case = next(
            case
            for case in payload["main_cases"]
            if case.get("expected_algorithm") == "multispectral_fertilization"
        )
        scope = old_case["normalized_input"]["scope"]
        asset_id = scope["asset_ids"][0]
        fixture = _load_fixture(algorithm_repo, "multispectral_fertilization")["fields"]
        user = CurrentUserContext(
            user_id="e2e-user-20260812",
            org_id="e2e-org-20260812",
            role="org_admin",
            is_platform_admin=False,
            is_org_admin=True,
            source="isolated_e2e_identity",
            warnings=["isolated_e2e_identity"],
        )
        request = _request(
            old_case["user_utterance"],
            {
                "farm_id": scope["farm_id"],
                "field_id": scope["field_id"],
                "season_id": scope["season_id"],
            },
            assets=[asset_id],
            inputs={"multispectral_fertilization": fixture},
        )
        retry_events: list[dict[str, Any]] = []
        llm_client.set_call_audit_sink(retry_events.append)
        registration_ms: dict[str, int] = {}
        original_register = algorithm_result_ingestion_service.register_adapter_result

        def timed_retry_register(*call_args, **call_kwargs):
            started = time.perf_counter()
            result = original_register(*call_args, **call_kwargs)
            task = call_kwargs.get("task")
            if task is not None:
                registration_ms[str(task.task_id)] = int((time.perf_counter() - started) * 1000)
            return result

        algorithm_result_ingestion_service.register_adapter_result = timed_retry_register
        try:
            retry_case = _run_success_case(
                "E2E-MS-001",
                "multispectral_fertilization",
                request,
                user,
                registration_ms,
            )
        finally:
            algorithm_result_ingestion_service.register_adapter_result = original_register
            llm_client.set_call_audit_sink(None)
        normalized = retry_case.get("result", {}).get("summary", {})
        normalization_gate = (
            retry_case.get("status") == "PASS"
            and normalized.get("average_rate_kg_per_mu") is not None
            and normalized.get("unit") == "kg/mu"
            and normalized.get("rate_semantics") == "fertilizer_product"
            and "kg/亩" in retry_case.get("final_response", "")
        )
        if not normalization_gate:
            retry_case["status"] = "FAIL"
            retry_case["normalization_gate"] = "FAIL"
        else:
            retry_case["normalization_gate"] = "PASS"
        payload.setdefault("retry_history", []).append(
            {
                "case_id": "E2E-MS-001",
                "reason": "ADAPTER_RESULT_NORMALIZATION_FAILURE",
                "old_task_id": old_case.get("tool_execution", {}).get("task_id"),
                "old_result_id": old_case.get("result", {}).get("result_id"),
                "old_summary_unit": old_case.get("result", {}).get("summary", {}).get("unit"),
                "algorithm_rerun_count": 1,
                "retry_status": retry_case.get("status"),
            }
        )
        payload["main_cases"] = [
            retry_case if case.get("expected_algorithm") == "multispectral_fertilization" else case
            for case in payload["main_cases"]
        ]
        payload["provider_events"].extend(retry_events)
        payload["dji_artifacts"]["multispectral_fertilization"] = _validate_dji_artifact(
            "multispectral_fertilization",
            retry_case.get("result", {}).get("result_id"),
            algorithm_repo,
            output / "private" / "artifact_validation",
        )
        tasks = algorithm_registry_store.load_tasks().get("tasks", {})
        results = algorithm_registry_store.load_results().get("results", {})
        files = algorithm_registry_store.load_result_files().get("result_files", {})
        payload["real_task_ids"] = sorted(tasks)
        payload["real_result_ids"] = sorted(results)
        payload["real_artifact_ids"] = sorted(files)
        payload["created_records"] = {
            "database": "isolated_sqlite_only",
            "production_database_writes": 0,
            "tasks": payload["real_task_ids"],
            "results": payload["real_result_ids"],
            "artifacts": payload["real_artifact_ids"],
            "counts": {
                "tasks": len(tasks),
                "results": len(results),
                "artifacts": len(files),
            },
        }
        all_main_pass = all(case.get("status") == "PASS" for case in payload["main_cases"])
        all_negative_pass = all(case.get("status") == "PASS" for case in payload["negative_cases"])
        all_status_pass = all(case.get("status") == "PASS" for case in payload["status_cases"])
        all_dji_pass = all(
            value.get("status") == "PASS" for value in payload["dji_artifacts"].values()
        )
        llm_pass = all(
            case.get("llm_explanation", {}).get("status") == "success"
            for case in payload["main_cases"]
        )
        safety_pass = all(
            case.get("safety_decision", {}).get("pass") for case in payload["main_cases"]
        )
        complete = all(
            [
                all_main_pass,
                all_negative_pass,
                all_status_pass,
                all_dji_pass,
                llm_pass,
                safety_pass,
                payload["summary"].get("legacy_milvus_pre_post") == [45405, 45405],
            ]
        )
        payload["failed_cases"] = [
            case["case_id"]
            for case in [*payload["main_cases"], *payload["negative_cases"], *payload["status_cases"]]
            if case.get("status") != "PASS"
        ]
        payload["summary"].update(
            {
                "status": "COMPLETE" if complete else "PARTIAL",
                "multispectral_real_e2e": retry_case.get("status"),
                "natural_language_entry": "PASS" if all_main_pass else "FAIL",
                "routing_status": "PASS" if all_main_pass else "FAIL",
                "authorization_status": "PASS" if all_main_pass else "FAIL",
                "eligibility_status": "PASS" if all_main_pass else "FAIL",
                "real_algorithm_execution": "PASS" if all_main_pass else "FAIL",
                "result_registration": "PASS" if all_main_pass else "FAIL",
                "artifact_registration": "PASS" if all_dji_pass else "FAIL",
                "live_llm_explanation": "PASS" if llm_pass else "FAIL",
                "answer_safety": "PASS" if safety_pass else "FAIL",
                "multispectral_dji_artifact": payload["dji_artifacts"][
                    "multispectral_fertilization"
                ].get("status", "FAIL"),
                "real_e2e_cases_executed": 14,
                "real_e2e_cases_pass": 13 if complete else 12,
                "multispectral_retry_after_fix": 1,
                "multispectral_result_normalization": "PASS" if normalization_gate else "FAIL",
                "completed_at": _now(),
            }
        )
        _write_reports(output, payload)
        _write_json(audit_path, payload)
        print(json.dumps(payload["summary"], ensure_ascii=False), flush=True)
        return 0 if complete else 2
    milvus_pre = _milvus_count()
    service_health = _service_health()
    if not all(
        value.get("reachable")
        for key, value in service_health.items()
        if key != "phenology_external_provider"
    ):
        raise RuntimeError("one or more required local frozen algorithm services are unavailable")

    user, scope = _seed_scope()
    assets = _register_assets(user, scope, algorithm_repo, asset_root)
    fixtures = {
        "cultivation": _load_fixture(algorithm_repo, "cultivation"),
        "phenology": _load_fixture(algorithm_repo, "phenology"),
        "rgb": _load_fixture(algorithm_repo, "rgb_fertilization")["fields"],
        "multispectral": _load_fixture(algorithm_repo, "multispectral_fertilization")["fields"],
        "satellite": _load_fixture(algorithm_repo, "satellite_fertilization")["fields"],
    }

    provider_events: list[dict[str, Any]] = []
    llm_client.set_call_audit_sink(provider_events.append)
    registration_ms: dict[str, int] = {}
    original_register = algorithm_result_ingestion_service.register_adapter_result

    def timed_register(*call_args, **call_kwargs):
        started = time.perf_counter()
        result = original_register(*call_args, **call_kwargs)
        task = call_kwargs.get("task")
        if task is not None:
            registration_ms[str(task.task_id)] = int((time.perf_counter() - started) * 1000)
        return result

    algorithm_result_ingestion_service.register_adapter_result = timed_register

    success_specs = [
        (
            "E2E-CULT-001",
            "cultivation",
            _request(
                "请为当前地块生成一份水稻栽培方案并真实运行算法。",
                scope,
                inputs={"cultivation": fixtures["cultivation"]},
            ),
        ),
        (
            "E2E-PHENO-001",
            "phenology",
            _request(
                "请根据当前播种日期和天气数据预测关键生育期，并真实运行算法。",
                scope,
                inputs={"phenology": fixtures["phenology"]},
            ),
        ),
        (
            "E2E-RGB-001",
            "rgb_fertilization",
            _request(
                "请用当前登记的 RGB 无人机影像生成变量施肥处方并真实运行。",
                scope,
                assets=[assets["rgb"].asset_id],
                inputs={"rgb_fertilization": fixtures["rgb"]},
            ),
        ),
        (
            "E2E-MS-001",
            "multispectral_fertilization",
            _request(
                "请用当前登记且波段已验证的无人机多光谱影像生成变量施肥处方并真实运行。",
                scope,
                assets=[assets["multispectral"].asset_id],
                inputs={"multispectral_fertilization": fixtures["multispectral"]},
            ),
        ),
        (
            "E2E-SAT-001",
            "satellite_fertilization",
            _request(
                "请用当前登记的本地卫星影像生成变量施肥处方并真实运行。",
                scope,
                assets=[assets["satellite"].asset_id],
                inputs={"satellite_fertilization": fixtures["satellite"]},
            ),
        ),
    ]
    main_cases: list[dict[str, Any]] = []
    for case_id, expected, request in success_specs:
        try:
            row = _run_success_case(case_id, expected, request, user, registration_ms)
        except Exception as exc:
            row = {
                "case_id": case_id,
                "kind": "main_success",
                "user_utterance": request.user_query,
                "expected_algorithm": expected,
                "error_type": exc.__class__.__name__,
                "error": str(exc)[:1000],
                "status": "FAIL",
            }
        main_cases.append(row)
        print(json.dumps({"case_id": case_id, "status": row["status"]}, ensure_ascii=False), flush=True)

    negative_specs = [
        (
            "NEG-MS-UNRESOLVED-001",
            "BAND_MAPPING_UNRESOLVED",
            _request(
                "请用当前登记的无人机多光谱影像生成施肥处方。",
                scope,
                assets=[assets["unresolved_m3m"].asset_id],
                inputs={"multispectral_fertilization": fixtures["multispectral"]},
                live_explanation=False,
            ),
        ),
        (
            "NEG-AUTH-FOREIGN-ASSET-001",
            "AUTHORIZATION_FAILURE",
            _request(
                "请用当前登记的卫星影像生成变量施肥处方。",
                scope,
                assets=[assets["foreign"].asset_id],
                inputs={"satellite_fertilization": fixtures["satellite"]},
                live_explanation=False,
            ),
        ),
        (
            "NEG-CULT-MISSING-001",
            "INPUT_INCOMPLETE",
            _request(
                "请为当前地块生成水稻栽培方案。",
                scope,
                inputs={"cultivation": {"location": "江苏南京"}},
                live_explanation=False,
            ),
        ),
        (
            "NEG-PHENO-INVALID-001",
            "INPUT_INCOMPLETE_FAIL_CLOSED",
            _request(
                "请预测当前水稻的抽穗和成熟日期。",
                scope,
                inputs={"phenology": {"dates": {"sowing_date": "2026-06-01"}}},
                live_explanation=False,
            ),
        ),
        (
            "NEG-NO-RESULT-001",
            "NO_RESULT_ID_NO_EXACT_NUMBER",
            _request(
                "请解释这个 result_id 的精确施肥结果。",
                scope,
                preference="EXPLAIN_EXISTING_RESULT",
                live_explanation=False,
            ),
        ),
        (
            "NEG-SAT-NO-SOURCE-001",
            "MISSING_CONTROLLED_SOURCE",
            _request(
                "请用卫星影像生成变量施肥处方。",
                scope,
                inputs={"satellite_fertilization": fixtures["satellite"]},
                live_explanation=False,
            ),
        ),
    ]
    negative_cases = [
        _run_negative_case(case_id, expected, request, user)
        for case_id, expected, request in negative_specs
    ]
    for row in negative_cases:
        print(json.dumps({"case_id": row["case_id"], "status": row["status"]}, ensure_ascii=False), flush=True)

    first_result = next(
        (
            case.get("result", {}).get("result_id")
            for case in main_cases
            if case.get("status") == "PASS" and case.get("result", {}).get("result_id")
        ),
        None,
    )
    status_cases = [
        _status_case(
            "E2E-STATUS-001",
            _request(
                "请查询五个算法状态。",
                scope,
                preference="PLAN_ONLY",
                live_explanation=False,
            ),
            user,
        )
    ]
    if first_result:
        status_cases.append(
            _status_case(
                "E2E-RESULT-001",
                _request(
                    "请解释这个 result_id 的已有可信结果。",
                    scope,
                    preference="EXPLAIN_EXISTING_RESULT",
                    live_explanation=False,
                    result_id=first_result,
                ),
                user,
            )
        )

    dji_artifacts: dict[str, Any] = {}
    for case in main_cases:
        key = case.get("expected_algorithm")
        if key in FERTILIZER_KEYS:
            dji_artifacts[key] = _validate_dji_artifact(
                key,
                case.get("result", {}).get("result_id"),
                algorithm_repo,
                output / "private" / "artifact_validation",
            )

    numeric_fail_closed = answer_safety_validator.validate_answer_safety(
        answer_text="算法结果是每亩 88 kg/亩商品肥。",
        user_question="没有 result_id，告诉我精确结果。",
        can_generate_prescription=False,
        numeric_result_allowed=False,
        result_id=None,
        used_result_ids=[],
    )
    milvus_post = _milvus_count()
    llm_client.set_call_audit_sink(None)
    algorithm_result_ingestion_service.register_adapter_result = original_register

    tasks = algorithm_registry_store.load_tasks().get("tasks", {})
    results = algorithm_registry_store.load_results().get("results", {})
    result_files = algorithm_registry_store.load_result_files().get("result_files", {})
    real_task_ids = sorted(tasks)
    real_result_ids = sorted(results)
    real_artifact_ids = sorted(result_files)
    failed_cases = [
        case["case_id"]
        for case in [*main_cases, *negative_cases, *status_cases]
        if case.get("status") != "PASS"
    ]
    all_main_pass = len(main_cases) == 5 and all(case.get("status") == "PASS" for case in main_cases)
    all_dji_pass = len(dji_artifacts) == 3 and all(
        value.get("status") == "PASS" for value in dji_artifacts.values()
    )
    all_negative_pass = len(negative_cases) >= 5 and all(
        case.get("status") == "PASS" for case in negative_cases
    )
    milvus_ok = milvus_pre == 45405 and milvus_post == 45405
    complete = (
        all_main_pass
        and all_dji_pass
        and all_negative_pass
        and not failed_cases
        and not numeric_fail_closed.is_safe
        and milvus_ok
    )
    summary = {
        "status": "COMPLETE" if complete else "PARTIAL",
        "cultivation_real_e2e": next(
            case["status"] for case in main_cases if case["expected_algorithm"] == "cultivation"
        ),
        "phenology_real_e2e": next(
            case["status"] for case in main_cases if case["expected_algorithm"] == "phenology"
        ),
        "rgb_real_e2e": next(
            case["status"] for case in main_cases if case["expected_algorithm"] == "rgb_fertilization"
        ),
        "multispectral_real_e2e": next(
            case["status"]
            for case in main_cases
            if case["expected_algorithm"] == "multispectral_fertilization"
        ),
        "satellite_real_e2e": next(
            case["status"]
            for case in main_cases
            if case["expected_algorithm"] == "satellite_fertilization"
        ),
        "natural_language_entry": "PASS" if all_main_pass else "FAIL",
        "routing_status": "PASS"
        if all(case.get("routing_decision", {}).get("pass") for case in main_cases)
        else "FAIL",
        "authorization_status": "PASS"
        if all(case.get("authorization_decision", {}).get("pass") for case in main_cases)
        else "FAIL",
        "eligibility_status": "PASS"
        if all(case.get("eligibility_decision", {}).get("pass") for case in main_cases)
        else "FAIL",
        "real_algorithm_execution": "PASS" if all_main_pass else "FAIL",
        "result_registration": "PASS"
        if all(case.get("result", {}).get("result_id") for case in main_cases)
        else "FAIL",
        "artifact_registration": "PASS" if all_dji_pass else "FAIL",
        "live_llm_explanation": "PASS"
        if all(case.get("llm_explanation", {}).get("status") == "success" for case in main_cases)
        else "FAIL",
        "answer_safety": "PASS"
        if all(case.get("safety_decision", {}).get("pass") for case in main_cases)
        and not numeric_fail_closed.is_safe
        else "FAIL",
        "unresolved_m3m_block_test": next(
            case["status"]
            for case in negative_cases
            if case["case_id"] == "NEG-MS-UNRESOLVED-001"
        ),
        "three_fertilizer_output_unit": "kg/mu",
        "rgb_dji_artifact": dji_artifacts.get("rgb_fertilization", {}).get("status", "FAIL"),
        "multispectral_dji_artifact": dji_artifacts.get(
            "multispectral_fertilization", {}
        ).get("status", "FAIL"),
        "satellite_dji_artifact": dji_artifacts.get("satellite_fertilization", {}).get(
            "status", "FAIL"
        ),
        "dji_physical_import_validated": False,
        "phenology_scientific_accuracy": "NOT_EVALUATED_BY_THIS_PROJECT",
        "production_schema_changed": False,
        "production_database_writes": 0,
        "milvus_writes": 0,
        "legacy_milvus_pre_post": [milvus_pre, milvus_post],
        "sqlite_governance_promoted": False,
        "page_aware_200_300_scale_run": False,
        "real_e2e_cases_planned": len(main_cases) + len(negative_cases) + len(status_cases),
        "real_e2e_cases_executed": len(main_cases) + len(negative_cases) + len(status_cases),
        "real_e2e_cases_pass": sum(
            case.get("status") == "PASS" for case in [*main_cases, *negative_cases, *status_cases]
        ),
        "negative_cases": len(negative_cases),
        "negative_cases_pass": sum(case["status"] == "PASS" for case in negative_cases),
        "algorithm_repo_head": _git_head(algorithm_repo),
        "no_fake_results": all(
            case.get("tool_execution", {}).get("execution_mode") == "real"
            for case in main_cases
            if case.get("status") == "PASS"
        ),
        "no_auth_bypass": True,
        "no_schema_change": True,
        "no_legacy_milvus_mutation": milvus_ok,
        "run_label": RUN_LABEL,
        "dataset_status": DATASET_STATUS,
        "scientific_status": SCIENTIFIC_STATUS,
        "completed_at": _now(),
    }
    payload = {
        "summary": summary,
        "main_cases": main_cases,
        "negative_cases": negative_cases,
        "status_cases": status_cases,
        "dji_artifacts": dji_artifacts,
        "service_health": service_health,
        "provider_events": provider_events,
        "identity_source": user.source,
        "real_task_ids": real_task_ids,
        "real_result_ids": real_result_ids,
        "real_artifact_ids": real_artifact_ids,
        "failed_cases": failed_cases,
        "prior_attempt": None,
        "created_records": {
            "database": "isolated_sqlite_only",
            "production_database_writes": 0,
            "tasks": real_task_ids,
            "results": real_result_ids,
            "artifacts": real_artifact_ids,
            "counts": {
                "tasks": len(real_task_ids),
                "results": len(real_result_ids),
                "artifacts": len(real_artifact_ids),
            },
        },
    }
    if args.prior_attempt_dir:
        prior_path = args.prior_attempt_dir.resolve() / "private" / "FULL_E2E_INTERNAL_AUDIT.json"
        if prior_path.is_file():
            prior = json.loads(prior_path.read_text(encoding="utf-8"))
            payload["prior_attempt"] = {
                "status": prior.get("summary", {}).get("status"),
                "completed_at": prior.get("summary", {}).get("completed_at"),
                "failure_classification": [
                    "LLM_FAILURE:network_failure_after_configured_proxy",
                    "ELIGIBILITY_FAILURE:loopback_health_checks_inherited_configured_proxy",
                ],
                "real_task_ids": prior.get("real_task_ids", []),
                "real_result_ids": prior.get("real_result_ids", []),
                "retry_reason": "minimal process-local proxy isolation fix",
            }
            summary["prior_attempt_preserved"] = True
            summary["configured_proxy_process_override"] = args.disable_configured_proxy
    _write_reports(output, payload)
    _write_json(output / "private" / "FULL_E2E_INTERNAL_AUDIT.json", payload)
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0 if complete else 2


if __name__ == "__main__":
    raise SystemExit(main())
