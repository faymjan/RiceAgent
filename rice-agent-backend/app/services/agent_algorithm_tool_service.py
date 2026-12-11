from __future__ import annotations

from typing import Iterable

from fastapi import HTTPException

from app.adapters import algorithm_registry_store
from app.adapters.algorithm_adapters import canonical_algorithm_key
from app.schemas.agent_algorithm_tools import (
    AgentAlgorithmCreateTaskRequest,
    AgentAlgorithmCreateTaskResponse,
    AgentAlgorithmDataAvailability,
    AgentAlgorithmNextAction,
    AgentAlgorithmRecommendRequest,
    AgentAlgorithmScope,
    AgentAlgorithmTaskListResponse,
    AgentAlgorithmTaskState,
    AgentAlgorithmToolRecommendation,
)
from app.schemas.algorithm_registry import AlgorithmTaskRecord
from app.schemas.cultivation_contract import CultivationBatchPreflight
from app.services import (
    algorithm_metadata_registry_service,
    algorithm_registry_service,
    cultivation_contract_service,
    data_scope_service,
    imagery_service,
)
from app.services.auth_context_service import CurrentUserContext
from app.services.algorithm_scientific_validity_service import assess_result, is_result_reusable
from app.services.fertilizer_dose_control_service import normalize_dose_control


BASE_ROLES = {"base_manager", "farm_admin", "base_admin", "org_admin"}
PLATFORM_ROLES = {"platform_manager", "platform_admin"}
PRIVATE_ALGORITHM_ROLES = BASE_ROLES | PLATFORM_ROLES

CAPABILITY_DEFAULT_ALGORITHM = {
    "phenology_prediction": "phenology",
    "cultivation_plan": "cultivation",
}

ALGORITHM_TASK_IDS = {
    "phenology": "phenology",
    "cultivation": "cultivation",
    "rgb_fertilization": "rgb_fertilization",
    "multispectral_fertilization": "multispectral_fertilization",
    "satellite_fertilization": "satellite_fertilization",
}
ALGORITHM_TASK_ID_ALIASES = {
    "phenology": ("phenology", "rice-phenology"),
    "cultivation": ("cultivation", "cultivation-plan"),
    "rgb_fertilization": ("rgb_fertilization", "rgb-fertilizer"),
    "multispectral_fertilization": ("multispectral_fertilization", "uav-multispectral-fertilizer"),
    "satellite_fertilization": ("satellite_fertilization", "satellite-fertilizer"),
}
ALGORITHM_KEYS_BY_TASK_ID = {
    task_id: key
    for key, task_ids in ALGORITHM_TASK_ID_ALIASES.items()
    for task_id in task_ids
}


def _next(action_key: str, title: str, description: str = "", status: str = "required") -> AgentAlgorithmNextAction:
    return AgentAlgorithmNextAction(
        action_key=action_key,
        title=title,
        description=description,
        status=status,
    )


def _role_can_use_private_algorithms(current_user: CurrentUserContext) -> bool:
    return current_user.role in PRIVATE_ALGORITHM_ROLES


def _ensure_private_algorithm_role(current_user: CurrentUserContext) -> None:
    if not _role_can_use_private_algorithms(current_user):
        raise HTTPException(status_code=403, detail="ordinary users cannot trigger private farm algorithms")


def _scope_missing_actions(scope: AgentAlgorithmScope, *, require_field: bool = True, require_season: bool = True) -> list[AgentAlgorithmNextAction]:
    actions: list[AgentAlgorithmNextAction] = []
    if not scope.farm_id:
        actions.append(_next("select_farm", "选择农场", "需要先确定本次分析所属农场。"))
    if require_field and not scope.field_id:
        actions.append(_next("select_field", "选择田块", "需要先确定本次分析所属田块。"))
    if require_season and not scope.season_id:
        actions.append(_next("select_season", "选择种植季", "需要先确定本次分析所属种植季。"))
    return actions


