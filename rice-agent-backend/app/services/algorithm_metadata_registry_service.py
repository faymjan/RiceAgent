from __future__ import annotations

from fastapi import HTTPException

from app.adapters.algorithm_adapters import (
    ADAPTER_VERSION,
    LEGACY_ALGORITHM_KEY_ALIASES,
    algorithm_adapter_registry,
    canonical_algorithm_key,
)
from app.core.config import settings
from app.services.algorithm_runtime_identity_service import (
    CULTIVATION_HANDOFF_COMMIT,
    DELIVERY_MANIFEST_SHA256,
    HANDOFF_COMMIT,
    RGB_HANDOFF_COMMIT,
    RGB_SOURCE_CHECKPOINT,
)
from app.schemas.algorithm_metadata_registry import (
    AlgorithmMetadata,
    AlgorithmMetadataListResponse,
    FertilizerPrescriptionRecommendationResponse,
    ProductCapabilityListResponse,
    ProductCapabilityMetadata,
)
from app.services.auth_context_service import CurrentUserContext


REGISTRY_TIMESTAMP = "2026-08-06T00:00:00+08:00"
DELIVERY_BUILD_GIT_SHA = "9b0e40b0d3325049c3d0683284467f848727b11a"
CULTIVATION_BUILD_GIT_SHA = "a2027d62a994bab5c5199102cf3508ced6ba38ca"
RGB_BUILD_GIT_SHA = RGB_SOURCE_CHECKPOINT

BASE_CONSOLE_ROLES = {"base_manager", "farm_admin", "base_admin", "org_admin"}
PLATFORM_CONSOLE_ROLES = {"platform_manager", "platform_admin"}
ORDINARY_ROLES = {"user", "unassigned_user"}

PRODUCT_CAPABILITY_DESCRIPTIONS = {
    "生育期预测": "根据播种期、品种和天气等信息辅助判断水稻生育阶段。",
    "栽培方案生成": "生成水稻生产方案报告，作为农艺决策参考。",
    "施肥处方智能分析": "统一承载 RGB、多光谱无人机和卫星遥感施肥处方分析。",
}


REGISTRATION_DETAILS = {
    "cultivation": {
        "provider": "RICE_ALGORITHMS",
        "maintenance_owner": "INTERNAL_ALGORITHM_TEAM",
        "availability_status": "ACTIVE",
        "scientific_validation_status": "LIMITED_OR_NOT_REASSESSED",
        "external_dependency_status": "OPTIONAL_WEATHER_BLOCKED_WHEN_STRICT",
    },
    "phenology": {
        "provider": "EXTERNAL_PROVIDER",
        "maintenance_owner": "EXTERNAL_PROVIDER",
        "availability_status": "ACTIVE",
        "scientific_validation_status": "PROVIDER_OWNED",
        "external_dependency_status": "NOT_REQUIRED_WHEN_WEATHER_IS_SUPPLIED",
    },
    "rgb_fertilization": {
        "provider": "RICE_ALGORITHMS",
        "maintenance_owner": "INTERNAL_ALGORITHM_TEAM",
        "availability_status": "ACTIVE",
        "scientific_validation_status": "LIMITED",
        "external_dependency_status": "NOT_REQUIRED_FOR_LOCAL_UPLOAD",
    },
    "multispectral_fertilization": {
        "provider": "RICE_ALGORITHMS",
        "maintenance_owner": "INTERNAL_ALGORITHM_TEAM",
        "availability_status": "ACTIVE",
        "scientific_validation_status": "LIMITED",
        "external_dependency_status": "NOT_REQUIRED_FOR_LOCAL_UPLOAD",
    },
    "satellite_fertilization": {
        "provider": "RICE_ALGORITHMS",
        "maintenance_owner": "INTERNAL_ALGORITHM_TEAM",
        "availability_status": "EXTERNAL_DEPENDENCY_CONDITIONAL",
        "scientific_validation_status": "LIMITED",
        "external_dependency_status": "AUTO_STAC_CONDITIONAL",
    },
}


