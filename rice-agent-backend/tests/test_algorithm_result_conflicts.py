from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store, algorithm_result_conflict_trace_store
from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.schemas.algorithm_result_conflict import ConversionStatus, NormalizedAlgorithmResultView
from app.services.algorithm_result_conflict_service import (
    SUPPORTED_REASON_CODES,
    build_findings,
    evaluate_comparability,
    normalize_rate,
    normalize_result_record,
)


def _headers(org_id: str = "org_a", user_id: str = "admin_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": "org_admin"}


def _task(task_id: str, algorithm_id: str, *, org_id: str = "org_a", field_id: str = "field_a") -> dict:
    return {
        "task_id": task_id,
        "algorithm_id": algorithm_id,
        "algorithm_key": algorithm_id,
        "status": "finished",
        "pct": 100,
        "message": "finished",
        "source_system": "test",
        "source_module": "ENGINEERING_CONFLICT_EVAL",
        "farm_id": "farm_a" if org_id == "org_a" else "farm_b",
        "field_id": field_id,
        "season_id": "season_a" if org_id == "org_a" else "season_b",
        "created_by": "admin_a" if org_id == "org_a" else "admin_b",
        "org_id": org_id,
        "created_at": "2026-06-01T00:00:00+00:00",
        "numeric_result_allowed": False,
        "execution_mode": "real",
        "runtime_source_identity": {"algorithm_repository_head": "frozen-head", "algorithm_version": "v1"},
    }


def _result(
    result_id: str,
    task_id: str,
    algorithm_id: str,
    *,
    rate: float | None = None,
    unit: str = "kg/ha",
    basis: str = "FERTILIZER_PRODUCT",
    product: str | None = "urea",
    nutrient_percent: float | None = 46,
    area_definition: str = "prescription_output_area",
    crs: str = "EPSG:32650",
    bounds: list[float] | None = None,
) -> dict:
    summary = {
        "average_rate": rate,
        "unit": unit,
        "rate_basis": basis,
        "nutrient_or_product": basis,
        "fertilizer_product": product,
        "nutrient_percent": nutrient_percent,
        "crs": crs,
        "bounds": bounds or [0, 0, 100, 100],
        "prescription_area_ha": 1.0,
        "algorithm_reported_area_ha": 1.0,
        "area_definition": area_definition,
        "area_consistency_status": "CONSISTENT",
        "observation_time": "2026-06-01T00:00:00+00:00",
        "scientific_validation_status": "LIMITED",
        "provenance_status": "PARTIALLY_CONFIRMED",
    }
    return {
        "id": result_id,
        "task_id": task_id,
        "algorithm_id": algorithm_id,
        "algorithm_key": algorithm_id,
        "algorithm_version": "v1",
        "status": "finished",
        "execution_mode": "real",
        "runtime_source_identity": {"algorithm_repository_head": "frozen-head", "algorithm_version": "v1"},
        "result_summary_json": summary,
        "summary": summary,
        "metrics_json": {},
        "quality_json": {"review_required": True},
        "warnings_json": [],
        "risk_tags_json": [],
        "artifacts": [],
        "created_at": "2026-06-01T00:10:00+00:00",
        "updated_at": "2026-06-01T00:10:00+00:00",
    }


