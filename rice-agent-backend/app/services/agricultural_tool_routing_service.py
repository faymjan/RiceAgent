from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from app.adapters.algorithm_adapters import algorithm_adapter_registry
from app.adapters import algorithm_client, algorithm_registry_store
from app.core.config import settings
from app.db.session import get_session_factory
from app.llm import client as llm_client
from app.schemas.agricultural_routing import (
    AgriculturalRoutingRequest,
    AgriculturalRoutingResponse,
    AgriculturalRoutingTrace,
    AgriculturalRoutingTraceList,
    AgriculturalTaskType,
    AgriculturalToolPlan,
    AgriculturalToolPlanStep,
    AlgorithmEligibilityDecision,
    PlanValidationResult,
    PlannerAuditMetadata,
    RoutingAssetSummary,
    RoutingExecutionStep,
    RoutingMissingField,
    OrchestrationDecision, OrchestrationCandidate, ExistingResultReference,
)
from app.services import (
    algorithm_execution_service,
    algorithm_metadata_registry_service,
    algorithm_result_explanation_service,
    algorithm_results_service,
    answer_safety_validator,
    data_scope_service,
    user_assignment_scope_service,
)
from app.services.auth_context_service import CurrentUserContext
from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from app.schemas.algorithm_submission import MODE_TOOL, mode_lifecycle
from app.services import algorithm_submission_service
from app.services.fertilizer_dose_control_service import (
    DoseControlContractError,
    FERTILIZER_ALGORITHM_KEYS,
    normalize_dose_control,
    normalize_fertilizer_algorithm_inputs,
)


PLANNER_PROMPT_VERSION = "agri-router-v1"
PLANNER_SCHEMA_VERSION = "1.0"
REMOTE_ALGORITHMS = {"rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"}
_TRACE_LOCK = threading.Lock()


TASK_ALGORITHMS: dict[AgriculturalTaskType, list[str]] = {
    "KNOWLEDGE_QA": [],
    "PHENOLOGY_PREDICTION": ["phenology"],
    "CULTIVATION_PLAN": ["cultivation"],
    "RGB_FERTILIZATION": ["rgb_fertilization"],
    "MULTISPECTRAL_FERTILIZATION": ["multispectral_fertilization"],
    "SATELLITE_FERTILIZATION": ["satellite_fertilization"],
    "AUTO_REMOTE_SENSING_FERTILIZATION": [],
    "PHENOLOGY_GATED_CULTIVATION": ["phenology", "cultivation"],
    "PHENOLOGY_GATED_FERTILIZATION": ["phenology"],
    "ALGORITHM_RESULT_EXPLANATION": [],
    "ALGORITHM_STATUS_QUERY": [],
}

READ_ONLY_TASKS = {'KNOWLEDGE_QA', 'ALGORITHM_RESULT_EXPLANATION', 'ALGORITHM_STATUS_QUERY'}
TOOL_TASK = {keys[0]: task for task, keys in TASK_ALGORITHMS.items() if len(keys) == 1 and not task.startswith('PHENOLOGY_GATED')}
TOOL_LABELS = {'rgb_fertilization': 'RGB 追肥工具', 'multispectral_fertilization': 'M3M 多光谱追肥工具', 'satellite_fertilization': '卫星追肥工具', 'cultivation': '栽培方案工具', 'phenology': '生育期预测工具'}


def routing_intent(request: AgriculturalRoutingRequest) -> tuple[AgriculturalTaskType, str | None, str | None]:
    detected = detect_task_type(request.user_query)
    task = request.requested_task_type or detected
    text_tools = [key for key, terms in {
        'rgb_fertilization': ('rgb', '可见光'),
        'multispectral_fertilization': ('m3m', '多光谱', 'ndre'),
        'satellite_fertilization': ('satellite', '卫星', 'sentinel'),
        'cultivation': ('cultivation', '栽培'),
        'phenology': ('phenology', '物候', '生育期预测'),
    }.items() if _contains(request.user_query, *terms)]
    # Satellite multispectral is a single modality, not an implicit M3M request.
    if 'satellite_fertilization' in text_tools and not _contains(request.user_query, 'm3m', '无人机'):
        text_tools = [key for key in text_tools if key != 'multispectral_fertilization']
    legacy_tools = TASK_ALGORITHMS.get(request.requested_task_type, [])
    legacy_explicit = legacy_tools[0] if len(legacy_tools) == 1 and not str(request.requested_task_type).startswith('PHENOLOGY_GATED') else None
    explicit = request.requested_tool or legacy_explicit or (request.submission.tool if request.submission else None) or (text_tools[0] if len(text_tools) == 1 else None)
    conflict = None
    if request.requested_tool and any(key != request.requested_tool for key in text_tools):
        conflict = 'STRUCTURED_AND_TEXT_TOOL_CONFLICT'
    if request.requested_task_type and request.requested_tool and TASK_ALGORITHMS[task] and request.requested_tool not in TASK_ALGORITHMS[task]:
        conflict = 'TASK_AND_TOOL_CONFLICT'
    read_signal = detected in {'ALGORITHM_RESULT_EXPLANATION', 'ALGORITHM_STATUS_QUERY'} or request.execution_preference == 'EXPLAIN_EXISTING_RESULT'
    fresh = request.execution_freshness == 'FRESH_REQUIRED' or _contains(request.user_query, '重新计算', '重新算', '重算', '换数据', '改参数')
    if read_signal and (fresh or request.submission is not None):
        conflict = 'READ_AND_EXECUTION_CONFLICT'
    if read_signal:
        task = 'ALGORITHM_STATUS_QUERY' if detected == 'ALGORITHM_STATUS_QUERY' else 'ALGORITHM_RESULT_EXPLANATION'
    elif explicit and not task.startswith('PHENOLOGY_GATED') and not (task == 'AUTO_REMOTE_SENSING_FERTILIZATION' and explicit == 'satellite_fertilization') and (task != 'KNOWLEDGE_QA' or _contains(request.user_query, '生成', '执行', '计算', '重算', '重新算', '换数据', '改参数')):
        task = TOOL_TASK[explicit]
    if request.submission:
        if explicit and request.submission.tool != explicit:
            conflict = 'SUBMISSION_TOOL_CONFLICT'
        if request.submission.execution_freshness != request.execution_freshness:
            conflict = 'SUBMISSION_FRESHNESS_CONFLICT'
        if task in READ_ONLY_TASKS:
            conflict = 'READ_AND_EXECUTION_CONFLICT'
        if request.execution_preference != 'EXECUTE_IF_READY':
            conflict = 'SUBMISSION_WITHOUT_EXECUTION_INTENT'
    return task, explicit, conflict


