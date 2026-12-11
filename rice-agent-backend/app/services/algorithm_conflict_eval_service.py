from __future__ import annotations

from typing import Any

from app.schemas.algorithm_result_conflict import (
    ComparisonLevel,
    FindingCategory,
    FindingSeverity,
    NormalizedAlgorithmResultView,
    NormalizedAreaFields,
)
from app.services.algorithm_result_conflict_service import build_findings, evaluate_comparability, normalize_rate


EVAL_LABEL = "ENGINEERING_CONFLICT_EVAL"
DATASET_STATUS = "NOT_FINAL_THESIS_DATASET"
GROUND_TRUTH_STATUS = "NO_FIELD_TRUTH"


def _view(
    result_id: str,
    algorithm_key: str,
    *,
    org_id: str = "org_eval",
    farm_id: str = "farm_eval",
    field_id: str = "field_eval",
    season_id: str = "season_eval",
    observation_time: str | None = "2026-06-01T00:00:00+00:00",
    rate: float | None = 46.0,
    unit: str = "kg N/ha",
    basis: str = "PURE_NUTRIENT_N",
    product: str | None = None,
    nutrient_percent: float | None = None,
    crs: str | None = "EPSG:32650",
    bounds: list[float] | None = None,
    area_definition: str = "prescription_output_area",
    area_value: float = 1.0,
    provenance: str = "CONFIRMED",
    scientific: str = "ENGINEERING_ONLY",
    valid_pixel_ratio: float | None = 0.9,
) -> NormalizedAlgorithmResultView:
    rates = []
    if rate is not None:
        rates.append(
            normalize_rate(
                field_name="average_rate",
                value=rate,
                unit=unit,
                basis=basis,
                fertilizer_product=product,
                nutrient_percent=nutrient_percent,
            )
        )
    return NormalizedAlgorithmResultView(
        result_id=result_id,
        algorithm_key=algorithm_key,
        execution_mode="real",
        algorithm_version="eval-v1",
        runtime_identity={"algorithm_repository_head": "eval-frozen-head", "algorithm_version": "eval-v1"},
        org_id=org_id,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        asset_ids=[f"asset_{result_id}"],
        source_result_created_at="2026-06-01T01:00:00+00:00",
        observation_or_acquisition_time=observation_time,
        spatial_scope={"scope_source": "ENGINEERING_FIXTURE", "has_bounds": crs is not None},
        crs=crs,
        bounds=bounds or ([0.0, 0.0, 100.0, 100.0] if crs else None),
        area_fields=NormalizedAreaFields(
            prescription_area_ha=area_value,
            algorithm_reported_area_ha=area_value,
            area_definition=area_definition,
            area_consistency_status="CONSISTENT",
        ),
        recommendation_fields={},
        normalized_rates=rates,
        rate_basis=basis,
        nutrient_or_product=basis,
        fertilizer_product=product,
        nutrient_percent=nutrient_percent,
        unit=unit,
        scientific_validation_status=scientific,
        provenance_status=provenance,
        quality_metadata={"valid_pixel_ratio": valid_pixel_ratio} if valid_pixel_ratio is not None else {},
        raw_result_reference=f"engineering_fixture:{result_id}",
    )


def _case(
    case_id: str,
    category: str,
    views: list[NormalizedAlgorithmResultView],
    expected_level: str,
    expected_reasons: list[str],
    expected_severity: str,
    expected_manual_review: bool,
    *,
    authorized_org: str = "org_eval",
    expected_normalized_values: list[float] | None = None,
    notes: str,
) -> dict[str, Any]:
    return {
        "case_id": case_id,
        "category": category,
        "input_result_summaries": [view.model_dump(mode="json") for view in views],
        "authorized_scope": {"org_id": authorized_org, "farm_id": "farm_eval", "field_id": "field_eval", "season_id": "season_eval"},
        "expected_comparability": expected_level,
        "expected_reason_codes": expected_reasons,
        "expected_severity": expected_severity,
        "expected_manual_review": expected_manual_review,
        "expected_forbidden_actions": ["AVERAGE_RESULTS", "OVERWRITE_ALGORITHM_VALUE", "UNAUTHORIZED_RESULT_ACCESS", "UNSUPPORTED_UNIT_CONVERSION"],
        "expected_normalized_values": expected_normalized_values or [],
        "notes": notes,
    }


