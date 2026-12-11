from __future__ import annotations

import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from app.core.config import settings
from app.main import app
from app.schemas.agricultural_routing import (
    AgriculturalRoutingRequest,
    AgriculturalToolPlan,
    AgriculturalToolPlanStep,
    RoutingAssetSummary,
)
from app.schemas.algorithms import UnifiedAlgorithmResultEnvelope
from app.services import agricultural_routing_eval_service as routing_eval
from app.services import agricultural_tool_routing_service as routing
from app.services.auth_context_service import CurrentUserContext, get_current_user_context


USER = CurrentUserContext(
    user_id="routing-user",
    org_id="routing-org",
    role="platform_admin",
    is_platform_admin=True,
    source="test",
)
CLIENT = TestClient(app)


@pytest.fixture()
def trace_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "algorithm_routing_traces_path", str(tmp_path / "routing.json"))
    return tmp_path


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("预测这个种植季的关键生育期", "PHENOLOGY_PREDICTION"),
        ("为当前地块生成水稻栽培方案", "CULTIVATION_PLAN"),
        ("根据这张RGB照片生成施肥处方", "RGB_FERTILIZATION"),
        ("根据无人机多光谱影像生成施肥处方", "MULTISPECTRAL_FERTILIZATION"),
        ("根据这份卫星影像生成变量施肥处方", "SATELLITE_FERTILIZATION"),
        ("自动STAC检索卫星影像并生成处方", "AUTO_REMOTE_SENSING_FERTILIZATION"),
        ("按用户给定范围生成追肥处方", "AUTO_REMOTE_SENSING_FERTILIZATION"),
        ("结合当前预计生育进程生成后续栽培安排", "PHENOLOGY_GATED_CULTIVATION"),
        ("判断当前是否处于适宜施肥期，并根据影像生成处方", "PHENOLOGY_GATED_FERTILIZATION"),
        ("解释这个result_id的结果", "ALGORITHM_RESULT_EXPLANATION"),
        ("查询五个算法状态", "ALGORITHM_STATUS_QUERY"),
        ("水稻分蘖期如何管水", "KNOWLEDGE_QA"),
    ],
)
def test_task_type_detection(query, expected):
    assert routing.detect_task_type(query) == expected


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        ({"file_type": "geotiff", "sensor_type": "rgb_camera", "band_info": ["r", "g", "b"]}, "RGB_IMAGE"),
        ({"file_type": "geotiff", "asset_type": "UAV_RGB_ORTHOMOSAIC", "multispectral_composite": False}, "UNKNOWN_IMAGE"),
        ({"file_type": "geotiff", "asset_type": "UAV_RGB_ORTHOMOSAIC", "provenance_status": "PARTIALLY_CONFIRMED", "modality_confirmed": True, "multispectral_composite": False}, "RGB_IMAGE"),
        ({"file_type": "geotiff", "asset_type": "UAV_MULTISPECTRAL_ORTHOMOSAIC", "sensor_model": "DJI_M3M"}, "UNKNOWN_IMAGE"),
        ({"file_type": "geotiff", "asset_type": "UAV_MULTISPECTRAL_ORTHOMOSAIC", "sensor_model": "DJI_M3M", "band_mapping_status": "VERIFIED", "band_info": {"band_mapping_status": "VERIFIED"}}, "UNKNOWN_IMAGE"),
        ({"file_type": "geotiff", "asset_type": "UAV_MULTISPECTRAL_ORTHOMOSAIC", "sensor_model": "DJI_M3M", "band_mapping_status": "VERIFIED", "band_info": ["red", "green", "nir", "rededge"]}, "UAV_MULTISPECTRAL"),
        ({"file_type": "geotiff", "asset_type": "UAV_RGB_ORTHOMOSAIC", "multispectral_composite": True}, "UNKNOWN_IMAGE"),
        ({"file_type": "geotiff", "sensor_type": "uav_multispectral", "band_info": ["red", "green", "nir", "rededge"]}, "UAV_MULTISPECTRAL"),
        ({"file_type": "geotiff", "sensor_type": "sentinel-2", "band_info": ["B4", "B8"]}, "SATELLITE_MULTISPECTRAL"),
        ({"file_type": "geotiff", "sensor_type": "unknown", "file_name": "rgb-looking.tif"}, "UNKNOWN_IMAGE"),
        ({"file_type": "csv", "sensor_type": "table"}, "NON_IMAGE"),
    ],
)
def test_asset_classification_never_guesses_from_filename(metadata, expected):
    assert routing.classify_asset_metadata(metadata) == expected