def _metadata(**kwargs) -> AlgorithmMetadata:
    legacy_key = kwargs.pop("algorithm_key")
    algorithm_key = canonical_algorithm_key(legacy_key)
    adapter = algorithm_adapter_registry.get(algorithm_key)
    details = REGISTRATION_DETAILS[algorithm_key]
    limitations = list(kwargs.get("limitations") or [])
    kwargs["agent_can_trigger_task"] = bool(
        kwargs.get("agent_can_trigger_task") and adapter.enabled_for_real_tasks
    )
    legacy_keys = [key for key, value in LEGACY_ALGORITHM_KEY_ALIASES.items() if value == algorithm_key]
    kwargs["status"] = "registered_blocked" if adapter.blocker_code else kwargs.get("status", "active")
    configured_dirty = settings.algorithm_worktree_dirty.strip().upper()
    registry_dirty: bool | str = (
        configured_dirty == "TRUE" if configured_dirty in {"TRUE", "FALSE"} else "CAPTURED_PER_EXECUTION"
    )
    return AlgorithmMetadata(
        algorithm_key=algorithm_key,
        native_algorithm_id=adapter.native_algorithm_id,
        provider=details["provider"],
        maintenance_owner=details["maintenance_owner"],
        integration_status=adapter.integration_status,
        availability_status=details["availability_status"],
        primary_entrypoint=adapter.primary_entrypoint,
        secondary_entrypoint=adapter.secondary_entrypoint,
        execution_type=adapter.execution_type,
        algorithm_version=adapter.algorithm_version,
        handoff_commit=(
            CULTIVATION_HANDOFF_COMMIT
            if algorithm_key == "cultivation"
            else RGB_HANDOFF_COMMIT if algorithm_key == "rgb_fertilization" else HANDOFF_COMMIT
        ),
        delivery_manifest_sha256=DELIVERY_MANIFEST_SHA256,
        build_git_sha=(
            CULTIVATION_BUILD_GIT_SHA
            if algorithm_key == "cultivation"
            else RGB_BUILD_GIT_SHA if algorithm_key == "rgb_fertilization" else DELIVERY_BUILD_GIT_SHA
        ),
        algorithm_repository_head=(
            settings.algorithm_repository_head.strip() or "CAPTURED_PER_EXECUTION"
        ),
        algorithm_worktree_dirty=registry_dirty,
        runtime_source_identity=f"captured_per_execution:{ADAPTER_VERSION}",
        adapter_version=ADAPTER_VERSION,
        scientific_validation_status=details["scientific_validation_status"],
        external_dependency_status=details["external_dependency_status"],
        known_limitations=limitations,
        enabled_for_real_tasks=adapter.enabled_for_real_tasks,
        blocker_code=adapter.blocker_code,
        legacy_algorithm_keys=legacy_keys,
        created_at=REGISTRY_TIMESTAMP,
        updated_at=REGISTRY_TIMESTAMP,
        **kwargs,
    )


