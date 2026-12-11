from __future__ import annotations

import hashlib
import json
import uuid
from copy import deepcopy
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters import algorithm_registry_store
from app.db.models import CultivationSamplingBinding, Farm, Field, GrowingSeason, SoilSamplePoint
from app.db.session import get_session_factory
from app.services import source_authority_service, weather_authority_service
from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from app.schemas.cultivation_contract import (
    CultivationBatchPreflight,
    CultivationBatchState,
    CultivationChildTaskState,
    CultivationExecutionInputs,
    CultivationFieldReadiness,
    CultivationFieldSelection,
    CultivationSampleValues,
    CultivationSamplingBindingResponse,
    CultivationSamplingBindingUpsert,
    CultivationSamplingCandidate,
    CultivationSamplingOptionsResponse,
)
from app.services import (
    algorithm_execution_service,
    algorithm_metadata_registry_service,
    algorithm_registry_service,
    data_scope_service,
)
from app.services.auth_context_service import CurrentUserContext


REQUIRED_SAMPLE_FIELDS = (
    "ph",
    "organic_matter_g_kg",
    "total_n_g_kg",
    "alkali_hydrolyzable_n_mg_kg",
    "available_p_mg_kg",
    "available_k_mg_kg",
)

REQUIRED_EXECUTION_FIELDS = (
    "target_yield_kg_per_mu",
    "seed_purity_percent",
    "germination_rate_percent",
    "emergence_rate_percent",
    "thousand_grain_weight_g",
)


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def _sample_values(point: SoilSamplePoint) -> CultivationSampleValues:
    return CultivationSampleValues(
        ph=point.ph,
        organic_matter_g_kg=point.organic_matter_g_kg,
        total_n_g_kg=point.total_n_g_kg,
        alkali_hydrolyzable_n_mg_kg=point.alkali_hydrolyzable_n_mg_kg,
        available_p_mg_kg=point.available_p_mg_kg,
        available_k_mg_kg=point.available_k_mg_kg,
        total_p_g_kg=point.total_p_g_kg,
        total_k_g_kg=point.total_k_g_kg,
    )


def _sample_blockers(point: SoilSamplePoint, *, farm_id: str, field_id: str, season_id: str) -> list[str]:
    blockers: list[str] = []
    if point.farm_id != farm_id:
        blockers.append("SAMPLE_FARM_MISMATCH")
    if point.field_id != field_id:
        blockers.append("SAMPLE_FIELD_MISMATCH")
    if point.season_id not in (None, season_id):
        blockers.append("SAMPLE_SEASON_MISMATCH")
    if point.need_manual_review:
        blockers.append("SAMPLE_REVIEW_REQUIRED")
    missing = [key for key in REQUIRED_SAMPLE_FIELDS if getattr(point, key) is None]
    blockers.extend(f"SAMPLE_VALUE_MISSING:{key}" for key in missing)
    return blockers


def _candidate(point: SoilSamplePoint, *, farm_id: str, field_id: str, season_id: str) -> CultivationSamplingCandidate:
    blockers = _sample_blockers(point, farm_id=farm_id, field_id=field_id, season_id=season_id)
    return CultivationSamplingCandidate(
        sampling_point_id=point.id,
        sample_code=point.sample_code,
        sampled_at=_iso(point.sampled_at),
        source_file=point.source_file,
        confidence_level=point.confidence_level,
        need_manual_review=point.need_manual_review,
        status="INVALID" if blockers else "VALID",
        blocker_codes=blockers,
        values=_sample_values(point),
    )


def _authorized_scope(
    db: Session,
    current_user: CurrentUserContext,
    *,
    farm_id: str,
    field_id: str,
    season_id: str,
) -> tuple[Farm, Field, GrowingSeason]:
    farm, field, season = data_scope_service.ensure_resource_scope_for_user(
        db,
        current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
    )
    assert farm is not None and field is not None and season is not None
    return farm, field, season


