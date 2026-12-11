from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from app.adapters import algorithm_client
from app.adapters.algorithm_adapters import algorithm_adapter_registry
from app.core.config import settings
from app.schemas.algorithms import (
    AlgorithmGatewayRequest,
    AlgorithmHealthResponse,
    AlgorithmHealthService,
    AlgorithmResponse,
    CultivationPlanRequest,
    FertilizerPlanRequest,
    RgbFertilizerByAssetRequest,
    VarietySuitabilityRequest,
)
from app.services import algorithm_metadata_registry_service, algorithm_registry_service, imagery_service
from app.services.algorithm_runtime_identity_service import (
    RASTER_ALGORITHM_KEYS,
    validate_production_runtime_manifest,
)
from app.services.fertilizer_dose_control_service import normalize_fertilizer_algorithm_inputs


GATEWAY_VERSION = "gateway-v0.2"


def _registered_blocked_response(
    *,
    request_id: str,
    algorithm: str,
    blocker_code: str,
    inputs: dict[str, Any],
    source_module: str,
) -> AlgorithmResponse:
    response = AlgorithmResponse(
        request_id=request_id,
        algorithm=algorithm,
        version=GATEWAY_VERSION,
        status="registered_blocked",
        pct=0,
        message="algorithm is registered but blocked for real tasks",
        real_algorithm_connected=False,
        summary="算法已登记，但当前阻断条件未解除，未向算法服务发送请求。",
        numeric_result_allowed=False,
        input_summary=_input_summary(inputs),
        warnings=[f"blocker_code={blocker_code}"],
        blocked_actions=["submit_real_algorithm_task"],
        blocked_outputs=["formal_algorithm_result"],
        raw={"blocker_code": blocker_code, "execution_mode": "real"},
    )
    _attach_registry_task(
        response,
        algorithm_id=algorithm,
        source_module=source_module,
        inputs=inputs,
    )
    return response


REMOTE_SENSING_WARNINGS = [
    "遥感施肥算法结果需结合田间调查、SPAD/叶色卡、土壤检测、历史施肥记录和当地农技规程复核。",
    "gateway 不从未完成、失败或缺少正式结果的任务中推断具体施肥量。",
]

PHENOLOGY_WARNINGS = [
    "生育期预测结果不能直接等同于最终农事处方，需结合业务规则和人工复核。",
    "大模型只能解释真实算法结果，不允许自行生成或推断生育期日期。",
]
PHENOLOGY_RISK_TAGS = [
    "phenology_prediction_requires_expert_review",
    "variety_parameters_require_confirmation",
]
PHENOLOGY_BLOCKED = [
    "大模型不得在无真实 result_id 时自行预测或推断生育期日期。",
    "品种参数来源不明时不能直接用于生产决策，需标记 needs_parameter_confirmation。",
]

REMOTE_SENSING_RISK_TAGS = [
    "remote_sensing_not_direct_prescription",
    "fertilizer_recommendation_requires_local_validation",
]
REMOTE_SENSING_BLOCKED = [
    "不在 gateway 层提取或编写具体施肥量自然语言建议。",
    "任务未完成、失败或 raw 中没有正式结果时，不允许给出具体施肥量。",
]

ALGORITHM_HEALTH_SERVICES = [
    ("cultivation", "栽培方案算法", lambda: settings.cultivation_algorithm_base_url),
    ("rgb", "RGB 施肥算法", lambda: settings.rgb_fertilizer_base_url),
    ("uav", "UAV 多光谱算法", lambda: settings.uav_multispectral_base_url),
    ("satellite", "卫星遥感算法", lambda: settings.satellite_fertilizer_base_url),
]


def _clean_inputs(req) -> dict[str, Any]:
    return {
        key: value.strip() if isinstance(value, str) else value
        for key, value in req.model_dump().items()
    }


def _input_summary(inputs: dict[str, Any]) -> dict[str, Any]:
    summary: dict[str, Any] = {}
    for key, value in inputs.items():
        if value in (None, "", [], {}):
            continue
        if key == "_upload_files" and isinstance(value, dict):
            summary["upload_files"] = {
                field_name: {
                    "filename": file_info.get("filename"),
                    "content_type": file_info.get("content_type"),
                    "size_bytes": file_info.get("size_bytes"),
                }
                for field_name, file_info in value.items()
                if isinstance(file_info, dict)
            }
        if key.endswith("_path") and isinstance(value, str):
            summary[key] = Path(value).name
        elif key != "_upload_files":
            summary[key] = value
    return summary


def _as_dict(raw: Any) -> dict[str, Any]:
    return raw if isinstance(raw, dict) else {}


def _health_message(client_result: dict[str, Any]) -> str:
    if client_result.get("ok"):
        raw = _as_dict(client_result.get("raw"))
        for key in ("message", "msg", "status"):
            value = raw.get(key)
            if value:
                return str(value)
        return "服务正常"
    if client_result.get("error_type") == "timeout":
        return "服务健康检查超时"
    if client_result.get("error_type") == "runtime_identity_mismatch":
        return "算法运行版本与生产绑定不一致"
    return "服务不可用"