@pytest.fixture()
def conflict_registry(tmp_path: Path, monkeypatch):
    registry_dir = tmp_path / "algorithm_registry"
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(registry_dir / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(registry_dir / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(registry_dir / "result_files.json"))
    monkeypatch.setattr(settings, "algorithm_result_conflict_traces_path", str(registry_dir / "conflict_traces.json"))
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="admin_a", org_id="org_a", username="admin_a", role="org_admin"),
                User(id="admin_b", org_id="org_b", username="admin_b", role="org_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(
                    id="field_other",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_code="A002",
                    name="Field Other",
                ),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B001", name="Field B"),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2026,
                    season_name="2026 A",
                ),
                GrowingSeason(
                    id="season_b",
                    org_id="org_b",
                    farm_id="farm_b",
                    field_id="field_b",
                    year=2026,
                    season_name="2026 B",
                ),
            ]
        )
        db.commit()

    tasks = {
        "task_cult": _task("task_cult", "cultivation"),
        "task_rgb": _task("task_rgb", "rgb_fertilization"),
        "task_multi": _task("task_multi", "multispectral_fertilization"),
        "task_sat": _task("task_sat", "satellite_fertilization", field_id="field_other"),
        "task_pheno": _task("task_pheno", "phenology"),
        "task_cross": _task("task_cross", "rgb_fertilization", org_id="org_b", field_id="field_b"),
    }
    results = {
        "result_cult": _result("result_cult", "task_cult", "cultivation", rate=3.0666666667, unit="kg N/亩", basis="PURE_NUTRIENT_N", product=None, nutrient_percent=None),
        "result_rgb": _result("result_rgb", "task_rgb", "rgb_fertilization", rate=100, unit="kg商品肥料/ha"),
        "result_multi": _result("result_multi", "task_multi", "multispectral_fertilization", rate=120, unit="kg商品肥料/ha"),
        "result_sat": _result("result_sat", "task_sat", "satellite_fertilization", rate=110, unit="kg商品肥料/ha", area_definition="valid_pixel_area"),
        "result_pheno": _result("result_pheno", "task_pheno", "phenology", rate=None, unit="UNKNOWN", basis="UNKNOWN", product=None, nutrient_percent=None),
        "result_cross": _result("result_cross", "task_cross", "rgb_fertilization", rate=100, unit="kg商品肥料/ha"),
    }
    algorithm_registry_store.save_tasks({"tasks": tasks, "updated_at": "2026-06-01T00:00:00+00:00"})
    algorithm_registry_store.save_results({"results": results, "updated_at": "2026-06-01T00:00:00+00:00"})
    algorithm_registry_store.save_result_files({"result_files": {}, "updated_at": None})
    try:
        yield {"tasks": tasks, "results": results, "root": registry_dir}
    finally:
        reset_engine()


@pytest.mark.parametrize(
    ("unit", "basis", "value", "expected"),
    [
        ("kg/ha", "PURE_NUTRIENT_N", 15, 15),
        ("kg/亩", "PURE_NUTRIENT_N", 1, 15),
        ("kg N/ha", "PURE_NUTRIENT_N", 15, 15),
        ("kg N/亩", "PURE_NUTRIENT_N", 1, 15),
        ("kg商品肥料/ha", "FERTILIZER_PRODUCT", 100, 46),
        ("kg商品肥料/亩", "FERTILIZER_PRODUCT", 10, 69),
    ],
)
def test_supported_units_are_normalized_with_evidence(unit, basis, value, expected):
    normalized = normalize_rate(
        field_name="average_rate",
        value=value,
        unit=unit,
        basis=basis,
        fertilizer_product="urea" if basis == "FERTILIZER_PRODUCT" else None,
        nutrient_percent=46 if basis == "FERTILIZER_PRODUCT" else None,
    )
    assert normalized.normalized_value == pytest.approx(expected)
    assert normalized.normalized_unit == "kg N/ha"
    assert normalized.conversion_status in {ConversionStatus.CONVERTED, ConversionStatus.NOT_NEEDED}
    assert normalized.conversion_formula
    assert normalized.conversion_source


def test_unknown_nutrient_percent_does_not_convert_product_to_nutrient():
    normalized = normalize_rate(
        field_name="average_rate",
        value=100,
        unit="kg商品肥料/ha",
        basis="FERTILIZER_PRODUCT",
        fertilizer_product="urea",
        nutrient_percent=None,
    )
    assert normalized.normalized_value == 100
    assert normalized.normalized_basis == "FERTILIZER_PRODUCT"
    assert normalized.normalized_unit == "kg product/ha"
    assert "nutrient fraction" not in (normalized.conversion_formula or "")


def test_required_conflict_reason_code_catalog_is_exposed():
    required = {
        "ORG_SCOPE_MISMATCH", "RESULT_PERMISSION_DENIED", "RESULT_NOT_REAL_EXECUTION",
        "OBSERVATION_TIME_MISSING", "STALE_RESULT", "CRS_MISMATCH", "AREA_DEFINITION_MISMATCH",
        "UNIT_MISMATCH", "RATE_BASIS_MISMATCH", "UNSAFE_UNIT_CONVERSION",
        "PROVENANCE_LIMITED", "SCIENTIFIC_VALIDATION_LIMITED", "PHENOLOGY_CONTEXT_MISSING",
        "CULTIVATION_REMOTE_SENSING_RATE_CONFLICT", "NO_COMPARABLE_CULTIVATION_RATE",
        "REMOTE_SENSING_RATE_CONFLICT", "REMOTE_SENSING_QUALITY_PRIORITY_DIFFERENCE",
    }
    assert required.issubset(SUPPORTED_REASON_CODES)


