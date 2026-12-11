from __future__ import annotations

from app.llm.client import ChatResult
from app.schemas.agricultural_routing import (
    AgriculturalRoutingRequest,
    AgriculturalRoutingResponse,
    AgriculturalToolPlan,
    PlanValidationResult,
    PlannerAuditMetadata,
    RoutingExecutionStep,
)
from app.services import algorithm_result_explanation_service as explanation


def _response() -> AgriculturalRoutingResponse:
    return AgriculturalRoutingResponse(
        route_id="route-test",
        plan_id="plan-test",
        request_id="request-test",
        task_type="RGB_FERTILIZATION",
        selected_algorithms=["rgb_fertilization"],
        plan=AgriculturalToolPlan(
            task_type="RGB_FERTILIZATION",
            intent_summary="real result test",
            scope={},
            candidate_algorithms=["rgb_fertilization"],
            selected_steps=[],
            execution_allowed=True,
            answer_mode="execute_and_explain",
        ),
        planner=PlannerAuditMetadata(
            planner_provider="deterministic",
            planner_model="rules",
        ),
        plan_validation=PlanValidationResult(valid=True),
        execution_status="success",
        execution_steps=[
            RoutingExecutionStep(
                step_id="step_1",
                algorithm_key="rgb_fertilization",
                business_task_id="task-real",
                result_id="result-real",
                execution_mode="real",
                status="success",
                summary={
                    "average_rate_kg_per_mu": 44.9,
                    "fertilization_levels_kg_per_mu": [30.0, 45.0, 60.0],
                    "unit": "kg/mu",
                    "rate_semantics": "fertilizer_product",
                    "internal_note": "E:\\private\\result.tif https://internal.invalid/file",
                },
                artifacts=[
                    {
                        "artifact_type": "dji_machine_tiff",
                        "source_reference": "https://internal.invalid/download",
                    }
                ],
            )
        ],
        task_ids=["task-real"],
        result_ids=["result-real"],
    )


def test_result_explanation_requires_explicit_per_request_authorization(monkeypatch):
    monkeypatch.setattr(
        explanation.llm_client,
        "chat_with_metadata",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("LLM called")),
    )
    answer, audit = explanation.explain_successful_execution(
        _response(),
        AgriculturalRoutingRequest(user_query="解释刚刚完成的结果"),
        fallback_answer="fallback",
    )

    assert answer == "fallback"
    assert audit.status == "blocked_on_authorization"
    assert "raw_raster_or_geotiff" in audit.excluded_data


def test_live_explanation_uses_minimal_sanitized_payload_and_server_facts(monkeypatch):
    captured = {}

    def fake_chat(messages, **_kwargs):
        captured["messages"] = messages
        return ChatResult(
            content="该处方反映影像范围内的空间差异，应结合田间调查和农艺复核后使用。",
            tokens=80,
            input_tokens=55,
            output_tokens=25,
            attempts=1,
            response_status=200,
        )

    monkeypatch.setattr(explanation.llm_client, "chat_with_metadata", fake_chat)
    answer, audit = explanation.explain_successful_execution(
        _response(),
        AgriculturalRoutingRequest(
            user_query="解释刚刚完成的结果",
            allow_live_result_explanation=True,
        ),
        fallback_answer="fallback",
    )

    outbound = "\n".join(item["content"] for item in captured["messages"])
    assert "E:\\private" not in outbound
    assert "https://internal.invalid" not in outbound
    assert "source_reference" not in outbound
    assert "44.9 kg/亩" in answer
    assert "DeepSeek 解释" in answer
    assert audit.status == "success"
    assert audit.total_tokens == 80
    assert audit.outbound_payload_sha256


def test_model_numeric_addition_fails_closed(monkeypatch):
    monkeypatch.setattr(
        explanation.llm_client,
        "chat_with_metadata",
        lambda *_args, **_kwargs: ChatResult(content="建议追加施肥 10 kg/亩。", tokens=10),
    )
    answer, audit = explanation.explain_successful_execution(
        _response(),
        AgriculturalRoutingRequest(
            user_query="解释刚刚完成的结果",
            allow_live_result_explanation=True,
        ),
        fallback_answer="safe fallback",
    )

    assert answer == "safe fallback"
    assert audit.status == "failed"
    assert audit.error_type == "ValueError"


def test_user_range_explanation_distinguishes_constraint_from_algorithm_recommendation(monkeypatch):
    response = _response()
    response.execution_steps[0].summary.update(
        {
            "dose_control_mode": "USER_RANGE",
            "requested_min_rate_kg_per_mu": 8.0,
            "requested_max_rate_kg_per_mu": 12.0,
            "zone_map_preserved": True,
            "spatial_order_preserved": True,
        }
    )
    monkeypatch.setattr(
        explanation.llm_client,
        "chat_with_metadata",
        lambda *_args, **_kwargs: ChatResult(content="空间差异仍需田间复核。", tokens=10),
    )
    answer, audit = explanation.explain_successful_execution(
        response,
        AgriculturalRoutingRequest(
            user_query="解释用户范围结果",
            allow_live_result_explanation=True,
        ),
        fallback_answer="fallback",
    )
    assert "采用用户自定义最终施肥范围" in answer
    assert "空间分区与排序仍由算法生成" in answer
    assert audit.status == "success"