def get_algorithms_health() -> AlgorithmHealthResponse:
    services: list[AlgorithmHealthService] = []
    for adapter in algorithm_adapter_registry.all():
        metadata = algorithm_metadata_registry_service.get_algorithm(adapter.algorithm_key, include_all=True)
        if adapter.blocker_code:
            services.append(
                AlgorithmHealthService(
                    key=adapter.algorithm_key,
                    name=metadata.display_name,
                    base_url=adapter.base_url,
                    online=False,
                    message="算法已登记但正式任务被阻断",
                    raw={"blocker_code": adapter.blocker_code},
                    integration_status=adapter.integration_status,
                    availability_status=metadata.availability_status,
                    blocker_code=adapter.blocker_code,
                )
            )
            continue
        base_url = adapter.base_url
        key = adapter.algorithm_key
        result = algorithm_client.check_algorithm_health(key, base_url)
        if (
            result.get("ok")
            and settings.rice_agent_environment == "production"
            and key in RASTER_ALGORITHM_KEYS
        ):
            manifest_result = algorithm_client.get_runtime_manifest(base_url)
            manifest = manifest_result.get("raw") if manifest_result.get("ok") else None
            issue = validate_production_runtime_manifest(
                algorithm_key=key,
                runtime_manifest=manifest if isinstance(manifest, dict) else None,
                required_source_commit=settings.algorithm_repository_head,
            )
            if issue is not None:
                result = {
                    **result,
                    "ok": False,
                    "error_type": "runtime_identity_mismatch",
                    "message": issue,
                }
        raw = result.get("raw")
        services.append(
            AlgorithmHealthService(
                key=key,
                name=metadata.display_name,
                base_url=base_url,
                online=bool(result.get("ok")),
                latency_ms=result.get("latency_ms") if result.get("ok") else None,
                message=_health_message(result),
                raw=raw if isinstance(raw, dict) else None,
                integration_status=adapter.integration_status,
                availability_status=metadata.availability_status,
                blocker_code=adapter.blocker_code,
            )
        )
    return AlgorithmHealthResponse(status="ok", services=services)


def _unwrap(raw: Any) -> dict[str, Any]:
    data = _as_dict(raw)
    nested = data.get("data")
    return nested if isinstance(nested, dict) else data


def _client_error_response(
    request_id: str,
    algorithm: str,
    client_result: dict[str, Any],
    *,
    remote_sensing: bool = False,
) -> AlgorithmResponse:
    warnings = [
        f"下游算法服务不可用或返回错误：{client_result.get('message') or 'unknown error'}"
    ]
    risk_tags: list[str] = []
    blocked_actions: list[str] = []
    if remote_sensing:
        warnings.extend(REMOTE_SENSING_WARNINGS)
        risk_tags.extend(REMOTE_SENSING_RISK_TAGS)
        blocked_actions.extend(REMOTE_SENSING_BLOCKED)

    raw = client_result.get("raw")
    if isinstance(raw, dict):
        raw_payload = dict(raw)
        if client_result.get("request_summary"):
            raw_payload["downstream_request"] = client_result["request_summary"]
    else:
        raw_payload = None
        if client_result.get("request_summary"):
            raw_payload = {"downstream_request": client_result["request_summary"]}

    return AlgorithmResponse(
        request_id=request_id,
        algorithm=algorithm,
        version=GATEWAY_VERSION,
        status="error",
        task_id=None,
        pct=0,
        message=client_result.get("message") or "downstream algorithm service error",
        download_urls=[],
        real_algorithm_connected=False,
        summary="算法网关已收到请求，但下游算法服务不可用或返回错误。",
        numeric_result_allowed=False,
        input_summary={},
        risk_tags=risk_tags,
        warnings=warnings,
        blocked_actions=blocked_actions,
        blocked_outputs=blocked_actions,
        raw=raw_payload,
    )


def _extract_task_id(raw: Any) -> str | None:
    data = _unwrap(raw)
    for key in ("task_id", "taskId", "id"):
        value = data.get(key)
        if value:
            return str(value)
    return None


def _extract_pct(raw: Any, default: int = 0) -> int:
    data = _unwrap(raw)
    value = data.get("pct", data.get("progress", default))
    try:
        return max(0, min(100, int(float(value))))
    except (TypeError, ValueError):
        return default


def _extract_message(raw: Any, default: str = "") -> str:
    data = _unwrap(raw)
    value = data.get("message", data.get("msg", default))
    return str(value or default)


def _extract_report_id(raw: Any) -> str | None:
    data = _unwrap(raw)
    result = data.get("result") if isinstance(data.get("result"), dict) else {}
    for source in (data, result):
        value = source.get("report_id")
        if value:
            return str(value)
    return None