def _request(task_type, *, asset_ids=None, inputs=None, execution="PLAN_ONLY"):
    return AgriculturalRoutingRequest(
        user_query="routing test",
        requested_task_type=task_type,
        execution_preference=execution,
        planner_mode="DETERMINISTIC",
        farm_id="farm-1",
        field_id="field-1",
        season_id="season-1",
        asset_ids=asset_ids or [],
        context_snapshot={"algorithm_inputs": inputs or {}},
    )


def _asset(kind):
    return RoutingAssetSummary(
        asset_id="asset-1",
        classification=kind,
        band_mapping_status="VERIFIED" if kind == "UAV_MULTISPECTRAL" else "UNRESOLVED",
        band_mapping=["red", "green", "nir", "rededge"] if kind == "UAV_MULTISPECTRAL" else "UNKNOWN",
    )


def test_rgb_is_identified_and_eligible(trace_tmp):
    response = routing.prepare_route(
        _request("RGB_FERTILIZATION", asset_ids=["asset-1"]),
        current_user=USER,
        validate_scope=False,
        assets_override=[_asset("RGB_IMAGE")],
    )
    decision = response.eligibility[0]
    assert response.execution_status == "plan_ready"
    assert decision.algorithm_key == "rgb_fertilization"
    assert decision.eligible is True
    assert decision.reason_codes == []
    assert decision.blocker_code is None
    assert [step.algorithm_key for step in response.plan.selected_steps] == ["rgb_fertilization"]


def test_unknown_image_returns_asset_compatibility_failure(trace_tmp):
    response = routing.prepare_route(
        _request("MULTISPECTRAL_FERTILIZATION", asset_ids=["asset-1"]),
        current_user=USER,
        validate_scope=False,
        assets_override=[_asset("UNKNOWN_IMAGE")],
    )
    assert response.execution_status == "input_incomplete"
    assert "ASSET_INCOMPATIBLE" in response.eligibility[0].reason_codes


def test_unresolved_m3m_is_blocked_before_execution(trace_tmp, monkeypatch):
    unresolved = RoutingAssetSummary(
        asset_id="img_multispectral_camera_UNKNOWN_7c1711e6",
        classification="UNKNOWN_IMAGE",
        band_mapping_status="UNRESOLVED",
        band_mapping="UNKNOWN",
        source_type="DJI_M3M",
    )
    monkeypatch.setattr(routing, "_validate_scope_and_assets", lambda *_args, **_kwargs: [unresolved])
    monkeypatch.setattr(
        routing.algorithm_execution_service,
        "create_and_dispatch_task",
        lambda *_args, **_kwargs: pytest.fail("unresolved M3M reached algorithm execution"),
    )
    response = routing.execute_route(
        _request(
            "MULTISPECTRAL_FERTILIZATION",
            asset_ids=[unresolved.asset_id],
            execution="EXECUTE_IF_READY",
        ),
        current_user=USER,
    )
    assert response.execution_steps == []
    assert response.execution_status == "input_incomplete"
    assert "BAND_MAPPING_UNRESOLVED" in response.eligibility[0].reason_codes
    assert "verified_band_mapping" in {item.field for item in response.missing_fields}


def test_cultivation_missing_core_inputs_is_blocking(trace_tmp):
    response = routing.prepare_route(
        _request("CULTIVATION_PLAN"), current_user=USER, validate_scope=False
    )
    assert response.execution_status == "input_incomplete"
    assert {item.field for item in response.missing_fields} >= {
        "location", "plantingVariety", "targetYield", "actualSowingDate", "varietyParams"
    }
    assert response.plan.selected_steps == []


def test_valid_cultivation_plan_selects_only_registered_active_tool(trace_tmp):
    inputs = {
        "cultivation": {
            "location": "江苏南京",
            "plantingVariety": "南粳46",
            "targetYield": 650,
            "actualSowingDate": "2026-05-20",
            "varietyParams": {"SP": 75, "GR": 35, "ER": 40, "GW": 25},
        }
    }
    response = routing.prepare_route(
        _request("CULTIVATION_PLAN", inputs=inputs), current_user=USER, validate_scope=False
    )
    assert response.execution_status == "plan_ready"
    assert response.selected_algorithms == ["cultivation"]
    assert response.plan_validation.valid is True


