from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from app.schemas.algorithm_submission import ToolKey, ExecutionFreshness, SubmissionEnvelope, ModeLifecycle


AgriculturalTaskType = Literal[
    "KNOWLEDGE_QA",
    "PHENOLOGY_PREDICTION",
    "CULTIVATION_PLAN",
    "RGB_FERTILIZATION",
    "MULTISPECTRAL_FERTILIZATION",
    "SATELLITE_FERTILIZATION",
    "AUTO_REMOTE_SENSING_FERTILIZATION",
    "PHENOLOGY_GATED_CULTIVATION",
    "PHENOLOGY_GATED_FERTILIZATION",
    "ALGORITHM_RESULT_EXPLANATION",
    "ALGORITHM_STATUS_QUERY",
]
ExecutionPreference = Literal["PLAN_ONLY", "EXECUTE_IF_READY", "EXPLAIN_EXISTING_RESULT"]
AssetClassification = Literal[
    "RGB_IMAGE", "UAV_MULTISPECTRAL", "SATELLITE_MULTISPECTRAL", "UNKNOWN_IMAGE", "NON_IMAGE"
]


class AgriculturalRoutingRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str | None = None
    user_query: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    user_id: str | None = None
    org_id: str | None = None
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    asset_ids: list[str] = Field(default_factory=list, max_length=4)
    requested_task_type: AgriculturalTaskType | None = None
    requested_tool: ToolKey | None = None
    execution_freshness: ExecutionFreshness = "REUSE_ALLOWED"
    submission: SubmissionEnvelope | None = None
    execution_preference: ExecutionPreference = "PLAN_ONLY"
    context_snapshot: dict[str, Any] = Field(default_factory=dict)
    planner_mode: Literal["DETERMINISTIC", "LLM_IF_CONFIGURED"] = "LLM_IF_CONFIGURED"
    allow_live_result_explanation: bool = False


class RoutingMissingField(BaseModel):
    field: str
    required: bool = True
    recommended: bool = False
    source_hint: str
    blocking: bool = True


class RoutingAssetSummary(BaseModel):
    asset_id: str
    classification: AssetClassification
    media_type: str = "UNKNOWN"
    file_name: str = "UNKNOWN"
    band_count: int | None = None
    band_mapping: Any = "UNKNOWN"
    band_mapping_status: str = "UNRESOLVED"
    crs: str = "UNKNOWN"
    spatial_resolution: Any = "UNKNOWN"
    acquisition_time: str = "UNKNOWN"
    source_type: str = "UNKNOWN"
    provenance_status: str = "UNRESOLVED"
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None


class AlgorithmEligibilityDecision(BaseModel):
    algorithm_key: str
    registered: bool
    enabled_for_real_tasks: bool
    integration_status: str
    availability_status: str
    permission_allowed: bool
    required_inputs_present: bool
    asset_compatible: bool
    external_dependency_ready: bool
    service_health_ready: bool | None = None
    eligible: bool
    reason_codes: list[str] = Field(default_factory=list)
    missing_fields: list[RoutingMissingField] = Field(default_factory=list)
    blocker_code: str | None = None


class AgriculturalToolPlanStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_id: str = Field(pattern=r"^step_[1-3]$")
    algorithm_key: str
    action: Literal["execute", "read_existing"] = "execute"
    depends_on: list[str] = Field(default_factory=list, max_length=2)
    input_bindings: dict[str, Any] = Field(default_factory=dict)
    brief_reason: str = Field(max_length=240)


class AgriculturalToolPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_type: AgriculturalTaskType
    intent_summary: str = Field(max_length=300)
    scope: dict[str, Any]
    candidate_algorithms: list[str] = Field(default_factory=list, max_length=5)
    selected_steps: list[AgriculturalToolPlanStep] = Field(default_factory=list, max_length=3)
    missing_fields: list[RoutingMissingField] = Field(default_factory=list)
    execution_allowed: bool = False
    needs_user_input: bool = False
    answer_mode: Literal["plan_only", "execute_and_explain", "explain_existing", "status_only", "knowledge_answer"]


class PlannerAuditMetadata(BaseModel):
    planner_provider: str
    planner_model: str
    planner_prompt_version: str = "agri-router-v1"
    planner_schema_version: str = "1.0"
    planner_latency_ms: int = 0
    planner_raw_response_hash: str = "NOT_APPLICABLE"
    live_llm_used: bool = False
    llm_call_attempted: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    attempts: int = 0
    retry_count: int = 0
    response_status: int | None = None
    error_type: str | None = None
    fallback_reason: str | None = None


class PlanValidationResult(BaseModel):
    valid: bool
    errors: list[str] = Field(default_factory=list)