def _extract_first_string(raw: Any, keys: tuple[str, ...]) -> str | None:
    if isinstance(raw, dict):
        for key in keys:
            value = raw.get(key)
            if isinstance(value, str) and value:
                return value
        for value in raw.values():
            found = _extract_first_string(value, keys)
            if found:
                return found
    elif isinstance(raw, list):
        for item in raw:
            found = _extract_first_string(item, keys)
            if found:
                return found
    return None


def _extract_download_urls(raw: Any) -> list[str]:
    urls: list[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("download_url", "download_urls", "pdf_download_url", "json_result_url", "report_url"):
                    visit(item)
                else:
                    visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)
        elif isinstance(value, str) and (
            value.startswith("http://")
            or value.startswith("https://")
            or value.startswith("/api/")
            or value.startswith("/download/")
            or value.startswith("api/")
        ):
            if value not in urls:
                urls.append(value)

    visit(raw)
    return urls


def _make_absolute(urls: list[str], base_url_fn: Callable[[str], str] | None = None) -> list[str]:
    out: list[str] = []
    for url in urls:
        if url.startswith("http://") or url.startswith("https://"):
            normalized = url
        elif base_url_fn:
            normalized = base_url_fn(url)
        else:
            normalized = url
        if normalized not in out:
            out.append(normalized)
    return out


def _map_cultivation_status(raw_status: Any) -> str:
    status = str(raw_status or "").lower()
    if status in ("success", "succeeded", "done", "finished", "complete", "completed"):
        return "finished"
    if status in ("failed", "fail", "error"):
        return "error"
    if status in ("queued", "pending"):
        return "queued"
    return "running"


def _map_standard_status(raw_status: Any) -> str:
    status = str(raw_status or "").lower()
    if status in ("success", "succeeded", "done", "finished", "complete", "completed"):
        return "finished"
    if status in ("failed", "fail", "error"):
        return "error"
    if status in ("queued", "pending"):
        return "queued"
    return "running"


def _start_response(
    request_id: str,
    algorithm: str,
    client_result: dict[str, Any],
    inputs: dict[str, Any],
    *,
    remote_sensing: bool,
) -> AlgorithmResponse:
    if not client_result.get("ok"):
        resp = _client_error_response(
            request_id,
            algorithm,
            client_result,
            remote_sensing=remote_sensing,
        )
        resp.input_summary = _input_summary(inputs)
        return resp

    raw = client_result.get("raw")
    data = _unwrap(raw)
    task_id = _extract_task_id(raw)
    status = "queued" if task_id else "finished"
    pct = 0 if task_id else 100
    message = _extract_message(raw, "任务已提交" if task_id else "算法调用完成")

    warnings = REMOTE_SENSING_WARNINGS[:] if remote_sensing else []
    risk_tags = REMOTE_SENSING_RISK_TAGS[:] if remote_sensing else []
    blocked = REMOTE_SENSING_BLOCKED[:] if remote_sensing else []
    download_urls = _result_download_urls(_download_algorithm_key(algorithm), raw) if status == "finished" else []

    return AlgorithmResponse(
        request_id=request_id,
        algorithm=algorithm,
        version=GATEWAY_VERSION,
        status=status,
        task_id=task_id,
        pct=pct,
        message=message,
        download_urls=download_urls,
        real_algorithm_connected=True,
        summary="算法网关已调用下游算法服务。",
        numeric_result_allowed=False if remote_sensing else status == "finished",
        input_summary=_input_summary(inputs),
        risk_tags=risk_tags,
        warnings=warnings,
        blocked_actions=blocked,
        blocked_outputs=blocked,
        raw=raw if isinstance(raw, dict) else {"raw": raw},
        mock_result=data.get("result") if isinstance(data.get("result"), dict) else {},
    )