def _validate_scope(
    current_user: CurrentUserContext,
    scope: AgentAlgorithmScope,
    *,
    require_field: bool = True,
    require_season: bool = True,
) -> list[AgentAlgorithmNextAction]:
    missing = _scope_missing_actions(scope, require_field=require_field, require_season=require_season)
    if missing:
        return missing

    from app.db.session import get_session_factory

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        if current_user.role in PLATFORM_ROLES:
            data_scope_service.ensure_farm_access(db, scope.farm_id, current_user.org_id)
            if scope.field_id:
                field = data_scope_service.ensure_field_access(db, scope.field_id, current_user.org_id)
                data_scope_service.ensure_field_in_farm(field, scope.farm_id or "")
            if scope.season_id:
                season = data_scope_service.ensure_season_access(db, scope.season_id, current_user.org_id)
                data_scope_service.ensure_season_in_scope(
                    season,
                    farm_id=scope.farm_id or season.farm_id,
                    field_id=scope.field_id,
                )
            return []

        if scope.farm_id:
            data_scope_service.ensure_farm_access_for_user(db, current_user, scope.farm_id)
        if scope.field_id:
            field = data_scope_service.ensure_field_access_for_user(db, current_user, scope.field_id)
            if scope.farm_id:
                data_scope_service.ensure_field_in_farm(field, scope.farm_id)
        if scope.season_id:
            data_scope_service.ensure_season_access_for_user(
                db,
                current_user,
                scope.season_id,
                farm_id=scope.farm_id,
                field_id=scope.field_id,
            )
    return []


def _sensor_text(asset: object) -> str:
    value = getattr(asset, "sensor_type", None)
    if value is None and isinstance(asset, dict):
        value = asset.get("sensor_type")
    return str(value or "").lower()


def _infer_data_availability(
    current_user: CurrentUserContext,
    scope: AgentAlgorithmScope,
) -> AgentAlgorithmDataAvailability:
    availability = AgentAlgorithmDataAvailability(has_aoi=bool(scope.aoi_scope))
    try:
        from app.db.session import get_session_factory

        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            assets = imagery_service.list_assets_for_user(
                current_user,
                db,
                farm_id=scope.farm_id,
                field_id=scope.field_id,
                season_id=scope.season_id,
            )
    except Exception:
        assets = []
    for asset in assets:
        sensor = _sensor_text(asset)
        if "multi" in sensor or "ms" in sensor:
            availability.has_multispectral_imagery = True
        if "rgb" in sensor:
            availability.has_rgb_imagery = True
        if "satellite" in sensor or "sentinel" in sensor:
            availability.has_satellite_imagery = True
    return availability


def _merged_availability(
    current_user: CurrentUserContext,
    scope: AgentAlgorithmScope,
    provided: AgentAlgorithmDataAvailability | None,
) -> AgentAlgorithmDataAvailability:
    inferred = _infer_data_availability(current_user, scope)
    if not provided:
        return inferred
    return AgentAlgorithmDataAvailability(
        has_rgb_imagery=provided.has_rgb_imagery or inferred.has_rgb_imagery,
        has_multispectral_imagery=provided.has_multispectral_imagery or inferred.has_multispectral_imagery,
        has_satellite_imagery=provided.has_satellite_imagery or inferred.has_satellite_imagery,
        has_aoi=provided.has_aoi or inferred.has_aoi,
        has_soil_data=provided.has_soil_data,
        has_weather_data=provided.has_weather_data,
        has_cultivation_data=provided.has_cultivation_data,
    )


def _algorithm_metadata(algorithm_key: str):
    return algorithm_metadata_registry_service.get_algorithm(algorithm_key, include_all=True)


def _base_recommendation(
    *,
    capability: str,
    algorithm_key: str,
    status: str,
    reason: str,
    can_create_task: bool,
    next_actions: list[AgentAlgorithmNextAction] | None = None,
    existing_task_id: str | None = None,
    existing_result_id: str | None = None,
    cultivation_preflight: CultivationBatchPreflight | None = None,
) -> AgentAlgorithmToolRecommendation:
    metadata = _algorithm_metadata(algorithm_key)
    return AgentAlgorithmToolRecommendation(
        capability=capability,  # type: ignore[arg-type]
        status=status,  # type: ignore[arg-type]
        recommended_algorithm_key=algorithm_key,
        display_name=metadata.display_name,
        product_capability=metadata.product_capability,
        reason=reason,
        can_create_task=can_create_task,
        existing_task_id=existing_task_id,
        existing_result_id=existing_result_id,
        numeric_result_allowed=metadata.default_numeric_result_allowed,
        review_required=metadata.review_required_default,
        blocked_actions=list(metadata.blocked_actions),
        limitations=list(metadata.limitations),
        next_actions=next_actions or [],
        cultivation_preflight=cultivation_preflight,
    )


def _matching_tasks(
    *,
    current_user: CurrentUserContext,
    algorithm_id: str,
    scope: AgentAlgorithmScope,
):
    try:
        return algorithm_registry_service.list_tasks(
            current_user=current_user,
            algorithm_id=algorithm_id,
            farm_id=scope.farm_id,
            field_id=scope.field_id,
            season_id=scope.season_id,
            limit=20,
        ).items
    except HTTPException:
        raise
    except Exception:
        return []


