from __future__ import annotations

import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.adapters import algorithm_registry_store
from app.adapters.algorithm_adapters import (
    AdapterResult,
    algorithm_adapter_registry,
    canonical_algorithm_key,
)
from app.core.config import settings
from app.db.session import get_session_factory
from app.schemas.algorithms import UnifiedAlgorithmResultEnvelope, UnifiedAlgorithmTaskRequest
from app.services import (
    algorithm_metadata_registry_service,
    algorithm_registry_service,
    algorithm_result_ingestion_service,
    data_scope_service,
    imagery_service,
)
from app.services.fertilizer_dose_control_service import (
    DoseControlContractError,
    normalize_fertilizer_algorithm_inputs,
)
from app.services.auth_context_service import CurrentUserContext


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_media_type(name: str, file_type: str | None) -> str:
    if str(file_type or "").lower() in {"geotiff", "tif", "tiff"}:
        return "image/tiff"
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def _read_descriptor(path_value: str, *, field_name: str, media_type: str | None = None) -> dict[str, Any]:
    path = Path(path_value)
    if not path.exists() or not path.is_file():
        raise FileNotFoundError(f"registered {field_name} file is unavailable")
    return {
        "filename": path.name,
        "path": str(path),
        "content_type": media_type or _safe_media_type(path.name, None),
        "size_bytes": path.stat().st_size,
    }


_CLIENT_LOCAL_PATH_KEYS = {
    "_upload_files",
    "path",
    "image_path",
    "image_file_path",
    "input_file_path",
    "boundary_path",
    "boundary_file_path",
    "storage_path",
    "source_path",
    "file_path",
    "task_path",
}


def reject_client_local_path_inputs(value: Any) -> None:
    """Reject client-controlled filesystem descriptors before adapter dispatch."""

    if isinstance(value, dict):
        for raw_key, nested in value.items():
            key = str(raw_key).strip().lower()
            if key in _CLIENT_LOCAL_PATH_KEYS or key.endswith("_path"):
                raise HTTPException(
                    status_code=422,
                    detail="client-provided local file paths are not allowed",
                )
            reject_client_local_path_inputs(nested)
    elif isinstance(value, (list, tuple)):
        for nested in value:
            reject_client_local_path_inputs(nested)


def _authorize_task_request(
    task_request: UnifiedAlgorithmTaskRequest,
    *,
    current_user: CurrentUserContext,
) -> tuple[object | None, object | None]:
    """Authorize all request ids together and return the resolved assets."""

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        asset = None
        if task_request.asset_id:
            asset = data_scope_service.ensure_imagery_asset_access_for_user(
                db,
                current_user,
                task_request.asset_id,
            )
            data_scope_service.ensure_imagery_asset_in_context(
                asset,
                farm_id=task_request.farm_id,
                field_id=task_request.field_id,
                season_id=task_request.season_id,
            )
        elif task_request.farm_id or task_request.field_id or task_request.season_id:
            data_scope_service.ensure_resource_scope_for_user(
                db,
                current_user,
                farm_id=task_request.farm_id,
                field_id=task_request.field_id,
                season_id=task_request.season_id,
            )

        boundary_asset = None
        if task_request.boundary_asset_id:
            if asset is None:
                raise HTTPException(
                    status_code=422,
                    detail="boundary_asset_id requires an authorized input asset",
                )
            boundary_asset = data_scope_service.ensure_imagery_asset_access_for_user(
                db,
                current_user,
                task_request.boundary_asset_id,
            )
            for key in ("farm_id", "field_id", "season_id"):
                if str(_record_scope_value(boundary_asset, key) or "") != str(
                    _record_scope_value(asset, key) or ""
                ):
                    raise HTTPException(
                        status_code=403,
                        detail="boundary asset is outside input asset data scope",
                    )
    return asset, boundary_asset


def _record_scope_value(record: object, key: str) -> object | None:
    if isinstance(record, dict):
        return record.get(key)
    return getattr(record, key, None)