def start_cultivation_gateway(
    request_id: str,
    req: AlgorithmGatewayRequest,
    *,
    org_id: str | None = None,
    created_by: str | None = None,
) -> AlgorithmResponse:
    inputs = _clean_inputs(req)
    if org_id:
        inputs["org_id"] = org_id
    if created_by:
        inputs["created_by"] = created_by
    mapped = dict(inputs)
    aliases = {
        "region": "location",
        "variety_name": "plantingVariety",
        "cultivation_method": "plantingMethod",
        "transplanting_method": "plantingMethod",
        "sowing_date": "actualSowingDate",
        "target_yield_kg_per_mu": "targetYield",
    }
    for source, target in aliases.items():
        if mapped.get(target) in (None, "") and mapped.get(source) not in (None, ""):
            mapped[target] = mapped[source]
    from app.services.rice_variety_service import structured_variety_parameters_are_approved

    if not structured_variety_parameters_are_approved(mapped):
        return AlgorithmResponse(
            request_id=request_id,
            algorithm="cultivation",
            status="input_incomplete",
            message="unapproved structured variety parameters are blocked from cultivation execution",
            real_algorithm_connected=True,
            summary="未审核品种参数已在真实栽培算法调用前被拦截。",
            numeric_result_allowed=False,
            risk_tags=["UNAPPROVED_VARIETY_PARAMETER"],
            warnings=[
                "UNAPPROVED_VARIETY_PARAMETER",
                "NOT_FOR_AUTOMATIC_NUMERIC_RECOMMENDATION",
            ],
            blocked_actions=["cultivation_algorithm_execution"],
            blocked_outputs=["automatic_numeric_recommendation"],
            input_summary=_input_summary(mapped),
        )
    structured_status_present = any(
        mapped.get(key) is not None for key in ("varietyParameterReviewStatus", "variety_parameter_review_status")
    ) or (
        isinstance(mapped.get("varietyParams"), dict)
        and any(mapped["varietyParams"].get(key) is not None for key in ("review_status", "_review_status", "source_review_status"))
    )
    if structured_status_present:
        from app.db.session import get_session_factory
        from app.services.rice_variety_review_service import structured_review_decision_id, validate_persisted_algorithm_default

        decision_id = structured_review_decision_id(mapped)
        try:
            with get_session_factory()() as db:
                persisted = bool(org_id and decision_id and validate_persisted_algorithm_default(db, org_id=org_id, decision_id=decision_id))
        except Exception:
            # A missing migration or unavailable review store must fail closed before any real algorithm call.
            persisted = False
        if not persisted:
            return AlgorithmResponse(
                request_id=request_id,
                algorithm="cultivation",
                status="input_incomplete",
                message="structured variety approval attestation is not persisted or is not valid for this organization",
                real_algorithm_connected=True,
                summary="品种算法默认参数缺少可验证的分范围审核记录，已在真实算法调用前拦截。",
                numeric_result_allowed=False,
                risk_tags=["UNAPPROVED_VARIETY_PARAMETER", "VARIETY_REVIEW_ATTESTATION_INVALID"],
                warnings=["UNAPPROVED_VARIETY_PARAMETER", "NOT_FOR_AUTOMATIC_NUMERIC_RECOMMENDATION"],
                blocked_actions=["cultivation_algorithm_execution"],
                blocked_outputs=["automatic_numeric_recommendation"],
                input_summary=_input_summary(mapped),
            )
    # The legacy gateway has no scoped planting/weather preflight or durable
    # submission reservation. New execution must use the governed facade.
    return AlgorithmResponse(request_id=request_id, algorithm='cultivation', status='input_incomplete',
        message='CULTIVATION_GOVERNED_SUBMISSION_REQUIRED', real_algorithm_connected=True,
        summary='请使用具有逐田采样、栽培制度与授权天气来源预检的栽培工作台提交。',
        numeric_result_allowed=False, blocked_actions=['cultivation_algorithm_execution'],
        warnings=['CULTIVATION_GOVERNED_SUBMISSION_REQUIRED'])

def start_rgb_gateway(
    request_id: str,
    req: AlgorithmGatewayRequest,
    *,
    org_id: str | None = None,
    created_by: str | None = None,
) -> AlgorithmResponse:
    inputs = normalize_fertilizer_algorithm_inputs("rgb_fertilization", _clean_inputs(req))
    if org_id:
        inputs["org_id"] = org_id
    if created_by:
        inputs["created_by"] = created_by
    result = algorithm_client.start_rgb_fertilizer(inputs)
    response = _start_response(
        request_id,
        "rgb_fertilization",
        result,
        inputs,
        remote_sensing=True,
    )
    _attach_registry_task(
        response,
        algorithm_id="rgb_fertilization",
        source_module="POST /api/algorithms/rgb-fertilizer",
        inputs=inputs,
    )
    return response


def _attach_registry_task(
    response: AlgorithmResponse,
    *,
    algorithm_id: str,
    source_module: str,
    inputs: dict[str, Any],
) -> None:
    task = algorithm_registry_service.create_task(
        algorithm_id=algorithm_id,
        downstream_task_id=None,
        status="registered",
        pct=0,
        message="algorithm gateway task registered",
        source_module=source_module,
        farm_id=inputs.get("farm_id") if isinstance(inputs.get("farm_id"), str) else None,
        field_id=inputs.get("field_id") if isinstance(inputs.get("field_id"), str) else None,
        season_id=inputs.get("season_id") if isinstance(inputs.get("season_id"), str) else None,
        asset_id=inputs.get("asset_id") if isinstance(inputs.get("asset_id"), str) else None,
        created_by=inputs.get("created_by") if isinstance(inputs.get("created_by"), str) else None,
        org_id=inputs.get("org_id") if isinstance(inputs.get("org_id"), str) else None,
        raw_request_json=_input_summary(inputs),
        raw_progress_json=response.raw,
        error_message=response.message if response.status == "error" else None,
    )
    task = algorithm_registry_service.update_task_status(
        task.task_id,
        status="queued",
        message="algorithm gateway task queued for dispatch",
        event_source="QUEUE",
    )
    response_is_nonterminal = response.status in {"queued", "running"}
    if not response_is_nonterminal:
        task = algorithm_registry_service.update_task_status(
            task.task_id,
            status="running",
            message="algorithm gateway execution started",
            event_source="ALGORITHM_ADAPTER",
        )
    task = algorithm_registry_service.update_task_status(
        task.task_id,
        status=response.status,
        pct=response.pct,
        message=response.message,
        error_message=response.message if response.status in {"error", "failed"} else None,
        downstream_task_id=response.task_id,
        raw_response=response.raw,
        event_source="ALGORITHM_ADAPTER",
        event_reason=response.message if response.status in {"error", "failed"} else None,
        record_lifecycle=response.status != "queued",
    )
    response.registry_task_id = task.task_id
    raw = dict(response.raw) if isinstance(response.raw, dict) else {}
    raw["algorithm_task_id"] = task.task_id
    response.raw = raw