def _binding(
    db: Session, *, org_id: str, field_id: str, season_id: str
) -> CultivationSamplingBinding | None:
    return db.scalar(
        select(CultivationSamplingBinding).where(
            CultivationSamplingBinding.org_id == org_id,
            CultivationSamplingBinding.field_id == field_id,
            CultivationSamplingBinding.season_id == season_id,
        )
    )


def _binding_blockers(
    binding: CultivationSamplingBinding,
    *,
    org_id: str,
    farm_id: str,
    field_id: str,
    season_id: str,
) -> list[str]:
    blockers: list[str] = []
    if binding.org_id != org_id:
        blockers.append("BINDING_ORG_MISMATCH")
    if binding.farm_id != farm_id:
        blockers.append("BINDING_FARM_MISMATCH")
    if binding.field_id != field_id:
        blockers.append("BINDING_FIELD_MISMATCH")
    if binding.season_id != season_id:
        blockers.append("BINDING_SEASON_MISMATCH")
    return blockers


def get_sampling_options(
    *, farm_id: str, field_id: str, season_id: str, current_user: CurrentUserContext
) -> CultivationSamplingOptionsResponse:
    with get_session_factory()() as db:
        _authorized_scope(
            db, current_user, farm_id=farm_id, field_id=field_id, season_id=season_id
        )
        current = _binding(db, org_id=current_user.org_id, field_id=field_id, season_id=season_id)
        points = list(
            db.scalars(
                select(SoilSamplePoint)
                .where(
                    SoilSamplePoint.org_id == current_user.org_id,
                    SoilSamplePoint.farm_id == farm_id,
                    SoilSamplePoint.field_id == field_id,
                )
                .order_by(
                    SoilSamplePoint.sampled_at.is_(None),
                    SoilSamplePoint.sampled_at.desc(),
                    SoilSamplePoint.sample_code,
                )
            )
        )
        return CultivationSamplingOptionsResponse(
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            current_binding_id=(
                current.binding_id
                if current and current.farm_id == farm_id
                else None
            ),
            current_sampling_point_id=(
                current.sampling_point_id
                if current and current.farm_id == farm_id
                else None
            ),
            candidates=[
                _candidate(point, farm_id=farm_id, field_id=field_id, season_id=season_id)
                for point in points
            ],
        )


def upsert_sampling_binding(
    field_id: str,
    payload: CultivationSamplingBindingUpsert,
    *,
    current_user: CurrentUserContext,
) -> CultivationSamplingBindingResponse:
    with get_session_factory()() as db:
        _authorized_scope(
            db,
            current_user,
            farm_id=payload.farm_id,
            field_id=field_id,
            season_id=payload.season_id,
        )
        point = data_scope_service.ensure_soil_sample_access_for_user(
            db, current_user, payload.effective_sampling_point_id
        )
        blockers = _sample_blockers(
            point,
            farm_id=payload.farm_id,
            field_id=field_id,
            season_id=payload.season_id,
        )
        if blockers:
            raise HTTPException(
                status_code=422,
                detail={"code": "INVALID_SAMPLING_BINDING", "blocker_codes": blockers},
            )
        item = _binding(
            db, org_id=current_user.org_id, field_id=field_id, season_id=payload.season_id
        )
        if item is None:
            item = CultivationSamplingBinding(
                binding_id=f"cult_binding_{uuid.uuid4().hex[:16]}",
                org_id=current_user.org_id,
                farm_id=payload.farm_id,
                field_id=field_id,
                season_id=payload.season_id,
                sampling_point_id=point.id,
                created_by=current_user.user_id,
                updated_by=current_user.user_id,
            )
            db.add(item)
        else:
            item.farm_id = payload.farm_id
            item.sampling_point_id = point.id
            item.updated_by = current_user.user_id
        db.commit()
        db.refresh(item)
        return CultivationSamplingBindingResponse(
            binding_id=item.binding_id,
            farm_id=item.farm_id,
            field_id=item.field_id,
            season_id=item.season_id,
            effective_sampling_point_id=item.sampling_point_id,
            sample_code=point.sample_code,
            sampled_at=_iso(point.sampled_at),
            updated_at=_iso(item.updated_at) or "",
        )