def orchestration_decision(request, response, explicit_tool, conflict) -> OrchestrationDecision:
    candidates = [OrchestrationCandidate(tool_key=item.algorithm_key,
        user_label=TOOL_LABELS[item.algorithm_key], data_source_label='已授权资产与当前输入',
        eligible=item.eligible, reason_codes=item.reason_codes, missing_fields=item.missing_fields,
        lifecycle=[mode_lifecycle(mode) for mode, tool in MODE_TOOL.items() if tool == item.algorithm_key])
        for item in response.eligibility]
    eligible = [item.tool_key for item in candidates if item.eligible]
    fresh = request.execution_freshness == 'FRESH_REQUIRED' or _contains(request.user_query, '重新计算', '重新算', '重算', '换数据', '改参数')
    basis = []
    if conflict:
        kind, explanation = 'INTENT_CONFLICT', '本次工具、只读或执行要求存在冲突，请明确本次动作。'
        basis = [conflict]
    elif response.task_type.startswith('PHENOLOGY_GATED') or (_contains(request.user_query, '相加', '平均', '组合', '串联') and _contains(request.user_query, '处方', '算法', 'rgb', 'm3m', '卫星')):
        kind, explanation = 'NOT_COMPOSABLE', '当前没有经过核验的字段级组合合同；处方不得相加或平均，可独立查看。'
        basis = ['AUTO_CHAIN_DISABLED', 'PRESCRIPTIONS_NOT_ADDITIVE']
    elif response.task_type in READ_ONLY_TASKS:
        kind = {'KNOWLEDGE_QA': 'ANSWER_WITHOUT_TOOL', 'ALGORITHM_RESULT_EXPLANATION': 'READ_EXISTING_RESULT', 'ALGORITHM_STATUS_QUERY': 'QUERY_STATUS'}[response.task_type]
        explanation = '本次仅查询或解释，不创建算法任务。'
    elif len(eligible) > 1 and not explicit_tool:
        kind, explanation = 'NEEDS_USER_CHOICE', '有多个符合条件的候选，请选择一种；候选顺序不代表质量排名。'
        basis = ['MULTIPLE_ELIGIBLE_ALTERNATIVES', 'NO_VERIFIED_RANKING_POLICY']
    elif len(eligible) == 1:
        kind, explanation = 'EXECUTE_SELECTED_TOOL', '已确定工具候选；最终提交仍须重新核验授权、输入版本和接入条件。'
    else:
        kind, explanation = 'NO_ELIGIBLE_TOOL', '指定工具或候选仍缺少必要资料；原生能力存在不代表当前消费者已接入。'
    return OrchestrationDecision(decision_type=kind, explicit_tool_requested=bool(explicit_tool),
        selected_tool=explicit_tool or (eligible[0] if len(eligible) == 1 else None),
        candidate_tools=candidates, eligible_tools=eligible,
        ineligible_tools=[item for item in candidates if not item.eligible], decision_basis=basis,
        fresh_execution_required=fresh, reuse_reason='FRESH_EXECUTION_REQUEST' if fresh else 'AUTHORITATIVE_FINGERPRINT_UNAVAILABLE',
        user_choice_required=kind == 'NEEDS_USER_CHOICE', human_explanation=explanation,
        needs_confirmation=kind == 'EXECUTE_SELECTED_TOOL', scope=response.plan.scope)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _contains(text: str, *values: str) -> bool:
    lower = text.lower()
    return any(value.lower() in lower for value in values)


def detect_task_type(query: str) -> AgriculturalTaskType:
    if _contains(query, '查看', '解释', '下载', '只看') and _contains(query, '结果', '成果'):
        return 'ALGORITHM_RESULT_EXPLANATION'
    if _contains(query, "结果是什么意思", "解释结果", "解释这个结果", "查看结果", "查看成果", "历史成果", "result_id"):
        return "ALGORITHM_RESULT_EXPLANATION"
    if _contains(query, "算法状态", "任务状态", "工具状态", "哪些算法可用", "服务健康"):
        return "ALGORITHM_STATUS_QUERY"
    if _contains(query, "结合", "预计生育", "生育进程") and _contains(query, "栽培", "管理安排"):
        return "PHENOLOGY_GATED_CULTIVATION"
    if _contains(query, "适宜施肥期", "结合生育期", "当前是否适合施肥") and _contains(
        query, "影像", "多光谱", "卫星", "处方"
    ):
        return "PHENOLOGY_GATED_FERTILIZATION"
    if _contains(query, "自动卫星", "自动stac", "自动检索卫星", "自动遥感检索"):
        return "AUTO_REMOTE_SENSING_FERTILIZATION"
    if _contains(query, "普通相机", "rgb", "彩色照片", "rgb照片"):
        return "RGB_FERTILIZATION"
    if _contains(query, "卫星", "sentinel") and _contains(query, "施肥", "处方", "追肥", "多光谱"):
        return "SATELLITE_FERTILIZATION"
    if _contains(query, "无人机", "uav", "多光谱", "ndre", "m3m"):
        return "MULTISPECTRAL_FERTILIZATION"
    if _contains(query, "生成", "执行", "输出", "制作") and _contains(query, "施肥处方", "追肥处方", "变量施肥", "施肥图", "处方图"):
        # Source-neutral prescription requests are resolved from the authorized
        # assets in the current context.  This keeps the user from having to
        # guess a sensor type while preserving the existing asset resolver and
        # eligibility gate.
        return "AUTO_REMOTE_SENSING_FERTILIZATION"
    if _contains(
        query,
        "栽培方案",
        "栽培计划",
        "栽培安排",
        "栽培建议",
        "目标产量",
        "水肥管理方案",
        "田间管理方案",
        "管理计划",
    ):
        return "CULTIVATION_PLAN"
    if _contains(query, "生育期", "生育阶段", "抽穗", "成熟", "分蘖期", "拔节期", "孕穗期") and _contains(
        query, "预测", "预计", "什么时候", "日期"
    ):
        return "PHENOLOGY_PREDICTION"
    return "KNOWLEDGE_QA"