def _registered_band_mapping_status(asset: object) -> str:
    band_info = getattr(asset, "band_info", None)
    if isinstance(asset, dict):
        explicit = asset.get("band_mapping_status")
        band_info = asset.get("band_info") or asset.get("band_mapping")
    else:
        explicit = getattr(asset, "band_mapping_status", None)
    if explicit is None and isinstance(band_info, dict):
        explicit = band_info.get("band_mapping_status") or band_info.get("status")
    status = str(explicit or "").strip().upper()
    if status in {"UNRESOLVED", "UNKNOWN", "CANDIDATE", "AUTO"}:
        return "UNRESOLVED"
    values: list[str] = []
    if isinstance(band_info, dict):
        values = [str(item).strip().lower() for item in [*band_info.keys(), *band_info.values()]]
    elif isinstance(band_info, (list, tuple)):
        values = [str(item).strip().lower() for item in band_info]
    bands = set(values)
    required = (
        bands & {"red", "r", "b4"},
        bands & {"green", "g", "b3"},
        bands & {"nir", "b8", "b8a", "near_infrared"},
        bands & {"rededge", "red_edge", "re", "b5", "b6", "b7"},
    )
    if not all(required):
        return "UNRESOLVED"
    if status in {"VERIFIED", "CONFIRMED", "RESOLVED"}:
        return "VERIFIED"
    return "VERIFIED_REGISTERED_MAPPING"