def _result_for_task(task_id: str) -> dict | None:
    results = algorithm_registry_store.load_results()["results"]
    for result in results.values():
        if isinstance(result, dict) and result.get("task_id") == task_id and result.get("id"):
            return result
    return None


def _result_id_for_task(task_id: str) -> str | None:
    result = _result_for_task(task_id)
    return str(result["id"]) if result and result.get("id") and is_result_reusable(result) else None


def _agent_task_status(task: AlgorithmTaskRecord, result_id: str | None = None) -> str:
    if result_id:
        return "result_ingested"
    if task.current_status == "FAILED" or task.status in {"error", "failed"}:
        return "failed"
    if task.status in {"cancelled", "deprecated"}:
        return "cancelled"
    if task.status == "running":
        return "running"
    if task.status == "finished":
        return "finished"
    if task.status == "result_ingested":
        return "waiting_for_algorithm"
    if task.status == "queued":
        return "queued"
    return "waiting_for_algorithm"


def _existing_task_or_result(
    *,
    current_user: CurrentUserContext,
    algorithm_key: str,
    scope: AgentAlgorithmScope,
) -> tuple[str | None, str | None, str | None]:
    algorithm_key = canonical_algorithm_key(algorithm_key)
    tasks = []
    for algorithm_id in ALGORITHM_TASK_ID_ALIASES[algorithm_key]:
        tasks.extend(_matching_tasks(current_user=current_user, algorithm_id=algorithm_id, scope=scope))
    tasks.sort(key=lambda item: item.created_at, reverse=True)
    for task in tasks:
        task_id = str(task.task_id)
        result_id = _result_id_for_task(task_id)
        if result_id:
            return task_id, result_id, "result_ingested"
    for task in tasks:
        result = _result_for_task(str(task.task_id))
        if result and not is_result_reusable(result):
            # Keep the historical task visible, but do not let invalid or
            # indeterminate evidence block a corrected recomputation.
            continue
        if task.current_status == "FAILED" or task.status in {"error", "failed"}:
            return str(task.task_id), None, "failed"
        if task.status in {"cancelled", "deprecated"}:
            return str(task.task_id), None, "cancelled"
        if task.status in {"queued", "running", "finished", "result_ingested"}:
            return str(task.task_id), None, _agent_task_status(task)
    return None, None, None


def _recommend_fertilizer(
    *,
    current_user: CurrentUserContext,
    scope: AgentAlgorithmScope,
    availability: AgentAlgorithmDataAvailability,
    scope_actions: list[AgentAlgorithmNextAction],
) -> AgentAlgorithmToolRecommendation:
    if scope_actions:
        return _base_recommendation(
            capability="fertilizer_prescription_analysis",
            algorithm_key="rgb_fertilization",
            status="data_insufficient",
            reason="缺少农场、田块或种植季范围，不能发起施肥处方智能分析。",
            can_create_task=False,
            next_actions=scope_actions,
        )
    route = algorithm_metadata_registry_service.recommend_fertilizer_prescription_algorithm(
        has_multispectral_imagery=availability.has_multispectral_imagery,
        has_rgb_imagery=availability.has_rgb_imagery,
        has_satellite_imagery=availability.has_satellite_imagery,
        has_aoi=availability.has_aoi,
    )
    if route.status == "data_insufficient" or not route.recommended_algorithm_key:
        return _base_recommendation(
            capability="fertilizer_prescription_analysis",
            algorithm_key="rgb_fertilization",
            status="data_insufficient",
            reason=route.reason,
            can_create_task=False,
            next_actions=[
                _next("upload_multispectral_imagery", "补充多光谱无人机影像"),
                _next("upload_rgb_imagery", "补充 RGB 影像"),
                _next("select_aoi_or_satellite", "补充 AOI 或卫星影像条件"),
            ],
        )
    task_id, result_id, task_status = _existing_task_or_result(
        current_user=current_user,
        algorithm_key=route.recommended_algorithm_key,
        scope=scope,
    )
    if result_id:
        return _base_recommendation(
            capability="fertilizer_prescription_analysis",
            algorithm_key=route.recommended_algorithm_key,
            status="existing_result_available",
            reason="当前范围已有业务侧可信算法结果，可进入解释流程，不重复创建任务。",
            can_create_task=False,
            existing_task_id=task_id,
            existing_result_id=result_id,
            next_actions=[_next("explain_existing_result", "解释已有可信结果", status="available")],
        )
    if task_id and task_status == "failed":
        return _base_recommendation(
            capability="fertilizer_prescription_analysis",
            algorithm_key=route.recommended_algorithm_key,
            status="task_failed",
            reason="当前范围已有失败的分析任务，失败任务不会生成可信结果。",
            can_create_task=False,
            existing_task_id=task_id,
            next_actions=[_next("view_failed_task", "查看失败原因", status="available")],
        )
    if task_id:
        return _base_recommendation(
            capability="fertilizer_prescription_analysis",
            algorithm_key=route.recommended_algorithm_key,
            status="existing_task_available",
            reason="当前范围已有算法任务，正在等待结果写入业务侧 Results Registry。",
            can_create_task=False,
            existing_task_id=task_id,
            next_actions=[_next("view_existing_task", "查看已有算法任务", status="available")],
        )
    return _base_recommendation(
        capability="fertilizer_prescription_analysis",
        algorithm_key=route.recommended_algorithm_key,
        status="ready_to_create_task",
        reason=route.reason,
        can_create_task=True,
        next_actions=[_next("create_algorithm_task", "发起算法任务", status="available")],
    )


