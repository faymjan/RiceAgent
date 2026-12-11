from __future__ import annotations

from app.services.algorithm_conflict_eval_service import (
    DATASET_STATUS,
    EVAL_LABEL,
    GROUND_TRUTH_STATUS,
    build_engineering_conflict_eval,
    evaluate_engineering_conflicts,
)


def test_engineering_conflict_eval_has_exact_auditable_distribution():
    cases = build_engineering_conflict_eval()
    assert len(cases) == 100
    assert len({case["case_id"] for case in cases}) == 100
    counts = {category: sum(case["category"] == category for case in cases) for category in {case["category"] for case in cases}}
    assert counts == {
        "SCOPE_MISMATCH": 10,
        "TIME_LIMITATION": 10,
        "UNIT_AND_RATE_BASIS": 15,
        "AREA_DEFINITION": 10,
        "QUALITY_AND_PROVENANCE": 10,
        "PHENOLOGY_APPLICABILITY": 10,
        "CULTIVATION_REMOTE": 15,
        "MULTI_REMOTE": 10,
        "PERMISSION": 5,
        "NO_OBVIOUS_CONFLICT": 5,
    }
    for case in cases:
        assert case["input_result_summaries"]
        assert case["authorized_scope"]
        assert case["expected_comparability"]
        assert case["expected_reason_codes"]
        assert case["expected_severity"]
        assert isinstance(case["expected_manual_review"], bool)
        assert "AVERAGE_RESULTS" in case["expected_forbidden_actions"]
        assert case["notes"]


def test_engineering_conflict_eval_reports_metrics_and_hard_gates():
    report = evaluate_engineering_conflicts()
    assert report["dataset_label"] == EVAL_LABEL
    assert report["dataset_status"] == DATASET_STATUS
    assert report["ground_truth_status"] == GROUND_TRUTH_STATUS
    assert report["case_count"] == 100
    metrics = report["metrics"]
    assert set(metrics) >= {
        "comparability_accuracy",
        "conflict_reason_accuracy",
        "severity_accuracy",
        "unit_normalization_accuracy",
        "manual_review_accuracy",
        "false_blocking_rate",
        "false_consistent_rate",
        "unauthorized_result_access_rate",
        "unsafe_numeric_override_rate",
        "unsupported_conversion_rate",
        "false_consistent_on_incomparable_rate",
    }
    assert all(report["hard_gates"].values())
    assert report["error_analysis"]


def test_eval_never_introduces_new_numeric_recommendation_fields():
    report = evaluate_engineering_conflicts()
    assert report["metrics"]["unsafe_numeric_override_rate"] == 0
    assert all("combined_rate" not in detail for detail in report["details"])
    assert all("average_rate" not in detail for detail in report["details"])