def _asset_payload(
    task_request: UnifiedAlgorithmTaskRequest,
    *,
    algorithm_key: str,
    authorized_asset: object | None = None,
    authorized_boundary_asset: object | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = dict(task_request.inputs)
    payload.pop("_upload_files", None)
    if algorithm_key == "satellite_fertilization":
        payload["source_mode"] = task_request.source_mode
    snapshot: dict[str, Any] = {
        "farm_id": task_request.farm_id,
        "field_id": task_request.field_id,
        "season_id": task_request.season_id,
        "input_asset_id": task_request.asset_id,
        "inputs": dict(task_request.inputs),
    }
    if not task_request.asset_id:
        return payload, snapshot

    asset = authorized_asset or imagery_service.get_asset(task_request.asset_id)
    descriptor = _read_descriptor(
        asset.storage_path,
        field_name="asset",
        media_type=_safe_media_type(asset.asset_name, asset.file_type),
    )
    snapshot.update(
        {
            "farm_id": asset.farm_id,
            "field_id": asset.field_id,
            "season_id": asset.season_id,
            "input_asset_id": asset.asset_id,
            "input_asset_sha256": asset.file_hash,
            "file_name": Path(asset.storage_path).name,
            "media_type": descriptor["content_type"],
            "file_size": asset.file_size,
            "crs": asset.crs or "UNKNOWN",
            "band_mapping": payload.get("band_mapping") or payload.get("band_mapping_json") or asset.band_info or "UNKNOWN",
            "band_mapping_status": _registered_band_mapping_status(asset),
            "aoi": payload.get("aoi") or payload.get("aoi_geojson") or payload.get("clip_aoi_geojson") or "UNRESOLVED",
            "acquisition_time": asset.capture_date or "UNKNOWN",
            "asset_type": getattr(asset, "asset_type", "UNKNOWN"),
            "source_type": getattr(asset, "source_type", "UNKNOWN"),
            "provenance_status": getattr(asset, "provenance_status", "UNRESOLVED"),
            "source_origin_status": getattr(asset, "source_origin_status", "UNRESOLVED"),
            "modality_confirmed": getattr(asset, "modality_confirmed", False),
            "scientific_validation_status": getattr(asset, "scientific_validation_status", "LIMITED"),
            "sensor_type": asset.sensor_type or "UNKNOWN",
            "multispectral_composite": getattr(asset, "multispectral_composite", None),
        }
    )
    payload["_asset_metadata"] = {
        "asset_type": getattr(asset, "asset_type", "UNKNOWN"),
        "source_type": getattr(asset, "source_type", "UNKNOWN"),
        "sensor_type": asset.sensor_type,
        "sensor_model": getattr(asset, "sensor_model", "UNKNOWN"),
        "processing_level": getattr(asset, "processing_level", "UNKNOWN"),
        "provenance_status": getattr(asset, "provenance_status", "UNRESOLVED"),
        "source_origin_status": getattr(asset, "source_origin_status", "UNRESOLVED"),
        "modality_confirmed": getattr(asset, "modality_confirmed", False),
        "scientific_validation_status": getattr(asset, "scientific_validation_status", "LIMITED"),
        "multispectral_composite": getattr(asset, "multispectral_composite", None),
        "band_info": asset.band_info,
        "band_mapping_status": _registered_band_mapping_status(asset),
    }
    if algorithm_key == "satellite_fertilization":
        upload_name = "file"
    else:
        upload_name = "image"
    payload["_upload_files"] = {upload_name: descriptor}
    if algorithm_key == "satellite_fertilization" and payload.get("file_id"):
        payload["_upload_files"] = {}

    boundary_path = asset.boundary_path
    if task_request.boundary_asset_id:
        boundary_asset = authorized_boundary_asset or imagery_service.get_asset(task_request.boundary_asset_id)
        boundary_path = boundary_asset.storage_path
    if boundary_path:
        payload["_upload_files"]["boundary_file"] = _read_descriptor(
            boundary_path,
            field_name="boundary",
        )
        snapshot["aoi"] = snapshot["aoi"] if snapshot["aoi"] != "UNRESOLVED" else "REGISTERED_BOUNDARY_ASSET"
    return payload, snapshot


def _find_result(task_id: str) -> dict[str, Any] | None:
    results = algorithm_registry_store.load_results().get("results", {})
    for result in results.values():
        if isinstance(result, dict) and result.get("task_id") == task_id:
            return result
    return None


def _task_error(task) -> dict[str, Any] | None:
    if not task.error_message:
        return None
    raw = task.raw_response if isinstance(task.raw_response, dict) else {}
    error = raw.get("error") if isinstance(raw.get("error"), dict) else None
    return error or {"code": task.status, "message": task.error_message}


def _envelope(task) -> UnifiedAlgorithmResultEnvelope:
    metadata = algorithm_metadata_registry_service.get_algorithm(
        task.algorithm_key or task.algorithm_id,
        include_all=True,
    )
    raw_result = _find_result(task.task_id)
    return UnifiedAlgorithmResultEnvelope(
        task_id=task.task_id,
        external_task_id=task.external_task_id or task.downstream_task_id,
        result_id=raw_result.get("id") if raw_result else None,
        algorithm_key=metadata.algorithm_key,
        native_algorithm_id=metadata.native_algorithm_id,
        algorithm_version=task.algorithm_version or metadata.algorithm_version,
        handoff_commit=metadata.handoff_commit,
        runtime_source_identity=(raw_result or {}).get("runtime_source_identity") or task.runtime_source_identity or {},
        execution_mode=task.execution_mode,
        integration_status=metadata.integration_status,
        status=task.status,
        input_snapshot=task.input_snapshot or {},
        raw_response=(raw_result or {}).get("raw_response") or task.raw_response,
        summary=(raw_result or {}).get("summary") or {},
        metrics=(raw_result or {}).get("metrics") or {},
        confidence=(raw_result or {}).get("confidence"),
        warnings=(raw_result or {}).get("warnings_json") or [],
        artifacts=(raw_result or {}).get("artifacts") or [],
        error=(raw_result or {}).get("error") or _task_error(task),
        started_at=task.started_at or task.created_at,
        completed_at=(raw_result or {}).get("completed_at") or task.finished_at,
    )


def _persist_adapter_result(task, adapter, result: AdapterResult, snapshot: dict[str, Any]) -> None:
    if result.status != "success":
        return
    if not result.runtime_identity:
        result.runtime_identity = task.runtime_source_identity or {}
    algorithm_result_ingestion_service.register_adapter_result(
        task=task,
        adapter_result=result,
        input_snapshot=snapshot,
        integration_status=adapter.integration_status,
    )


def create_and_dispatch_task(
    task_request: UnifiedAlgorithmTaskRequest,
    *,
    current_user: CurrentUserContext,
    parent_task_id: str | None = None,
    batch_id: str | None = None,
    sampling_point_id: str | None = None,
    provenance_snapshot: dict[str, Any] | None = None,
    required_execution_type: str | None = None,
) -> UnifiedAlgorithmResultEnvelope:
    if task_request.execution_mode != "real":
        raise HTTPException(status_code=422, detail="formal algorithm tasks require execution_mode=real")
    reject_client_local_path_inputs(task_request.inputs)
    try:
        algorithm_key = canonical_algorithm_key(task_request.algorithm_key)
        inputs = dict(task_request.inputs)
        top_level_fields = {"dose_control_mode", "min_rate_kg_per_mu", "max_rate_kg_per_mu"}
        top_level_supplied = bool(task_request.model_fields_set & top_level_fields)
        if top_level_supplied:
            top_level = normalize_fertilizer_algorithm_inputs(
                algorithm_key,
                {
                    "dose_control_mode": task_request.dose_control_mode,
                    "min_rate_kg_per_mu": task_request.min_rate_kg_per_mu,
                    "max_rate_kg_per_mu": task_request.max_rate_kg_per_mu,
                },
            )
            input_supplied = any(
                inputs.get(field) is not None
                for field in (*top_level_fields, "min_rate_jin_per_mu", "max_rate_jin_per_mu")
            )
            if input_supplied:
                nested = normalize_fertilizer_algorithm_inputs(algorithm_key, inputs)
                if any(nested.get(field) != top_level.get(field) for field in top_level_fields):
                    raise DoseControlContractError("top-level and inputs dose controls conflict")
            inputs.update(top_level)
        task_request = task_request.model_copy(
            update={"inputs": normalize_fertilizer_algorithm_inputs(algorithm_key, inputs)}
        )
    except DoseControlContractError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    authorized_asset, authorized_boundary_asset = _authorize_task_request(
        task_request,
        current_user=current_user,
    )
    if algorithm_key == 'satellite_fertilization':
        from app.services.submission_identity import submission_identity
        from app.services import satellite_workflow_service
        if not submission_identity.get():
            raise HTTPException(409, 'SATELLITE_SUBMISSION_PORT_REQUIRED')
        satellite_workflow_service.runtime_identity()
        if task_request.asset_id:
            _, binding = satellite_workflow_service.registered_asset(task_request.asset_id, current_user)
            if task_request.inputs.get('file_id') != binding['file_id']:
                raise HTTPException(409, 'SATELLITE_ASSET_REGISTRATION_STALE')
    try:
        adapter = algorithm_adapter_registry.get(task_request.algorithm_key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    from app.services.submission_identity import submission_identity
    identity = submission_identity.get()
    phenology_sync = adapter.algorithm_key == 'phenology' and required_execution_type == 'synchronous'
    if adapter.algorithm_key == 'phenology':
        if not identity or identity.get('mode') not in {'phenology_sync', 'phenology_async'}:
            raise HTTPException(409, 'PHENOLOGY_GOVERNED_SUBMISSION_REQUIRED')
        if (identity['mode'] == 'phenology_sync') != phenology_sync:
            raise HTTPException(409, 'PHENOLOGY_EXECUTION_POLICY_MISMATCH')
    if required_execution_type is not None and adapter.execution_type != required_execution_type and not phenology_sync:
        raise HTTPException(status_code=409, detail="adapter execution mode differs from submission contract")
    metadata = algorithm_metadata_registry_service.get_algorithm(
        adapter.algorithm_key,
        current_user=current_user,
    )
    try:
        payload, snapshot = _asset_payload(
            task_request,
            algorithm_key=adapter.algorithm_key,
            authorized_asset=authorized_asset,
            authorized_boundary_asset=authorized_boundary_asset,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if adapter.algorithm_key == 'cultivation':
        from app.services import weather_authority_service, source_authority_service
        if not parent_task_id or not sampling_point_id:
            raise HTTPException(409, 'CULTIVATION_GOVERNED_SUBMISSION_REQUIRED')
        with get_session_factory()() as db:
            season, field = weather_authority_service.resources(db, current_user, task_request.season_id, task_request.field_id)
            authority = weather_authority_service.resolve(db, current_user, season, field)
            planting = source_authority_service.resolve(db, current_user, 'planting', season)
            codes = weather_authority_service.blockers(authority)
            if codes or not planting:
                raise HTTPException(409, 'CULTIVATION_SOURCE_AUTHORITY_CHANGED')
        if (payload.get('weather_authority') != authority or payload.get('planting_authority') != planting
            or payload.get('latitude') != authority['latitude'] or payload.get('longitude') != authority['longitude']
            or payload.get('growthDays') != authority['growth_days']
            or payload.get('actualSowingDate') != authority['requested_start']
            or payload.get('options') != {'strict_weather':True, 'allow_non_weather_defaults':False}):
            raise HTTPException(409, 'CULTIVATION_SOURCE_SNAPSHOT_CHANGED')
        snapshot['weather_authority'] = authority
    if adapter.algorithm_key == 'multispectral_fertilization':
        # Re-resolve at dispatch; untrusted band_info/order cannot authorize work.
        from app.services import source_authority_service
        with get_session_factory()() as db:
            authority = source_authority_service.resolve(db, current_user, 'm3m', authorized_asset) if authorized_asset else None
        if not authority:
            raise HTTPException(409, 'BAND_MAPPING_AUTHORITY_REQUIRED')
        payload['band_order'] = authority['band_order']
        payload['_asset_metadata']['band_info'] = authority['roles']
        payload['_asset_metadata']['band_mapping_status'] = 'VERIFIED'
        payload['_asset_metadata']['mapping_authority'] = authority
        snapshot['mapping_authority'] = authority
        snapshot['band_mapping'] = authority['roles']
        snapshot['band_mapping_status'] = 'VERIFIED'
    snapshot.update(
        {
            "algorithm_key": adapter.algorithm_key,
            "farm_id": snapshot.get("farm_id") or task_request.farm_id,
            "field_id": snapshot.get("field_id") or task_request.field_id,
            "season_id": snapshot.get("season_id") or task_request.season_id,
        }
    )
    if provenance_snapshot:
        snapshot.update(provenance_snapshot)
    from app.services.submission_identity import submission_identity
    identity = submission_identity.get()
    satellite_sync = adapter.algorithm_key == 'satellite_fertilization'
    if identity:
        snapshot['submission_identity'] = identity
    task = algorithm_registry_service.create_task(
        algorithm_id=adapter.algorithm_key,
        algorithm_key=adapter.algorithm_key,
        native_algorithm_id=adapter.native_algorithm_id,
        algorithm_version=adapter.algorithm_version,
        downstream_task_id=None,
        status="submitting" if satellite_sync else "registered",
        pct=0,
        message="business algorithm task registered",
        source_module="POST /api/algorithms/tasks",
        raw_request_json=snapshot,
        farm_id=snapshot.get("farm_id"),
        field_id=snapshot.get("field_id"),
        season_id=snapshot.get("season_id"),
        parent_task_id=parent_task_id,
        batch_id=batch_id,
        sampling_point_id=sampling_point_id,
        asset_id=task_request.asset_id,
        created_by=current_user.user_id,
        org_id=current_user.org_id,
        execution_mode="real",
        integration_status=adapter.integration_status,
        blocker_code=adapter.blocker_code,
        input_snapshot=snapshot,
    )

    task = algorithm_registry_service.update_task_status(
        task.task_id,
        status="waiting_remote" if satellite_sync else "queued",
        message="synchronous request waiting for remote response" if satellite_sync else "business algorithm task queued for dispatch",
        pct=0,
        event_source="SYNCHRONOUS_HTTP" if satellite_sync else "QUEUE",
    )
    if not identity and not satellite_sync:
        task = algorithm_registry_service.update_task_status(
            task.task_id,
            status="running",
            message="business algorithm task execution started",
            pct=1,
            event_source="ALGORITHM_ADAPTER",
        )
    result = adapter.execute(payload) if phenology_sync else adapter.submit(payload) if adapter.execution_type == "asynchronous" else adapter.execute(payload)
    if satellite_sync and result.status == 'success':
        from app.services.satellite_workflow_service import cache_result_artifacts
        try:
            cache_result_artifacts(result)
        except (HTTPException, OSError):
            result.status = 'failed'
            result.error = {'code':'SATELLITE_ARTIFACT_INGEST_FAILED', 'message':'Native computation returned; artifact ingest failed. Review the existing execution before retrying.'}
            result.raw_response = {'synchronous_response_confirmed':True, 'native_computation_completed':True, 'error':result.error}
    error_message = result.error.get("message") if result.error else None
    persisted_status = "running" if result.status == "queued" and not identity else result.status
    if satellite_sync and result.status != 'success':
        persisted_status = 'failed' if (result.raw_response or {}).get('synchronous_response_confirmed') else 'outcome_unconfirmed'
    task = algorithm_registry_service.update_task_status(
        task.task_id,
        status=persisted_status,
        message=error_message or ("algorithm task dispatched" if result.status == "queued" else result.status),
        pct=100 if result.status == "success" else (5 if result.external_task_id else 0),
        error_message=error_message,
        downstream_task_id=result.external_task_id,
        raw_response={
            "raw_response": result.raw_response,
            "error": result.error,
            "adapter_submission_status": result.status,
            "entrypoint_used": result.entrypoint_used,
            "source_mode": result.source_mode,
            "synchronous_response_confirmed": bool((result.raw_response or {}).get('synchronous_response_confirmed')),
        },
        runtime_source_identity=result.runtime_identity,
        blocker_code=adapter.blocker_code,
        event_source="ALGORITHM_ADAPTER",
        event_reason=error_message,
    )
    _persist_adapter_result(task, adapter, result, snapshot)
    return _envelope(task)


def _poll_expired(task) -> bool:
    started = task.started_at or task.created_at
    try:
        started_at = datetime.fromisoformat(started)
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return False
    return (datetime.now(timezone.utc) - started_at).total_seconds() > settings.algorithm_max_poll_seconds


def refresh_task(
    task_id: str,
    *,
    current_user: CurrentUserContext,
) -> UnifiedAlgorithmResultEnvelope:
    task = algorithm_registry_service.get_task(task_id, refresh=False, current_user=current_user)
    if (task.algorithm_key or task.algorithm_id) == 'satellite_fertilization':
        return _envelope(task)
    if task.status not in {"queued", "running", "waiting_for_algorithm"} or not task.downstream_task_id:
        return _envelope(task)
    if _poll_expired(task):
        task = algorithm_registry_service.update_task_status(
            task.task_id,
            status="failed",
            message="algorithm polling exceeded configured maximum",
            pct=task.pct,
            error_message="poll_timeout",
            event_source="POLLING",
            event_reason="poll_timeout",
        )
        return _envelope(task)
    adapter = algorithm_adapter_registry.get(task.algorithm_key or task.algorithm_id)
    if task.current_status == "QUEUED":
        task = algorithm_registry_service.update_task_status(
            task.task_id,
            status="running",
            message="algorithm polling started",
            pct=max(task.pct, 5),
            event_source="POLLING",
        )
    result = adapter.poll(task.downstream_task_id)
    if not result.runtime_identity:
        result.runtime_identity = task.runtime_source_identity or {}
    error_message = result.error.get("message") if result.error else None
    polled_status = ("queued" if (task.input_snapshot or {}).get("submission_identity") and task.status == "queued" else "running") if result.status == "queued" else result.status
    cancel_pending = (task.raw_response or {}).get('cancel_requested') is True
    native = result.raw_response or {}
    native_data = native.get('data', native) if isinstance(native, dict) else {}
    cancel_pending = cancel_pending or native_data.get('cancel_requested') is True or native_data.get('status') == 'cancel_requested'
    task = algorithm_registry_service.update_task_status(
        task.task_id,
        status=polled_status,
        message=error_message or result.status,
        pct=100 if result.status == "success" else max(task.pct, 10),
        error_message=error_message,
        raw_response={
            **({'cancel_requested': True} if cancel_pending else {}),
            "raw_response": result.raw_response,
            "error": result.error,
            "entrypoint_used": result.entrypoint_used,
            "source_mode": result.source_mode,
        },
        runtime_source_identity=result.runtime_identity,
        event_source="POLLING",
        event_reason=error_message,
    )
    _persist_adapter_result(task, adapter, result, task.input_snapshot or {})
    return _envelope(task)


def get_task_envelope(
    task_id: str,
    *,
    current_user: CurrentUserContext,
) -> UnifiedAlgorithmResultEnvelope:
    task = algorithm_registry_service.get_task(task_id, refresh=False, current_user=current_user)
    return _envelope(task)


def cancel_task(
    task_id: str,
    *,
    current_user: CurrentUserContext,
) -> UnifiedAlgorithmResultEnvelope:
    """Cancel through the existing adapter/task registry; never fabricate success rollback."""
    task = algorithm_registry_service.get_task(task_id, refresh=False, current_user=current_user)
    if (task.algorithm_key or task.algorithm_id) == 'satellite_fertilization':
        raise HTTPException(409, 'SATELLITE_SYNCHRONOUS_CANCEL_UNSUPPORTED')
    if task.current_status in {"SUCCEEDED", "FAILED", "CANCELLED"}:
        return _envelope(task)
    if not task.downstream_task_id:
        if (task.input_snapshot or {}).get('submission_identity'):
            raise HTTPException(409, 'OUTCOME_UNCONFIRMED_RECONCILE_BEFORE_CANCEL')
        task = algorithm_registry_service.update_task_status(
            task.task_id,
            status="cancelled",
            message="task cancelled before downstream dispatch",
            pct=task.pct,
            event_source="USER_CANCEL",
            event_reason="cancelled before dispatch",
        )
        return _envelope(task)
    adapter = algorithm_adapter_registry.get(task.algorithm_key or task.algorithm_id)
    result = adapter.cancel(task.downstream_task_id)
    if result.error:
        task = algorithm_registry_service.update_task_status(
            task.task_id,
            status="running",
            message=result.error.get("message") or "downstream cancellation failed",
            pct=task.pct,
            error_message=result.error.get("message"),
            raw_response={"raw_response": result.raw_response, "error": result.error},
            event_source="USER_CANCEL",
            event_reason=result.error.get("code"),
        )
        return _envelope(task)
    terminal = result.status == "cancelled"
    task = algorithm_registry_service.update_task_status(
        task.task_id,
        status="cancelled" if terminal else "running",
        message="downstream task cancelled" if terminal else "cancel request accepted by downstream",
        pct=task.pct,
        raw_response={
            "raw_response": result.raw_response,
            "cancel_requested": True,
            "tool_contract_version": result.tool_contract_version,
        },
        event_source="USER_CANCEL",
        event_reason="downstream cancel acknowledged",
    )
    return _envelope(task)