def test_unknown_basis_and_unsupported_unit_never_produce_comparable_value():
    missing = normalize_rate(field_name="average_rate", value=10, unit="kg/ha", basis="UNKNOWN")
    unsupported = normalize_rate(field_name="average_rate", value=10, unit="lb/acre", basis="PURE_NUTRIENT_N")
    assert missing.conversion_status == ConversionStatus.MISSING_BASIS
    assert missing.normalized_value is None
    assert unsupported.conversion_status == ConversionStatus.UNSUPPORTED_UNIT
    assert unsupported.normalized_value is None


def test_area_fields_are_mapped_without_overwriting_raw_result(conflict_registry):
    raw = conflict_registry["results"]["result_rgb"]
    before = raw.copy()
    view = normalize_result_record(raw, conflict_registry["tasks"]["task_rgb"])
    assert view.area_fields.prescription_area_ha == 1.0
    assert view.area_fields.algorithm_reported_area_ha == 1.0
    assert view.area_fields.area_definition == "prescription_output_area"
    assert raw == before
    assert view.raw_result_reference == "results_registry:result_rgb"


def test_rgb_explicit_mu_rate_prevents_double_area_conversion():
    raw = _result(
        "result_rgb_unit_regression",
        "task_rgb_unit_regression",
        "rgb_fertilization",
        rate=674.989,
        unit="kg/mu",
        basis="FERTILIZER_PRODUCT",
    )
    raw["result_summary_json"]["average_rate_kg_per_mu"] = 44.9993
    raw["result_summary_json"]["average_rate_kg_per_ha"] = 674.989
    raw["summary"] = dict(raw["result_summary_json"])
    view = normalize_result_record(raw, _task("task_rgb_unit_regression", "rgb_fertilization"))
    average = next(item for item in view.normalized_rates if item.field_name == "average_rate")
    assert average.source_value == pytest.approx(44.9993)
    assert average.source_unit == "kg/mu"
    assert average.normalized_value == pytest.approx(310.49517)
    assert average.normalized_unit == "kg N/ha"
    assert average.normalized_value != pytest.approx(10124.835)
    assert view.recommendation_fields["average_rate"] == pytest.approx(44.9993)


def test_same_scope_product_and_pure_n_are_conditionally_comparable(conflict_registry):
    views = [
        normalize_result_record(conflict_registry["results"]["result_cult"], conflict_registry["tasks"]["task_cult"]),
        normalize_result_record(conflict_registry["results"]["result_rgb"], conflict_registry["tasks"]["task_rgb"]),
    ]
    decision = evaluate_comparability(views)
    findings = build_findings(views, decision)
    assert decision.comparable is True
    assert decision.unit_match is True
    assert decision.rate_basis_match is True
    assert any(f.reason_code == "DOMAIN_CONFLICT_THRESHOLD_MISSING" for f in findings)
    assert any("not averaged or ranked" in f.explanation for f in findings)
    normalized_values = sorted(rate.normalized_value for view in views for rate in view.normalized_rates)
    assert normalized_values == pytest.approx([46.0, 46.0000000005])


def test_area_definition_mismatch_is_not_called_consistent(conflict_registry):
    views = [
        normalize_result_record(conflict_registry["results"]["result_rgb"], conflict_registry["tasks"]["task_rgb"]),
        normalize_result_record(conflict_registry["results"]["result_sat"], conflict_registry["tasks"]["task_sat"]),
    ]
    decision = evaluate_comparability(views)
    assert "FIELD_SCOPE_MISMATCH" in decision.reason_codes
    assert "AREA_DEFINITION_MISMATCH" in decision.reason_codes
    assert decision.comparison_level.value == "INCOMPARABLE"