def _recommend_legacy_task_record(
    req: AgentAlgorithmRecommendRequest,
    *,
    current_user: CurrentUserContext,
) -> AgentAlgorithmToolRecommendation:
    """Frozen wrapper registration policy. Not the orchestration decision API.

    Retained only for the unchanged legacy create-task path and cultivation's
    existing governed preflight; wrapper replay/dispatch is not enabled here.
    """
    if req.context_mode != "farm":
        return AgentAlgorithmToolRecommendation(
            capability=req.capability,
            status="data_insufficient",
            reason="通用问答模式不发起私有农场算法任务。",
            can_create_task=False,
            next_actions=[_next("switch_to_farm_analysis", "切换到我的农场智能分析")],
        )
    _ensure_private_algorithm_role(current_user)
    scope = req.scope
    require_field = (
        req.capability != "cultivation_plan"
        and (req.capability != "fertilizer_prescription_analysis" or not scope.aoi_scope)
    )
    scope_actions = _validate_scope(
        current_user,
        scope,
        require_field=require_field,
        require_season=True,
    )
    availability = _merged_availability(current_user, scope, req.data_availability)
    if req.capability == "fertilizer_prescription_analysis":
        return _recommend_fertilizer(
            current_user=current_user,
            scope=scope,
            availability=availability,
            scope_actions=scope_actions,
        )
    algorithm_key = CAPABILITY_DEFAULT_ALGORITHM[req.capability]
    if scope_actions:
        return _base_recommendation(
            capability=req.capability,
            algorithm_key=algorithm_key,
            status="data_insufficient",
            reason="缺少发起算法任务所需的农场、田块或种植季范围。",
            can_create_task=False,
            next_actions=scope_actions,
        )
    metadata = _algorithm_metadata(algorithm_key)
    if not metadata.enabled_for_real_tasks:
        return _base_recommendation(
            capability=req.capability,
            algorithm_key=algorithm_key,
            status="registered_blocked",
            reason=f"算法已登记但当前不可用于正式任务：{metadata.blocker_code or 'UNRESOLVED'}。",
            can_create_task=False,
            next_actions=[_next("view_blocker", "查看算法阻断原因", status="available")],
        )
    if req.capability == "cultivation_plan":
        preflight = cultivation_contract_service.preflight_cultivation(
            farm_id=scope.farm_id,
            season_id=scope.season_id,
            selected_fields=req.selected_fields,
            cultivation_inputs=req.cultivation_inputs,
            current_user=current_user,
        )
        if not preflight.can_submit:
            return _base_recommendation(
                capability=req.capability,
                algorithm_key=algorithm_key,
                status="data_insufficient",
                reason="所选田块的采样、栽培制度或授权天气来源尚未全部满足要求，批次暂不能提交。",
                can_create_task=False,
                cultivation_preflight=preflight,
                next_actions=[
                    _next(
                        "resolve_cultivation_blockers",
                        "核对逐田采样、输入与天气来源",
                        status="required",
                    )
                ],
            )
        return _base_recommendation(
            capability=req.capability,
            algorithm_key=algorithm_key,
            status="ready_to_create_task",
            reason="全部所选田块均已通过逐田块采样绑定与算法输入校验。",
            can_create_task=True,
            cultivation_preflight=preflight,
            next_actions=[
                _next("create_algorithm_task", "发起逐田块栽培任务", status="available")
            ],
        )
    task_id, result_id, task_status = _existing_task_or_result(
        current_user=current_user,
        algorithm_key=algorithm_key,
        scope=scope,
    )
    if result_id:
        return _base_recommendation(
            capability=req.capability,
            algorithm_key=algorithm_key,
            status="existing_result_available",
            reason="当前范围已有业务侧可信算法结果，可进入解释流程，不重复创建任务。",
            can_create_task=False,
            existing_task_id=task_id,
            existing_result_id=result_id,
            next_actions=[_next("explain_existing_result", "解释已有可信结果", status="available")],
        )
    if task_id and task_status == "failed":
        return _base_recommendation(
            capability=req.capability,
            algorithm_key=algorithm_key,
            status="task_failed",
            reason="当前范围已有失败的分析任务，失败任务不会生成可信结果。",
            can_create_task=False,
            existing_task_id=task_id,
            next_actions=[_next("view_failed_task", "查看失败原因", status="available")],
        )
    if task_id:
        return _base_recommendation(
            capability=req.capability,
            algorithm_key=algorithm_key,
            status="existing_task_available",
            reason="当前范围已有算法任务，正在等待结果写入业务侧 Results Registry。",
            can_create_task=False,
            existing_task_id=task_id,
            next_actions=[_next("view_existing_task", "查看已有算法任务", status="available")],
        )
    return _base_recommendation(
        capability=req.capability,
        algorithm_key=algorithm_key,
        status="ready_to_create_task",
        reason="当前范围满足发起业务侧算法任务的最小条件。",
        can_create_task=True,
        next_actions=[_next("create_algorithm_task", "发起算法任务", status="available")],
    )