def _is_traceable_rgb_asset(asset: Any) -> bool:
    provenance_status = str(getattr(asset, "provenance_status", "")).upper()
    modality_confirmed = getattr(asset, "modality_confirmed", None)
    provenance_eligible = provenance_status == "CONFIRMED" or (
        provenance_status == "PARTIALLY_CONFIRMED" and modality_confirmed is True
    )
    return (
        str(getattr(asset, "asset_type", "")).upper() == "UAV_RGB_ORTHOMOSAIC"
        and provenance_eligible
        and modality_confirmed is not False
        and getattr(asset, "multispectral_composite", None) is False
    )


def start_rgb_gateway_by_asset(
    request_id: str,
    req: RgbFertilizerByAssetRequest,
    *,
    org_id: str | None = None,
    created_by: str | None = None,
) -> AlgorithmResponse:
    asset = imagery_service.get_asset(req.asset_id)
    if not _is_traceable_rgb_asset(asset):
        raise ValueError("asset must have confirmed RGB modality, eligible provenance, and must not be a multispectral composite")
    image_path = Path(asset.storage_path)
    if not image_path.exists() or not image_path.is_file():
        raise FileNotFoundError("registered RGB asset file is unavailable")

    inputs = normalize_fertilizer_algorithm_inputs("rgb_fertilization", _clean_inputs(req))
    if org_id:
        inputs["org_id"] = org_id
    if created_by:
        inputs["created_by"] = created_by
    inputs["farm_id"] = asset.farm_id
    inputs["field_id"] = asset.field_id
    inputs["season_id"] = asset.season_id
    inputs["image_file_path"] = str(image_path)
    boundary_asset_id = inputs.pop("boundary_asset_id", None)
    if boundary_asset_id:
        boundary_asset = imagery_service.get_asset(str(boundary_asset_id))
        boundary_path = Path(boundary_asset.storage_path)
        if not boundary_path.exists() or not boundary_path.is_file():
            raise FileNotFoundError("registered boundary asset file is unavailable")
        inputs["boundary_file_path"] = str(boundary_path)
    elif asset.boundary_path:
        inputs["boundary_file_path"] = asset.boundary_path
    result = algorithm_client.start_rgb_fertilizer(inputs)
    response = _start_response(
        request_id,
        "rgb_fertilization",
        result,
        inputs,
        remote_sensing=True,
    )
    _attach_registry_task(
        response,
        algorithm_id="rgb_fertilization",
        source_module="POST /api/algorithms/rgb-fertilizer/by-asset",
        inputs=inputs,
    )
    return response


def start_uav_gateway(
    request_id: str,
    req: AlgorithmGatewayRequest,
    *,
    org_id: str | None = None,
    created_by: str | None = None,
) -> AlgorithmResponse:
    inputs = normalize_fertilizer_algorithm_inputs("multispectral_fertilization", _clean_inputs(req))
    if org_id:
        inputs["org_id"] = org_id
    if created_by:
        inputs["created_by"] = created_by
    result = algorithm_client.start_uav_multispectral_fertilizer(inputs)
    response = _start_response(
        request_id,
        "uav-multispectral-fertilizer",
        result,
        inputs,
        remote_sensing=True,
    )
    _attach_registry_task(
        response,
        algorithm_id="uav-multispectral-fertilizer",
        source_module="POST /api/algorithms/uav-multispectral-fertilizer",
        inputs=inputs,
    )
    return response


def start_satellite_gateway(
    request_id: str,
    req: AlgorithmGatewayRequest,
    *,
    org_id: str | None = None,
    created_by: str | None = None,
) -> AlgorithmResponse:
    inputs = normalize_fertilizer_algorithm_inputs("satellite_fertilization", _clean_inputs(req))
    if org_id:
        inputs["org_id"] = org_id
    if created_by:
        inputs["created_by"] = created_by
    result = algorithm_client.start_satellite_fertilizer(inputs)
    response = _start_response(
        request_id,
        "satellite-fertilizer",
        result,
        inputs,
        remote_sensing=True,
    )
    _attach_registry_task(
        response,
        algorithm_id="satellite-fertilizer",
        source_module="POST /api/algorithms/satellite-fertilizer",
        inputs=inputs,
    )
    return response


