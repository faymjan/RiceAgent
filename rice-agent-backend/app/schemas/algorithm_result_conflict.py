from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, model_validator


class ConversionStatus(StrEnum):
    NOT_NEEDED = "NOT_NEEDED"
    CONVERTED = "CONVERTED"
    MISSING_BASIS = "MISSING_BASIS"
    UNSUPPORTED_UNIT = "UNSUPPORTED_UNIT"
    AMBIGUOUS_PRODUCT = "AMBIGUOUS_PRODUCT"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


class ComparisonLevel(StrEnum):
    DIRECT = "DIRECT"
    CONDITIONAL = "CONDITIONAL"
    SUMMARY_ONLY = "SUMMARY_ONLY"
    INCOMPARABLE = "INCOMPARABLE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class FindingCategory(StrEnum):
    CONSISTENCY = "CONSISTENCY"
    CONFLICT = "CONFLICT"
    LIMITATION = "LIMITATION"
    INCOMPARABLE = "INCOMPARABLE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class FindingSeverity(StrEnum):
    INFO = "INFO"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    BLOCKING = "BLOCKING"


class ConflictOverallStatus(StrEnum):
    CONSISTENT = "CONSISTENT"
    CONSISTENT_WITH_LIMITATIONS = "CONSISTENT_WITH_LIMITATIONS"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    BLOCKING_CONFLICT = "BLOCKING_CONFLICT"
    INCOMPARABLE = "INCOMPARABLE"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class RecommendedAction(StrEnum):
    NO_ACTION = "NO_ACTION"
    DISPLAY_LIMITATION = "DISPLAY_LIMITATION"
    REQUEST_MISSING_CONTEXT = "REQUEST_MISSING_CONTEXT"
    USE_LATEST_RESULT = "USE_LATEST_RESULT"
    RE_RUN_WITH_SAME_SCOPE = "RE_RUN_WITH_SAME_SCOPE"
    RE_RUN_WITH_VALID_ASSET = "RE_RUN_WITH_VALID_ASSET"
    CHECK_UNIT_AND_RATE_BASIS = "CHECK_UNIT_AND_RATE_BASIS"
    CHECK_AOI_AND_AREA_DEFINITION = "CHECK_AOI_AND_AREA_DEFINITION"
    REVIEW_IMAGE_QUALITY = "REVIEW_IMAGE_QUALITY"
    REVIEW_PHENOLOGY_APPLICABILITY = "REVIEW_PHENOLOGY_APPLICABILITY"
    EXPERT_REVIEW_REQUIRED = "EXPERT_REVIEW_REQUIRED"
    DO_NOT_COMBINE_RESULTS = "DO_NOT_COMBINE_RESULTS"


class NormalizedRateValue(BaseModel):
    field_name: str
    source_value: float | None = None
    source_unit: str = "UNKNOWN"
    source_basis: str = "UNKNOWN"
    fertilizer_product: str | None = None
    nutrient_percent: float | None = None
    normalized_value: float | None = None
    normalized_unit: str | None = None
    normalized_basis: str | None = None
    conversion_formula: str | None = None
    conversion_source: str | None = None
    conversion_status: ConversionStatus


class NormalizedAreaFields(BaseModel):
    raster_footprint_area_ha: float | None = None
    valid_pixel_area_ha: float | None = None
    requested_aoi_area_ha: float | None = None
    processed_area_ha: float | None = None
    prescription_area_ha: float | None = None
    algorithm_reported_area_ha: float | None = None
    field_registered_area_ha: float | None = None
    area_definition: str = "UNRESOLVED"
    area_consistency_status: str = "REVIEW_REQUIRED"