def _execution_blockers(
    farm: Farm,
    field: Field,
    season: GrowingSeason,
    inputs: CultivationExecutionInputs | None,
) -> list[str]:
    blockers: list[str] = []
    if not season.variety_name:
        blockers.append("CULTIVATION_INPUT_MISSING:variety_name")
    if not season.cultivation_method:
        blockers.append("CULTIVATION_INPUT_MISSING:cultivation_method")
    if not season.sowing_date:
        blockers.append("CULTIVATION_INPUT_MISSING:sowing_date")
    if field.centroid_lat is None or field.centroid_lon is None:
        blockers.append("CULTIVATION_INPUT_MISSING:field_coordinates")
    if not (farm.province or farm.city or farm.district or farm.address or farm.name):
        blockers.append("CULTIVATION_INPUT_MISSING:location")
    for key in REQUIRED_EXECUTION_FIELDS:
        if inputs is None or getattr(inputs, key) is None:
            blockers.append(f"CULTIVATION_INPUT_MISSING:{key}")
    return blockers


def _native_payload(
    *,
    farm: Farm,
    field: Field,
    season: GrowingSeason,
    point: SoilSamplePoint,
    inputs: CultivationExecutionInputs,
    planting_authority: dict[str, Any],
    weather_authority: dict[str, Any],
) -> dict[str, Any]:
    location = " ".join(
        value for value in (farm.province, farm.city, farm.district, farm.address) if value
    ) or farm.name
    variety_params: dict[str, float] = {
        "SP": float(inputs.seed_purity_percent),
        "GR": float(inputs.germination_rate_percent),
        "ER": float(inputs.emergence_rate_percent),
        "GW": float(inputs.thousand_grain_weight_g),
    }
    if inputs.optimal_density_plants_m2 is not None:
        variety_params["OPD"] = float(inputs.optimal_density_plants_m2)
    source = f"soil_sample_points:{point.id}"
    return {
        "farm_id": farm.id,
        "field_id": field.id,
        "season_id": season.id,
        "effective_sampling_point_id": point.id,
        "location": location,
        "latitude": float(field.centroid_lat),
        "longitude": float(field.centroid_lon),
        "plantingMethod": season.cultivation_method,
        "plantingVariety": season.variety_name,
        "plantingSystem": planting_authority["canonical_value"],
        "planting_authority": planting_authority,
        "weather_authority": weather_authority,
        "growthDays": weather_authority["growth_days"],
        "targetYield": float(inputs.target_yield_kg_per_mu),
        "actualSowingDate": season.sowing_date.isoformat(),
        **(
            {"actualTransplantDate": season.transplanting_date.isoformat()}
            if season.transplanting_date
            else {}
        ),
        "varietyParams": variety_params,
        "externalSoil": {
            "ph": float(point.ph),
            "organic_matter_g_per_kg": float(point.organic_matter_g_kg),
            "total_n_g_per_kg": float(point.total_n_g_kg),
            "source": source,
        },
        "externalSoilTest": {
            "alkali_hydrolyzable_n_mg_per_kg": float(point.alkali_hydrolyzable_n_mg_kg),
            "available_p_mg_per_kg": float(point.available_p_mg_kg),
            "available_k_mg_per_kg": float(point.available_k_mg_kg),
            "source": source,
        },
        "options": {"strict_weather": True, "allow_non_weather_defaults": False},
    }


def _provenance(binding: CultivationSamplingBinding, point: SoilSamplePoint) -> dict[str, Any]:
    return {
        "sampling_binding": {
            "binding_id": binding.binding_id,
            "effective_sampling_point_id": point.id,
            "sample_code": point.sample_code,
            "sampled_at": _iso(point.sampled_at),
            "source_file": point.source_file,
            "confidence_level": point.confidence_level,
            "values": _sample_values(point).model_dump(),
        }
    }