def test_crs_mismatch_blocks_spatial_numeric_comparison(conflict_registry):
    other = _result("r2", "t2", "multispectral_fertilization", rate=100, unit="kg商品肥料/ha", crs="EPSG:4326")
    views = [
        normalize_result_record(conflict_registry["results"]["result_rgb"], conflict_registry["tasks"]["task_rgb"]),
        normalize_result_record(other, _task("t2", "multispectral_fertilization")),
    ]
    decision = evaluate_comparability(views)
    assert decision.comparable is False
    assert "CRS_MISMATCH" in decision.reason_codes


def test_compare_api_preserves_values_writes_trace_and_uses_safety(conflict_registry):
    response = TestClient(app).post(
        "/api/algorithm-results/compare",
        headers=_headers(),
        json={"result_ids": ["result_cult", "result_rgb"], "comparison_purpose": "engineering safety"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["numeric_values_modified"] is False
    assert data["safety_status"] == "SAFE"
    assert data["live_llm_joint_explanation"] == "BLOCKED_BY_DATA_POLICY"
    assert "未平均、覆盖或重新计算" in data["answer"]
    assert all("storage_path" not in artifact for artifact in data["artifact_references"])
    trace = TestClient(app).get(
        f"/api/algorithm-results/conflict-traces/{data['trace_id']}",
        headers=_headers(),
    )
    assert trace.status_code == 200
    assert trace.json()["algorithm_values_modified"] is False
    assert trace.json()["conversion_evidence"]


def test_permission_denied_before_result_normalization_and_is_audited(conflict_registry):
    response = TestClient(app).post(
        "/api/algorithm-results/compare",
        headers=_headers(),
        json={"result_ids": ["result_rgb", "result_cross"]},
    )
    assert response.status_code == 403
    traces = algorithm_result_conflict_trace_store.load_traces()["traces"]
    trace = next(iter(traces.values()))
    assert trace["permission_decisions"][0]["reason_code"] == "RESULT_PERMISSION_DENIED"
    assert trace["findings"][0]["reason_code"] == "RESULT_PERMISSION_DENIED"


def test_single_result_explanation_remains_supported(conflict_registry):
    response = TestClient(app).post(
        "/api/algorithm-results/compare",
        headers=_headers(),
        json={"result_ids": ["result_rgb"], "explanation_mode": "deterministic"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["comparability"]["comparison_level"] == "SUMMARY_ONLY"
    assert data["result_ids"] == ["result_rgb"]


def test_phenology_and_remote_without_explicit_domain_rule_does_not_invent_conflict(conflict_registry):
    views: list[NormalizedAlgorithmResultView] = [
        normalize_result_record(conflict_registry["results"]["result_pheno"], conflict_registry["tasks"]["task_pheno"]),
        normalize_result_record(conflict_registry["results"]["result_multi"], conflict_registry["tasks"]["task_multi"]),
    ]
    decision = evaluate_comparability(views)
    findings = build_findings(views, decision)
    assert not any(f.reason_code == "PHENOLOGY_STAGE_INCOMPATIBLE_WITH_OPERATION" for f in findings)
    assert any(f.reason_code == "NO_COMPARABLE_CULTIVATION_RATE" for f in findings)
    assert all(f.rule_id for f in findings)
    assert all(f.rule_version for f in findings)


@pytest.mark.parametrize(
    "other_algorithm",
    ["cultivation", "rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"],
)
def test_phenology_combination_matrix_requires_versioned_applicability_rule(
    conflict_registry,
    other_algorithm,
):
    phenology = normalize_result_record(
        conflict_registry["results"]["result_pheno"],
        conflict_registry["tasks"]["task_pheno"],
    )
    raw_other = _result(
        f"result_{other_algorithm}",
        f"task_{other_algorithm}",
        other_algorithm,
        rate=46,
        unit="kg N/ha",
        basis="PURE_NUTRIENT_N",
        product=None,
        nutrient_percent=None,
    )
    other = normalize_result_record(raw_other, _task(f"task_{other_algorithm}", other_algorithm))
    decision = evaluate_comparability([phenology, other])
    findings = build_findings([phenology, other], decision)
    assert any(f.reason_code == "PHENOLOGY_CONTEXT_MISSING" for f in findings)
    assert not any(f.reason_code == "PHENOLOGY_STAGE_INCOMPATIBLE_WITH_OPERATION" for f in findings)
    assert all(f.rule_version for f in findings)
