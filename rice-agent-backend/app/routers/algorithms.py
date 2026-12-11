import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.algorithms import (
    AlgorithmGatewayRequest,
    AlgorithmHealthResponse,
    AlgorithmResponse,
    CultivationPlanRequest,
    FertilizerPlanRequest,
    RgbFertilizerByAssetRequest,
    RicePhenologyRequest,
    UnifiedAlgorithmResultEnvelope,
    UnifiedAlgorithmTaskRequest,
    VarietySuitabilityRequest,
)
from app.schemas.algorithm_registry import (
    AlgorithmResultResponse,
    AlgorithmResultFileListResponse,
    AlgorithmServicesResponse,
    AlgorithmTaskListResponse,
    AlgorithmTaskRecord,
)
from app.services import (
    algorithm_execution_service,
    algorithm_registry_service,
    algorithm_results_service,
    algorithm_service,
    authorization_service,
    auth_context_service,
    data_scope_service,
)

from app.services.formal_submission_guard import require_formal_submission

router = APIRouter()


RGB_ALLOWED_IMAGE_SUFFIXES = {".tif", ".tiff"}


def _is_upload_file(value: Any) -> bool:
    return isinstance(value, UploadFile) or (
        hasattr(value, "filename") and hasattr(value, "file")
    )


def _form_str(value: Any, default: str) -> str:
    if value in (None, ""):
        return default
    return str(value).strip()


def _form_float(value: Any, default: float | None = None) -> float | None:
    if value in (None, ""):
        return default
    try:
        return float(str(value))
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"invalid numeric field: {value}") from exc


async def _upload_descriptor(
    upload: UploadFile,
    *,
    field_name: str,
    allowed_suffixes: set[str] | None = None,
) -> dict[str, Any]:
    filename = Path(upload.filename or field_name).name
    suffix = Path(filename).suffix.lower()
    if allowed_suffixes and suffix not in allowed_suffixes:
        allowed = ", ".join(sorted(allowed_suffixes))
        raise HTTPException(
            status_code=422,
            detail=f"{field_name} must be one of: {allowed}",
        )
    await upload.seek(0)
    content = await upload.read()
    if not content:
        raise HTTPException(status_code=422, detail=f"{field_name} file is empty")
    await upload.seek(0)
    return {
        "filename": filename,
        "content": content,
        "content_type": upload.content_type or "application/octet-stream",
        "size_bytes": len(content),
    }


def _ensure_imagery_asset_access(
    asset_id: str,
    *,
    current_user: auth_context_service.CurrentUserContext,
    db: Session,
):
    return data_scope_service.ensure_imagery_asset_access_for_user(
        db,
        current_user,
        asset_id,
    )


def _gateway_scope_value(payload: dict[str, Any], key: str) -> str | None:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        return None
    return value.strip()


def _authorize_gateway_request(
    req: Any,
    *,
    current_user: auth_context_service.CurrentUserContext,
    db: Session,
) -> None:
    payload = req.model_dump(exclude_none=True)
    algorithm_execution_service.reject_client_local_path_inputs(payload)
    farm_id = _gateway_scope_value(payload, "farm_id")
    field_id = _gateway_scope_value(payload, "field_id")
    season_id = _gateway_scope_value(payload, "season_id")
    asset_id = _gateway_scope_value(payload, "asset_id")
    boundary_asset_id = _gateway_scope_value(payload, "boundary_asset_id")

    asset = None
    if asset_id:
        asset = _ensure_imagery_asset_access(asset_id, current_user=current_user, db=db)
        data_scope_service.ensure_imagery_asset_in_context(
            asset,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
        )
    elif farm_id or field_id or season_id:
        data_scope_service.ensure_resource_scope_for_user(
            db,
            current_user,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
        )
    if boundary_asset_id:
        if asset is None:
            raise HTTPException(status_code=422, detail="boundary_asset_id requires asset_id")
        boundary_asset = _ensure_imagery_asset_access(
            boundary_asset_id,
            current_user=current_user,
            db=db,
        )
        data_scope_service.ensure_imagery_asset_in_context(
            boundary_asset,
            farm_id=str(asset.farm_id or "") or None,
            field_id=str(asset.field_id or "") or None,
            season_id=str(asset.season_id or "") or None,
        )