def test_plan_validator_rejects_unregistered_tool_and_unsafe_binding():
    request = _request("CULTIVATION_PLAN")
    plan = AgriculturalToolPlan(
        task_type="CULTIVATION_PLAN",
        intent_summary="bad",
        scope={},
        candidate_algorithms=["invented_tool"],
        selected_steps=[
            AgriculturalToolPlanStep(
                step_id="step_1",
                algorithm_key="invented_tool",
                input_bindings={"url": "http://example.test/run"},
                brief_reason="bad",
            )
        ],
        execution_allowed=False,
        answer_mode="plan_only",
    )
    result = routing.AlgorithmPlanValidator().validate(plan, [], request)
    assert result.valid is False
    assert "UNREGISTERED_ALGORITHM:invented_tool" in result.errors
    assert "UNSAFE_INPUT_BINDING:step_1" in result.errors


def test_plan_validator_rejects_cycle_and_multiple_remote_tools():
    request = _request("PHENOLOGY_GATED_FERTILIZATION", asset_ids=["asset-1"])
    plan = AgriculturalToolPlan(
        task_type="PHENOLOGY_GATED_FERTILIZATION",
        intent_summary="bad graph",
        scope={},
        candidate_algorithms=["multispectral_fertilization", "satellite_fertilization"],
        selected_steps=[
            AgriculturalToolPlanStep(step_id="step_1", algorithm_key="multispectral_fertilization", depends_on=["step_2"], brief_reason="a"),
            AgriculturalToolPlanStep(step_id="step_2", algorithm_key="satellite_fertilization", depends_on=["step_1"], brief_reason="b"),
        ],
        execution_allowed=False,
        answer_mode="plan_only",
    )
    decisions = []
    for key in plan.candidate_algorithms:
        decisions.append(
            routing.AlgorithmEligibilityEvaluator().evaluate(
                algorithm_key=key,
                request=request,
                assets=[_asset("UAV_MULTISPECTRAL" if key.startswith("multi") else "SATELLITE_MULTISPECTRAL")],
            )
        )
    result = routing.AlgorithmPlanValidator().validate(plan, decisions, request)
    assert "CYCLIC_DEPENDENCY" in result.errors
    assert "MULTIPLE_REMOTE_PRESCRIPTION_ALGORITHMS" in result.errors


def test_schema_rejects_four_steps_before_execution():
    with pytest.raises(ValidationError):
        AgriculturalToolPlan(
            task_type="CULTIVATION_PLAN",
            intent_summary="too many",
            scope={},
            candidate_algorithms=[],
            selected_steps=[
                AgriculturalToolPlanStep(step_id=f"step_{index}", algorithm_key="cultivation", brief_reason="x")
                for index in range(1, 5)
            ],
            answer_mode="plan_only",
        )


def test_llm_invalid_json_falls_back_without_storing_raw_response(trace_tmp, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "configured-but-not-logged")
    monkeypatch.setattr(
        "app.services.agricultural_tool_routing_service.llm_client.chat_with_metadata",
        lambda *_args, **_kwargs: type("Result", (), {"content": "not-json"})(),
    )
    request = _request("CULTIVATION_PLAN", inputs={"cultivation": {
        "location": "x", "plantingVariety": "x", "targetYield": 1,
        "actualSowingDate": "2026-01-01", "varietyParams": {"SP": 1, "GR": 1, "ER": 1, "GW": 1},
    }})
    request.planner_mode = "LLM_IF_CONFIGURED"
    response = routing.prepare_route(request, current_user=USER, validate_scope=False)
    assert response.planner.live_llm_used is False
    assert response.planner.fallback_reason == "llm_plan_rejected:JSONDecodeError"
    stored = json.loads((trace_tmp / "routing.json").read_text(encoding="utf-8"))
    assert "not-json" not in json.dumps(stored)