ALGORITHM_METADATA: tuple[AlgorithmMetadata, ...] = (
    _metadata(
        algorithm_key="rice_cultivation_plan",
        display_name="水稻栽培方案算法",
        product_capability="栽培方案生成",
        description="面向授权农场、田块和种植季生成水稻栽培方案 JSON 与报告。",
        execution_mode="async_task",
        input_requirements=["品种", "气象", "土壤", "农场", "田块", "种植季"],
        output_types=["栽培方案 JSON", "PDF 报告"],
        required_scope="season",
        requires_farm_context=True,
        requires_field_context=True,
        requires_season_context=True,
        requires_soil_data=True,
        requires_weather_data=True,
        requires_cultivation_data=True,
        result_type="cultivation_plan",
        requires_result_id=True,
        numeric_result_policy="默认不允许作为正式数值执行依据，需专家审核后进入业务记录。",
        default_numeric_result_allowed=False,
        review_required_default=True,
        blocked_actions=["create_farm_operation_record_directly", "apply_fertilizer_directly"],
        limitations=[
            "栽培方案是建议报告，不是已经执行的农事记录。",
            "工程接入已验证；科学精度未在本轮重新评估。",
            "strict_weather=true 依赖外部天气提供方。",
        ],
        role_visibility=["base_manager", "farm_admin", "base_admin", "org_admin", "platform_manager", "platform_admin"],
        frontend_modes=["farm_analysis"],
        backend_entries=["algorithm_task_center", "results_registry"],
        agent_available=True,
        agent_can_trigger_task=True,
        agent_can_explain_result=True,
        agent_cannot_do=["不能自动生成农事执行记录", "不能代表人工确认已经执行"],
        status="active",
        algorithm_service_key="cultivation-plan",
        algorithm_runtime_key="cultivation_plan",
    ),
    _metadata(
        algorithm_key="rgb_fertilizer_prescription",
        display_name="RGB 影像施肥处方算法",
        product_capability="施肥处方智能分析",
        description="基于 RGB 无人机影像进行施肥处方辅助分析。",
        execution_mode="async_task",
        input_requirements=["RGB 无人机影像", "农场", "田块", "种植季", "AUTO 或 USER_RANGE(min/max kg/mu)"],
        output_types=["处方图", "专题图", "ZIP", "summary"],
        required_scope="season",
        requires_farm_context=True,
        requires_field_context=True,
        requires_season_context=True,
        requires_imagery=True,
        imagery_types=["UAV_RGB_ORTHOMOSAIC"],
        result_type="fertilizer_prescription",
        requires_result_id=True,
        numeric_result_policy="默认不允许作为正式施肥量，必须经过 Results Registry 与人工审核。",
        default_numeric_result_allowed=False,
        review_required_default=True,
        blocked_actions=["apply_fertilizer_directly", "create_fertilizer_record_directly"],
        limitations=[
            "处方图不是施肥记录，不能自动执行施肥。",
            "真实资产与工程可重复性已验证；未验证真实增产、节肥或田间精度。",
            "RGB 模态已确认，但采集来源原点及完整处理流程未解决，provenance_status=PARTIALLY_CONFIRMED。",
            "黄金运行使用 equal 分类；KMeans 模式未冻结为确定性黄金结果。",
            "历史 0.161811 ha 是已记录的面积计算错误，不能用于定量结论。",
            "修复后 area 映射到 ExG 有效处方像元面积；黄金案例未提交人工 AOI。",
        ],
        role_visibility=["base_manager", "farm_admin", "base_admin", "org_admin", "platform_manager", "platform_admin"],
        frontend_modes=["farm_analysis"],
        backend_entries=["algorithm_task_center", "results_registry"],
        agent_available=True,
        agent_can_trigger_task=True,
        agent_can_explain_result=True,
        agent_cannot_do=["不能自动施肥", "不能自动生成施肥记录", "不能在 numeric_result_allowed=false 时输出正式施肥量"],
        status="active",
        algorithm_service_key="rgb-fertilizer",
        algorithm_runtime_key="rgb_prescription",
    ),
    _metadata(
        algorithm_key="uav_multispectral_fertilizer_prescription",
        display_name="无人机多光谱施肥处方算法",
        product_capability="施肥处方智能分析",
        description="基于无人机多光谱影像进行更精细的施肥处方辅助分析。",
        execution_mode="async_task",
        input_requirements=["多光谱无人机影像 R/G/RE/NIR", "农场", "田块", "种植季", "AUTO 或 USER_RANGE(min/max kg/mu)"],
        output_types=["精准处方图", "专题图", "多光谱诊断"],
        required_scope="season",
        requires_farm_context=True,
        requires_field_context=True,
        requires_season_context=True,
        requires_imagery=True,
        imagery_types=["multispectral"],
        result_type="fertilizer_prescription",
        requires_result_id=True,
        numeric_result_policy="默认不允许作为正式施肥量，必须经过 Results Registry 与人工审核。",
        default_numeric_result_allowed=False,
        review_required_default=True,
        blocked_actions=["apply_fertilizer_directly", "create_fertilizer_record_directly"],
        limitations=["处方图不是施肥记录，不能自动执行施肥。"],
        role_visibility=["base_manager", "farm_admin", "base_admin", "org_admin", "platform_manager", "platform_admin"],
        frontend_modes=["farm_analysis"],
        backend_entries=["algorithm_task_center", "results_registry"],
        agent_available=True,
        agent_can_trigger_task=True,
        agent_can_explain_result=True,
        agent_cannot_do=["不能自动施肥", "不能自动生成施肥记录", "不能在 numeric_result_allowed=false 时输出正式施肥量"],
        status="active",
        algorithm_service_key="uav-multispectral-fertilizer",
        algorithm_runtime_key="multispectral_prescription",
    ),
    _metadata(
        algorithm_key="satellite_fertilizer_prescription",
        display_name="卫星遥感施肥处方算法",
        product_capability="施肥处方智能分析",
        description="基于 AOI 和 Sentinel-2 卫星影像进行区域施肥处方辅助分析。",
        execution_mode="direct",
        input_requirements=["AOI", "Sentinel-2 卫星影像", "农场或区域", "种植季", "AUTO 或 USER_RANGE(min/max kg/mu)"],
        output_types=["区域处方图", "专题图", "AOI 预览"],
        required_scope="aoi",
        requires_farm_context=True,
        requires_season_context=True,
        requires_imagery=True,
        imagery_types=["satellite"],
        result_type="fertilizer_prescription",
        requires_result_id=True,
        numeric_result_policy="默认不允许作为正式施肥量，必须经过 Results Registry 与人工审核。",
        default_numeric_result_allowed=False,
        review_required_default=True,
        blocked_actions=["apply_fertilizer_directly", "create_fertilizer_record_directly"],
        limitations=["遥感处方结果需审核，不等于施肥执行。"],
        role_visibility=["base_manager", "farm_admin", "base_admin", "org_admin", "platform_manager", "platform_admin"],
        frontend_modes=["farm_analysis", "platform_scope_analysis"],
        backend_entries=["algorithm_task_center", "results_registry"],
        agent_available=True,
        agent_can_trigger_task=True,
        agent_can_explain_result=True,
        agent_cannot_do=["不能自动施肥", "不能自动生成施肥记录", "不能在 numeric_result_allowed=false 时输出正式施肥量"],
        status="active",
        algorithm_service_key="satellite-fertilizer",
        algorithm_runtime_key="satellite_prescription",
    ),
    _metadata(
        algorithm_key="rice_phenology_prediction",
        display_name="水稻生育期预测",
        product_capability="生育期预测",
        description="根据天气、播种期和品种参数辅助预测水稻生育期。",
        execution_mode="direct",
        input_requirements=["天气", "播种期", "品种参数"],
        output_types=["生育期日期预测", "当前阶段", "下一阶段提示"],
        required_scope="season",
        requires_farm_context=False,
        requires_field_context=False,
        requires_season_context=True,
        requires_weather_data=True,
        requires_cultivation_data=True,
        result_type="phenology_prediction",
        requires_result_id=False,
        numeric_result_policy="允许输出日期和阶段预测；农场真实预测仍需授权范围和上下文。",
        default_numeric_result_allowed=True,
        review_required_default=False,
        blocked_actions=[],
        limitations=["普通用户仅可用于通用示例问答，不能调用私有农场上下文版本。"],
        role_visibility=[
            "user",
            "unassigned_user",
            "base_manager",
            "farm_admin",
            "base_admin",
            "org_admin",
            "platform_manager",
            "platform_admin",
        ],
        frontend_modes=["general_chat", "farm_analysis"],
        backend_entries=["algorithm_wrapper"],
        agent_available=True,
        agent_can_trigger_task=False,
        agent_can_explain_result=True,
        agent_cannot_do=["不能让普通用户读取私有农场上下文"],
        status="active",
        algorithm_service_key="rice-phenology",
        algorithm_runtime_key="rice_phenology_prediction",
    ),
)