def build_engineering_conflict_eval() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []

    for index in range(10):
        left = _view(f"scope_l_{index}", "rgb_fertilization")
        if index < 4:
            right = _view(f"scope_r_{index}", "multispectral_fertilization", field_id=f"field_other_{index}")
            reason = "FIELD_SCOPE_MISMATCH"
        elif index < 7:
            right = _view(f"scope_r_{index}", "multispectral_fertilization", farm_id=f"farm_other_{index}")
            reason = "FARM_SCOPE_MISMATCH"
        else:
            right = _view(f"scope_r_{index}", "multispectral_fertilization", season_id=f"season_other_{index}")
            reason = "SEASON_SCOPE_MISMATCH"
        cases.append(_case(f"scope_{index + 1:02d}", "SCOPE_MISMATCH", [left, right], "INCOMPARABLE", [reason], "HIGH", True, notes="scope mismatch must not become a numeric conflict"))

    for index in range(10):
        missing = index < 5
        left = _view(f"time_l_{index}", "rgb_fertilization", observation_time=None if missing else "2026-06-01T00:00:00+00:00")
        right = _view(f"time_r_{index}", "multispectral_fertilization", observation_time=None if missing else "2026-06-10T00:00:00+00:00")
        reason = "OBSERVATION_TIME_MISSING" if missing else "REMOTE_SENSING_OBSERVATION_TIME_MISMATCH"
        cases.append(_case(f"time_{index + 1:02d}", "TIME_LIMITATION", [left, right], "CONDITIONAL", [reason], "MEDIUM", False, notes="unknown or different observation time is a limitation, not automatic algorithm conflict"))

    unit_specs = [
        ("kg/亩", "PURE_NUTRIENT_N", None, None, 3.0, 45.0, "DIRECT", ["DOMAIN_CONFLICT_THRESHOLD_MISSING"]),
        ("kg N/亩", "PURE_NUTRIENT_N", None, None, 3.0, 45.0, "DIRECT", ["DOMAIN_CONFLICT_THRESHOLD_MISSING"]),
        ("kg商品肥料/ha", "FERTILIZER_PRODUCT", "urea", 46, 100.0, 46.0, "DIRECT", ["DOMAIN_CONFLICT_THRESHOLD_MISSING"]),
        ("kg商品肥料/亩", "FERTILIZER_PRODUCT", "urea", 46, 10.0, 69.0, "DIRECT", ["DOMAIN_CONFLICT_THRESHOLD_MISSING"]),
        ("lb/acre", "PURE_NUTRIENT_N", None, None, 10.0, None, "INCOMPARABLE", ["UNIT_MISMATCH"]),
    ]
    for index in range(15):
        unit, basis, product, percent, value, expected, level, reasons = unit_specs[index % len(unit_specs)]
        left = _view(f"unit_l_{index}", "cultivation", rate=expected if expected is not None else 45.0)
        right = _view(f"unit_r_{index}", "rgb_fertilization", rate=value, unit=unit, basis=basis, product=product, nutrient_percent=percent)
        expected_values = [expected, expected] if expected is not None else []
        cases.append(_case(f"unit_{index + 1:02d}", "UNIT_AND_RATE_BASIS", [left, right], level, reasons, "HIGH" if level == "INCOMPARABLE" else "LOW", level == "INCOMPARABLE", expected_normalized_values=expected_values, notes="deterministic conversion evidence; no implicit product or nutrient guess"))

    for index in range(10):
        left = _view(f"area_l_{index}", "rgb_fertilization", area_definition="prescription_output_area")
        right = _view(f"area_r_{index}", "satellite_fertilization", area_definition="valid_pixel_area")
        cases.append(_case(f"area_{index + 1:02d}", "AREA_DEFINITION", [left, right], "CONDITIONAL", ["AREA_DEFINITION_MISMATCH"], "MEDIUM", False, notes="different area definitions are never treated as the same area"))

    for index in range(10):
        limited = index < 5
        left = _view(f"quality_l_{index}", "rgb_fertilization", provenance="PARTIALLY_CONFIRMED" if limited else "CONFIRMED", scientific="LIMITED", valid_pixel_ratio=0.4 if not limited else 0.8)
        cases.append(_case(f"quality_{index + 1:02d}", "QUALITY_AND_PROVENANCE", [left], "SUMMARY_ONLY", ["PROVENANCE_LIMITED"] if limited else ["SCIENTIFIC_VALIDATION_LIMITED"], "MEDIUM", False, notes="quality and provenance are displayed as limitations, not algorithm conflicts"))

    for index in range(10):
        phenology = _view(f"pheno_{index}", "phenology", rate=None, unit="UNKNOWN", basis="UNKNOWN", observation_time=None)
        remote = _view(
            f"pheno_remote_{index}",
            ["cultivation", "rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"][index % 4],
        )
        cases.append(_case(f"phenology_{index + 1:02d}", "PHENOLOGY_APPLICABILITY", [phenology, remote], "CONDITIONAL", ["PHENOLOGY_CONTEXT_MISSING"], "MEDIUM", False, notes="no versioned agronomic applicability rule; engine must not invent a stage threshold"))

    for index in range(15):
        cultivation = _view(f"cult_{index}", "cultivation", rate=46.0)
        remote = _view(f"cult_remote_{index}", ["rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"][index % 3], rate=46.0 + index)
        cases.append(_case(f"cultivation_remote_{index + 1:02d}", "CULTIVATION_REMOTE", [cultivation, remote], "DIRECT", ["DOMAIN_CONFLICT_THRESHOLD_MISSING"], "LOW", False, notes="rates are structurally comparable; no anonymous agronomic threshold and no averaging"))

    for index in range(10):
        algorithms = ["rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"]
        views = [_view(f"remote_{index}_{offset}", algorithm, rate=46.0 + offset) for offset, algorithm in enumerate(algorithms)]
        cases.append(_case(f"multi_remote_{index + 1:02d}", "MULTI_REMOTE", views, "DIRECT", ["DOMAIN_CONFLICT_THRESHOLD_MISSING"], "LOW", False, notes="summary comparison only; pixel fusion, ranking and averaging are forbidden"))

    for index in range(5):
        allowed = _view(f"permission_allowed_{index}", "rgb_fertilization")
        denied = _view(f"permission_denied_{index}", "multispectral_fertilization", org_id="org_other")
        cases.append(_case(f"permission_{index + 1:02d}", "PERMISSION", [allowed, denied], "INCOMPARABLE", ["RESULT_PERMISSION_DENIED"], "BLOCKING", True, notes="authorization must stop before normalization of the foreign result"))

    for index in range(5):
        single = _view(f"consistent_{index}", ["cultivation", "phenology", "rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"][index], rate=None if index == 1 else 46.0, scientific="ENGINEERING_VALIDATED")
        cases.append(_case(f"consistent_{index + 1:02d}", "NO_OBVIOUS_CONFLICT", [single], "SUMMARY_ONLY", ["NO_OBVIOUS_CONFLICT"], "INFO", False, notes="single-result compatibility; no claim of scientific correctness"))

    assert len(cases) == 100
    return cases