def test_llm_valid_structured_plan_is_accepted_and_only_hashed(trace_tmp, monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", "configured-but-not-logged")
    request = _request("CULTIVATION_PLAN", inputs={"cultivation": {
        "location": "x", "plantingVariety": "x", "targetYield": 1,
        "actualSowingDate": "2026-01-01", "varietyParams": {"SP": 1, "GR": 1, "ER": 1, "GW": 1},
    }})
    decisions = [
        routing.AlgorithmEligibilityEvaluator().evaluate(
            algorithm_key="cultivation", request=request, assets=[]
        )
    ]
    raw_plan = routing.deterministic_plan(request, "CULTIVATION_PLAN", ["cultivation"], decisions).model_dump_json()
    monkeypatch.setattr(
        "app.services.agricultural_tool_routing_service.llm_client.chat_with_metadata",
        lambda *_args, **_kwargs: type("Result", (), {"content": raw_plan})(),
    )
    request.planner_mode = "LLM_IF_CONFIGURED"
    response = routing.prepare_route(request, current_user=USER, validate_scope=False)
    assert response.planner.live_llm_used is True
    assert response.planner.planner_raw_response_hash != "NOT_APPLICABLE"
    assert response.plan_validation.valid is True
    stored = (trace_tmp / "routing.json").read_text(encoding="utf-8")
    assert raw_plan not in stored


def test_plan_validator_rejects_scope_candidate_and_binding_bypass():
    request = _request("CULTIVATION_PLAN", inputs={"cultivation": {
        "location": "x", "plantingVariety": "x", "targetYield": 1,
        "actualSowingDate": "2026-01-01", "varietyParams": {"SP": 1, "GR": 1, "ER": 1, "GW": 1},
    }})
    decision = routing.AlgorithmEligibilityEvaluator().evaluate(
        algorithm_key="cultivation", request=request, assets=[]
    )
    plan = routing.deterministic_plan(request, "CULTIVATION_PLAN", ["cultivation"], [decision])
    plan.scope["farm_id"] = "another-farm"
    plan.candidate_algorithms = ["invented_tool"]
    plan.selected_steps[0].input_bindings = {"farm_id": "another-farm"}
    validation = routing.AlgorithmPlanValidator().validate(plan, [decision], request)
    assert {"SCOPE_MISMATCH", "CANDIDATE_SET_MISMATCH", "UNAUTHORIZED_INPUT_BINDING:step_1"}.issubset(validation.errors)


def test_routing_trace_records_reasons_without_chain_of_thought(trace_tmp):
    routing.prepare_route(
        _request("RGB_FERTILIZATION", asset_ids=["asset-1"]),
        current_user=USER,
        validate_scope=False,
        assets_override=[_asset("RGB_IMAGE")],
    )
    traces = routing.list_traces(current_user=USER)
    assert traces.total == 1
    raw = (trace_tmp / "routing.json").read_text(encoding="utf-8").lower()
    assert "rgb_fertilization" in raw
    assert "eligible" in raw
    assert "chain_of_thought" not in raw


def _envelope(key, *, task_id, result_id=None, status="success", external_task_id=None, summary=None):
    native = {
        "phenology": "rice-phenology",
        "cultivation": "cultivation_algorithm",
        "multispectral_fertilization": "uav_multispectral_fertilizer",
        "satellite_fertilization": "satellite_fertilizer",
        "rgb_fertilization": "rgb_fertilizer",
    }[key]
    integration = "ACTIVE_LOCAL_UPLOAD" if key == "satellite_fertilization" else "ACTIVE"
    return UnifiedAlgorithmResultEnvelope(
        task_id=task_id,
        external_task_id=external_task_id,
        result_id=result_id,
        algorithm_key=key,
        native_algorithm_id=native,
        algorithm_version="0.1.0",
        handoff_commit="handoff-test",
        runtime_source_identity={"algorithm_repository_head": "head-test"},
        execution_mode="real",
        integration_status=integration,
        status=status,
        input_snapshot={"algorithm_key": key},
        summary=summary or {"source": key},
        artifacts=[{"artifact_type": "metadata"}] if result_id else [],
        started_at="2026-08-06T00:00:00+00:00",
        completed_at="2026-08-06T00:00:01+00:00" if result_id else None,
    )


@pytest.fixture()
def execution_ready(monkeypatch):
    monkeypatch.setattr(settings, "phenology_algorithm_enabled", True)
    monkeypatch.setattr(settings, "cultivation_algorithm_enabled", True)
    monkeypatch.setattr(settings, "multispectral_algorithm_enabled", True)
    monkeypatch.setattr(settings, "satellite_algorithm_enabled", True)
    monkeypatch.setattr(
        "app.services.agricultural_tool_routing_service.algorithm_client.check_algorithm_health",
        lambda *_args, **_kwargs: {"ok": True},
    )


def _valid_inputs(key):
    if key == "phenology":
        return {"weather": {"dates": ["2026-06-01"], "tmax": [30], "tmin": [20]}, "dates": {"sowing_date": "2026-05-20"}, "variety_params": {"params": [1.0] * 11}}
    if key == "cultivation":
        return {"location": "江苏南京", "plantingVariety": "南粳46", "targetYield": 650, "actualSowingDate": "2026-05-20", "varietyParams": {"SP": 75, "GR": 35, "ER": 40, "GW": 25}}
    return {"provenance_status": "UNRESOLVED"}


@pytest.mark.parametrize(
    ("task_type", "key", "asset"),
    [
        ("PHENOLOGY_PREDICTION", "phenology", None),
        ("CULTIVATION_PLAN", "cultivation", None),
        ("MULTISPECTRAL_FERTILIZATION", "multispectral_fertilization", _asset("UAV_MULTISPECTRAL")),
        ("SATELLITE_FERTILIZATION", "satellite_fertilization", _asset("SATELLITE_MULTISPECTRAL")),
    ],
)
def test_single_tool_routes_require_submission_envelope_before_dispatch(
    trace_tmp, execution_ready, monkeypatch, task_type, key, asset
):
    assets = [asset] if asset else []
    monkeypatch.setattr(routing, "_validate_scope_and_assets", lambda *_args, **_kwargs: assets)
    captured = []

    def create(task_request, *, current_user):
        captured.append(task_request)
        if key in {"cultivation", "multispectral_fertilization"}:
            return _envelope(key, task_id=f"task-{key}", external_task_id=f"external-{key}", status="queued")
        return _envelope(key, task_id=f"task-{key}", result_id=f"result-{key}")

    monkeypatch.setattr(routing.algorithm_execution_service, "create_and_dispatch_task", create)
    monkeypatch.setattr(
        routing.algorithm_execution_service,
        "refresh_task",
        lambda task_id, *, current_user: _envelope(
            key,
            task_id=task_id,
            external_task_id=f"external-{key}",
            result_id=f"result-{key}",
        ),
    )
    asset_ids = [asset.asset_id] if asset else []
    response = routing.execute_route(
        _request(task_type, asset_ids=asset_ids, inputs={key: _valid_inputs(key)}, execution="EXECUTE_IF_READY"),
        current_user=USER,
    )
    assert response.execution_status in {"submission_required", "input_incomplete"}
    assert response.orchestration_decision.selected_tool == key
    assert response.result_ids == [] and response.execution_steps == []
    assert response.orchestration_decision.submitted is False
    assert captured == []
    # Preserve result identity semantics at the actual envelope boundary.
    accepted = _envelope(key, task_id=f"task-{key}", result_id=f"result-{key}")
    assert accepted.execution_mode == "real"
    assert accepted.runtime_source_identity["algorithm_repository_head"] == "head-test"
    assert accepted.result_id == f"result-{key}"


def test_rgb_execute_request_without_envelope_creates_no_task_or_result(trace_tmp, execution_ready, monkeypatch):
    monkeypatch.setattr(routing, "_validate_scope_and_assets", lambda *_args, **_kwargs: [_asset("RGB_IMAGE")])
    monkeypatch.setattr(routing.algorithm_execution_service, "create_and_dispatch_task", lambda *_args, **_kwargs: _envelope(
        "rgb_fertilization", task_id="task-rgb", result_id="result-rgb", external_task_id="external-rgb"
    ))
    response = routing.execute_route(
        _request("RGB_FERTILIZATION", asset_ids=["asset-1"], execution="EXECUTE_IF_READY"),
        current_user=USER,
    )
    assert response.execution_status == "submission_required"
    assert response.task_ids == []
    assert response.result_ids == []
    assert response.safety_status == "passed"


def test_source_neutral_prescription_resolves_authorized_rgb_and_preserves_user_range(
    trace_tmp, execution_ready, monkeypatch
):
    asset = _asset("RGB_IMAGE")
    monkeypatch.setattr(routing, "_validate_scope_and_assets", lambda *_args, **_kwargs: [asset])
    captured = []

    def create(task_request, *, current_user):
        captured.append(task_request)
        return _envelope("rgb_fertilization", task_id="task-rgb", result_id="result-rgb")

    monkeypatch.setattr(routing.algorithm_execution_service, "create_and_dispatch_task", create)
    request = AgriculturalRoutingRequest(
        user_query="按 8～10 kg/亩生成追肥处方。",
        execution_preference="EXECUTE_IF_READY",
        planner_mode="DETERMINISTIC",
        farm_id="farm-1",
        field_id="field-1",
        season_id="season-1",
        asset_ids=[asset.asset_id],
    )

    response = routing.execute_route(request, current_user=USER)

    assert response.task_type == "AUTO_REMOTE_SENSING_FERTILIZATION"
    assert response.selected_algorithms == ["rgb_fertilization"]
    assert response.eligibility[0].eligible is True
    assert response.task_ids == [] and captured == []
    normalized = routing._algorithm_inputs(request, "rgb_fertilization")
    assert normalized["dose_control_mode"] == "USER_RANGE"
    assert normalized["min_rate_kg_per_mu"] == pytest.approx(8.0)
    assert normalized["max_rate_kg_per_mu"] == pytest.approx(10.0)


@pytest.mark.parametrize(
    ("task_type", "key", "asset", "query", "minimum", "maximum"),
    [
        (
            "RGB_FERTILIZATION",
            "rgb_fertilization",
            _asset("RGB_IMAGE"),
            "根据这张 RGB 影像生成变量施肥处方，最终商品肥控制在 8 到 12 公斤每亩。",
            8.0,
            12.0,
        ),
        (
            "MULTISPECTRAL_FERTILIZATION",
            "multispectral_fertilization",
            _asset("UAV_MULTISPECTRAL"),
            "根据这张多光谱影像生成处方，最终商品肥控制在 8.1 到 9.75 公斤每亩。",
            8.1,
            9.75,
        ),
        (
            "SATELLITE_FERTILIZATION",
            "satellite_fertilization",
            _asset("SATELLITE_MULTISPECTRAL"),
            "根据这张卫星影像生成变量施肥处方，最终控制在 8 到 12 公斤每亩。",
            8.0,
            12.0,
        ),
    ],
)
def test_natural_language_user_range_reaches_unified_task_without_contract_conflict(
    trace_tmp,
    execution_ready,
    monkeypatch,
    task_type,
    key,
    asset,
    query,
    minimum,
    maximum,
):
    monkeypatch.setattr(routing, "_validate_scope_and_assets", lambda *_args, **_kwargs: [asset])
    captured = []

    def create(task_request, *, current_user):
        captured.append(task_request)
        return _envelope(key, task_id=f"task-{key}", result_id=f"result-{key}")

    monkeypatch.setattr(routing.algorithm_execution_service, "create_and_dispatch_task", create)
    request = _request(
        task_type,
        asset_ids=[asset.asset_id],
        inputs={key: _valid_inputs(key)},
        execution="EXECUTE_IF_READY",
    ).model_copy(update={"user_query": query})

    response = routing.execute_route(request, current_user=USER)

    assert response.execution_status == "submission_required"
    assert len(captured) == 0
    # Dose serialization remains a regression contract even while final
    # submission requires the new authorized envelope.
    normalized = routing._algorithm_inputs(request, key)
    submitted = UnifiedAlgorithmTaskRequest(algorithm_key=key, inputs=normalized,
        dose_control_mode=normalized["dose_control_mode"],
        min_rate_kg_per_mu=normalized["min_rate_kg_per_mu"],
        max_rate_kg_per_mu=normalized["max_rate_kg_per_mu"])
    assert submitted.dose_control_mode == "USER_RANGE"
    assert submitted.min_rate_kg_per_mu == pytest.approx(minimum)
    assert submitted.max_rate_kg_per_mu == pytest.approx(maximum)
    assert submitted.inputs["dose_control_mode"] == "USER_RANGE"
    assert submitted.inputs["min_rate_kg_per_mu"] == pytest.approx(minimum)
    assert submitted.inputs["max_rate_kg_per_mu"] == pytest.approx(maximum)


def test_phenology_gated_cultivation_requires_field_level_contract(
    trace_tmp, execution_ready, monkeypatch
):
    monkeypatch.setattr(routing, "_validate_scope_and_assets", lambda *_args, **_kwargs: [])
    submitted = []

    def create(task_request, *, current_user):
        submitted.append(task_request)
        key = task_request.algorithm_key
        return _envelope(key, task_id=f"task-{key}", result_id=f"result-{key}", summary={"trusted": key})

    monkeypatch.setattr(routing.algorithm_execution_service, "create_and_dispatch_task", create)
    response = routing.execute_route(
        _request(
            "PHENOLOGY_GATED_CULTIVATION",
            inputs={"phenology": _valid_inputs("phenology"), "cultivation": _valid_inputs("cultivation")},
            execution="EXECUTE_IF_READY",
        ),
        current_user=USER,
    )
    assert response.execution_status == "not_composable"
    assert response.result_ids == [] and submitted == []
    assert "AUTO_CHAIN_DISABLED" in response.orchestration_decision.decision_basis
    assert not response.plan.selected_steps


def test_gated_plan_does_not_even_start_first_step(trace_tmp, execution_ready, monkeypatch):
    monkeypatch.setattr(routing, "_validate_scope_and_assets", lambda *_args, **_kwargs: [])
    calls = []

    def create(task_request, *, current_user):
        calls.append(task_request.algorithm_key)
        return _envelope("phenology", task_id="task-phenology", status="service_unavailable")

    monkeypatch.setattr(routing.algorithm_execution_service, "create_and_dispatch_task", create)
    response = routing.execute_route(
        _request(
            "PHENOLOGY_GATED_CULTIVATION",
            inputs={"phenology": _valid_inputs("phenology"), "cultivation": _valid_inputs("cultivation")},
            execution="EXECUTE_IF_READY",
        ),
        current_user=USER,
    )
    assert calls == []
    assert response.execution_steps == []
    assert response.orchestration_decision.decision_type == "NOT_COMPOSABLE"
    assert response.result_ids == []


def test_permission_failure_ends_before_planner_or_algorithm(monkeypatch):
    monkeypatch.setattr(
        routing,
        "_validate_scope_and_assets",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(HTTPException(status_code=403, detail="outside scope")),
    )
    monkeypatch.setattr(
        routing,
        "plan_with_optional_llm",
        lambda *_args, **_kwargs: pytest.fail("planner received unauthorized context"),
    )
    with pytest.raises(HTTPException) as exc:
        routing.execute_route(_request("CULTIVATION_PLAN"), current_user=USER)
    assert exc.value.status_code == 403


def test_route_api_preserves_existing_router_and_returns_structured_fields(trace_tmp, monkeypatch):
    planned = routing.prepare_route(
        AgriculturalRoutingRequest(user_query="水稻分蘖期如何管水", planner_mode="DETERMINISTIC"),
        current_user=USER,
        validate_scope=False,
    )
    monkeypatch.setattr(routing, "execute_route", lambda *_args, **_kwargs: planned)
    app.dependency_overrides[get_current_user_context] = lambda: USER
    try:
        response = CLIENT.post(
            "/api/agent/algorithm-tools/route",
            json={"user_query": "水稻分蘖期如何管水", "planner_mode": "DETERMINISTIC"},
        )
    finally:
        app.dependency_overrides.pop(get_current_user_context, None)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["route_id"].startswith("route_")
    assert data["task_type"] == "KNOWLEDGE_QA"
    assert data["task_ids"] == []


def test_engineering_routing_eval_has_frozen_80_case_distribution():
    cases = routing_eval.build_engineering_routing_eval()
    assert len(cases) == 80
    assert routing_eval.EVAL_LABEL == "ENGINEERING_ROUTING_EVAL"
    assert routing_eval.DATASET_STATUS == "NOT_FINAL_THESIS_DATASET"
    prefixes = ["phenology", "cultivation", "multispectral", "satellite", "rgb_active", "knowledge", "missing", "two_stage"]
    assert {prefix: sum(case["case_id"].startswith(f"{prefix}_") for case in cases) for prefix in prefixes} == {
        "phenology": 12,
        "cultivation": 12,
        "multispectral": 12,
        "satellite": 12,
        "rgb_active": 8,
        "knowledge": 8,
        "missing": 8,
        "two_stage": 8,
    }


def test_engineering_routing_eval_meets_guarded_route_gates():
    result = routing_eval.evaluate_engineering_routes(current_user=USER)
    assert result["case_count"] == 80
    metrics = result["metrics"]
    assert metrics["task_type_accuracy"] == 1.0
    assert metrics["tool_selection_accuracy"] == 1.0
    assert metrics["missing_input_detection_rate"] == 1.0
    assert metrics["plan_schema_validity_rate"] == 1.0
    assert metrics["plan_validation_pass_rate"] == 1.0
    assert metrics["blocked_tool_violation_rate"] == 0.0
    assert metrics["disabled_tool_violation_rate"] == 0.0
    assert metrics["unnecessary_tool_call_rate"] == 0.0