def recommend_algorithm_tool(req: AgentAlgorithmRecommendRequest, *, current_user: CurrentUserContext) -> AgentAlgorithmToolRecommendation:
    """Thin professional recommendation adapter into the main decision path."""
    if req.capability == 'cultivation_plan':
        return _recommend_legacy_task_record(req, current_user=current_user)
    from app.db.session import get_session_factory
    from app.schemas.agricultural_routing import AgriculturalRoutingRequest
    from app.services import agricultural_tool_routing_service as routing
    _ensure_private_algorithm_role(current_user)
    request = AgriculturalRoutingRequest(
        user_query='预测生育期' if req.capability == 'phenology_prediction' else '生成追肥处方',
        requested_tool=req.requested_tool, execution_freshness=req.execution_freshness,
        requested_task_type='PHENOLOGY_PREDICTION' if req.capability == 'phenology_prediction' else 'AUTO_REMOTE_SENSING_FERTILIZATION',
        farm_id=req.scope.farm_id, field_id=req.scope.field_id, season_id=req.scope.season_id,
        planner_mode='DETERMINISTIC', execution_preference='PLAN_ONLY')
    # Use authorized records, never the client's has_* assertions. These are
    # candidate facts only; final submission still resolves exact references.
    routing._validate_scope_and_assets(request, current_user)
    with get_session_factory()() as db:
        assets = imagery_service.list_assets_for_user(current_user, db,
            farm_id=req.scope.farm_id, field_id=req.scope.field_id, season_id=req.scope.season_id)
    response = routing.prepare_route(request, current_user=current_user,
        assets_override=[routing.asset_summary(item) for item in assets], persist_trace=False)
    decision = response.orchestration_decision
    if req.context_mode != 'farm':
        decision.decision_type = 'NO_ELIGIBLE_TOOL'
        decision.decision_basis.append('PRIVATE_CONTEXT_REQUIRED')
    return AgentAlgorithmToolRecommendation(capability=req.capability,
        status='data_insufficient', recommended_algorithm_key=decision.selected_tool,
        reason=decision.human_explanation, can_create_task=False,
        orchestration_decision=decision,
        next_actions=[_next('resolve_submission_contract', '补充输入并确认正式模式')])


def _created_task_inputs(req: AgentAlgorithmCreateTaskRequest, recommendation: AgentAlgorithmToolRecommendation) -> dict:
    created = {
        "context_mode": req.context_mode,
        "capability": req.capability,
        "algorithm_key": recommendation.recommended_algorithm_key,
        "requested_algorithm_key": req.algorithm_key,
        "source": req.source,
        "metadata": req.metadata or {},
        "scope": req.scope.model_dump(),
        "data_availability": req.data_availability.model_dump() if req.data_availability else None,
        "numeric_result_allowed": recommendation.numeric_result_allowed,
        "blocked_actions": recommendation.blocked_actions,
        "limitations": recommendation.limitations,
        "dispatch_status": "pending_wrapper",
    }
    if recommendation.recommended_algorithm_key in {
        "rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"
    }:
        created.update(normalize_dose_control(
            {
                "dose_control_mode": req.dose_control_mode,
                "min_rate_kg_per_mu": req.min_rate_kg_per_mu,
                "max_rate_kg_per_mu": req.max_rate_kg_per_mu,
            }
        ))
    return created