class RoutingExecutionStep(BaseModel):
    step_id: str
    algorithm_key: str
    business_task_id: str | None = None
    external_task_id: str | None = None
    result_id: str | None = None
    execution_mode: str = "real"
    status: str
    eligibility_snapshot: dict[str, Any] = Field(default_factory=dict)
    input_snapshot: dict[str, Any] = Field(default_factory=dict)
    summary: dict[str, Any] = Field(default_factory=dict)
    started_at: str | None = None
    completed_at: str | None = None
    warnings: list[str] = Field(default_factory=list)
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    runtime_identity: dict[str, Any] = Field(default_factory=dict)


class LiveResultExplanationAudit(BaseModel):
    status: str = "not_requested"
    provider: str | None = None
    model: str | None = None
    api_surface: str | None = None
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    attempts: int = 0
    retry_count: int = 0
    response_status: int | None = None
    error_type: str | None = None
    outbound_payload_sha256: str | None = None
    outbound_content_chars: int = 0
    redaction_counts: dict[str, int] = Field(default_factory=dict)
    excluded_data: list[str] = Field(default_factory=list)


class AgriculturalRoutingResponse(BaseModel):
    route_id: str
    plan_id: str
    request_id: str
    task_type: AgriculturalTaskType
    selected_algorithms: list[str] = Field(default_factory=list)
    plan: AgriculturalToolPlan
    eligibility: list[AlgorithmEligibilityDecision] = Field(default_factory=list)
    planner: PlannerAuditMetadata
    plan_validation: PlanValidationResult
    missing_fields: list[RoutingMissingField] = Field(default_factory=list)
    execution_status: str
    execution_steps: list[RoutingExecutionStep] = Field(default_factory=list)
    task_ids: list[str] = Field(default_factory=list)
    result_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    blocked_reasons: list[str] = Field(default_factory=list)
    answer: str = ""
    safety_status: str = "not_evaluated"
    orchestration_decision: OrchestrationDecision | None = None
    live_result_explanation: LiveResultExplanationAudit = Field(
        default_factory=LiveResultExplanationAudit
    )


class AgriculturalRoutingTrace(BaseModel):
    route_id: str
    request_id: str
    user_id: str | None = None
    task_type: AgriculturalTaskType
    context_scope: dict[str, Any]
    candidate_algorithms: list[str]
    eligibility_decisions: list[AlgorithmEligibilityDecision]
    selected_plan: AgriculturalToolPlan
    planner_model: str
    planner_prompt_version: str
    plan_validation_status: str
    execution_step_ids: list[str]
    result_ids: list[str]
    safety_status: str
    live_result_explanation_status: str = "not_requested"
    final_status: str
    created_at: str


class AgriculturalRoutingTraceList(BaseModel):
    items: list[AgriculturalRoutingTrace] = Field(default_factory=list)
    total: int = 0


class OrchestrationCandidate(BaseModel):
    tool_key: ToolKey
    user_label: str
    data_source_label: str
    eligible: bool
    reason_codes: list[str] = Field(default_factory=list)
    missing_fields: list[RoutingMissingField] = Field(default_factory=list)
    lifecycle: list[ModeLifecycle] = Field(default_factory=list)


class ExistingResultReference(BaseModel):
    result_id: str
    task_id: str
    tool_key: str
    user_label: str


class OrchestrationDecision(BaseModel):
    contract_version: Literal['1.0'] = '1.0'
    decision_type: Literal['REUSE_EXISTING_RESULT', 'EXECUTE_SELECTED_TOOL', 'NEEDS_USER_CHOICE', 'NO_ELIGIBLE_TOOL', 'ANSWER_WITHOUT_TOOL', 'READ_EXISTING_RESULT', 'QUERY_STATUS', 'INTENT_CONFLICT', 'NOT_COMPOSABLE']
    explicit_tool_requested: bool
    selected_tool: ToolKey | None = None
    candidate_tools: list[OrchestrationCandidate] = Field(default_factory=list)
    eligible_tools: list[str] = Field(default_factory=list)
    ineligible_tools: list[OrchestrationCandidate] = Field(default_factory=list)
    decision_basis: list[str] = Field(default_factory=list)
    fresh_execution_required: bool = False
    existing_result: ExistingResultReference | None = None
    existing_result_candidates: list[ExistingResultReference] = Field(default_factory=list)
    reuse_reason: str = 'AUTHORITATIVE_FINGERPRINT_UNAVAILABLE'
    result_readability: Literal['NOT_REQUESTED', 'READABLE', 'UNREADABLE', 'NOT_FOUND'] = 'NOT_REQUESTED'
    artifact_readability: Literal['UNKNOWN', 'READABLE', 'UNREADABLE'] = 'UNKNOWN'
    user_choice_required: bool = False
    human_explanation: str
    submitted: bool = False
    needs_confirmation: bool = False
    scope: dict[str, Any] = Field(default_factory=dict)
    input_fingerprint: str | None = None
    task_ids: list[str] = Field(default_factory=list)
    result_ids: list[str] = Field(default_factory=list)


AgriculturalRoutingResponse.model_rebuild()