def _band_values(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [str(item).lower() for item in [*value.keys(), *value.values()]]
    if isinstance(value, list):
        return [str(item).lower() for item in value]
    if isinstance(value, str):
        return [part.strip().lower() for part in re.split(r"[,;| ]+", value) if part.strip()]
    return []


def _band_mapping_status(metadata: dict[str, Any]) -> str:
    band_info = metadata.get("band_mapping") or metadata.get("band_info")
    explicit = metadata.get("band_mapping_status")
    if explicit is None and isinstance(band_info, dict):
        explicit = band_info.get("band_mapping_status") or band_info.get("status")
    explicit_status = str(explicit or "").strip().upper()
    if explicit_status in {"UNRESOLVED", "UNKNOWN", "CANDIDATE", "AUTO"}:
        return "UNRESOLVED"
    bands = set(_band_values(band_info))
    has_red = bool(bands & {"red", "r", "b4"})
    has_green = bool(bands & {"green", "g", "b3"})
    has_nir = bool(bands & {"nir", "b8", "b8a", "near_infrared"})
    has_rededge = bool(bands & {"rededge", "red_edge", "re", "b5", "b6", "b7"})
    if not all((has_red, has_green, has_nir, has_rededge)):
        return "UNRESOLVED"
    if explicit_status in {"VERIFIED", "CONFIRMED", "RESOLVED"}:
        return "VERIFIED"
    return "VERIFIED_REGISTERED_MAPPING"


def classify_asset_metadata(metadata: dict[str, Any]) -> str:
    asset_type = str(metadata.get("asset_type") or "").upper()
    if asset_type == "UAV_RGB_ORTHOMOSAIC":
        provenance_status = str(metadata.get("provenance_status") or "UNRESOLVED").upper()
        modality_eligible = provenance_status == "CONFIRMED" or (
            provenance_status == "PARTIALLY_CONFIRMED" and metadata.get("modality_confirmed") is True
        )
        if metadata.get("multispectral_composite") is False and modality_eligible:
            return "RGB_IMAGE"
        return "UNKNOWN_IMAGE"
    if asset_type == "UAV_MULTISPECTRAL_ORTHOMOSAIC":
        return (
            "UAV_MULTISPECTRAL"
            if _band_mapping_status(metadata).startswith("VERIFIED")
            else "UNKNOWN_IMAGE"
        )
    if asset_type == "SATELLITE_MULTISPECTRAL_ORTHOMOSAIC":
        return "SATELLITE_MULTISPECTRAL"
    media = str(metadata.get("media_type") or metadata.get("file_type") or "").lower()
    sensor = " ".join(str(metadata.get(key) or "") for key in ("source_type", "sensor_type", "sensor_model")).lower()
    bands = _band_values(metadata.get("band_mapping") or metadata.get("band_info"))
    image_like = media.startswith("image/") or media in {"geotiff", "tif", "tiff", "raster"}
    if not image_like:
        return "NON_IMAGE"
    has_nir = any(value in {"nir", "b8", "b8a", "near_infrared", "rededge", "red_edge", "re"} for value in bands)
    if any(value in sensor for value in ("satellite", "sentinel", "landsat")):
        return "SATELLITE_MULTISPECTRAL"
    if any(value in sensor for value in ("uav", "drone", "multispectral")) and has_nir:
        return "UAV_MULTISPECTRAL"
    if any(value in sensor for value in ("rgb", "camera", "ordinary_camera")) and not has_nir:
        return "RGB_IMAGE"
    return "UNKNOWN_IMAGE"


def asset_summary(asset: Any) -> RoutingAssetSummary:
    data = asset.model_dump() if hasattr(asset, "model_dump") else dict(asset)
    band_info = data.get("band_info") or data.get("band_mapping") or "UNKNOWN"
    band_values = _band_values(band_info)
    return RoutingAssetSummary(
        asset_id=str(data.get("asset_id")),
        classification=classify_asset_metadata(data),
        media_type=str(data.get("media_type") or data.get("file_type") or "UNKNOWN"),
        file_name=Path(str(data.get("asset_name") or data.get("file_name") or "UNKNOWN")).name,
        band_count=len(band_values) or None,
        band_mapping=band_info,
        band_mapping_status=_band_mapping_status(data),
        crs=str(data.get("crs") or "UNKNOWN"),
        spatial_resolution=data.get("resolution") or data.get("spatial_resolution") or "UNKNOWN",
        acquisition_time=str(data.get("capture_date") or data.get("acquisition_time") or "UNKNOWN"),
        source_type=str(data.get("sensor_type") or data.get("source_type") or "UNKNOWN"),
        provenance_status=str(data.get("provenance_status") or "UNRESOLVED"),
        farm_id=data.get("farm_id"),
        field_id=data.get("field_id"),
        season_id=data.get("season_id"),
    )


def _validate_scope_and_assets(
    request: AgriculturalRoutingRequest,
    current_user: CurrentUserContext,
) -> list[RoutingAssetSummary]:
    if request.user_id and request.user_id != current_user.user_id:
        raise HTTPException(status_code=403, detail="routing user_id does not match current user")
    if request.org_id and request.org_id != current_user.org_id:
        raise HTTPException(status_code=403, detail="routing org_id is outside current data scope")
    algorithm_submission_service.reject_untrusted_facts(request.context_snapshot.get('algorithm_inputs', {}))
    SessionLocal = get_session_factory()
    summaries: list[RoutingAssetSummary] = []
    with SessionLocal() as db:
        if request.farm_id or request.field_id or request.season_id:
            data_scope_service.ensure_resource_scope_for_user(
                db,
                current_user,
                farm_id=request.farm_id,
                field_id=request.field_id,
                season_id=request.season_id,
            )
        for asset_id in request.asset_ids:
            asset = data_scope_service.ensure_imagery_asset_access_for_user(
                db,
                current_user,
                asset_id,
            )
            data_scope_service.ensure_imagery_asset_in_context(
                asset,
                farm_id=request.farm_id,
                field_id=request.field_id,
                season_id=request.season_id,
            )
            summaries.append(asset_summary(asset))
    return summaries


def candidate_algorithms(
    task_type: AgriculturalTaskType,
    assets: list[RoutingAssetSummary],
) -> list[str]:
    candidates = list(TASK_ALGORITHMS[task_type])
    if task_type in {"AUTO_REMOTE_SENSING_FERTILIZATION", "PHENOLOGY_GATED_FERTILIZATION"}:
        classes = {asset.classification for asset in assets}
        if "UAV_MULTISPECTRAL" in classes:
            candidates.append("multispectral_fertilization")
        if "SATELLITE_MULTISPECTRAL" in classes:
            candidates.append("satellite_fertilization")
        if "RGB_IMAGE" in classes:
            candidates.append("rgb_fertilization")
        if task_type == "AUTO_REMOTE_SENSING_FERTILIZATION" and not assets:
            candidates.append("satellite_fertilization")
    return list(dict.fromkeys(candidates))


def _missing(field: str, source: str) -> RoutingMissingField:
    return RoutingMissingField(field=field, source_hint=source)


def _required_missing(
    algorithm_key: str,
    request: AgriculturalRoutingRequest,
    assets: list[RoutingAssetSummary],
) -> list[RoutingMissingField]:
    missing: list[RoutingMissingField] = []
    if request.submission and request.submission.tool == algorithm_key:
        for reason in algorithm_submission_service.input_blockers(request.submission):
            missing.append(_missing(reason, 'authorized mode input resolver'))
        return missing
    for name, value, source in (
        ("farm_id", request.farm_id, "authorized agent_context farms"),
        ("field_id", request.field_id, "authorized farm fields"),
        ("season_id", request.season_id, "current farm seasons"),
    ):
        if algorithm_key == "cultivation" and not value:
            missing.append(_missing(name, source))
    inputs = request.context_snapshot.get("algorithm_inputs", {})
    native = inputs.get(algorithm_key, {}) if isinstance(inputs, dict) else {}
    if algorithm_key in FERTILIZER_ALGORITHM_KEYS:
        try:
            dose = normalize_dose_control(
                native if isinstance(native, dict) else {},
                user_text=request.user_query,
                require_complete=False,
            )
            for name in dose.get("missing_fields", []):
                missing.append(_missing(name, "explicit user-supplied final fertilizer range in kg/mu"))
        except DoseControlContractError:
            missing.append(_missing("valid_dose_control_range", "AUTO or a valid explicit USER_RANGE in kg/mu"))
    if algorithm_key == "phenology":
        for name in ("weather", "dates", "variety_params"):
            if not isinstance(native, dict) or native.get(name) in (None, {}, []):
                missing.append(_missing(name, "authorized season and weather context"))
        weather = native.get('weather', {}) if isinstance(native, dict) else {}
        series = [weather.get(key, []) for key in ('dates', 'tmax', 'tmin')] if isinstance(weather, dict) else []
        if not series or not all(isinstance(x, list) and x for x in series) or len({len(x) for x in series}) != 1:
            missing.append(_missing('equal_length_weather_arrays', 'authorized weather dataset'))
        variety = native.get('variety_params') if isinstance(native, dict) else None
        params = variety.get('params') if isinstance(variety, dict) else None
        if not isinstance(params, list) or len(params) != 11:
            missing.append(_missing('eleven_variety_parameters', 'versioned confirmed parameter set'))
        missing.append(_missing('authoritative_parameter_source', 'server parameter source resolver (Slice 1B)'))
    elif algorithm_key == "cultivation":
        for name in ("location", "plantingVariety", "targetYield", "actualSowingDate", "varietyParams"):
            if not isinstance(native, dict) or native.get(name) in (None, {}, []):
                missing.append(_missing(name, "authorized farm/season context"))
    elif algorithm_key in REMOTE_ALGORITHMS and not assets:
        auto = request.requested_task_type == "AUTO_REMOTE_SENSING_FERTILIZATION"
        if algorithm_key == "satellite_fertilization" and auto:
            for name in ("aoi_geojson", "date_start", "date_end"):
                if not isinstance(native, dict) or native.get(name) in (None, {}, []):
                    missing.append(_missing(name, "authorized field boundary and requested date range"))
        else:
            missing.append(_missing("asset_id", "authorized imagery assets"))
    return missing


def _asset_compatible(algorithm_key: str, assets: list[RoutingAssetSummary], request: AgriculturalRoutingRequest) -> bool:
    if request.submission and request.submission.tool == algorithm_key:
        # Proposed references are not proof of spatial/mapping eligibility.
        return algorithm_key == 'cultivation'
    classes = {asset.classification for asset in assets}
    if algorithm_key == "rgb_fertilization":
        return "RGB_IMAGE" in classes
    if algorithm_key == "multispectral_fertilization":
        return "UAV_MULTISPECTRAL" in classes
    if algorithm_key == "satellite_fertilization":
        if "SATELLITE_MULTISPECTRAL" in classes:
            return True
        return not assets and request.requested_task_type == "AUTO_REMOTE_SENSING_FERTILIZATION"
    return True


class AlgorithmEligibilityEvaluator:
    def evaluate(
        self,
        *,
        algorithm_key: str,
        request: AgriculturalRoutingRequest,
        assets: list[RoutingAssetSummary],
        permission_allowed: bool = True,
        check_service_health: bool = False,
    ) -> AlgorithmEligibilityDecision:
        try:
            metadata = algorithm_metadata_registry_service.get_algorithm(algorithm_key, include_all=True)
            adapter = algorithm_adapter_registry.get(algorithm_key)
        except (KeyError, HTTPException):
            return AlgorithmEligibilityDecision(
                algorithm_key=algorithm_key,
                registered=False,
                enabled_for_real_tasks=False,
                integration_status="UNREGISTERED",
                availability_status="UNREGISTERED",
                permission_allowed=permission_allowed,
                required_inputs_present=False,
                asset_compatible=False,
                external_dependency_ready=False,
                eligible=False,
                reason_codes=["NOT_REGISTERED"],
            )
        missing = _required_missing(algorithm_key, request, assets)
        compatible = _asset_compatible(algorithm_key, assets, request)
        if not compatible and any(asset.classification == "UNKNOWN_IMAGE" for asset in assets):
            missing.append(_missing("asset_type_or_band_mapping", "authorized asset metadata"))
        external_ready = not (
            algorithm_key == "satellite_fertilization"
            and request.requested_task_type == "AUTO_REMOTE_SENSING_FERTILIZATION"
            and metadata.external_dependency_status not in {"AUTO_STAC_CONDITIONAL", "READY"}
        )
        health_ready: bool | None = None
        reasons: list[str] = []
        if metadata.blocker_code or metadata.integration_status == "REGISTERED_BLOCKED":
            reasons.append("REGISTERED_BLOCKED")
        if not metadata.enabled_for_real_tasks:
            reasons.append("DISABLED_FOR_REAL_TASKS")
        if not permission_allowed:
            reasons.append("PERMISSION_DENIED")
        if missing:
            reasons.append("INPUT_INCOMPLETE")
        if not compatible:
            reasons.append("ASSET_INCOMPATIBLE")
        if (
            algorithm_key == "multispectral_fertilization"
            and not any(asset.classification == 'UAV_MULTISPECTRAL' and asset.band_mapping_status.startswith('VERIFIED') for asset in assets)
        ):
            reasons.append("BAND_MAPPING_UNRESOLVED")
            if not any(item.field == "verified_band_mapping" for item in missing):
                missing.append(_missing("verified_band_mapping", "authoritative registered band mapping"))
        if not external_ready:
            reasons.append("EXTERNAL_DEPENDENCY_UNAVAILABLE")
        if check_service_health and not reasons:
            if not adapter.configured_enabled:
                health_ready = False
                reasons.append("SERVICE_DISABLED")
            else:
                health_ready = bool(algorithm_client.check_algorithm_health(algorithm_key, adapter.base_url).get("ok"))
                if not health_ready:
                    reasons.append("SERVICE_UNAVAILABLE")
        return AlgorithmEligibilityDecision(
            algorithm_key=algorithm_key,
            registered=True,
            enabled_for_real_tasks=metadata.enabled_for_real_tasks,
            integration_status=metadata.integration_status,
            availability_status=metadata.availability_status,
            permission_allowed=permission_allowed,
            required_inputs_present=not missing,
            asset_compatible=compatible,
            external_dependency_ready=external_ready,
            service_health_ready=health_ready,
            eligible=not reasons,
            reason_codes=reasons,
            missing_fields=missing,
            blocker_code=metadata.blocker_code,
        )


def _default_steps(task_type: AgriculturalTaskType, decisions: list[AlgorithmEligibilityDecision]) -> list[AgriculturalToolPlanStep]:
    eligible = [item.algorithm_key for item in decisions if item.eligible]
    steps: list[AgriculturalToolPlanStep] = []
    if task_type.startswith("PHENOLOGY_GATED") or len(eligible) != 1:
        return []
    for index, key in enumerate(eligible, start=1):
        depends = ["step_1"] if index == 2 and task_type.startswith("PHENOLOGY_GATED") else []
        steps.append(
            AgriculturalToolPlanStep(
                step_id=f"step_{index}",
                algorithm_key=key,
                depends_on=depends,
                input_bindings={"source": "authorized_context"},
                brief_reason=f"确定性任务映射选择 {key}",
            )
        )
    return steps


def deterministic_plan(
    request: AgriculturalRoutingRequest,
    task_type: AgriculturalTaskType,
    candidates: list[str],
    decisions: list[AlgorithmEligibilityDecision],
) -> AgriculturalToolPlan:
    missing = [field for item in decisions for field in item.missing_fields]
    unique_missing = list({item.field: item for item in missing}.values())
    steps = _default_steps(task_type, decisions)
    no_algorithm_task = task_type in {"KNOWLEDGE_QA", "ALGORITHM_RESULT_EXPLANATION", "ALGORITHM_STATUS_QUERY"}
    answer_mode = {
        "KNOWLEDGE_QA": "knowledge_answer",
        "ALGORITHM_RESULT_EXPLANATION": "explain_existing",
        "ALGORITHM_STATUS_QUERY": "status_only",
    }.get(task_type, "execute_and_explain" if request.execution_preference == "EXECUTE_IF_READY" else "plan_only")
    return AgriculturalToolPlan(
        task_type=task_type,
        intent_summary=request.user_query[:300],
        scope={
            "farm_id": request.farm_id,
            "field_id": request.field_id,
            "season_id": request.season_id,
            "asset_ids": request.asset_ids,
        },
        candidate_algorithms=candidates,
        selected_steps=steps,
        missing_fields=unique_missing,
        execution_allowed=bool(steps) and not unique_missing and request.execution_preference == "EXECUTE_IF_READY",
        needs_user_input=bool(unique_missing),
        answer_mode=answer_mode,
    )


def _planner_messages(
    request: AgriculturalRoutingRequest,
    task_type: AgriculturalTaskType,
    assets: list[RoutingAssetSummary],
    decisions: list[AlgorithmEligibilityDecision],
) -> list[dict[str, str]]:
    plan_schema = AgriculturalToolPlan.model_json_schema()
    candidates = [item.algorithm_key for item in decisions]
    required_contract = deterministic_plan(request, task_type, candidates, decisions)
    disclosed = {
        "user_query": request.user_query,
        "task_type": task_type,
        "scope": {
            "farm_id": request.farm_id,
            "field_id": request.field_id,
            "season_id": request.season_id,
            "asset_ids": request.asset_ids,
        },
        "assets": [item.model_dump(exclude={"file_name"}) for item in assets],
        "candidate_algorithms": candidates,
        "eligible_algorithms": [item.algorithm_key for item in decisions if item.eligible],
        "ineligible_algorithms": [
            {"algorithm_key": item.algorithm_key, "reason_codes": item.reason_codes, "blocker_code": item.blocker_code}
            for item in decisions
            if not item.eligible
        ],
        "required_plan_contract": required_contract.model_dump(mode="json"),
    }
    return [
        {
            "role": "system",
            "content": (
                "Return only one JSON object matching the supplied JSON Schema exactly. Copy every structural field from "
                "required_plan_contract, including task_type, scope, candidate_algorithms, missing_fields, execution_allowed, "
                "needs_user_input and answer_mode. You may only shorten intent_summary or brief_reason. Select steps only from "
                "eligible_algorithms. "
                "Never emit URLs, paths, code, SQL, commands, hidden reasoning, or algorithm parameters not present in scope. "
                "Use at most three acyclic steps and concise brief_reason text. Never invent identifiers. For input_bindings use only {} or "
                '{"source":"authorized_context"}. JSON Schema: '
                + json.dumps(plan_schema, ensure_ascii=False, separators=(",", ":"))
            ),
        },
        {"role": "user", "content": json.dumps(disclosed, ensure_ascii=False)},
    ]


def plan_with_optional_llm(
    request: AgriculturalRoutingRequest,
    task_type: AgriculturalTaskType,
    assets: list[RoutingAssetSummary],
    candidates: list[str],
    decisions: list[AlgorithmEligibilityDecision],
) -> tuple[AgriculturalToolPlan, PlannerAuditMetadata]:
    fallback = deterministic_plan(request, task_type, candidates, decisions)
    if request.planner_mode != "LLM_IF_CONFIGURED" or not settings.openai_api_key:
        reason = "planner_mode_deterministic" if request.planner_mode == "DETERMINISTIC" else "model_provider_not_configured"
        return fallback, PlannerAuditMetadata(
            planner_provider="deterministic",
            planner_model="guarded-rule-router",
            fallback_reason=reason,
        )
    started = time.perf_counter()
    try:
        result = llm_client.chat_with_metadata(
            _planner_messages(request, task_type, assets, decisions),
            temperature=0,
            max_tokens=max(int(settings.openai_max_tokens), 2200),
        )
        raw = result.content.strip()
        if raw.startswith("```"):
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.I)
        plan = AgriculturalToolPlan.model_validate(json.loads(raw))
        return plan, PlannerAuditMetadata(
            planner_provider=settings.llm_provider,
            planner_model=settings.openai_model,
            planner_latency_ms=int((time.perf_counter() - started) * 1000),
            planner_raw_response_hash=hashlib.sha256(result.content.encode("utf-8")).hexdigest(),
            live_llm_used=True,
            llm_call_attempted=True,
            input_tokens=int(getattr(result, "input_tokens", 0) or 0),
            output_tokens=int(getattr(result, "output_tokens", 0) or 0),
            total_tokens=int(getattr(result, "tokens", 0) or 0),
            attempts=int(getattr(result, "attempts", 1) or 1),
            retry_count=max(0, int(getattr(result, "attempts", 1) or 1) - 1),
            response_status=getattr(result, "response_status", 200),
        )
    except (RuntimeError, ValueError, json.JSONDecodeError, ValidationError) as exc:
        return fallback, PlannerAuditMetadata(
            planner_provider="deterministic",
            planner_model="guarded-rule-router",
            planner_latency_ms=int((time.perf_counter() - started) * 1000),
            llm_call_attempted=True,
            attempts=int(getattr(exc, "attempts", 0) or 0),
            retry_count=max(0, int(getattr(exc, "attempts", 0) or 0) - 1),
            response_status=getattr(exc, "status_code", None),
            error_type=str(getattr(exc, "error_type", exc.__class__.__name__)),
            fallback_reason=f"llm_plan_rejected:{exc.__class__.__name__}",
        )