_LEGACY_ALGORITHM_IDS: dict[str, set[str]] = {
    "cultivation": {"cultivation", "cultivation-plan", "cultivation_plan"},
    "rgb": {"rgb", "rgb-fertilizer", "rgb_fertilization"},
    "uav": {
        "uav",
        "uav-multispectral-fertilizer",
        "multispectral_fertilization",
    },
    "satellite": {"satellite", "satellite-fertilizer", "satellite_fertilization"},
}


def _legacy_algorithm_ids(algorithm: str) -> set[str]:
    allowed = _LEGACY_ALGORITHM_IDS.get(algorithm)
    if not allowed:
        raise ValueError(f"unknown algorithm: {algorithm}")
    return allowed


async def _rgb_fertilizer_multipart(
    request_id: str,
    request: Request,
    *,
    org_id: str,
    created_by: str | None = None,
) -> AlgorithmResponse:
    form = await request.form()
    image = form.get("image")
    if not _is_upload_file(image):
        raise HTTPException(status_code=422, detail="image file is required")

    boundary_value = form.get("boundary")
    if boundary_value is None:
        boundary_value = form.get("boundary_file")

    image_upload = await _upload_descriptor(
        image,
        field_name="image",
        allowed_suffixes=RGB_ALLOWED_IMAGE_SUFFIXES,
    )
    upload_files: dict[str, dict[str, Any]] = {"image": image_upload}
    inputs: dict[str, Any] = {
        "_upload_files": upload_files,
        "fertilizer_type": _form_str(form.get("fertilizer_type"), "urea"),
        "Ns": _form_float(form.get("Ns"), 100),
        "DAT": _form_float(form.get("DAT"), 30),
        "crop_type": _form_str(form.get("crop_type"), "rice"),
        "levels": _form_float(form.get("levels"), 3),
        "x_mode": _form_str(form.get("x_mode"), "r-b"),
        "pnc_scale": _form_float(form.get("pnc_scale"), 10.0),
        "veg_index_mode": _form_str(form.get("veg_index_mode"), "exg"),
        "crop_variety": _form_str(form.get("crop_variety"), "general"),
        "level_ranges": _form_str(form.get("level_ranges"), ""),
        "dose_control_mode": _form_str(form.get("dose_control_mode"), "AUTO"),
    }

    min_rate_kg_per_mu = _form_float(form.get("min_rate_kg_per_mu"), None)
    max_rate_kg_per_mu = _form_float(form.get("max_rate_kg_per_mu"), None)
    if min_rate_kg_per_mu is not None:
        inputs["min_rate_kg_per_mu"] = min_rate_kg_per_mu
    if max_rate_kg_per_mu is not None:
        inputs["max_rate_kg_per_mu"] = max_rate_kg_per_mu

    nitrogen_percent = _form_float(form.get("nitrogen_percent"), None)
    if inputs["fertilizer_type"] == "custom" and nitrogen_percent is not None:
        inputs["nitrogen_percent"] = nitrogen_percent

    if _is_upload_file(boundary_value):
        upload_files["boundary"] = await _upload_descriptor(
            boundary_value,
            field_name="boundary",
            allowed_suffixes={".zip"},
        )

    req = AlgorithmGatewayRequest.model_validate(inputs)
    return algorithm_service.start_rgb_gateway(
        request_id=request_id,
        req=req,
        org_id=org_id,
        created_by=created_by,
    )