def _progress_client(algorithm: str) -> tuple[str, Callable[[str], dict[str, Any]], bool]:
    if algorithm == "cultivation":
        return "cultivation-plan", algorithm_client.get_cultivation_progress, False
    if algorithm == "rgb":
        return "rgb-fertilizer", algorithm_client.get_rgb_progress, True
    if algorithm == "uav":
        return "uav-multispectral-fertilizer", algorithm_client.get_uav_progress, True
    if algorithm == "satellite":
        return "satellite-fertilizer", algorithm_client.get_satellite_progress, True
    raise ValueError(f"unknown algorithm: {algorithm}")


def get_task_progress(request_id: str, algorithm: str, task_id: str) -> AlgorithmResponse:
    algorithm_name, client, remote_sensing = _progress_client(algorithm)
    result = client(task_id)
    if not result.get("ok"):
        return _client_error_response(
            request_id,
            algorithm_name,
            result,
            remote_sensing=remote_sensing,
        )

    raw = result.get("raw")
    data = _unwrap(raw)
    mapper = _map_cultivation_status if algorithm == "cultivation" else _map_standard_status
    status = mapper(data.get("status"))
    pct = _extract_pct(raw, 100 if status == "finished" else 0)
    message = _extract_message(raw, status)
    warnings = REMOTE_SENSING_WARNINGS[:] if remote_sensing else []
    risk_tags = REMOTE_SENSING_RISK_TAGS[:] if remote_sensing else []
    blocked = REMOTE_SENSING_BLOCKED[:] if remote_sensing else []
    download_urls = _result_download_urls(algorithm, raw) if status == "finished" else []

    return AlgorithmResponse(
        request_id=request_id,
        algorithm=algorithm_name,
        version=GATEWAY_VERSION,
        status=status,
        task_id=task_id,
        pct=pct,
        message=message,
        download_urls=download_urls,
        real_algorithm_connected=True,
        summary="算法网关已获取下游任务状态。",
        numeric_result_allowed=False,
        input_summary={},
        risk_tags=risk_tags,
        warnings=warnings,
        blocked_actions=blocked,
        blocked_outputs=blocked,
        raw=raw if isinstance(raw, dict) else {"raw": raw},
    )


def _result_download_urls(algorithm: str, raw: Any) -> list[str]:
    data = _unwrap(raw)
    urls = _extract_download_urls(raw)

    if algorithm == "cultivation":
        report_id = _extract_report_id(raw)
        if report_id:
            urls.extend(
                [
                    algorithm_client.get_cultivation_pdf_download_url(report_id),
                    algorithm_client.get_cultivation_json_download_url(report_id),
                ]
            )
        return list(dict.fromkeys(urls))

    if algorithm == "rgb":
        urls = []
        task_path = _extract_first_string(data, ("task_path", "task_basename"))
        if not task_path:
            dl = _extract_first_string(data, ("download_url",))
            if dl:
                task_path = dl.rstrip("/").split("/")[-1]
        if task_path:
            safe_path = quote(task_path.strip().lstrip("/"), safe="/")
            urls.append(f"/api/algorithms/download/rgb/{safe_path}")
        return list(dict.fromkeys(urls))

    if algorithm == "uav":
        task_path = _extract_first_string(data, ("task_path", "task_basename"))
        rel_path = _extract_first_string(data, ("rel_path", "download_url"))
        if task_path:
            urls.append(algorithm_client.get_uav_zip_download_url(task_path))
        if rel_path:
            urls.append(algorithm_client.get_uav_download_url(rel_path))
        return list(dict.fromkeys(urls))

    if algorithm == "satellite":
        rel_path = _extract_first_string(
            data,
            (
                "report_rel",
                "rel_path",
                "prescription_file",
                "prescription_zip_file",
                "prescription_download_url",
                "report_url",
                "download_url",
            ),
        )
        if rel_path and not (rel_path.startswith("http") or rel_path.startswith("/")):
            urls.append(algorithm_client.get_satellite_download_url(rel_path))
        return list(dict.fromkeys(urls))

    return list(dict.fromkeys(urls))


def _download_algorithm_key(algorithm: str) -> str:
    if algorithm == "cultivation-plan":
        return "cultivation"
    if algorithm == "rgb-fertilizer":
        return "rgb"
    if algorithm == "uav-multispectral-fertilizer":
        return "uav"
    if algorithm == "satellite-fertilizer":
        return "satellite"
    return algorithm