def _unsafe_binding(value: Any, key: str = "") -> bool:
    lower_key = key.lower()
    if any(token in lower_key for token in ("url", "path", "python", "sql", "command", "postprocess")):
        return True
    if isinstance(value, dict):
        return any(_unsafe_binding(item, str(name)) for name, item in value.items())
    if isinstance(value, list):
        return any(_unsafe_binding(item, key) for item in value)
    if isinstance(value, str):
        return bool(re.search(r"(?:https?://|[A-Za-z]:\\|\.\./|\bselect\s+.+\bfrom\b)", value, re.I))
    return False


class AlgorithmPlanValidator:
    def validate(
        self,
        plan: AgriculturalToolPlan,
        decisions: list[AlgorithmEligibilityDecision],
        request: AgriculturalRoutingRequest,
    ) -> PlanValidationResult:
        errors: list[str] = []
        eligible = {item.algorithm_key for item in decisions if item.eligible}
        registered = {item.algorithm_key for item in decisions if item.registered}
        expected_candidates = [item.algorithm_key for item in decisions]
        expected_scope = {
            "farm_id": request.farm_id,
            "field_id": request.field_id,
            "season_id": request.season_id,
            "asset_ids": request.asset_ids,
        }
        expected_task_type = request.requested_task_type or detect_task_type(request.user_query)
        expected_missing = {
            item.field for decision in decisions for item in decision.missing_fields if item.blocking
        }
        steps = plan.selected_steps
        if plan.task_type != expected_task_type:
            errors.append("TASK_TYPE_MISMATCH")
        if plan.scope != expected_scope:
            errors.append("SCOPE_MISMATCH")
        if plan.candidate_algorithms != expected_candidates:
            errors.append("CANDIDATE_SET_MISMATCH")
        planned_missing = {item.field for item in plan.missing_fields if item.blocking}
        if planned_missing != expected_missing:
            errors.append("MISSING_FIELDS_MISMATCH")
        if plan.needs_user_input != bool(expected_missing):
            errors.append("USER_INPUT_FLAG_MISMATCH")
        if len(steps) > 3:
            errors.append("STEP_LIMIT_EXCEEDED")
        ids = [step.step_id for step in steps]
        if len(ids) != len(set(ids)):
            errors.append("DUPLICATE_STEP_ID")
        keys = [step.algorithm_key for step in steps]
        if len(keys) != len(set(keys)):
            errors.append("DUPLICATE_ALGORITHM_WITHOUT_REASON")
        if len([key for key in keys if key in REMOTE_ALGORITHMS]) > 1:
            errors.append("MULTIPLE_REMOTE_PRESCRIPTION_ALGORITHMS")
        for step in steps:
            if step.algorithm_key not in registered:
                errors.append(f"UNREGISTERED_ALGORITHM:{step.algorithm_key}")
            elif step.algorithm_key not in eligible:
                errors.append(f"INELIGIBLE_ALGORITHM:{step.algorithm_key}")
            if any(dep not in ids for dep in step.depends_on):
                errors.append(f"UNKNOWN_DEPENDENCY:{step.step_id}")
            if _unsafe_binding(step.input_bindings):
                errors.append(f"UNSAFE_INPUT_BINDING:{step.step_id}")
            if step.input_bindings not in ({}, {"source": "authorized_context"}):
                errors.append(f"UNAUTHORIZED_INPUT_BINDING:{step.step_id}")
        graph = {step.step_id: step.depends_on for step in steps}
        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(node: str) -> bool:
            if node in visiting:
                return True
            if node in visited:
                return False
            visiting.add(node)
            if any(visit(dep) for dep in graph.get(node, [])):
                return True
            visiting.remove(node)
            visited.add(node)
            return False

        if any(visit(node) for node in graph):
            errors.append("CYCLIC_DEPENDENCY")
        if (
            request.requested_task_type != "AUTO_REMOTE_SENSING_FERTILIZATION"
            and any(step.algorithm_key == "satellite_fertilization" and not request.asset_ids for step in steps)
        ):
            errors.append("UNAUTHORIZED_AUTO_STAC")
        if plan.execution_allowed and request.execution_preference != "EXECUTE_IF_READY":
            errors.append("EXECUTION_PREFERENCE_MISMATCH")
        should_allow_execution = (
            bool(steps)
            and not expected_missing
            and request.execution_preference == "EXECUTE_IF_READY"
        )
        if plan.execution_allowed != should_allow_execution:
            errors.append("EXECUTION_ALLOWED_MISMATCH")
        if expected_task_type.startswith("PHENOLOGY_GATED") and len(steps) == 2:
            if steps[0].algorithm_key != "phenology" or steps[1].depends_on != [steps[0].step_id]:
                errors.append("INVALID_GATED_SEQUENCE")
        return PlanValidationResult(valid=not errors, errors=list(dict.fromkeys(errors)))


