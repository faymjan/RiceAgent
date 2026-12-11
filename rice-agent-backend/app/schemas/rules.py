from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator

from app.schemas.agent_orchestrator import AgentPlan
from app.schemas.chat_files import ChatFileContext
from app.schemas.web_evidence import WebEvidenceResult
from app.schemas.rag import CitationReference, CitationRequirement


# ── /api/rule-check ───────────────────────────────────────────────────────────

class RuleCheckRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    variety_id: Optional[str] = None
    region: Optional[str] = None
    season: Optional[str] = None
    sowing_date: Optional[str] = None


class MatchedRule(BaseModel):
    rule_id: str
    category: str          # "remote_sensing" | "pesticide" | "variety" | "variety_json"
    description: str
    risk_level: str        # "info" | "warning" | "high"


class RuleCheckResponse(BaseModel):
    request_id: str
    matched_rules: list[MatchedRule]
    risk_tags: list[str]
    warnings: list[str]
    blocked_actions: list[str]
    suggestions: list[str]
    compliant: bool = True
    violations: list[str] = []
    rule_hits: list = []


# ── /api/rule-aware-answer ────────────────────────────────────────────────────

AgentContextMode = Literal["general", "farm"]
AgentContextFocus = Literal["farm_overview", "field", "multi_field", "asset", "algorithm_task"]
AnswerMode = Literal["intelligent_qa", "cultivation_plan", "topdressing", "knowledge_search"]


class RuleAwareRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    variety_id: Optional[str] = None
    region: Optional[str] = None
    season: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK"
    answer_mode: Optional[str] = None
    mode: Optional[str] = None
    context_mode: Optional[AgentContextMode] = None
    context_focus: Optional[AgentContextFocus] = None
    farm_id: Optional[str] = None
    field_id: Optional[str] = None
    season_id: Optional[str] = None
    asset_id: Optional[str] = None
    algorithm_task_id: Optional[str] = None
    registry_task_id: Optional[str] = None
    trusted_result_id: Optional[str] = None
    file_ids: list[str] = Field(default_factory=list)
    web_evidence_results: list[WebEvidenceResult] = Field(default_factory=list)


class RuleAwareStreamRequest(BaseModel):
    question: Optional[str] = Field(default=None, min_length=1, max_length=2000)
    message: Optional[str] = Field(default=None, min_length=1, max_length=2000)
    variety_id: Optional[str] = None
    region: Optional[str] = None
    season: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK"
    answer_mode: Optional[str] = None
    mode: Optional[str] = None
    context_mode: Optional[AgentContextMode] = None
    context_focus: Optional[AgentContextFocus] = None
    farm_id: Optional[str] = None
    field_id: Optional[str] = None
    season_id: Optional[str] = None
    asset_id: Optional[str] = None
    algorithm_task_id: Optional[str] = None
    registry_task_id: Optional[str] = None
    trusted_result_id: Optional[str] = None
    file_ids: list[str] = Field(default_factory=list)
    web_evidence_results: list[WebEvidenceResult] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_question_or_message(self) -> "RuleAwareStreamRequest":
        if not (self.question and self.question.strip()) and not (self.message and self.message.strip()):
            raise ValueError("question or message is required")
        return self

    @property
    def resolved_question(self) -> str:
        return (self.question or self.message or "").strip()


class AnalysisSummary(BaseModel):
    """Agent execution trace — NOT the model's internal chain-of-thought."""
    intent: str
    risk_assessment: list[str] = []
    evidence_summary: list[str] = []
    answer_strategy: str


class AnswerSafetyViolation(BaseModel):
    violation_type: str
    message: str
    matched_text: Optional[str] = None


class AnswerSafetyValidation(BaseModel):
    is_safe: bool
    violations: list[AnswerSafetyViolation] = []
    sanitized_answer: Optional[str] = None
    added_warnings: list[str] = []
    added_blocked_actions: list[str] = []


