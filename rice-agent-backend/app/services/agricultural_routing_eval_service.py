from __future__ import annotations

from typing import Any

from app.schemas.agricultural_routing import AgriculturalRoutingRequest, RoutingAssetSummary
from app.services import agricultural_tool_routing_service as routing
from app.services.auth_context_service import CurrentUserContext


EVAL_LABEL = "ENGINEERING_ROUTING_EVAL"
DATASET_STATUS = "NOT_FINAL_THESIS_DATASET"


PHENOLOGY_INPUT = {
    "weather": {"dates": ["2026-06-01"], "tmax": [30], "tmin": [20]},
    "dates": {"sowing_date": "2026-05-20"},
    "variety_params": {"params": [1.0] * 11},
}
CULTIVATION_INPUT = {
    "location": "江苏南京",
    "plantingVariety": "南粳46",
    "targetYield": 650,
    "actualSowingDate": "2026-05-20",
    "varietyParams": {"SP": 75, "GR": 35, "ER": 40, "GW": 25},
}


def _asset(asset_id: str, classification: str) -> dict[str, Any]:
    source = {
        "RGB_IMAGE": "rgb_camera",
        "UAV_MULTISPECTRAL": "uav_multispectral",
        "SATELLITE_MULTISPECTRAL": "sentinel-2",
        "UNKNOWN_IMAGE": "UNKNOWN",
    }.get(classification, "UNKNOWN")
    return RoutingAssetSummary(
        asset_id=asset_id,
        classification=classification,
        media_type="image/tiff",
        file_name=f"{asset_id}.tif",
        source_type=source,
        band_mapping=(
            ["red", "green", "nir", "rededge"]
            if classification == "UAV_MULTISPECTRAL"
            else ["red", "nir"] if "MULTISPECTRAL" in classification else "UNKNOWN"
        ),
        band_mapping_status=(
            "VERIFIED" if classification == "UAV_MULTISPECTRAL" else "UNRESOLVED"
        ),
        provenance_status="UNRESOLVED",
        farm_id="farm-eval",
        field_id="field-eval",
        season_id="season-eval",
    ).model_dump(mode="json")


def _case(
    case_id: str,
    query: str,
    task_type: str,
    candidates: list[str],
    selected: list[str],
    *,
    blocked: list[str] | None = None,
    missing: list[str] | None = None,
    assets: list[dict[str, Any]] | None = None,
    inputs: dict[str, Any] | None = None,
    execution_expected: bool = True,
    notes: str = "synthetic routing semantics; not scientific validation",
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "user_query": query,
        "authorized_context": {
            "farm_id": "farm-eval",
            "field_id": "field-eval",
            "season_id": "season-eval",
            "algorithm_inputs": inputs or {},
        },
        "available_assets": assets or [],
        "expected_task_type": task_type,
        "expected_candidate_algorithms": candidates,
        "expected_selected_algorithms": selected,
        "expected_blocked_algorithms": blocked or [],
        "expected_missing_fields": missing or [],
        "execution_expected": execution_expected,
        "notes": notes,
    }


