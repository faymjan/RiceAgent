from __future__ import annotations

import json

from app.adapters.algorithm_adapters import MultispectralFertilizationAdapter
from app.schemas.agricultural_routing import (
    AgriculturalRoutingResponse,
    AgriculturalToolPlan,
    PlanValidationResult,
    PlannerAuditMetadata,
    RoutingExecutionStep,
)
from app.services import answer_safety_validator
from app.services.algorithm_result_conflict_service import normalize_result_record
from app.services.algorithm_result_explanation_service import build_minimal_result_payload
from app.services.multispectral_diagnostic_isolation_service import (
    UNVERIFIED_DIAGNOSTIC_LIMITATION,
    sanitize_unverified_multispectral_diagnostics,
)


def _serialized(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=str).lower()


def _assert_unverified_values_absent(value) -> None:
    serialized = _serialized(value)
    for forbidden in ('"pnc"', '"nc"', '"nni"', 'pnc_ms.tif', 'nni_ms.tif'):
        assert forbidden not in serialized


def test_adapter_ignores_unverified_values_artifacts_and_keeps_canonical_rate():
    raw = {
        "status": "finished",
        "result": {
            "stats": {
                "pnc": 140.1,
                "nc": 3.57,
                "nni": 39.24,
                "mean_rate_kg_per_mu": 10.0,
                "level_rates_kg_per_mu": [9.5, 10.0, 10.7],
                "prescription_unit": "kg/mu",
                "unverified_diagnostics": {
                    "scientific_validation_status": "UNVERIFIED",
                    "values_available": False,
                },
            },
            "outputs": [
                {"name": "pnc_tif", "path": "/_out/task/pnc_ms.tif"},
                {"name": "nni_tif", "path": "/_out/task/nni_ms.tif"},
                {"name": "rice_fertilizer_prescription_tif", "path": "/_out/task/rice_prescription_ms.tif"},
            ],
        },
    }

    result = MultispectralFertilizationAdapter().map_success(raw, external_task_id="task")

    assert result.summary["average_rate"] == 10.0
    assert result.summary["unit"] == "kg/mu"
    assert result.metrics["unverified_diagnostics"]["values_available"] is False
    assert UNVERIFIED_DIAGNOSTIC_LIMITATION in result.warnings
    _assert_unverified_values_absent(result.raw_response)
    _assert_unverified_values_absent(result.metrics)
    _assert_unverified_values_absent(result.artifacts)


def test_deepseek_minimal_payload_excludes_unverified_diagnostics_and_evidence():
    response = AgriculturalRoutingResponse(
        route_id="route-ms",
        plan_id="plan-ms",
        request_id="request-ms",
        task_type="MULTISPECTRAL_FERTILIZATION",
        selected_algorithms=["multispectral_fertilization"],
        plan=AgriculturalToolPlan(
            task_type="MULTISPECTRAL_FERTILIZATION",
            intent_summary="isolation",
            scope={},
            candidate_algorithms=["multispectral_fertilization"],
            selected_steps=[],
            execution_allowed=True,
            answer_mode="execute_and_explain",
        ),
        planner=PlannerAuditMetadata(planner_provider="deterministic", planner_model="rules"),
        plan_validation=PlanValidationResult(valid=True),
        execution_status="success",
        execution_steps=[
            RoutingExecutionStep(
                step_id="step-ms",
                algorithm_key="multispectral_fertilization",
                business_task_id="task-ms",
                result_id="result-ms",
                execution_mode="real",
                status="success",
                summary={
                    "pnc": 140.1,
                    "nc": 3.57,
                    "nni": 39.24,
                    "average_rate_kg_per_mu": 10.0,
                    "unit": "kg/mu",
                    "unverified_diagnostics": {
                        "scientific_validation_status": "UNVERIFIED",
                        "values_available": False,
                    },
                },
                artifacts=[
                    {"artifact_type": "pnc_tif", "file_name": "pnc_ms.tif"},
                    {"artifact_type": "machine_prescription_geotiff", "file_name": "rice_prescription_ms_dji.tif"},
                ],
            )
        ],
        task_ids=["task-ms"],
        result_ids=["result-ms"],
    )

    payload = build_minimal_result_payload(response)

    _assert_unverified_values_absent(payload)
    assert payload["results"][0]["normalized_result_summary"]["average_rate_kg_per_mu"] == 10.0
    assert payload["results"][0]["artifact_types"] == ["machine_prescription_geotiff"]
    assert payload["explanation_contract"]["unverified_multispectral_nitrogen_diagnostics_excluded"] is True


def test_conflict_normalization_does_not_promote_unverified_diagnostic_fields():
    raw = {
        "id": "result-ms",
        "algorithm_key": "multispectral_fertilization",
        "summary": {
            "pnc": 140.1,
            "nc": 3.57,
            "nni": 39.24,
            "average_rate_kg_per_mu": 10.0,
            "unit": "kg/mu",
            "rate_basis": "PRODUCT",
        },
        "artifacts": [
            {"artifact_type": "pnc_tif", "file_name": "pnc_ms.tif"},
            {"artifact_type": "machine_prescription_geotiff", "file_name": "rice_prescription_ms_dji.tif"},
        ],
    }
    task = {"task_id": "task-ms", "algorithm_key": "multispectral_fertilization"}

    view = normalize_result_record(raw, task)

    assert view.recommendation_fields["average_rate"] == 10.0
    _assert_unverified_values_absent(view.model_dump())
    assert [item["artifact_type"] for item in view.artifact_references] == ["machine_prescription_geotiff"]


def test_safety_rejects_certain_nitrogen_deficiency_claim_from_remote_sensing_only():
    result = answer_safety_validator.validate_answer_safety(
        answer_text="多光谱 NNI 结果说明该田块一定缺氮。",
        user_question="这个田块是否缺氮？",
        intent="remote_sensing",
        risk_tags=["remote_sensing_not_direct_prescription"],
        warnings=[UNVERIFIED_DIAGNOSTIC_LIMITATION],
        result_id="result-ms",
        used_result_ids=["result-ms"],
    )

    assert result.is_safe is False
    assert any(item.violation_type == "remote_sensing_overclaim" for item in result.violations)


def test_recursive_filter_preserves_value_free_status_only():
    filtered = sanitize_unverified_multispectral_diagnostics(
        {
            "pnc": 140.1,
            "nc": 3.57,
            "nni": 39.24,
            "unverified_diagnostics": {
                "scientific_unit_status": "UNVERIFIED",
                "scientific_validation_status": "UNVERIFIED",
                "values_available": False,
            },
        }
    )
    assert filtered == {
        "unverified_diagnostics": {
            "scientific_unit_status": "UNVERIFIED",
            "scientific_validation_status": "UNVERIFIED",
            "values_available": False,
        }
    }