def get_task_result(request_id: str, algorithm: str, task_id: str) -> AlgorithmResponse:
    if algorithm == "satellite":
        algorithm_name = "satellite-fertilizer"
        result = algorithm_client.get_satellite_report(task_id)
        remote_sensing = True
        raw = result.get("raw")
        status = "finished" if result.get("ok") else "error"
        pct = 100 if result.get("ok") else 0
    else:
        progress = get_task_progress(request_id, algorithm, task_id)
        if progress.status != "finished":
            return progress
        algorithm_name = progress.algorithm
        result = {"ok": True, "raw": progress.raw}
        remote_sensing = algorithm in ("rgb", "uav")
        raw = progress.raw
        status = progress.status
        pct = progress.pct

    if not result.get("ok"):
        return _client_error_response(
            request_id,
            algorithm_name,
            result,
            remote_sensing=remote_sensing,
        )

    warnings = REMOTE_SENSING_WARNINGS[:] if remote_sensing else []
    risk_tags = REMOTE_SENSING_RISK_TAGS[:] if remote_sensing else []
    blocked = REMOTE_SENSING_BLOCKED[:] if remote_sensing else []

    return AlgorithmResponse(
        request_id=request_id,
        algorithm=algorithm_name,
        version=GATEWAY_VERSION,
        status=status,
        task_id=task_id,
        pct=pct,
        message=_extract_message(raw, "result available"),
        download_urls=_result_download_urls(algorithm, raw),
        real_algorithm_connected=True,
        summary="算法网关已整理下游结果下载信息。",
        numeric_result_allowed=False if remote_sensing else status == "finished",
        input_summary={},
        risk_tags=risk_tags,
        warnings=warnings,
        blocked_actions=blocked,
        blocked_outputs=blocked,
        raw=raw if isinstance(raw, dict) else {"raw": raw},
    )


def download_rgb_result(task_path: str) -> dict[str, Any]:
    return algorithm_client.download_rgb_zip(task_path)


def start_rice_phenology_gateway(
    request_id: str,
    req: Any,
    *,
    org_id: str | None = None,
    created_by: str | None = None,
) -> AlgorithmResponse:
    """同步调用 rice-phenology predict，立即落 registry task + result。"""
    inputs = _clean_inputs(req)
    if org_id:
        inputs["org_id"] = org_id
    if created_by:
        inputs["created_by"] = created_by
    client_result = algorithm_client.predict_rice_phenology(inputs)

    if not client_result.get("ok"):
        warnings = list(PHENOLOGY_WARNINGS)
        warnings.insert(
            0,
            f"下游算法服务不可用或返回错误：{client_result.get('message') or 'unknown error'}",
        )
        resp = AlgorithmResponse(
            request_id=request_id,
            algorithm="rice-phenology",
            version=GATEWAY_VERSION,
            status="error",
            task_id=None,
            pct=0,
            message=client_result.get("message") or "downstream algorithm service error",
            download_urls=[],
            real_algorithm_connected=False,
            summary="算法网关已收到请求，但下游 rice-phenology 服务不可用或返回错误。",
            numeric_result_allowed=False,
            input_summary=_input_summary(inputs),
            risk_tags=list(PHENOLOGY_RISK_TAGS),
            warnings=warnings,
            blocked_actions=list(PHENOLOGY_BLOCKED),
            blocked_outputs=list(PHENOLOGY_BLOCKED),
            raw=client_result.get("raw") if isinstance(client_result.get("raw"), dict) else None,
        )
        _attach_registry_task(
            resp,
            algorithm_id="rice-phenology",
            source_module="POST /api/algorithms/rice-phenology",
            inputs=inputs,
        )
        return resp

    raw = client_result.get("raw")
    data = _unwrap(raw)

    # 提取 parameter_status，决定 warnings
    param_status = data.get("parameter_status") or "needs_parameter_confirmation"
    warnings = list(PHENOLOGY_WARNINGS)
    algo_warnings = data.get("warnings") or []
    if isinstance(algo_warnings, list):
        for w in algo_warnings:
            if w and w not in warnings:
                warnings.append(str(w))
    if param_status == "needs_parameter_confirmation":
        needs_confirm_msg = "品种参数来源未经专家确认，结果仅供参考，不能直接用于生产决策。"
        if needs_confirm_msg not in warnings:
            warnings.append(needs_confirm_msg)

    resp = AlgorithmResponse(
        request_id=request_id,
        algorithm="rice-phenology",
        version=GATEWAY_VERSION,
        status="finished",
        task_id=None,
        pct=100,
        message=_extract_message(raw, "预测成功"),
        download_urls=[],
        real_algorithm_connected=True,
        summary="算法网关已调用 rice-phenology 服务并获取生育期预测结果。",
        numeric_result_allowed=False,
        input_summary=_input_summary(inputs),
        risk_tags=list(PHENOLOGY_RISK_TAGS),
        warnings=warnings,
        blocked_actions=list(PHENOLOGY_BLOCKED),
        blocked_outputs=list(PHENOLOGY_BLOCKED),
        raw=raw if isinstance(raw, dict) else {"raw": raw},
        mock_result=data if isinstance(data, dict) else {},
    )
    _attach_registry_task(
        resp,
        algorithm_id="rice-phenology",
        source_module="POST /api/algorithms/rice-phenology",
        inputs=inputs,
    )
    return resp


