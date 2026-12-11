from __future__ import annotations

from app.services import agent_algorithm_tool_service
from app.services.algorithm_scientific_validity_service import (
    CANONICAL_ALGORITHM_SOURCE_COMMIT,
    INVALIDATED,
    VALID,
    VALIDITY_REVIEW_REQUIRED,
    annotate_result,
    assess_result,
)


def _result(algorithm_key: str, **extra):
    value = {
        "id": "result-1",
        "task_id": "task-1",
        "algorithm_id": algorithm_key,
        "algorithm_key": algorithm_key,
        "quality_json": {},
        "warnings_json": [],
        "risk_tags_json": [],
        "numeric_result_allowed": False,
        "raw_metadata_json": {},
    }
    value.update(extra)
    return value


def test_current_runtime_identity_is_valid_and_new_summary_survives():
    raw = _result(
        "multispectral_fertilization",
        result_summary_json={"headline": "new result", "optional_explanation": {"basis": "NDRE"}},
        runtime_source_identity={"algorithm_repository_head": CANONICAL_ALGORITHM_SOURCE_COMMIT},
    )
    annotated = annotate_result(raw)
    assert annotated["scientific_validity"] == VALID
    assert annotated["result_summary_json"] == raw["result_summary_json"]


def test_phase5_m3m_is_invalidated_and_not_reused(monkeypatch):
    raw = _result(
        "multispectral_fertilization",
        raw_metadata_json={"acceptance_phase": "Phase 5", "artifact_id": "old-m3m"},
    )
    assessment = assess_result(raw)
    assert assessment.scientific_validity == INVALIDATED
    assert assessment.recompute_required is True

    monkeypatch.setattr(
        agent_algorithm_tool_service.algorithm_registry_store,
        "load_results",
        lambda: {"results": {raw["id"]: annotate_result(raw)}},
    )
    assert agent_algorithm_tool_service._result_id_for_task("task-1") is None


def test_rgb_conditional_invalidation_and_unknown_review():
    affected = _result(
        "rgb_fertilization",
        raw_metadata_json={"nni_for_nr": "fallback", "synthetic_gradient": True},
    )
    normal = _result("rgb_fertilization", raw_metadata_json={"nni_for_nr": "used"})
    unknown = _result("rgb_fertilization")
    assert assess_result(affected).scientific_validity == INVALIDATED
    assert assess_result(normal).scientific_validity == VALID
    assert assess_result(unknown).scientific_validity == VALIDITY_REVIEW_REQUIRED


def test_satellite_invalidation_is_metadata_driven_not_global():
    affected = _result(
        "satellite_fertilization",
        raw_metadata_json={
            "provider": "earth-search",
            "assets": {"red": {"scale": 0.0001, "offset": -0.1}},
        },
    )
    equivalent = _result(
        "satellite_fertilization",
        raw_metadata_json={
            "provider": "earth-search",
            "assets": {"red": {"scale": 0.0001, "offset": 0.0}},
        },
    )
    unknown = _result(
        "satellite_fertilization",
        raw_metadata_json={"provider": "earth-search", "stac_item_id": "item-1"},
    )
    assert assess_result(affected).scientific_validity == INVALIDATED
    assert assess_result(equivalent).scientific_validity == VALID
    assert assess_result(unknown).scientific_validity == VALIDITY_REVIEW_REQUIRED


def test_annotation_preserves_artifact_references():
    artifacts = [{"id": "artifact-1", "download_url": "/files/1"}]
    raw = _result(
        "rgb_fertilization",
        raw_metadata_json={"nni_for_nr": "fallback", "skip_classification": True},
        artifacts=artifacts,
    )
    annotated = annotate_result(raw)
    assert annotated["scientific_validity"] == INVALIDATED
    assert annotated["artifacts"] == artifacts
    assert annotated["numeric_result_allowed"] is False