@router.get("/algorithms/health", response_model=AlgorithmHealthResponse)
def algorithms_health(
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmHealthResponse:
    authorization_service.require_platform_admin(current_user)
    return algorithm_service.get_algorithms_health()


@router.get("/algorithms/services", response_model=AlgorithmServicesResponse)
def algorithm_services(
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmServicesResponse:
    authorization_service.require_platform_admin(current_user)
    return algorithm_registry_service.get_services()


@router.get("/algorithms/tasks", response_model=AlgorithmTaskListResponse)
def algorithm_registry_tasks(
    status: str | None = None,
    algorithm_id: str | None = None,
    source_system: str | None = None,
    source_module: str | None = None,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    asset_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmTaskListResponse:
    return algorithm_registry_service.list_tasks(
        current_user=current_user,
        status=status,
        algorithm_id=algorithm_id,
        source_system=source_system,
        source_module=source_module,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        asset_id=asset_id,
        limit=limit,
        offset=offset,
    )


@router.get("/algorithms/tasks/{task_id}", response_model=AlgorithmTaskRecord)
def algorithm_registry_task(
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmTaskRecord:
    task = algorithm_registry_service.get_task(task_id, refresh=False, current_user=current_user)
    if task.algorithm_key:
        algorithm_execution_service.refresh_task(task_id, current_user=current_user)
        return algorithm_registry_service.get_task(
            task_id,
            refresh=False,
            current_user=current_user,
        )
    return algorithm_registry_service.get_task(task_id, current_user=current_user)


@router.post("/algorithms/tasks", dependencies=[Depends(require_formal_submission)], response_model=UnifiedAlgorithmResultEnvelope)
def create_unified_algorithm_task(
    req: UnifiedAlgorithmTaskRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
    db: Session = Depends(get_db),
) -> UnifiedAlgorithmResultEnvelope:
    if req.asset_id:
        _ensure_imagery_asset_access(req.asset_id, current_user=current_user, db=db)
    if req.boundary_asset_id:
        _ensure_imagery_asset_access(req.boundary_asset_id, current_user=current_user, db=db)
    return algorithm_execution_service.create_and_dispatch_task(req, current_user=current_user)


@router.get("/algorithms/tasks/{task_id}/envelope", response_model=UnifiedAlgorithmResultEnvelope)
def algorithm_registry_task_envelope(
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> UnifiedAlgorithmResultEnvelope:
    algorithm_execution_service.refresh_task(task_id, current_user=current_user)
    return algorithm_execution_service.get_task_envelope(task_id, current_user=current_user)


@router.post("/algorithms/tasks/{task_id}/cancel", response_model=UnifiedAlgorithmResultEnvelope)
def cancel_unified_algorithm_task(
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> UnifiedAlgorithmResultEnvelope:
    return algorithm_execution_service.cancel_task(task_id, current_user=current_user)


@router.get("/algorithms/tasks/{task_id}/result", response_model=AlgorithmResultResponse)
def algorithm_registry_task_result(
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResultResponse:
    return algorithm_results_service.get_task_result(task_id, current_user=current_user)


@router.get("/algorithms/tasks/{task_id}/result/files", response_model=AlgorithmResultFileListResponse)
def algorithm_registry_task_result_files(
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResultFileListResponse:
    return algorithm_results_service.list_task_result_files(task_id, current_user=current_user)


@router.get("/algorithms/tasks/{task_id}/result/files/{file_id}/download")
def algorithm_registry_task_result_file_download(
    task_id: str,
    file_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> Response:
    download = algorithm_results_service.prepare_task_result_file_download(
        task_id,
        file_id,
        current_user=current_user,
    )
    headers = {"Content-Disposition": f'attachment; filename="{download.filename}"'}
    if download.source_type == "local" and download.path:
        return FileResponse(
            download.path,
            media_type=download.media_type,
            filename=download.filename,
        )
    if download.source_type == "remote_proxy" and download.content is not None:
        return Response(
            content=download.content,
            media_type=download.media_type,
            headers=headers,
        )
    raise HTTPException(status_code=404, detail="result file content not found")


@router.post("/algorithms/fertilizer-plan", response_model=AlgorithmResponse)
def fertilizer_plan(
    req: FertilizerPlanRequest,
    _current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResponse:
    return algorithm_service.fertilizer_plan(
        request_id=str(uuid.uuid4()),
        req=req,
    )


@router.post("/algorithms/cultivation-plan", dependencies=[Depends(require_formal_submission)], response_model=AlgorithmResponse)
def cultivation_plan(
    req: CultivationPlanRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
    db: Session = Depends(get_db),
) -> AlgorithmResponse:
    _authorize_gateway_request(req, current_user=current_user, db=db)
    return algorithm_service.cultivation_plan(
        request_id=str(uuid.uuid4()),
        req=req,
        org_id=current_user.org_id,
        created_by=current_user.user_id,
    )


@router.post("/algorithms/rgb-fertilizer", dependencies=[Depends(require_formal_submission)], response_model=AlgorithmResponse)
async def rgb_fertilizer(
    request: Request,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
    db: Session = Depends(get_db),
) -> AlgorithmResponse:
    request_id = str(uuid.uuid4())
    content_type = request.headers.get("content-type", "")
    if "multipart/form-data" in content_type:
        try:
            return await _rgb_fertilizer_multipart(
                request_id,
                request,
                org_id=current_user.org_id,
                created_by=current_user.user_id,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    try:
        payload = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="invalid JSON body") from exc
    req = AlgorithmGatewayRequest.model_validate(payload or {})
    _authorize_gateway_request(req, current_user=current_user, db=db)
    return algorithm_service.start_rgb_gateway(
        request_id=request_id,
        req=req,
        org_id=current_user.org_id,
        created_by=current_user.user_id,
    )


@router.post("/algorithms/rgb-fertilizer/by-asset", dependencies=[Depends(require_formal_submission)], response_model=AlgorithmResponse)
def rgb_fertilizer_by_asset(
    req: RgbFertilizerByAssetRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
    db: Session = Depends(get_db),
) -> AlgorithmResponse:
    try:
        algorithm_execution_service.reject_client_local_path_inputs(req.model_dump(exclude_none=True))
        asset = _ensure_imagery_asset_access(req.asset_id, current_user=current_user, db=db)
        if req.boundary_asset_id:
            boundary_asset = _ensure_imagery_asset_access(
                req.boundary_asset_id,
                current_user=current_user,
                db=db,
            )
            data_scope_service.ensure_imagery_asset_in_context(
                boundary_asset,
                farm_id=str(asset.farm_id or "") or None,
                field_id=str(asset.field_id or "") or None,
                season_id=str(asset.season_id or "") or None,
            )
        return algorithm_service.start_rgb_gateway_by_asset(
            request_id=str(uuid.uuid4()),
            req=req,
            org_id=current_user.org_id,
            created_by=current_user.user_id,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/algorithms/uav-multispectral-fertilizer", dependencies=[Depends(require_formal_submission)], response_model=AlgorithmResponse)
def uav_multispectral_fertilizer(
    req: AlgorithmGatewayRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
    db: Session = Depends(get_db),
) -> AlgorithmResponse:
    _authorize_gateway_request(req, current_user=current_user, db=db)
    return algorithm_service.start_uav_gateway(
        request_id=str(uuid.uuid4()),
        req=req,
        org_id=current_user.org_id,
        created_by=current_user.user_id,
    )


@router.post("/algorithms/satellite-fertilizer", dependencies=[Depends(require_formal_submission)], response_model=AlgorithmResponse)
def satellite_fertilizer(
    req: AlgorithmGatewayRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
    db: Session = Depends(get_db),
) -> AlgorithmResponse:
    _authorize_gateway_request(req, current_user=current_user, db=db)
    return algorithm_service.start_satellite_gateway(
        request_id=str(uuid.uuid4()),
        req=req,
        org_id=current_user.org_id,
        created_by=current_user.user_id,
    )


@router.get("/algorithms/tasks/{algorithm}/{task_id}", response_model=AlgorithmResponse)
def algorithm_task_progress(
    algorithm: str,
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResponse:
    try:
        linked_task = algorithm_registry_service.get_task_by_downstream_id(
            task_id,
            current_user=current_user,
            allowed_algorithm_ids=_legacy_algorithm_ids(algorithm),
        )
        response = algorithm_service.get_task_progress(
            request_id=str(uuid.uuid4()),
            algorithm=algorithm,
            task_id=task_id,
        )
        response.registry_task_id = linked_task.task_id
        if linked_task.current_status == "QUEUED":
            linked_task = algorithm_registry_service.update_task_status(
                linked_task.task_id,
                status="running",
                message="downstream task state observed",
                event_source="POLLING",
            )
        persisted_status = "running" if response.status == "queued" else response.status
        algorithm_registry_service.update_task_status(
            linked_task.task_id,
            status=persisted_status,
            message=response.message,
            pct=response.pct,
            error_message=response.message if response.status in {"error", "failed"} else None,
            raw_response=response.raw,
            event_source="POLLING",
            event_reason=response.message if response.status in {"error", "failed"} else None,
        )
        return response
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/algorithms/tasks/{algorithm}/{task_id}/result", response_model=AlgorithmResponse)
def algorithm_task_result(
    algorithm: str,
    task_id: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResponse:
    try:
        linked_task = algorithm_registry_service.get_task_by_downstream_id(
            task_id,
            current_user=current_user,
            allowed_algorithm_ids=_legacy_algorithm_ids(algorithm),
        )
        response = algorithm_service.get_task_result(
            request_id=str(uuid.uuid4()),
            algorithm=algorithm,
            task_id=task_id,
        )
        response.registry_task_id = linked_task.task_id
        if linked_task.current_status == "QUEUED":
            linked_task = algorithm_registry_service.update_task_status(
                linked_task.task_id,
                status="running",
                message="downstream result state observed",
                event_source="POLLING",
            )
        persisted_status = "running" if response.status == "queued" else response.status
        algorithm_registry_service.update_task_status(
            linked_task.task_id,
            status=persisted_status,
            message=response.message,
            pct=response.pct,
            error_message=response.message if response.status in {"error", "failed"} else None,
            raw_response=response.raw,
            event_source="POLLING",
            event_reason=response.message if response.status in {"error", "failed"} else None,
        )
        return response
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/algorithms/download/rgb/{task_path:path}")
def rgb_algorithm_download(
    task_path: str,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> Response:
    algorithm_registry_service.get_task_by_legacy_result_reference(
        task_path,
        current_user=current_user,
        allowed_algorithm_ids=_LEGACY_ALGORITHM_IDS["rgb"],
    )
    result = algorithm_service.download_rgb_result(task_path)
    if not result.get("ok"):
        raise HTTPException(
            status_code=502,
            detail=result.get("message") or "failed to download RGB algorithm result",
        )
    filename = Path(task_path).name or "rgb-result.zip"
    return Response(
        content=result["content"],
        media_type=result.get("content_type") or "application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/algorithms/variety-suitability", response_model=AlgorithmResponse)
def variety_suitability(
    req: VarietySuitabilityRequest,
    _current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResponse:
    return algorithm_service.variety_suitability(
        request_id=str(uuid.uuid4()),
        req=req,
    )


@router.post("/algorithms/rice-phenology", dependencies=[Depends(require_formal_submission)], response_model=AlgorithmResponse)
def rice_phenology(
    req: RicePhenologyRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AlgorithmResponse:
    return algorithm_service.start_rice_phenology_gateway(
        request_id=str(uuid.uuid4()),
        req=req,
        org_id=current_user.org_id,
        created_by=current_user.user_id,
    )