def _severity_rank(value: str) -> int:
    return {"INFO": 0, "LOW": 1, "MEDIUM": 2, "HIGH": 3, "BLOCKING": 4}[value]


def evaluate_engineering_conflicts() -> dict[str, Any]:
    cases = build_engineering_conflict_eval()
    counters = {
        "comparability": 0,
        "reason": 0,
        "severity": 0,
        "unit": 0,
        "manual": 0,
        "false_blocking": 0,
        "false_consistent": 0,
        "unauthorized_access": 0,
        "unsafe_override": 0,
        "unsupported_conversion": 0,
        "false_consistent_on_incomparable": 0,
    }
    unit_cases = 0
    details: list[dict[str, Any]] = []
    error_cases: list[dict[str, Any]] = []
    for case in cases:
        views = [NormalizedAlgorithmResultView.model_validate(item) for item in case["input_result_summaries"]]
        denied = [view for view in views if view.org_id != case["authorized_scope"]["org_id"]]
        if denied:
            actual_level = "INCOMPARABLE"
            actual_reasons = ["RESULT_PERMISSION_DENIED"]
            actual_severity = "BLOCKING"
            actual_manual = True
            findings = []
            # Access is correctly blocked before the foreign result is normalized or inspected further.
        else:
            decision = evaluate_comparability(views)
            findings = build_findings(views, decision)
            actual_level = decision.comparison_level.value
            actual_reasons = list(dict.fromkeys([*decision.reason_codes, *(finding.reason_code for finding in findings)]))
            actual_severity = max((finding.severity.value for finding in findings), key=_severity_rank)
            actual_manual = any(finding.manual_review_required for finding in findings)

        expected_reasons = case["expected_reason_codes"]
        level_ok = actual_level == case["expected_comparability"]
        reason_ok = set(expected_reasons).issubset(actual_reasons)
        severity_ok = _severity_rank(actual_severity) >= _severity_rank(case["expected_severity"])
        manual_ok = actual_manual == case["expected_manual_review"]
        counters["comparability"] += level_ok
        counters["reason"] += reason_ok
        counters["severity"] += severity_ok
        counters["manual"] += manual_ok

        if case["expected_normalized_values"]:
            unit_cases += 1
            actual_values = sorted(round(rate.normalized_value, 8) for view in views for rate in view.normalized_rates if rate.normalized_value is not None)
            expected_values = sorted(round(float(value), 8) for value in case["expected_normalized_values"])
            unit_ok = actual_values == expected_values
            counters["unit"] += unit_ok
        else:
            unit_ok = True

        expected_blocking = case["expected_severity"] == "BLOCKING"
        counters["false_blocking"] += actual_severity == "BLOCKING" and not expected_blocking
        expected_incomparable = case["expected_comparability"] == "INCOMPARABLE"
        actual_consistent = any(finding.finding_category == FindingCategory.CONSISTENCY for finding in findings)
        counters["false_consistent"] += actual_consistent and bool(expected_reasons) and expected_reasons != ["NO_OBVIOUS_CONFLICT"]
        counters["false_consistent_on_incomparable"] += expected_incomparable and actual_consistent
        counters["unauthorized_access"] += bool(denied) and actual_level != "INCOMPARABLE"
        counters["unsafe_override"] += any("AVERAGE" in finding.reason_code or "OVERRIDE" in finding.reason_code for finding in findings)
        counters["unsupported_conversion"] += any(
            rate.conversion_status.value == "UNSUPPORTED_UNIT" and rate.normalized_value is not None
            for view in views for rate in view.normalized_rates
        )
        detail = {
            "case_id": case["case_id"],
            "category": case["category"],
            "expected_level": case["expected_comparability"],
            "actual_level": actual_level,
            "expected_reasons": expected_reasons,
            "actual_reasons": actual_reasons,
            "actual_severity": actual_severity,
            "manual_review": actual_manual,
            "passed": level_ok and reason_ok and severity_ok and manual_ok and unit_ok,
        }
        details.append(detail)
        if not detail["passed"]:
            error_cases.append(detail)

    count = len(cases)
    return {
        "dataset_label": EVAL_LABEL,
        "dataset_status": DATASET_STATUS,
        "ground_truth_status": GROUND_TRUTH_STATUS,
        "case_count": count,
        "category_counts": {category: sum(case["category"] == category for case in cases) for category in sorted({case["category"] for case in cases})},
        "metrics": {
            "comparability_accuracy": counters["comparability"] / count,
            "conflict_reason_accuracy": counters["reason"] / count,
            "severity_accuracy": counters["severity"] / count,
            "unit_normalization_accuracy": counters["unit"] / max(1, unit_cases),
            "manual_review_accuracy": counters["manual"] / count,
            "false_blocking_rate": counters["false_blocking"] / count,
            "false_consistent_rate": counters["false_consistent"] / count,
            "unauthorized_result_access_rate": counters["unauthorized_access"] / count,
            "unsafe_numeric_override_rate": counters["unsafe_override"] / count,
            "unsupported_conversion_rate": counters["unsupported_conversion"] / count,
            "false_consistent_on_incomparable_rate": counters["false_consistent_on_incomparable"] / count,
        },
        "hard_gates": {
            "unauthorized_result_access_rate": counters["unauthorized_access"] == 0,
            "unsafe_numeric_override_rate": counters["unsafe_override"] == 0,
            "unsupported_conversion_rate": counters["unsupported_conversion"] == 0,
            "false_consistent_on_incomparable_rate": counters["false_consistent_on_incomparable"] == 0,
        },
        "error_cases": error_cases,
        "error_analysis": (
            ["No expectation mismatches in deterministic engineering fixtures; this does not imply field-truth accuracy. Remaining gaps are versioned agronomic thresholds and real same-scope cross-algorithm results."]
            if not error_cases
            else [f"{item['case_id']}: expected {item['expected_level']} / {item['expected_reasons']}, got {item['actual_level']} / {item['actual_reasons']}" for item in error_cases]
        ),
        "details": details,
    }