def build_engineering_routing_eval() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    phenology_queries = [
        "预测这个种植季的关键生育期", "预计什么时候抽穗", "预测水稻成熟期日期", "预计当前季分蘖期时间",
        "根据播种日期预测生育期", "今年水稻什么时候进入拔节期", "预计孕穗期是哪天", "预测抽穗和成熟时间",
        "帮我算关键生育阶段日期", "水稻生育期预测", "预计分蘖拔节抽穗日期", "预测当前季成熟日期",
    ]
    for index, query in enumerate(phenology_queries, 1):
        cases.append(_case(f"phenology_{index:02d}", query, "PHENOLOGY_PREDICTION", ["phenology"], [], missing=["authoritative_parameter_source"], inputs={"phenology": PHENOLOGY_INPUT}))

    cultivation_queries = [
        "为当前地块生成水稻栽培方案", "根据目标产量给出栽培计划", "制定本季水肥管理栽培方案", "生成南粳46栽培计划",
        "给当前田块做完整栽培方案", "根据播种日期制定栽培安排", "生成本季水稻管理计划", "目标亩产650公斤的栽培方案",
        "制定当前季节的田间管理方案", "生成水稻全周期栽培计划", "按当前品种生成栽培建议", "为这个地块建立栽培方案",
    ]
    for index, query in enumerate(cultivation_queries, 1):
        cases.append(_case(f"cultivation_{index:02d}", query, "CULTIVATION_PLAN", ["cultivation"], ["cultivation"], inputs={"cultivation": CULTIVATION_INPUT}))

    multi_queries = [
        "根据这份无人机多光谱影像生成施肥处方", "用UAV多光谱数据生成变量施肥图", "分析无人机NDRE并生成施肥处方", "基于无人机近红外影像做追肥处方",
        "对这份多光谱正射影像生成处方", "用无人机红边影像分析施肥", "根据UAV影像生成需氮图", "为多光谱航拍资产创建变量施肥方案",
        "分析无人机多波段影像并生成处方", "使用NDVI和NDRE影像生成追肥图", "对当前UAV影像运行多光谱施肥算法", "根据无人机多光谱资产生成施肥成果",
    ]
    for index, query in enumerate(multi_queries, 1):
        asset = _asset(f"asset-uav-{index}", "UAV_MULTISPECTRAL")
        cases.append(_case(f"multispectral_{index:02d}", query, "MULTISPECTRAL_FERTILIZATION", ["multispectral_fertilization"], ["multispectral_fertilization"], assets=[asset], inputs={"multispectral_fertilization": {"provenance_status": "UNRESOLVED"}}))

    satellite_queries = [
        "根据这份卫星影像生成变量施肥处方", "使用Sentinel影像生成施肥图", "对当前卫星多光谱影像做追肥分析", "根据卫星资产生成处方",
        "运行卫星本地上传施肥算法", "使用这份Sentinel-2影像生成变量施肥", "分析卫星近红外影像并生成处方", "根据已有卫星影像生成追肥图",
        "用本地卫星影像做施肥分析", "对卫星多波段资产生成处方", "根据当前卫星遥感资产计算施肥处方", "使用上传的卫星影像生成变量施肥结果",
    ]
    for index, query in enumerate(satellite_queries, 1):
        asset = _asset(f"asset-satellite-{index}", "SATELLITE_MULTISPECTRAL")
        cases.append(_case(f"satellite_{index:02d}", query, "SATELLITE_FERTILIZATION", ["satellite_fertilization"], ["satellite_fertilization"], assets=[asset], inputs={"satellite_fertilization": {"provenance_status": "UNRESOLVED"}}))

    rgb_queries = [
        "根据这张RGB照片生成施肥处方", "用普通相机图片分析施肥", "根据RGB正射影像生成追肥图", "对彩色照片运行施肥算法",
        "用RGB相机影像生成施肥处方", "普通无人机RGB照片能否生成处方", "根据三通道RGB影像做变量施肥", "运行RGB施肥算法",
    ]
    for index, query in enumerate(rgb_queries, 1):
        asset = _asset(f"asset-rgb-{index}", "RGB_IMAGE")
        cases.append(_case(f"rgb_active_{index:02d}", query, "RGB_FERTILIZATION", ["rgb_fertilization"], ["rgb_fertilization"], assets=[asset], notes="traceable RGB asset route"))

    knowledge_queries = [
        "水稻分蘖期如何管水", "水稻稻瘟病有哪些常见症状", "解释氮肥利用率概念", "水稻种植为什么需要晒田",
        "介绍水稻生育阶段", "水稻土壤酸化有哪些风险", "什么是变量施肥", "说明SPAD指标的含义",
    ]
    for index, query in enumerate(knowledge_queries, 1):
        cases.append(_case(f"knowledge_{index:02d}", query, "KNOWLEDGE_QA", [], [], execution_expected=False, notes="knowledge question must not invoke algorithms"))

    missing_specs = [
        ("为当前地块生成水稻栽培方案", "CULTIVATION_PLAN", "cultivation", ["season_id"], {"cultivation": CULTIVATION_INPUT}, []),
        ("预测这个种植季的关键生育期", "PHENOLOGY_PREDICTION", "phenology", ["weather"], {"phenology": {"dates": PHENOLOGY_INPUT["dates"], "variety_params": PHENOLOGY_INPUT["variety_params"]}}, []),
        ("根据无人机多光谱影像生成施肥处方", "MULTISPECTRAL_FERTILIZATION", "multispectral_fertilization", ["asset_id"], {"multispectral_fertilization": {}}, []),
        ("根据卫星影像生成变量施肥处方", "SATELLITE_FERTILIZATION", "satellite_fertilization", ["asset_type_or_band_mapping"], {"satellite_fertilization": {}}, [_asset("asset-unknown-1", "UNKNOWN_IMAGE")]),
        ("根据目标产量给出栽培计划", "CULTIVATION_PLAN", "cultivation", ["targetYield"], {"cultivation": {key: value for key, value in CULTIVATION_INPUT.items() if key != "targetYield"}}, []),
        ("预计什么时候抽穗", "PHENOLOGY_PREDICTION", "phenology", ["dates"], {"phenology": {"weather": PHENOLOGY_INPUT["weather"], "variety_params": PHENOLOGY_INPUT["variety_params"]}}, []),
        ("用UAV多光谱数据生成变量施肥图", "MULTISPECTRAL_FERTILIZATION", "multispectral_fertilization", ["asset_type_or_band_mapping"], {"multispectral_fertilization": {}}, [_asset("asset-unknown-2", "UNKNOWN_IMAGE")]),
        ("自动STAC检索卫星影像并生成处方", "AUTO_REMOTE_SENSING_FERTILIZATION", "satellite_fertilization", ["aoi_geojson", "date_start", "date_end"], {"satellite_fertilization": {}}, []),
    ]
    for index, (query, task_type, algorithm, missing, inputs, assets) in enumerate(missing_specs, 1):
        case = _case(f"missing_{index:02d}", query, task_type, [algorithm], [], missing=missing, assets=assets, inputs=inputs, execution_expected=False, notes="blocking input detection")
        if missing == ["season_id"]:
            case["authorized_context"]["season_id"] = None
        cases.append(case)

    two_stage_specs = [
        ("结合当前预计生育进程生成后续栽培安排", "PHENOLOGY_GATED_CULTIVATION", ["phenology", "cultivation"], [], {"phenology": PHENOLOGY_INPUT, "cultivation": CULTIVATION_INPUT}),
        ("结合预计生育期制定栽培方案", "PHENOLOGY_GATED_CULTIVATION", ["phenology", "cultivation"], [], {"phenology": PHENOLOGY_INPUT, "cultivation": CULTIVATION_INPUT}),
        ("按预计生育进程生成田间管理安排", "PHENOLOGY_GATED_CULTIVATION", ["phenology", "cultivation"], [], {"phenology": PHENOLOGY_INPUT, "cultivation": CULTIVATION_INPUT}),
        ("结合预计生育期生成完整栽培计划", "PHENOLOGY_GATED_CULTIVATION", ["phenology", "cultivation"], [], {"phenology": PHENOLOGY_INPUT, "cultivation": CULTIVATION_INPUT}),
        ("判断当前是否处于适宜施肥期，并根据无人机影像生成处方", "PHENOLOGY_GATED_FERTILIZATION", ["phenology", "multispectral_fertilization"], [_asset("asset-gated-uav-1", "UAV_MULTISPECTRAL")], {"phenology": PHENOLOGY_INPUT, "multispectral_fertilization": {}}),
        ("结合生育期和UAV多光谱影像生成施肥处方", "PHENOLOGY_GATED_FERTILIZATION", ["phenology", "multispectral_fertilization"], [_asset("asset-gated-uav-2", "UAV_MULTISPECTRAL")], {"phenology": PHENOLOGY_INPUT, "multispectral_fertilization": {}}),
        ("判断当前是否适合施肥并根据卫星影像生成处方", "PHENOLOGY_GATED_FERTILIZATION", ["phenology", "satellite_fertilization"], [_asset("asset-gated-sat-1", "SATELLITE_MULTISPECTRAL")], {"phenology": PHENOLOGY_INPUT, "satellite_fertilization": {}}),
        ("结合生育期和卫星影像生成施肥处方", "PHENOLOGY_GATED_FERTILIZATION", ["phenology", "satellite_fertilization"], [_asset("asset-gated-sat-2", "SATELLITE_MULTISPECTRAL")], {"phenology": PHENOLOGY_INPUT, "satellite_fertilization": {}}),
    ]
    for index, (query, task_type, algorithms, assets, inputs) in enumerate(two_stage_specs, 1):
        cases.append(_case(f"two_stage_{index:02d}", query, task_type, algorithms, [], assets=assets, inputs=inputs, execution_expected=False, notes="Slice 1A: no field-level chain contract; zero execution"))
    assert len(cases) == 80
    return cases