def preflight_cultivation(
    *,
    farm_id: str | None,
    season_id: str | None,
    selected_fields: list[CultivationFieldSelection],
    cultivation_inputs: CultivationExecutionInputs | None,
    current_user: CurrentUserContext,
) -> CultivationBatchPreflight:
    if not farm_id or not season_id or not selected_fields:
        return CultivationBatchPreflight(
            selected_count=len(selected_fields),
            ready_count=0,
            blocked_count=len(selected_fields),
            blocked_fields=[item.field_id for item in selected_fields],
            can_submit=False,
            fields=[],
        )
    field_ids = [item.field_id for item in selected_fields]
    if len(field_ids) != len(set(field_ids)):
        raise HTTPException(status_code=422, detail="selected_fields must contain unique field_id values")

    rows: list[CultivationFieldReadiness] = []
    with get_session_factory()() as db:
        for selection in selected_fields:
            farm, field, season = _authorized_scope(
                db,
                current_user,
                farm_id=farm_id,
                field_id=selection.field_id,
                season_id=season_id,
            )
            binding = _binding(
                db,
                org_id=current_user.org_id,
                field_id=field.id,
                season_id=season.id,
            )
            candidates = list(
                db.scalars(
                    select(SoilSamplePoint).where(
                        SoilSamplePoint.org_id == current_user.org_id,
                        SoilSamplePoint.farm_id == farm.id,
                        SoilSamplePoint.field_id == field.id,
                    )
                )
            )
            if binding is None:
                usable = [
                    point
                    for point in candidates
                    if not _sample_blockers(
                        point, farm_id=farm.id, field_id=field.id, season_id=season.id
                    )
                ]
                if len(usable) > 1:
                    status = "AMBIGUOUS"
                    code = "SAMPLING_BINDING_AMBIGUOUS"
                elif candidates and not usable:
                    status = "INVALID"
                    code = "NO_VALID_SAMPLING_CANDIDATE"
                else:
                    status = "MISSING"
                    code = "SAMPLING_BINDING_MISSING"
                rows.append(
                    CultivationFieldReadiness(
                        field_id=field.id,
                        field_name=field.name,
                        status=status,
                        eligible=False,
                        blocker_codes=[code],
                        blocker_message="必须明确选择并保存该田块的有效采样记录。",
                    )
                )
                continue
            point = db.get(SoilSamplePoint, binding.sampling_point_id)
            blockers = _binding_blockers(
                binding,
                org_id=current_user.org_id,
                farm_id=farm.id,
                field_id=field.id,
                season_id=season.id,
            )
            if not selection.effective_sampling_point_id:
                blockers.append("SAMPLING_SELECTION_REQUIRED")
            elif selection.effective_sampling_point_id != binding.sampling_point_id:
                blockers.append("SAMPLING_BINDING_MISMATCH")
            if point is None:
                blockers.append("SAMPLING_POINT_NOT_FOUND")
            else:
                blockers.extend(
                    _sample_blockers(
                        point, farm_id=farm.id, field_id=field.id, season_id=season.id
                    )
                )
            blockers.extend(_execution_blockers(farm, field, season, cultivation_inputs))
            planting_authority = source_authority_service.resolve(db, current_user, "planting", season)
            if not planting_authority:
                blockers.append("PLANTING_SYSTEM_MAPPING_UNRESOLVED")
            weather_authority = weather_authority_service.resolve(db, current_user, season, field)
            blockers.extend(weather_authority_service.blockers(weather_authority))
            eligible = not blockers and point is not None and cultivation_inputs is not None
            snapshot = (
                _native_payload(
                    farm=farm,
                    field=field,
                    season=season,
                    point=point,
                    inputs=cultivation_inputs,
                    planting_authority=planting_authority,
                    weather_authority=weather_authority,
                )
                if eligible and point is not None and cultivation_inputs is not None
                else None
            )
            rows.append(
                CultivationFieldReadiness(
                    field_id=field.id,
                    field_name=field.name,
                    effective_sampling_point_id=point.id if point else binding.sampling_point_id,
                    sample_code=point.sample_code if point else None,
                    sampled_at=_iso(point.sampled_at) if point else None,
                    binding_id=binding.binding_id,
                    status="BOUND_VALID" if point is not None and not _sample_blockers(
                        point, farm_id=farm.id, field_id=field.id, season_id=season.id
                    ) else "INVALID",
                    eligible=eligible,
                    blocker_codes=blockers,
                    blocker_message=("" if eligible else ("尚未配置授权天气凭据，暂不能执行。" if 'BLOCKED_CREDENTIAL_REQUIRED' in blockers else "采样、栽培输入或天气来源尚未满足执行条件。")),
                    sample_values=_sample_values(point) if point else None,
                    algorithm_input_snapshot=snapshot,
                )
            )
    ready = sum(1 for item in rows if item.eligible)
    blocked = [item.field_id for item in rows if not item.eligible]
    return CultivationBatchPreflight(
        selected_count=len(rows),
        ready_count=ready,
        blocked_count=len(blocked),
        blocked_fields=blocked,
        can_submit=bool(rows) and not blocked,
        fields=rows,
    )