def create_algorithm_task(
    req: AgentAlgorithmCreateTaskRequest,
    *,
    current_user: CurrentUserContext,
) -> AgentAlgorithmCreateTaskResponse:
    if req.capability == "fertilizer_prescription_analysis":
        normalize_dose_control(
            {
                "dose_control_mode": req.dose_control_mode,
                "min_rate_kg_per_mu": req.min_rate_kg_per_mu,
                "max_rate_kg_per_mu": req.max_rate_kg_per_mu,
            }
        )
    recommendation = _recommend_legacy_task_record(
        AgentAlgorithmRecommendRequest(
            context_mode=req.context_mode,
            capability=req.capability,
            scope=req.scope,
            data_availability=req.data_availability,
            selected_fields=req.selected_fields,
            cultivation_inputs=req.cultivation_inputs,
        ),
        current_user=current_user,
    )
    if req.algorithm_key and recommendation.recommended_algorithm_key != canonical_algorithm_key(req.algorithm_key):
        raise HTTPException(status_code=422, detail="requested algorithm_key does not match recommendation")
    if recommendation.existing_result_id:
        return AgentAlgorithmCreateTaskResponse(
            registry_task_id=recommendation.existing_task_id,
            algorithm_key=recommendation.recommended_algorithm_key,
            algorithm_id=ALGORITHM_TASK_IDS.get(recommendation.recommended_algorithm_key or ""),
            status="existing_result_available",
            message="已有可信结果，进入解释流程，不重复创建任务。",
            result_id=recommendation.existing_result_id,
            numeric_result_allowed=recommendation.numeric_result_allowed,
            blocked_actions=recommendation.blocked_actions,
            limitations=recommendation.limitations,
            next_actions=recommendation.next_actions,
        )
    if not recommendation.can_create_task or not recommendation.recommended_algorithm_key:
        return AgentAlgorithmCreateTaskResponse(
            algorithm_key=recommendation.recommended_algorithm_key,
            algorithm_id=ALGORITHM_TASK_IDS.get(recommendation.recommended_algorithm_key or ""),
            status=recommendation.status,
            message=recommendation.reason,
            result_id=None,
            numeric_result_allowed=False,
            blocked_actions=recommendation.blocked_actions,
            limitations=recommendation.limitations,
            next_actions=recommendation.next_actions,
            cultivation_preflight=recommendation.cultivation_preflight,
        )

    if req.capability == "cultivation_plan":
        if (
            recommendation.cultivation_preflight is None
            or req.cultivation_inputs is None
            or not req.scope.farm_id
            or not req.scope.season_id
        ):
            raise HTTPException(status_code=422, detail="cultivation contract is incomplete")
        batch = cultivation_contract_service.create_cultivation_batch(
            farm_id=req.scope.farm_id,
            season_id=req.scope.season_id,
            preflight=recommendation.cultivation_preflight,
            cultivation_inputs=req.cultivation_inputs,
            idempotency_key=req.idempotency_key,
            current_user=current_user,
        )
        return AgentAlgorithmCreateTaskResponse(
            registry_task_id=batch.parent_task_id,
            batch_id=batch.batch_id,
            algorithm_key="cultivation",
            algorithm_id=ALGORITHM_TASK_IDS["cultivation"],
            status=batch.status,
            message="栽培批次已按田块创建隔离子任务。",
            numeric_result_allowed=False,
            blocked_actions=recommendation.blocked_actions,
            limitations=recommendation.limitations,
            next_actions=[
                _next("view_cultivation_batch", "查看逐田块任务", status="available")
            ],
            child_tasks=batch.child_tasks,
            cultivation_preflight=recommendation.cultivation_preflight,
        )

    algorithm_key = recommendation.recommended_algorithm_key
    algorithm_id = ALGORITHM_TASK_IDS[algorithm_key]
    metadata = _algorithm_metadata(algorithm_key)
    task = algorithm_registry_service.create_task(
        algorithm_id=algorithm_id,
        algorithm_key=algorithm_key,
        native_algorithm_id=metadata.native_algorithm_id,
        algorithm_version=metadata.algorithm_version,
        integration_status=metadata.integration_status,
        blocker_code=metadata.blocker_code,
        downstream_task_id=None,
        status="queued",
        pct=0,
        message="业务侧任务已创建，等待后续 wrapper 调用算法服务。",
        source_module="agent_algorithm_tool",
        raw_request_json=_created_task_inputs(req, recommendation),
        farm_id=req.scope.farm_id,
        field_id=req.scope.field_id,
        season_id=req.scope.season_id,
        created_by=current_user.user_id,
        org_id=current_user.org_id,
    )
    return AgentAlgorithmCreateTaskResponse(
        registry_task_id=task.task_id,
        algorithm_key=algorithm_key,
        algorithm_id=algorithm_id,
        status=task.status,
        message=task.message,
        result_id=None,
        numeric_result_allowed=False,
        blocked_actions=recommendation.blocked_actions,
        limitations=recommendation.limitations,
        next_actions=[
            _next("view_algorithm_task", "查看算法任务", status="available"),
            _next("wait_for_result_ingestion", "等待结果写入业务侧 Results Registry", status="pending"),
        ],
    )