class AlgorithmResultContextSummary(BaseModel):
    latest_task_id: Optional[str] = None
    algorithm_id: Optional[str] = None
    status: str = "unknown"
    finished_at: Optional[str] = None
    has_result: bool = False
    has_trusted_result: bool = False
    result_id: Optional[str] = None
    trusted_result_id: Optional[str] = None
    result_summary: dict[str, Any] | str | None = None
    result_detail_path: Optional[str] = None
    result_detail_link: Optional[str] = None
    metrics: dict[str, Any] | None = None
    warnings: list[str] = []
    risk_tags: list[str] = []
    limitations: list[str] = []
    blocked_actions: list[str] = []
    result_files_count: int = 0
    numeric_result_allowed: bool = False
    review_required: bool = True
    message: Optional[str] = None
    error_message: Optional[str] = None


class AlgorithmContext(BaseModel):
    algorithm_result_summary: Optional[AlgorithmResultContextSummary] = None


class SoilSummaryContext(BaseModel):
    farm_id: str
    field_id: Optional[str] = None
    sample_count: int = 0
    matched_count: int = 0
    unmatched_count: int = 0
    ambiguous_count: int = 0
    metrics_summary: dict[str, Any] = Field(default_factory=dict)


LlmStatus = Literal["configured", "missing_api_key", "request_failed", "fallback_used", "fast_path"]
AnswerScope = Literal["general", "regional", "farm_overview", "field"]
RegionStatus = Literal["missing", "provided", "inferred"]
ConfidenceLevel = Literal["low", "medium", "high"]


class AnswerBoundary(BaseModel):
    context_mode: AgentContextMode = "general"
    used_farm_context: bool = False
    has_trusted_result: bool = False
    trusted_result_id: Optional[str] = None
    algorithm_task_id: Optional[str] = None
    algorithm_key: Optional[str] = None
    task_status: Optional[str] = None
    numeric_result_allowed: bool = False
    review_required: bool = False
    blocked_actions: list[str] = []
    limitations: list[str] = []
    boundary_summary: str = ""
    user_action_hint: str = ""
    links: dict[str, Optional[str]] = Field(default_factory=dict)


class RuleAwareResponse(BaseModel):
    request_id: str
    answer: str
    evidence: list = []
    matched_rules: list[MatchedRule] = []
    risk_tags: list[str] = []
    warnings: list[str] = []
    blocked_actions: list[str] = []
    suggestions: list[str] = []
    model: str
    tokens_used: int
    truncated: bool = False
    llm_finish_reason: Optional[str] = None
    citations: list[CitationReference] = []
    citation_status: str = "not_evaluated"
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK"
    page_aware_citation_supplement: str = "NOT_REQUIRED"
    page_level_citation_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    llm_attempts: int = 0
    llm_retry_count: int = 0
    provider_latency_ms: int = 0
    llm_error_type: Optional[str] = None
    answer_scope: AnswerScope = "general"
    region_status: RegionStatus = "missing"
    confidence_level: ConfidenceLevel = "medium"
    missing_fields: list[str] = []
    can_generate_prescription: bool = False
    llm_status: LlmStatus = "configured"
    analysis_summary: Optional[AnalysisSummary] = None
    context_mode: AgentContextMode = "general"
    context_focus: Optional[AgentContextFocus] = None
    answer_mode: AnswerMode = "intelligent_qa"
    context_pack_used: bool = False
    context_scope: Optional[str] = None
    context_guardrails: Optional[dict[str, Any]] = None
    context_unavailable_sections: list[str] = []
    algorithm_context: Optional[AlgorithmContext] = None
    answer_boundary: Optional[AnswerBoundary] = None
    agent_plan: Optional[AgentPlan] = None
    chat_files: Optional[ChatFileContext] = None
    web_evidence_results: list[WebEvidenceResult] = Field(default_factory=list)
    web_evidence_used: bool = False
    web_evidence_count: int = 0
    web_evidence_warnings: list[str] = Field(default_factory=list)
    source_boundary: Optional[str] = None
    soil_summary: Optional[SoilSummaryContext] = None
    safety_validation: Optional[AnswerSafetyValidation] = None
    answer_safety_status: str = "safe"
    answer_violations: list[str] = []
    intent_route: Optional[str] = None
    question_type: Optional[str] = None
    intent_route_ms: int = 0
    algorithm_recommend_ms: int = 0
    search_ms: int = 0
    embedding_load_ms: int = 0
    llm_ms: int = 0
    total_ms: int = 0
    rag_degraded: bool = False
    degrade_reason: Optional[str] = None
    # legacy
    rule_check: Optional[RuleCheckResponse] = None
    sources: list = []