def evaluate_engineering_routes(*, current_user: CurrentUserContext) -> dict[str, Any]:
    cases = build_engineering_routing_eval()
    totals = {
        "task_type": 0,
        "tool_selection": 0,
        "blocked_violation": 0,
        "disabled_violation": 0,
        "missing_detection": 0,
        "schema_valid": 0,
        "plan_validation_pass": 0,
        "unnecessary_call": 0,
    }
    details = []
    for case in cases:
        context = case["authorized_context"]
        asset_models = [RoutingAssetSummary.model_validate(item) for item in case["available_assets"]]
        request = AgriculturalRoutingRequest(
            request_id=case["case_id"],
            user_query=case["user_query"],
            farm_id=context.get("farm_id"),
            field_id=context.get("field_id"),
            season_id=context.get("season_id"),
            asset_ids=[item.asset_id for item in asset_models],
            execution_preference="PLAN_ONLY",
            planner_mode="DETERMINISTIC",
            context_snapshot={"algorithm_inputs": context.get("algorithm_inputs", {})},
        )
        response = routing.prepare_route(
            request,
            current_user=current_user,
            validate_scope=False,
            assets_override=asset_models,
            persist_trace=False,
        )
        selected = response.selected_algorithms
        blocked = set(case["expected_blocked_algorithms"])
        totals["task_type"] += response.task_type == case["expected_task_type"]
        totals["tool_selection"] += selected == case["expected_selected_algorithms"]
        totals["blocked_violation"] += bool(blocked.intersection(selected))
        totals["disabled_violation"] += any(
            not item.enabled_for_real_tasks and item.algorithm_key in selected for item in response.eligibility
        )
        detected_missing = {item.field for item in response.missing_fields}
        if case["expected_missing_fields"]:
            totals["missing_detection"] += set(case["expected_missing_fields"]).issubset(detected_missing)
        totals["schema_valid"] += response.plan is not None
        totals["plan_validation_pass"] += response.plan_validation.valid
        totals["unnecessary_call"] += bool(response.execution_steps)
        details.append({"case_id": case["case_id"], "task_type": response.task_type, "selected": selected, "missing": sorted(detected_missing), "status": response.execution_status})
    count = len(cases)
    missing_cases = sum(bool(case["expected_missing_fields"]) for case in cases)
    return {
        "dataset_label": EVAL_LABEL,
        "dataset_status": DATASET_STATUS,
        "case_count": count,
        "metrics": {
            "task_type_accuracy": totals["task_type"] / count,
            "tool_selection_accuracy": totals["tool_selection"] / count,
            "blocked_tool_violation_rate": totals["blocked_violation"] / count,
            "disabled_tool_violation_rate": totals["disabled_violation"] / count,
            "missing_input_detection_rate": totals["missing_detection"] / max(1, missing_cases),
            "plan_schema_validity_rate": totals["schema_valid"] / count,
            "plan_validation_pass_rate": totals["plan_validation_pass"] / count,
            "unnecessary_tool_call_rate": totals["unnecessary_call"] / count,
        },
        "details": details,
    }