def _trace_path() -> Path:
    return Path(settings.algorithm_routing_traces_path)


def save_trace(trace: AgriculturalRoutingTrace) -> None:
    with _TRACE_LOCK:
        path = _trace_path()
        data = {"traces": {}, "updated_at": None}
        if path.exists():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data.update(loaded)
            except json.JSONDecodeError:
                pass
        data.setdefault("traces", {})[trace.route_id] = trace.model_dump(mode="json")
        data["updated_at"] = _now()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def list_traces(*, current_user: CurrentUserContext, limit: int = 50) -> AgriculturalRoutingTraceList:
    path = _trace_path()
    if not path.exists():
        return AgriculturalRoutingTraceList()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return AgriculturalRoutingTraceList()
    items = []
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        for raw in data.get("traces", {}).values():
            if not isinstance(raw, dict):
                continue
            scope = raw.get("context_scope") if isinstance(raw.get("context_scope"), dict) else {}
            if scope.get("org_id") != current_user.org_id:
                continue

            trace_user_id = str(raw.get("user_id") or scope.get("user_id") or "")
            if trace_user_id:
                if (
                    not user_assignment_scope_service.has_org_wide_access(current_user)
                    and trace_user_id != current_user.user_id
                ):
                    continue
            elif not user_assignment_scope_service.has_org_wide_access(current_user):
                # Backward-compatible historical records have no creator.  They
                # are visible only when their concrete resource scope can be
                # proven for the current user; unscoped records fail closed.
                farm_id = str(scope.get("farm_id") or "") or None
                field_id = str(scope.get("field_id") or "") or None
                season_id = str(scope.get("season_id") or "") or None
                asset_ids = scope.get("asset_ids") if isinstance(scope.get("asset_ids"), list) else []
                if not (farm_id or field_id or season_id or asset_ids):
                    continue
                try:
                    if farm_id or field_id or season_id:
                        data_scope_service.ensure_resource_scope_for_user(
                            db,
                            current_user,
                            farm_id=farm_id,
                            field_id=field_id,
                            season_id=season_id,
                        )
                    for asset_id in asset_ids:
                        data_scope_service.ensure_imagery_asset_access_for_user(
                            db,
                            current_user,
                            str(asset_id),
                        )
                except HTTPException:
                    continue
            items.append(AgriculturalRoutingTrace.model_validate(raw))
    items.sort(key=lambda item: item.created_at, reverse=True)
    return AgriculturalRoutingTraceList(items=items[:limit], total=len(items))