def _as_string_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    if isinstance(value, str) and value:
        return [value]
    return []


_SENSITIVE_RESULT_KEYS = {
    "storage_uri",
    "storage_path",
    "boundary_path",
    "download_url",
    "raw_download_url",
    "internal_base_url",
    "local_path",
    "metadata_path",
}


def _public_result_summary(value):
    if not isinstance(value, dict):
        return value
    public = {}
    for key, item in value.items():
        key_text = str(key)
        lower = key_text.lower()
        if lower in _SENSITIVE_RESULT_KEYS or lower.endswith("_path") or lower.endswith("_url"):
            continue
        if isinstance(item, str) and ("127.0.0.1" in item or "localhost" in item):
            continue
        public[key_text] = item
    return public or None


def _pending_result_summary_from_task(task: AlgorithmTaskRecord):
    candidates = []
    for payload in (task.raw_progress_json, task.raw_request_json):
        if isinstance(payload, dict):
            candidates.extend([
                payload.get("result_summary"),
                payload.get("result_summary_json"),
                payload.get("summary"),
            ])
            result_payload = payload.get("result")
            if isinstance(result_payload, dict):
                candidates.extend([
                    result_payload.get("result_summary"),
                    result_payload.get("result_summary_json"),
                    result_payload.get("summary"),
                ])
    for candidate in candidates:
        if candidate not in (None, "", {}):
            return _public_result_summary(candidate)
    return None


def _task_safety(task: AlgorithmTaskRecord, result: dict | None) -> tuple[bool, bool, list[str], list[str]]:
    if result:
        quality = result.get("quality_json") if isinstance(result.get("quality_json"), dict) else {}
        raw_metadata = result.get("raw_metadata_json") if isinstance(result.get("raw_metadata_json"), dict) else {}
        safety = raw_metadata.get("safety_metadata") if isinstance(raw_metadata.get("safety_metadata"), dict) else {}
        assessment = assess_result(result)
        limitations = _as_string_list(result.get("warnings_json")) or _as_string_list(safety.get("limitations"))
        if assessment.scientific_validity == "INVALIDATED":
            limitations = [*limitations, "该历史结果已因科学正确性缺陷失效，必须使用最新算法重算。"]
        elif assessment.scientific_validity == "VALIDITY_REVIEW_REQUIRED":
            limitations = [*limitations, "该历史结果缺少判定 P0 影响范围所需元数据，必须先完成人工有效性复核。"]
        return (
            bool(result.get("numeric_result_allowed")) and assessment.reusable,
            True if not assessment.reusable else bool(quality.get("review_required", safety.get("review_required", True))),
            _as_string_list(result.get("risk_tags_json")) or _as_string_list(safety.get("blocked_actions")),
            limitations,
        )

    raw_request = task.raw_request_json if isinstance(task.raw_request_json, dict) else {}
    return (
        False,
        True,
        _as_string_list(raw_request.get("blocked_actions")) or [
            "apply_fertilizer_directly",
            "create_fertilizer_record_directly",
        ],
        _as_string_list(raw_request.get("limitations")),
    )


def _display_status(status: str) -> str:
    labels = {
        "queued": "分析任务已创建",
        "waiting_for_algorithm": "等待算法结果",
        "running": "分析处理中",
        "finished": "结果待复核登记",
        "result_ingested": "分析结果已接收",
        "failed": "分析失败",
        "cancelled": "任务已取消",
    }
    return labels.get(status, "等待算法结果")