def _request_fingerprint(
    *, farm_id: str, season_id: str, preflight: CultivationBatchPreflight, inputs: CultivationExecutionInputs
) -> str:
    value = {
        "farm_id": farm_id,
        "season_id": season_id,
        "fingerprint_version": "cultivation-submission-v2",
        "fields": [
            {"field_id": item.field_id, "sampling_point_id": item.effective_sampling_point_id,
             "binding_id": item.binding_id, "input": item.algorithm_input_snapshot}
            for item in sorted(preflight.fields, key=lambda field: field.field_id)
        ],
        "cultivation_inputs": inputs.model_dump(),
    }
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _result_id(task_id: str) -> str | None:
    for item in algorithm_registry_store.load_results().get("results", {}).values():
        if isinstance(item, dict) and item.get("task_id") == task_id:
            return str(item.get("id")) if item.get("id") else None
    return None


def get_cultivation_batch(
    batch_id: str, *, current_user: CurrentUserContext, refresh: bool = True
) -> CultivationBatchState:
    parent = algorithm_registry_service.get_task(batch_id, refresh=False, current_user=current_user)
    if parent.source_module != "cultivation_batch_orchestration":
        raise HTTPException(status_code=404, detail="cultivation batch not found")
    data = algorithm_registry_store.load_tasks().get("tasks", {})
    children = []
    for raw in data.values():
        if not isinstance(raw, dict) or raw.get("parent_task_id") != parent.task_id:
            continue
        task_id = str(raw["task_id"])
        task = algorithm_registry_service.get_task(task_id, refresh=False, current_user=current_user)
        if refresh and task.status in {"queued", "running", "waiting_for_algorithm"} and task.downstream_task_id:
            task_envelope = algorithm_execution_service.refresh_task(task_id, current_user=current_user)
            status = task_envelope.status
            result_id = task_envelope.result_id
            error_message = (task_envelope.error or {}).get("message") if task_envelope.error else None
        else:
            status = task.status
            result_id = _result_id(task.task_id)
            error_message = task.error_message
        from app.services.task_lifecycle_service import lifecycle_status_for_business_status
        if lifecycle_status_for_business_status(status) == 'FAILED':
            status = 'failed'
        children.append(
            CultivationChildTaskState(
                field_id=task.field_id or "",
                effective_sampling_point_id=task.sampling_point_id or "",
                registry_task_id=task.task_id,
                result_id=result_id,
                status=status,
                error_message=error_message,
            )
        )
    children.sort(key=lambda item: item.field_id)
    terminal_success = {"success", "finished", "result_ingested"}
    terminal_failure = {"failed", "error", "cancelled", "input_incomplete", "service_unavailable"}
    statuses = {item.status for item in children}
    aggregated = "running"
    if children and statuses <= terminal_success:
        aggregated = "success"
    elif children and statuses <= (terminal_success | terminal_failure) and statuses & terminal_failure:
        aggregated = "partial_success" if statuses & terminal_success else "failed"
    parent_status = 'failed' if aggregated == 'partial_success' else aggregated
    if parent_status != parent.status and parent_status in {"success", "failed"}:
        parent = algorithm_registry_service.update_task_status(
            parent.task_id,
            status=parent_status,
            message="cultivation batch partial success" if aggregated == 'partial_success' else "all cultivation child tasks reached terminal state",
            pct=100,
            event_source="CULTIVATION_BATCH",
        )
    request = parent.raw_request_json or {}
    selected_count = int(request.get("selected_count") or len(children))
    return CultivationBatchState(
        batch_id=parent.task_id,
        parent_task_id=parent.task_id,
        farm_id=parent.farm_id or "",
        season_id=parent.season_id or "",
        status=aggregated if children else parent.status,
        selected_count=selected_count,
        ready_count=selected_count,
        child_tasks=children,
    )


