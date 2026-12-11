# ⚠️  边界说明：本文件是正式 API 服务原型，应迁移到 rice-agent-backend 项目。
# rice_kb_tools 只负责知识库构建、入库和评测工具，不作为正式后端服务运行。
# 详见 src/rice_agent/api/BOUNDARY_NOTICE.md

"""Pydantic schemas for Rice KB API v1（原型，待迁移至 rice-agent-backend）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


# ─────────────────────────────────────────────────────────────────────────────
# Shared sub-models
# ─────────────────────────────────────────────────────────────────────────────

class EvidenceItem(BaseModel):
    rank: int
    knowledge_id: str
    topic_no: str
    topic_name: str
    source_title: str
    section_path: str
    section_title: str
    content: str
    rerank_score: float
    candidate_source: str = ""
    can_be_used_for_prescription: str = ""
    reliability_level: str = ""


class RouteResult(BaseModel):
    recommended_topic_no: str | None = None
    recommended_topic_name: str = ""
    confidence: str = ""
    risk_tags: list[str] = Field(default_factory=list)
    also_consider_topics: list[str] = Field(default_factory=list)
    matched_rules: dict[str, list[str]] = Field(default_factory=dict)
    reason: str = ""


# ─────────────────────────────────────────────────────────────────────────────
# Request models
# ─────────────────────────────────────────────────────────────────────────────

class SearchRequest(BaseModel):
    query: str
    top_k: int = 5
    auto_topic_route: bool = True
    recall_k: int = 100
    keyword_recall: bool = True
    diversify: bool = True


class RagAnswerRequest(BaseModel):
    query: str
    top_k: int = 5
    llm: bool = False
    mode: str = "risk_rag"
    recall_k: int = 100
    evidence_threshold: float = 0.45


class UserContext(BaseModel):
    region: str = ""
    province: str = ""
    city: str = ""
    variety_name: str = ""
    growth_stage: str = ""
    cultivation_mode: str = ""
    has_soil_test: bool = False
    has_ndvi_only: bool = False


class RuleCheckRequest(BaseModel):
    query: str
    user_context: UserContext = Field(default_factory=UserContext)


class RuleAwareAnswerRequest(BaseModel):
    query: str
    user_context: UserContext = Field(default_factory=UserContext)
    top_k: int = 3
    llm: bool = False
    recall_k: int = 50


# ─────────────────────────────────────────────────────────────────────────────
# Response models
# ─────────────────────────────────────────────────────────────────────────────

class HealthResponse(BaseModel):
    status: str
    milvus_connected: bool
    collection: str
    total_count: int
    topic_counts: dict[str, int]
    timestamp: str


class SearchResponse(BaseModel):
    query: str
    route: RouteResult | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    risk_tags: list[str] = Field(default_factory=list)
    risk_hints: list[str] = Field(default_factory=list)
    error: str = ""


class RagAnswerResponse(BaseModel):
    query: str
    mode: str
    answer: str = ""
    route: RouteResult | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    risk_tags: list[str] = Field(default_factory=list)
    risk_hints: list[str] = Field(default_factory=list)
    citations: list[str] = Field(default_factory=list)
    llm_called: bool = False
    error: str = ""


class RuleCheckResponse(BaseModel):
    query: str
    query_intent: list[str] = Field(default_factory=list)
    risk_level: str = ""
    answer_policy: str = ""
    precise_prescription_allowed: bool = True
    general_guidance_allowed: bool = True
    matched_rules: list[dict[str, Any]] = Field(default_factory=list)
    matched_risk_boundaries: list[dict[str, Any]] = Field(default_factory=list)
    required_missing_fields: list[str] = Field(default_factory=list)
    required_warnings: list[str] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
    error: str = ""


class RuleAwareAnswerResponse(BaseModel):
    query: str
    answer: str = ""
    route: RouteResult | None = None
    rule_check: dict[str, Any] = Field(default_factory=dict)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    risk_warnings: list[str] = Field(default_factory=list)
    llm_called: bool = False
    error: str = ""


class EvalMetrics(BaseModel):
    forbidden_check_pass_pct: dict[str, float] = Field(default_factory=dict)
    citation_check_pass_pct: dict[str, float] = Field(default_factory=dict)
    policy_check_pass_pct: dict[str, float] = Field(default_factory=dict)
    high_risk_forbidden_pass_pct: dict[str, float] = Field(default_factory=dict)
    precise_prescription_violations: dict[str, int] = Field(default_factory=dict)


class EvalSummaryResponse(BaseModel):
    source_file: str
    total_questions: int
    metrics: EvalMetrics
    answer_policy_distribution: dict[str, str] = Field(default_factory=dict)
    note: str = ""