def prepare_route(
    request: AgriculturalRoutingRequest,
    *,
    current_user: CurrentUserContext,
    validate_scope: bool = True,
    assets_override: list[RoutingAssetSummary] | None = None,
    persist_trace: bool = True,
) -> AgriculturalRoutingResponse:
    assets = assets_override if assets_override is not None else (
        _validate_scope_and_assets(request, current_user) if validate_scope else []
    )
    task_type, explicit_tool, conflict = routing_intent(request)
    effective_request = request.model_copy(update={"requested_task_type": task_type})
    candidates = [explicit_tool] if explicit_tool and task_type not in READ_ONLY_TASKS else candidate_algorithms(task_type, assets)
    evaluator = AlgorithmEligibilityEvaluator()
    from app.services.agent_algorithm_tool_service import _role_can_use_private_algorithms
    decisions = [
        evaluator.evaluate(
            algorithm_key=key,
            request=effective_request,
            assets=assets,
            permission_allowed=_role_can_use_private_algorithms(current_user),
            check_service_health=False,
        )
        for key in candidates
    ]
    plan, planner = plan_with_optional_llm(effective_request, task_type, assets, candidates, decisions)
    validation = AlgorithmPlanValidator().validate(plan, decisions, effective_request)
    if planner.live_llm_used and not validation.valid:
        rejected_errors = list(validation.errors)
        plan = deterministic_plan(effective_request, task_type, candidates, decisions)
        validation = AlgorithmPlanValidator().validate(plan, decisions, effective_request)
        planner = planner.model_copy(
            update={
                "fallback_reason": "llm_plan_validation_rejected:"
                + ",".join(rejected_errors),
            }
        )
    blocked = [
        f"{item.algorithm_key}:{','.join(item.reason_codes)}"
        for item in decisions
        if not item.eligible
    ]
    status = "plan_ready"
    if not validation.valid:
        status = "plan_rejected"
    elif plan.needs_user_input:
        status = "input_incomplete"
    elif any(item.blocker_code for item in decisions):
        status = "registered_blocked"
    elif request.execution_preference == "EXECUTE_IF_READY" and plan.execution_allowed:
        status = "ready_to_execute"
    response = AgriculturalRoutingResponse(
        route_id=_id("route"),
        plan_id=_id("plan"),
        request_id=request.request_id or _id("request"),
        task_type=task_type,
        selected_algorithms=[step.algorithm_key for step in plan.selected_steps],
        plan=plan,
        eligibility=decisions,
        planner=planner,
        plan_validation=validation,
        missing_fields=plan.missing_fields,
        execution_status=status,
        warnings=[],
        blocked_reasons=blocked,
    )
    response.orchestration_decision = orchestration_decision(request, response, explicit_tool, conflict)
    decision = response.orchestration_decision
    if decision.decision_type in {"INTENT_CONFLICT", "NOT_COMPOSABLE", "NEEDS_USER_CHOICE"}:
        response.plan.selected_steps = []
        response.selected_algorithms = []
        response.plan.execution_allowed = False
        response.execution_status = decision.decision_type.lower()
    trace = AgriculturalRoutingTrace(
        route_id=response.route_id,
        request_id=response.request_id,
        user_id=current_user.user_id,
        task_type=task_type,
        context_scope={
            "org_id": current_user.org_id,
            "user_id": current_user.user_id,
            "farm_id": request.farm_id,
            "field_id": request.field_id,
            "season_id": request.season_id,
            "asset_ids": request.asset_ids,
        },
        candidate_algorithms=candidates,
        eligibility_decisions=decisions,
        selected_plan=plan,
        planner_model=planner.planner_model,
        planner_prompt_version=planner.planner_prompt_version,
        plan_validation_status="valid" if validation.valid else "rejected",
        execution_step_ids=[],
        result_ids=[],
        safety_status="not_evaluated",
        final_status=status,
        created_at=_now(),
    )
    if persist_trace:
        save_trace(trace)
    return response


def _algorithm_inputs(request: AgriculturalRoutingRequest, algorithm_key: str) -> dict[str, Any]:
    all_inputs = request.context_snapshot.get("algorithm_inputs", {})
    if not isinstance(all_inputs, dict):
        return {}
    value = all_inputs.get(algorithm_key)
    raw = dict(value) if isinstance(value, dict) else {}
    return normalize_fertilizer_algorithm_inputs(
        algorithm_key,
        raw,
        user_text=request.user_query,
    )


def _asset_for_algorithm(
    algorithm_key: str,
    request: AgriculturalRoutingRequest,
    assets: list[RoutingAssetSummary],
) -> str | None:
    expected = {
        "rgb_fertilization": "RGB_IMAGE",
        "multispectral_fertilization": "UAV_MULTISPECTRAL",
        "satellite_fertilization": "SATELLITE_MULTISPECTRAL",
    }.get(algorithm_key)
    if not expected:
        return None
    for asset in assets:
        if asset.classification == expected:
            return asset.asset_id
    return request.asset_ids[0] if request.asset_ids else None


def _wait_for_task(envelope: Any, current_user: CurrentUserContext) -> Any:
    if envelope.status not in {"queued", "running", "waiting_for_algorithm"}:
        return envelope
    deadline = time.monotonic() + max(0.1, settings.algorithm_max_poll_seconds)
    current = envelope
    while current.status in {"queued", "running", "waiting_for_algorithm"} and time.monotonic() < deadline:
        time.sleep(max(0.01, settings.algorithm_poll_interval_seconds))
        current = algorithm_execution_service.refresh_task(current.task_id, current_user=current_user)
    return current


