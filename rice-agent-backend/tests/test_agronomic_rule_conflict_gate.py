from types import SimpleNamespace

from app.schemas.algorithm_result_conflict import (
    ComparabilityDecision,
    ComparisonLevel,
    ConversionStatus,
    NormalizedAlgorithmResultView,
    NormalizedRateValue,
)
from app.services import algorithm_result_conflict_service


def _views() -> list[NormalizedAlgorithmResultView]:
    items = []
    for index, value in enumerate((10.0, 14.0), 1):
        items.append(
            NormalizedAlgorithmResultView(
                result_id=f"result_{index}",
                algorithm_key="rgb_fertilization" if index == 1 else "satellite_fertilization",
                execution_mode="REAL_EXECUTION",
                org_id="org_a",
                farm_id="farm_a",
                field_id="field_a",
                season_id="season_a",
                normalized_rates=[
                    NormalizedRateValue(
                        field_name="average_rate",
                        source_value=value,
                        source_unit="kg/mu",
                        source_basis="PRODUCT_MASS",
                        normalized_value=value,
                        normalized_unit="kg/mu",
                        normalized_basis="PRODUCT_MASS",
                        conversion_status=ConversionStatus.NOT_NEEDED,
                    )
                ],
                raw_result_reference=f"result:{index}",
            )
        )
    return items


def _decision() -> ComparabilityDecision:
    return ComparabilityDecision(comparable=True, comparison_level=ComparisonLevel.DIRECT)


def _rule(review_status: str):
    return SimpleNamespace(
        review_status=review_status,
        rule_id="ag_rule_threshold",
        rule_version=3,
        value_max=2.0,
        unit="kg/mu",
        rate_basis="PRODUCT_MASS",
        source_document_id="kb_doc_source",
        source_document_version_id="kb_ver_source",
        source_page_start=12,
        source_page_end=13,
        source_chunk_ids_json='["kb_chunk_12"]',
    )


def test_unapproved_rule_never_drives_blocking_conflict(monkeypatch):
    monkeypatch.setattr(
        algorithm_result_conflict_service,
        "_approved_agronomic_rules",
        lambda *args, **kwargs: [_rule("CANDIDATE")],
    )
    findings = algorithm_result_conflict_service.build_findings(_views(), _decision())
    assert any(item.reason_code == "DOMAIN_CONFLICT_THRESHOLD_MISSING" for item in findings)
    assert not any(item.blocking for item in findings)


def test_approved_sourced_rule_drives_auditable_blocking_conflict(monkeypatch):
    monkeypatch.setattr(
        algorithm_result_conflict_service,
        "_approved_agronomic_rules",
        lambda *args, **kwargs: [_rule("APPROVED")],
    )
    findings = algorithm_result_conflict_service.build_findings(_views(), _decision())
    applied = next(item for item in findings if item.reason_code == "AGRONOMIC_RATE_CONFLICT_THRESHOLD_EXCEEDED")
    assert applied.blocking is True
    assert applied.rule_id == "ag_rule_threshold"
    assert applied.rule_version == "3"
    assert applied.source_document_id == "kb_doc_source"
    assert applied.source_pages == [12, 13]
    assert applied.rule_evidence["review_status"] == "APPROVED"
    assert applied.applied_conditions["maximum_allowed_difference"] == 2.0