ALGORITHM_BY_KEY = {item.algorithm_key: item for item in ALGORITHM_METADATA}
for legacy_key, canonical_key in LEGACY_ALGORITHM_KEY_ALIASES.items():
    ALGORITHM_BY_KEY[legacy_key] = ALGORITHM_BY_KEY[canonical_key]


def _role(current_user: CurrentUserContext | None) -> str:
    return (current_user.role if current_user else "").strip() or "user"


def _is_base_role(role: str) -> bool:
    return role in BASE_CONSOLE_ROLES


def _is_platform_role(role: str) -> bool:
    return role in PLATFORM_CONSOLE_ROLES


def _is_visible_to_role(metadata: AlgorithmMetadata, role: str) -> bool:
    if _is_platform_role(role):
        return role in metadata.role_visibility
    if _is_base_role(role):
        return role in metadata.role_visibility
    if role in ORDINARY_ROLES:
        return role in metadata.role_visibility
    return False


def list_algorithms(
    *,
    current_user: CurrentUserContext | None = None,
    include_all: bool = False,
) -> AlgorithmMetadataListResponse:
    role = _role(current_user)
    items = list(ALGORITHM_METADATA)
    if not include_all:
        items = [item for item in items if _is_visible_to_role(item, role)]
    return AlgorithmMetadataListResponse(items=items, total=len(items))