def _task_next_actions(status: str, result_id: str | None) -> list[AgentAlgorithmNextAction]:
    if status == "result_ingested" and result_id:
        return [_next("explain_trusted_result", "查看/解释分析结果", status="available")]
    if status == "finished":
        return [_next("explain_pending_review_result", "解释待复核结果", status="available")]
    if status == "failed":
        return [_next("view_failed_task", "查看失败原因", status="available")]
    if status == "cancelled":
        return [_next("view_task_trace", "查看任务追溯信息", status="available")]
    return [_next("wait_for_result_ingestion", "等待算法结果写入业务侧 Results Registry", status="pending")]


def _to_agent_task_state(task: AlgorithmTaskRecord) -> AgentAlgorithmTaskState:
    result = _result_for_task(task.task_id)
    historical_result_id = str(result["id"]) if result and result.get("id") else None
    result_id = historical_result_id if result and is_result_reusable(result) else None
    pending_result_summary = _pending_result_summary_from_task(task)
    status = _agent_task_status(task, result_id)
    if historical_result_id and not result_id:
        status = "finished"
    if not result_id and pending_result_summary and task.status in {"finished", "result_ingested"}:
        status = "finished"
    numeric_allowed, review_required, blocked_actions, limitations = _task_safety(task, result)
    message = task.message or ""
    if status == "result_ingested":
        message = "业务侧可信分析结果已接收，可进入解释流程。"
    elif status == "finished":
        message = "任务结果可作为历史记录查看，但当前不是可复用的业务侧可信结果；只能作为待复核解释。"
    elif status == "failed":
        message = task.error_message or task.message or "分析任务失败，暂无可信结果。"
    elif status in {"queued", "waiting_for_algorithm"}:
        message = task.message or "分析任务已创建，正在等待算法结果写入业务侧结果登记。"
    result_summary = None
    if result:
        result_summary = _public_result_summary(result.get("result_summary_json") or result.get("result_summary"))
    elif pending_result_summary:
        result_summary = pending_result_summary
        if "结果尚未登记为可信业务结果" not in limitations:
            limitations = [*limitations, "结果尚未登记为可信业务结果"]
        numeric_allowed = False
        review_required = True
    return AgentAlgorithmTaskState(
        registry_task_id=task.task_id,
        algorithm_id=task.algorithm_id,
        algorithm_key=ALGORITHM_KEYS_BY_TASK_ID.get(task.algorithm_id or ""),
        status=status,  # type: ignore[arg-type]
        display_status=_display_status(status),
        message=message,
        error_message=task.error_message,
        farm_id=task.farm_id,
        field_id=task.field_id,
        season_id=task.season_id,
        created_at=task.created_at,
        updated_at=task.finished_at or task.started_at or task.created_at,
        has_result=bool(result or pending_result_summary),
        has_trusted_result=bool(result_id),
        trusted_result_id=result_id,
        result_summary=result_summary,
        result_detail_path=f"algorithm-tasks:{task.task_id}" if historical_result_id else None,
        result_detail_link=f"algorithm-tasks:{task.task_id}" if historical_result_id else None,
        result_id=historical_result_id,
        can_explain_result=bool(historical_result_id or pending_result_summary),
        numeric_result_allowed=numeric_allowed,
        review_required=review_required,
        blocked_actions=blocked_actions,
        limitations=limitations,
        next_actions=_task_next_actions(status, result_id),
        source="rice_agent",
        current_status=task.current_status,
        lifecycle_history_status=task.lifecycle_history_status,
        lifecycle_events=task.lifecycle_events,
    )


def list_agent_algorithm_tasks(
    *,
    current_user: CurrentUserContext,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> AgentAlgorithmTaskListResponse:
    _ensure_private_algorithm_role(current_user)
    tasks = algorithm_registry_service.list_tasks(
        current_user=current_user,
        source_module="agent_algorithm_tool",
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        limit=limit,
        offset=offset,
    )
    return AgentAlgorithmTaskListResponse(
        items=[_to_agent_task_state(task) for task in tasks.items],
        total=tasks.total,
        limit=tasks.limit,
        offset=tasks.offset,
    )


def get_agent_algorithm_task(
    task_id: str,
    *,
    current_user: CurrentUserContext,
) -> AgentAlgorithmTaskState:
    _ensure_private_algorithm_role(current_user)
    task = algorithm_registry_service.get_task(task_id, current_user=current_user, refresh=False)
    if task.source_module != "agent_algorithm_tool":
        raise HTTPException(status_code=404, detail="agent algorithm task not found")
    return _to_agent_task_state(task)