def fertilizer_plan(request_id: str, req: FertilizerPlanRequest) -> AlgorithmResponse:
    inputs = _clean_inputs(req)
    risk_tags = ["fertilizer_recommendation_requires_local_validation"]
    warnings = [
        "legacy fertilizer-plan 已保留为安全占位；请改用 rgb/uav/satellite fertilizer gateway 接口。",
        "施肥决策需结合土壤检测、品种、生育期、苗情、历史施肥和地方农技规程。",
    ]
    blocked_actions = [
        "不输出具体施肥量处方。",
        "不根据 NDVI、遥感影像或单一模型指标直接生成用肥量。",
        "不生成处方图或可直接执行的田块变量施肥指令。",
    ]

    if req.ndvi_value is not None:
        risk_tags.append("remote_sensing_not_direct_prescription")
        warnings.append(
            "请求包含 NDVI 值；NDVI 只能作为长势或氮素风险线索，不能直接换算为具体施肥量。"
        )

    return AlgorithmResponse(
        request_id=request_id,
        algorithm="fertilizer-plan",
        version=GATEWAY_VERSION,
        status="deprecated",
        real_algorithm_connected=False,
        summary="旧 fertilizer-plan 接口仍保留为 legacy/deprecated 安全占位。",
        numeric_result_allowed=False,
        input_summary=_input_summary(inputs),
        answer="当前 legacy 接口不生成可直接执行的施肥数值处方。",
        plan_summary="请使用 /api/algorithms/rgb-fertilizer、/api/algorithms/uav-multispectral-fertilizer 或 /api/algorithms/satellite-fertilizer。",
        management_suggestions=[
            "核对土壤养分检测、基肥记录和前次追肥记录。",
            "结合叶色、SPAD 或叶色卡、分蘖动态和田间长势进行人工复核。",
            "NDVI 仅作为风险线索，不能直接换算为施肥量。",
        ],
        risk_tags=risk_tags,
        warnings=warnings,
        blocked_actions=blocked_actions,
        blocked_outputs=blocked_actions,
        required_field_checks=[
            "土壤养分检测结果，包括有机质、碱解氮、有效磷、速效钾、pH。",
            "水稻品种、当前生育期、群体苗情、叶色或 SPAD/叶色卡记录。",
            "基肥和前次追肥记录、田块肥力等级、灌排条件。",
            "当地农业农村部门或农技推广站的水稻施肥技术规程。",
        ],
        raw=None,
    )


def cultivation_plan(
    request_id: str,
    req: CultivationPlanRequest,
    *,
    org_id: str | None = None,
    created_by: str | None = None,
) -> AlgorithmResponse:
    return start_cultivation_gateway(request_id, req, org_id=org_id, created_by=created_by)


def variety_suitability(
    request_id: str,
    req: VarietySuitabilityRequest,
) -> AlgorithmResponse:
    inputs = _clean_inputs(req)

    return AlgorithmResponse(
        request_id=request_id,
        algorithm="variety-suitability",
        version=GATEWAY_VERSION,
        status="stub",
        real_algorithm_connected=False,
        summary="品种适宜性仍为非绝对化核验清单；未接入外部品种适宜性算法。",
        numeric_result_allowed=False,
        input_summary=_input_summary(inputs),
        suitability_level="needs_local_validation",
        suitability_reasons=[
            "当前只做接口占位，不计算品种适宜性等级。",
            "需结合目标区域的审定区域、推广目录、适应性表现和当地试验记录判断。",
            "还需核对生育期、积温条件、抗病抗逆性和种植制度匹配度。",
        ],
        required_checks=[
            "核对品种是否覆盖目标地区的审定区域。",
            "核对是否列入当地年度主推品种或推广目录。",
            "核对当地试验或示范记录中的适应性、产量、抗性和品质表现。",
            "核对积温、生育期、茬口和机械化栽培条件。",
        ],
        risk_tags=["variety_recommendation_requires_regional_validation"],
        warnings=[
            "不能用绝对化表达推荐单一品种或承诺适宜种植。",
            "品种选择必须核对审定区域、当地推广目录、适应性表现和当地试验结果。",
            "需结合熟期、抗病抗逆性、品质目标、种植制度和市场需求综合判断。",
        ],
        blocked_actions=[
            "不输出绝对化品种结论。",
            "不绕过当地审定区域、推广目录和区域试验结果直接推荐。",
        ],
        blocked_outputs=[
            "不输出绝对化品种结论。",
            "不绕过当地审定区域、推广目录和区域试验结果直接推荐。",
        ],
        required_field_checks=[
            "品种是否覆盖目标地区的审定区域。",
            "是否列入当地年度主推品种或推广目录。",
            "近年当地试验、示范或农技推广记录中的产量、抗性和品质表现。",
            "目标田块种植制度、熟期窗口、病虫害压力和倒伏风险。",
        ],
    )