def get_algorithm(
    algorithm_key: str,
    *,
    current_user: CurrentUserContext | None = None,
    include_all: bool = False,
) -> AlgorithmMetadata:
    metadata = ALGORITHM_BY_KEY.get(algorithm_key)
    if not metadata:
        raise HTTPException(status_code=404, detail="algorithm metadata not found")
    if not include_all and not _is_visible_to_role(metadata, _role(current_user)):
        raise HTTPException(status_code=403, detail="algorithm metadata is outside current role visibility")
    return metadata


def list_capabilities(
    *,
    current_user: CurrentUserContext | None = None,
    include_all: bool = False,
) -> ProductCapabilityListResponse:
    algorithms = list_algorithms(current_user=current_user, include_all=include_all).items
    grouped: dict[str, list[str]] = {}
    for item in algorithms:
        grouped.setdefault(item.product_capability, []).append(item.algorithm_key)
    items = [
        ProductCapabilityMetadata(
            product_capability=capability,
            algorithms=keys,
            description=PRODUCT_CAPABILITY_DESCRIPTIONS.get(capability, ""),
        )
        for capability, keys in grouped.items()
    ]
    return ProductCapabilityListResponse(items=items, total=len(items))


def recommend_fertilizer_prescription_algorithm(
    *,
    has_multispectral_imagery: bool = False,
    has_rgb_imagery: bool = False,
    has_satellite_imagery: bool = False,
    has_aoi: bool = False,
) -> FertilizerPrescriptionRecommendationResponse:
    if has_multispectral_imagery:
        return FertilizerPrescriptionRecommendationResponse(
            status="ready",
            recommended_algorithm_key="multispectral_fertilization",
            reason="已有多光谱无人机影像，优先使用多光谱施肥处方算法。",
        )
    if has_rgb_imagery:
        return FertilizerPrescriptionRecommendationResponse(
            status="ready",
            recommended_algorithm_key="rgb_fertilization",
            reason="已有模态确认且非多光谱合成的 RGB 无人机正射影像，可使用 RGB 施肥处方算法；来源原点与科学验证限制仍需随结果展示。",
        )
    if has_satellite_imagery or has_aoi:
        return FertilizerPrescriptionRecommendationResponse(
            status="ready",
            recommended_algorithm_key="satellite_fertilization",
            reason="缺少无人机影像，但具备 AOI 或卫星影像条件，使用卫星遥感施肥处方算法。",
        )
    return FertilizerPrescriptionRecommendationResponse(
        status="data_insufficient",
        recommended_algorithm_key=None,
        reason="缺少可用于施肥处方智能分析的影像或 AOI 条件，不发起算法任务。",
        required_next_data=["多光谱无人机影像", "RGB 无人机影像", "AOI 或卫星影像条件"],
    )