def create_cultivation_batch(
    *,
    farm_id: str,
    season_id: str,
    preflight: CultivationBatchPreflight,
    cultivation_inputs: CultivationExecutionInputs,
    idempotency_key: str | None,
    current_user: CurrentUserContext,
) -> CultivationBatchState:
    if not preflight.can_submit or preflight.blocked_count:
        raise HTTPException(status_code=422, detail="cultivation batch preflight is not ready")
    fingerprint = _request_fingerprint(
        farm_id=farm_id,
        season_id=season_id,
        preflight=preflight,
        inputs=cultivation_inputs,
    )
    if idempotency_key:
        for raw in algorithm_registry_store.load_tasks().get("tasks", {}).values():
            if not isinstance(raw, dict) or raw.get("source_module") != "cultivation_batch_orchestration":
                continue
            request = raw.get("raw_request_json") or {}
            if (
                raw.get("org_id") == current_user.org_id
                and raw.get("created_by") == current_user.user_id
                and request.get("idempotency_key") == idempotency_key
            ):
                if request.get("request_fingerprint") != fingerprint:
                    raise HTTPException(status_code=409, detail="idempotency key conflicts with another cultivation batch")
                return get_cultivation_batch(str(raw["task_id"]), current_user=current_user, refresh=False)

    # Re-resolve every persisted binding before any registry identity is
    # created.  These detached dictionaries are the immutable inputs used by
    # the dispatch loop; no SQLAlchemy session or mutable payload is shared
    # across fields.
    execution_items: list[dict[str, Any]] = []
    with get_session_factory()() as db:
        for item in preflight.fields:
            farm, field, season = _authorized_scope(
                db,
                current_user,
                farm_id=farm_id,
                field_id=item.field_id,
                season_id=season_id,
            )
            binding = _binding(
                db,
                org_id=current_user.org_id,
                field_id=field.id,
                season_id=season.id,
            )
            if (
                binding is None
                or binding.binding_id != item.binding_id
                or binding.sampling_point_id != item.effective_sampling_point_id
            ):
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "CULTIVATION_BINDING_CHANGED",
                        "field_id": field.id,
                    },
                )
            binding_blockers = _binding_blockers(
                binding,
                org_id=current_user.org_id,
                farm_id=farm.id,
                field_id=field.id,
                season_id=season.id,
            )
            if binding_blockers:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "INVALID_CULTIVATION_BINDING_SCOPE",
                        "field_id": field.id,
                        "blocker_codes": binding_blockers,
                    },
                )
            point = db.get(SoilSamplePoint, binding.sampling_point_id)
            sample_blockers = (
                ["SAMPLING_POINT_NOT_FOUND"]
                if point is None
                else _sample_blockers(
                    point,
                    farm_id=farm.id,
                    field_id=field.id,
                    season_id=season.id,
                )
            )
            blockers = sample_blockers + _execution_blockers(
                farm,
                field,
                season,
                cultivation_inputs,
            )
            if blockers or point is None:
                raise HTTPException(
                    status_code=422,
                    detail={
                        "code": "CULTIVATION_PREFLIGHT_CHANGED",
                        "field_id": field.id,
                        "blocker_codes": blockers,
                    },
                )
            planting_authority = source_authority_service.resolve(db, current_user, 'planting', season)
            if not planting_authority:
                raise HTTPException(409, 'PLANTING_SYSTEM_MAPPING_UNRESOLVED')
            weather_authority = weather_authority_service.resolve(db, current_user, season, field)
            weather_blockers = weather_authority_service.blockers(weather_authority)
            if weather_blockers:
                raise HTTPException(409, {'code':'CULTIVATION_WEATHER_AUTHORITY_CHANGED', 'blocker_codes':weather_blockers})
            current_payload = _native_payload(
                farm=farm, field=field, season=season, point=point, inputs=cultivation_inputs,
                planting_authority=planting_authority,
                weather_authority=weather_authority,
            )
            if current_payload != item.algorithm_input_snapshot:
                raise HTTPException(status_code=409, detail={
                    "code": "CULTIVATION_INPUT_CHANGED", "field_id": field.id,
                })
            execution_items.append(
                {
                    "field_id": field.id,
                    "sampling_point_id": point.id,
                    "algorithm_input": deepcopy(current_payload),
                    "provenance": deepcopy(_provenance(binding, point)),
                }
            )

    metadata = algorithm_metadata_registry_service.get_algorithm("cultivation", current_user=current_user)
    from app.services.submission_identity import submission_identity
    identity = submission_identity.get()
    parent = algorithm_registry_service.create_task(
        algorithm_id="cultivation",
        algorithm_key="cultivation",
        native_algorithm_id=metadata.native_algorithm_id,
        algorithm_version=metadata.algorithm_version,
        downstream_task_id=None,
        status="queued",
        pct=0,
        message="cultivation batch validated; child dispatch pending",
        source_module="cultivation_batch_orchestration",
        raw_request_json={
            "selected_count": preflight.selected_count,
            "field_bindings": [
                {
                    "field_id": item.field_id,
                    "effective_sampling_point_id": item.effective_sampling_point_id,
                }
                for item in preflight.fields
            ],
            "idempotency_key": idempotency_key,
            "request_fingerprint": fingerprint,
        },
        farm_id=farm_id,
        season_id=season_id,
        created_by=current_user.user_id,
        org_id=current_user.org_id,
        integration_status=metadata.integration_status,
        input_snapshot={
            **({'submission_identity': identity} if identity else {}),
            "farm_id": farm_id,
            "season_id": season_id,
            "selected_fields": [item.field_id for item in preflight.fields],
            "request_fingerprint": fingerprint,
        },
    )
    algorithm_registry_service.update_task_status(
        parent.task_id,
        status="running",
        message="dispatching isolated cultivation child tasks",
        pct=1,
        event_source="CULTIVATION_BATCH",
    )

    for item in execution_items:
        request = UnifiedAlgorithmTaskRequest(
            algorithm_key="cultivation",
            farm_id=farm_id,
            field_id=item["field_id"],
            season_id=season_id,
            source_mode="registered_sampling_binding",
            execution_mode="real",
            inputs=deepcopy(item["algorithm_input"]),
        )
        try:
            algorithm_execution_service.create_and_dispatch_task(
                request,
                current_user=current_user,
                parent_task_id=parent.task_id,
                batch_id=parent.task_id,
                sampling_point_id=item["sampling_point_id"],
                provenance_snapshot=deepcopy(item["provenance"]),
            )
        except Exception as exc:
            algorithm_registry_service.create_task(
                algorithm_id="cultivation",
                algorithm_key="cultivation",
                native_algorithm_id=metadata.native_algorithm_id,
                algorithm_version=metadata.algorithm_version,
                downstream_task_id=None,
                status="failed",
                pct=100,
                message="cultivation child dispatch failed",
                source_module="cultivation_batch_orchestration_child",
                raw_request_json=deepcopy(item["algorithm_input"]),
                farm_id=farm_id,
                field_id=item["field_id"],
                season_id=season_id,
                parent_task_id=parent.task_id,
                batch_id=parent.task_id,
                sampling_point_id=item["sampling_point_id"],
                created_by=current_user.user_id,
                org_id=current_user.org_id,
                error_message=str(exc),
                integration_status=metadata.integration_status,
                input_snapshot={
                    **deepcopy(item["algorithm_input"]),
                    **deepcopy(item["provenance"]),
                },
            )
    return get_cultivation_batch(parent.task_id, current_user=current_user, refresh=False)