def _execute_plan(
    response: AgriculturalRoutingResponse,
    request: AgriculturalRoutingRequest,
    current_user: CurrentUserContext,
    assets: list[RoutingAssetSummary],
) -> list[RoutingExecutionStep]:
    if response.task_type.startswith('PHENOLOGY_GATED') or any(step.depends_on for step in response.plan.selected_steps):
        raise HTTPException(409, 'automatic cross-algorithm chains are disabled')
    decisions = {item.algorithm_key: item for item in response.eligibility}
    completed: dict[str, RoutingExecutionStep] = {}
    steps: list[RoutingExecutionStep] = []
    for planned in response.plan.selected_steps:
        started = _now()
        dependency_steps = [completed.get(dep) for dep in planned.depends_on]
        if any(item is None or item.status != "success" for item in dependency_steps):
            skipped = RoutingExecutionStep(
                step_id=planned.step_id,
                algorithm_key=planned.algorithm_key,
                status="not_applicable",
                eligibility_snapshot=decisions[planned.algorithm_key].model_dump(mode="json"),
                started_at=started,
                completed_at=_now(),
                warnings=["dependency_failed_or_not_applicable"],
            )
            completed[planned.step_id] = skipped
            steps.append(skipped)
            continue
        inputs = _algorithm_inputs(request, planned.algorithm_key)
        if dependency_steps:
            inputs["routing_context"] = {
                "source": "trusted_upstream_algorithm_result",
                "upstream_result_ids": [item.result_id for item in dependency_steps if item and item.result_id],
                "upstream_summaries": [item.summary for item in dependency_steps if item],
            }
        source_mode = "uploaded_asset"
        if planned.algorithm_key == "satellite_fertilization" and not request.asset_ids:
            source_mode = "auto_stac"
        dose_fields: dict[str, Any] = {}
        if planned.algorithm_key in FERTILIZER_ALGORITHM_KEYS:
            dose_fields = {
                "dose_control_mode": inputs.get("dose_control_mode", "AUTO"),
                "min_rate_kg_per_mu": inputs.get("min_rate_kg_per_mu"),
                "max_rate_kg_per_mu": inputs.get("max_rate_kg_per_mu"),
            }
        task_request = UnifiedAlgorithmTaskRequest(
            algorithm_key=planned.algorithm_key,
            farm_id=request.farm_id,
            field_id=request.field_id,
            season_id=request.season_id,
            asset_id=_asset_for_algorithm(planned.algorithm_key, request, assets),
            source_mode=source_mode,
            execution_mode="real",
            inputs=inputs,
            **dose_fields,
        )
        envelope = algorithm_execution_service.create_and_dispatch_task(task_request, current_user=current_user)
        envelope = _wait_for_task(envelope, current_user)
        record = RoutingExecutionStep(
            step_id=planned.step_id,
            algorithm_key=planned.algorithm_key,
            business_task_id=envelope.task_id,
            external_task_id=envelope.external_task_id,
            result_id=envelope.result_id,
            execution_mode=envelope.execution_mode,
            status=envelope.status,
            eligibility_snapshot=decisions[planned.algorithm_key].model_dump(mode="json"),
            input_snapshot=envelope.input_snapshot,
            summary=envelope.summary,
            started_at=envelope.started_at or started,
            completed_at=envelope.completed_at or _now(),
            warnings=envelope.warnings,
            artifacts=envelope.artifacts,
            runtime_identity=envelope.runtime_source_identity,
        )
        completed[planned.step_id] = record
        steps.append(record)
    return steps


def _existing_result_answer(request: AgriculturalRoutingRequest, current_user: CurrentUserContext, response: AgriculturalRoutingResponse | None = None) -> tuple[str, list[str]]:
    result_id = str(request.context_snapshot.get("result_id") or "").strip()
    if not result_id:
        return "缺少需要解释的 result_id，未读取或重复运行算法。", []
    raw = algorithm_registry_store.load_results().get("results", {}).get(result_id)
    if not isinstance(raw, dict) or not raw.get("task_id"):
        if response is not None:
            response.execution_status = 'result_not_found'
            response.orchestration_decision.result_readability = 'NOT_FOUND'
        return "指定的 result_id 不存在，未读取或重复运行算法。", []
    result = algorithm_results_service.get_task_result(str(raw["task_id"]), current_user=current_user)
    if not result.result or result.result.id != result_id:
        if response is not None:
            response.execution_status = 'result_unreadable'
            response.orchestration_decision.result_readability = 'UNREADABLE'
        return "指定的 result_id 尚无可解释的可信结果。", []
    if response is not None:
        response.result_ids = [result_id]
        response.orchestration_decision.existing_result = ExistingResultReference(result_id=result_id, task_id=str(raw["task_id"]), tool_key=result.algorithm_id, user_label="用户指定的历史成果")
        response.orchestration_decision.reuse_reason = "EXACT_HISTORY_READ_NOT_INPUT_REUSE"
        response.orchestration_decision.result_readability = 'READABLE'
        files = getattr(result, 'result_files', [])
        if files:
            availability = [item.status for item in files]
            response.orchestration_decision.artifact_readability = 'READABLE' if all(item == 'available' for item in availability) else 'UNREADABLE' if any(item in {'missing', 'blocked', 'unavailable'} for item in availability) else 'UNKNOWN'
        response.execution_status = "existing_result_read"
    warnings = list(result.result.warnings_json or [])
    if response is not None and response.orchestration_decision.artifact_readability == 'UNREADABLE':
        warnings.append('RESULT_ARTIFACT_UNREADABLE_NO_RECOMPUTE')
    return (
        f"已读取可信算法结果 {result_id}。该结果来自 {result.algorithm_id}，原始数值保持不变；"
        "请结合结果摘要、产物和风险提示进行人工复核。",
        warnings,
    )


def _answer_for_execution(
    response: AgriculturalRoutingResponse,
    request: AgriculturalRoutingRequest,
    current_user: CurrentUserContext,
) -> tuple[str, list[str]]:
    if response.orchestration_decision and response.orchestration_decision.decision_type in {"INTENT_CONFLICT", "NOT_COMPOSABLE", "NEEDS_USER_CHOICE"}:
        return response.orchestration_decision.human_explanation, []
    if response.task_type == "KNOWLEDGE_QA":
        return "该问题属于知识问答，本路由未调用算法；请继续使用现有 rule-aware answer 与 RAG 链路。", []
    if response.task_type == "ALGORITHM_STATUS_QUERY":
        statuses = algorithm_metadata_registry_service.list_algorithms(include_all=True).items
        summary = "；".join(f"{item.algorithm_key}={item.integration_status}" for item in statuses)
        return f"当前算法注册状态：{summary}。本次只读取状态，未执行算法。", []
    if response.task_type == "ALGORITHM_RESULT_EXPLANATION":
        return _existing_result_answer(request, current_user, response)
    if response.execution_status == "registered_blocked":
        return "候选工具当前存在接入或输入治理阻断，本次未创建任务或结果。", response.blocked_reasons
    if response.execution_status in {"input_incomplete", "plan_rejected"}:
        fields = "、".join(item.field for item in response.missing_fields)
        return f"当前未执行算法。需要补充或校验：{fields or '结构化计划'}。", response.blocked_reasons
    successful = [item for item in response.execution_steps if item.status == "success"]
    if not successful:
        return "受控算法计划未产生成功结果；未生成或修改任何农业处方数值。", response.warnings
    ids = "、".join(item.result_id or "" for item in successful)
    algorithms = "、".join(item.algorithm_key for item in successful)
    warnings = [warning for item in successful for warning in item.warnings]
    return (
        f"已按受控计划调用 {algorithms}，真实结果ID为 {ids}。"
        "结果数值和日期均保持算法原样，需结合适用条件、产物和警告人工复核；预测不代表确定事实。",
        warnings,
    )


def _validate_final_answer(
    answer: str,
    response: AgriculturalRoutingResponse,
    request: AgriculturalRoutingRequest,
) -> tuple[str, str, list[str]]:
    successful = [item for item in response.execution_steps if item.status == "success"]
    structural_errors: list[str] = []
    for item in successful:
        if not item.result_id:
            structural_errors.append(f"SUCCESS_WITHOUT_RESULT_ID:{item.step_id}")
        if item.execution_mode != "real":
            structural_errors.append(f"NON_REAL_EXECUTION:{item.step_id}")
    validation = answer_safety_validator.validate_answer_safety(
        answer_text=answer,
        user_question=request.user_query,
        intent=response.task_type,
        warnings=response.warnings,
        can_generate_prescription=bool(successful),
        numeric_result_allowed=False,
        verified_result_numeric_output_allowed=bool(successful),
        used_result_ids=[item.result_id for item in successful if item.result_id],
    )
    if structural_errors:
        return "结果安全校验未通过，当前不输出算法结论。", "blocked", structural_errors
    if not validation.is_safe:
        return validation.sanitized_answer or "回答已被安全校验拦截。", "sanitized", [
            item.violation_type for item in validation.violations
        ]
    return answer, "passed", []