class NormalizedAlgorithmResultView(BaseModel):
    result_id: str
    algorithm_key: str
    execution_mode: str
    algorithm_version: str | None = None
    runtime_identity: dict[str, Any] = Field(default_factory=dict)
    org_id: str | None = None
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    asset_ids: list[str] = Field(default_factory=list)
    source_result_created_at: str | None = None
    observation_or_acquisition_time: str | None = None
    spatial_scope: dict[str, Any] = Field(default_factory=dict)
    aoi: dict[str, Any] | None = None
    crs: str | None = None
    bounds: list[float] | None = None
    spatial_overlap_ratio: float | None = None
    scope_source: str = "RESULT_TASK_SCOPE"
    area_fields: NormalizedAreaFields = Field(default_factory=NormalizedAreaFields)
    recommendation_fields: dict[str, Any] = Field(default_factory=dict)
    normalized_rates: list[NormalizedRateValue] = Field(default_factory=list)
    rate_basis: str = "UNKNOWN"
    nutrient_or_product: str = "UNKNOWN"
    fertilizer_product: str | None = None
    nutrient_percent: float | None = None
    unit: str = "UNKNOWN"
    confidence: Any = None
    warnings: list[str] = Field(default_factory=list)
    scientific_validation_status: str = "UNKNOWN"
    provenance_status: str = "UNKNOWN"
    quality_metadata: dict[str, Any] = Field(default_factory=dict)
    artifact_references: list[dict[str, Any]] = Field(default_factory=list)
    raw_result_reference: str


class ComparabilityDecision(BaseModel):
    comparable: bool
    comparison_level: ComparisonLevel
    reason_codes: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    scope_match: bool | None = None
    time_match: bool | None = None
    spatial_match: bool | None = None
    unit_match: bool | None = None
    rate_basis_match: bool | None = None
    scientific_limitations: list[str] = Field(default_factory=list)
    provenance_limitations: list[str] = Field(default_factory=list)


class AlgorithmResultConflictFinding(BaseModel):
    finding_id: str
    finding_type: str
    finding_category: FindingCategory
    severity: FindingSeverity
    status: str
    result_ids: list[str]
    evidence_fields: list[str] = Field(default_factory=list)
    observed_values: dict[str, Any] = Field(default_factory=dict)
    normalized_values: dict[str, Any] = Field(default_factory=dict)
    reason_code: str
    rule_type: str = "ENGINEERING_RULE"
    rule_id: str
    rule_version: str
    source_document_id: str | None = None
    source_pages: list[int] = Field(default_factory=list)
    rule_evidence: dict[str, Any] = Field(default_factory=dict)
    applied_conditions: dict[str, Any] = Field(default_factory=dict)
    explanation: str
    recommended_action: RecommendedAction
    manual_review_required: bool = False
    blocking: bool = False
    created_at: str

class AlgorithmResultCompareRequest(BaseModel):
    result_ids: list[str] = Field(min_length=1, max_length=10)
    comparison_purpose: str | None = None
    explanation_mode: str = "deterministic"

    @model_validator(mode="after")
    def validate_unique_result_ids(self):
        cleaned = [value.strip() for value in self.result_ids if value and value.strip()]
        if not cleaned:
            raise ValueError("at least one result_id is required")
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("result_ids must be unique")
        self.result_ids = cleaned
        return self


class AlgorithmResultCompareResponse(BaseModel):
    trace_id: str
    comparison_scope: dict[str, Any] = Field(default_factory=dict)
    source_results: list[dict[str, Any]] = Field(default_factory=list)
    comparability: ComparabilityDecision
    normalized_results: list[NormalizedAlgorithmResultView]
    findings: list[AlgorithmResultConflictFinding] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    recommended_actions: list[RecommendedAction] = Field(default_factory=list)
    manual_review_required: bool = False
    result_ids: list[str]
    artifact_references: list[dict[str, Any]] = Field(default_factory=list)
    safety_status: str
    final_status: ConflictOverallStatus
    answer: str
    live_llm_joint_explanation: str = "BLOCKED_BY_DATA_POLICY"
    numeric_values_modified: bool = False


class AlgorithmResultConflictTrace(BaseModel):
    trace_id: str
    request_id: str
    user_id: str
    org_id: str
    result_ids: list[str]
    comparison_purpose: str | None = None
    permission_decisions: list[dict[str, Any]] = Field(default_factory=list)
    comparability_decision: dict[str, Any] = Field(default_factory=dict)
    normalization_actions: list[dict[str, Any]] = Field(default_factory=list)
    conversion_evidence: list[dict[str, Any]] = Field(default_factory=list)
    findings: list[dict[str, Any]] = Field(default_factory=list)
    rule_versions: dict[str, str] = Field(default_factory=dict)
    manual_review_required: bool = False
    safety_status: str
    final_status: str
    algorithm_values_modified: bool = False
    created_at: str