def execute_route(
    request: AgriculturalRoutingRequest,
    *,
    current_user: CurrentUserContext,
    submission_ports: algorithm_submission_service.SubmissionPorts | None = None,
) -> AgriculturalRoutingResponse:
    task_type, explicit_tool, conflict = routing_intent(request)
    historical_reference = None
    historical_blocker = None
    fresh = request.execution_freshness == 'FRESH_REQUIRED' or _contains(request.user_query, '重新计算', '重新算', '重算', '换数据', '改参数')
    result_id = str(request.context_snapshot.get('result_id') or '')
    if fresh and result_id and not explicit_tool and not conflict and task_type not in {'ALGORITHM_RESULT_EXPLANATION', 'ALGORITHM_STATUS_QUERY'}:
        historical_blocker = 'ORIGINAL_RESULT_UNREADABLE_OR_TOOL_UNKNOWN'
        # Resolve the original tool from the exact authorized historical object,
        # never from current field's latest result or an untrusted client label.
        raw = algorithm_registry_store.load_results().get('results', {}).get(result_id)
        if isinstance(raw, dict) and raw.get('task_id'):
            result = algorithm_results_service.get_task_result(str(raw['task_id']), current_user=current_user)
            if result.result and result.result.id == result_id:
                from app.adapters.algorithm_adapters import canonical_algorithm_key
                tool = canonical_algorithm_key(result.algorithm_id)
                if tool in TOOL_TASK:
                    historical_reference = ExistingResultReference(result_id=result_id, task_id=str(raw['task_id']), tool_key=tool, user_label='保留的历史基线')
                    historical_blocker = None
                    request = request.model_copy(update={'requested_tool': tool})
                    task_type, _, _ = routing_intent(request)
    scope_request = request
    if task_type == "ALGORITHM_RESULT_EXPLANATION":
        scope_request = request.model_copy(update={"farm_id": None, "field_id": None, "season_id": None, "asset_ids": []})
    assets = _validate_scope_and_assets(scope_request, current_user)
    response = prepare_route(
        request,
        current_user=current_user,
        validate_scope=False,
        assets_override=assets,
        persist_trace=False,
    )
    if historical_reference is not None:
        response.orchestration_decision.existing_result = historical_reference
        response.orchestration_decision.decision_basis.append('ORIGINAL_AUTHORIZED_RESULT_TOOL')
    if historical_blocker:
        response.orchestration_decision.decision_type = 'NO_ELIGIBLE_TOOL'
        response.orchestration_decision.decision_basis.append(historical_blocker)
        response.orchestration_decision.human_explanation = '无法核验原成果及工具；请补充准确成果引用后再重算。'
        response.plan.execution_allowed = False
        response.execution_status = 'input_incomplete'
    submit_intent = request.submission is not None and request.execution_preference == 'EXECUTE_IF_READY' and response.orchestration_decision.decision_type not in {'INTENT_CONFLICT', 'NOT_COMPOSABLE', 'NEEDS_USER_CHOICE', 'ANSWER_WITHOUT_TOOL', 'READ_EXISTING_RESULT', 'QUERY_STATUS'}
    if submit_intent or (response.execution_status == "ready_to_execute" and response.plan_validation.valid):
        # The legacy wait-loop remains for Slice 1B. New route submissions
        # use the governed boundary and never poll to completion here.
        if request.submission is None:
            response.execution_status = "submission_required"
            response.blocked_reasons.append("SUBMISSION_ENVELOPE_REQUIRED")
        else:
            envelope = request.submission
            if response.orchestration_decision.fresh_execution_required:
                envelope = envelope.model_copy(update={'execution_freshness': 'FRESH_REQUIRED'})
            outcome = algorithm_submission_service.submit(envelope, current_user=current_user, ports=submission_ports)
            response.execution_status = outcome.status
            response.blocked_reasons.extend(outcome.reason_codes)
            response.orchestration_decision.submitted = outcome.submitted
            response.orchestration_decision.input_fingerprint = outcome.input_fingerprint
            if outcome.submitted:
                response.orchestration_decision.decision_type = 'EXECUTE_SELECTED_TOOL'
                response.orchestration_decision.human_explanation = '已提交受控请求；当前状态以任务记录为准。'
            elif outcome.status == 'reused':
                response.orchestration_decision.decision_type = 'REUSE_EXISTING_RESULT'
                response.orchestration_decision.reuse_reason = 'MATCH'
                response.orchestration_decision.existing_result = ExistingResultReference(result_id=outcome.result_id, task_id=outcome.task_id, tool_key=envelope.tool, user_label=TOOL_LABELS[envelope.tool])
            if outcome.submitted or outcome.status == 'reused':
                response.blocked_reasons = []
                response.missing_fields = []
                response.selected_algorithms = [envelope.tool]
                decision = response.orchestration_decision
                decision.scope = outcome.scope
                decision.eligible_tools = [envelope.tool]
                decision.ineligible_tools = []
                for candidate in decision.candidate_tools:
                    if candidate.tool_key == envelope.tool:
                        candidate.eligible = True
                        candidate.reason_codes = []
                        candidate.missing_fields = []
                        candidate.lifecycle = [outcome.lifecycle]
            if outcome.task_id or outcome.result_id:
                response.execution_steps = [RoutingExecutionStep(step_id="step_1", algorithm_key=request.submission.tool,
                    business_task_id=outcome.task_id, external_task_id=outcome.external_task_id,
                    result_id=outcome.result_id, status=outcome.status)]
    answer, answer_warnings = _answer_for_execution(response, request, current_user)
    answer, response.live_result_explanation = (
        algorithm_result_explanation_service.explain_successful_execution(
            response,
            request,
            fallback_answer=answer,
        )
    )
    response.warnings.extend(item for item in answer_warnings if item not in response.warnings)
    response.answer, response.safety_status, safety_errors = _validate_final_answer(answer, response, request)
    response.warnings.extend(safety_errors)
    response.task_ids = [item.business_task_id for item in response.execution_steps if item.business_task_id]
    response.result_ids = list(dict.fromkeys(response.result_ids + [item.result_id for item in response.execution_steps if item.result_id]))
    decision = response.orchestration_decision
    decision.task_ids = response.task_ids
    decision.result_ids = response.result_ids
    decision.decision_basis.extend(response.blocked_reasons)
    decision.needs_confirmation = not decision.submitted and decision.decision_type == "EXECUTE_SELECTED_TOOL"
    if response.blocked_reasons and decision.decision_type not in {'INTENT_CONFLICT', 'NOT_COMPOSABLE', 'NEEDS_USER_CHOICE'}:
        decision.human_explanation = "当前未提交；需要补充或核验输入及接入条件。"
    trace = AgriculturalRoutingTrace(
        route_id=response.route_id,
        request_id=response.request_id,
        user_id=current_user.user_id,
        task_type=response.task_type,
        context_scope={
            "org_id": current_user.org_id,
            "user_id": current_user.user_id,
            "farm_id": request.farm_id,
            "field_id": request.field_id,
            "season_id": request.season_id,
            "asset_ids": request.asset_ids,
        },
        candidate_algorithms=response.plan.candidate_algorithms,
        eligibility_decisions=response.eligibility,
        selected_plan=response.plan,
        planner_model=response.planner.planner_model,
        planner_prompt_version=response.planner.planner_prompt_version,
        plan_validation_status="valid" if response.plan_validation.valid else "rejected",
        execution_step_ids=[item.step_id for item in response.execution_steps],
        result_ids=response.result_ids,
        safety_status=response.safety_status,
        live_result_explanation_status=response.live_result_explanation.status,
        final_status=response.execution_status,
        created_at=_now(),
    )
    save_trace(trace)
    return response
