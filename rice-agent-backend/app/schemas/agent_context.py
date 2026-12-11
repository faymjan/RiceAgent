from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AgentContextScope(BaseModel):
    org_id: str
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    scope_level: str = "general"
    assignment_state: str = "none"
    warnings: list[str] = Field(default_factory=list)


class AgentContextFarm(BaseModel):
    farm_id: str | None = None
    farm_name: str | None = None
    region: str | None = None
    area_mu: float | None = None


class AgentContextField(BaseModel):
    field_id: str | None = None
    field_name: str | None = None
    area_mu: float | None = None
    crop: str | None = "rice"
    soil_summary: dict[str, Any] = Field(default_factory=dict)


class AgentContextSoil(BaseModel):
    available: bool = False
    latest_sampled_at: str | None = None
    sample_count: int = 0
    key_indicators: dict[str, float | None] = Field(default_factory=dict)
    trend_ready: bool = False
    warnings: list[str] = Field(default_factory=list)


class AgentContextImageryAsset(BaseModel):
    asset_id: str
    capture_date: str | None = None
    sensor_type: str | None = None
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    has_algorithm_task: bool = False
    has_result: bool = False
    result_id: str | None = None


class AgentContextImagery(BaseModel):
    available: bool = False
    latest_capture_date: str | None = None
    asset_count: int = 0
    latest_assets: list[AgentContextImageryAsset] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AgentContextAlgorithmTask(BaseModel):
    task_id: str
    algorithm_id: str | None = None
    status: str = "unknown"
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    asset_id: str | None = None
    result_id: str | None = None
    has_result: bool = False
    numeric_result_allowed: bool = False
    review_required: bool = True
    warnings: list[str] = Field(default_factory=list)


class AgentContextAlgorithmResult(BaseModel):
    result_id: str
    task_id: str
    algorithm_id: str | None = None
    status: str = "finished"
    result_summary: dict[str, Any] | None = None
    metrics: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    risk_tags: list[str] = Field(default_factory=list)
    numeric_result_allowed: bool = False
    review_required: bool = True
    result_files: list[dict[str, Any]] = Field(default_factory=list)


class AgentContextAlgorithmResults(BaseModel):
    available: bool = False
    latest_tasks: list[AgentContextAlgorithmTask] = Field(default_factory=list)
    latest_results: list[AgentContextAlgorithmResult] = Field(default_factory=list)
    numeric_result_allowed: bool = False
    warnings: list[str] = Field(default_factory=list)


class AgentGuardrails(BaseModel):
    can_generate_prescription: bool = False
    requires_result_id_for_numeric_result: bool = True
    blocked_actions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class AgentContextVariety(BaseModel):
    variety_id: str
    canonical_name: str
    approval_number: str | None = None
    candidate_characteristics: list[dict[str, Any]] = Field(default_factory=list)
    candidate_cultivation_parameters: list[dict[str, Any]] = Field(default_factory=list)
    review_status: str
    source_batch_id: str | None = None
    warnings: list[str] = Field(default_factory=list)
    approved_identity: dict[str, Any] | None = None
    approved_approval_metadata: dict[str, Any] | None = None
    approved_descriptive_data: list[dict[str, Any]] = Field(default_factory=list)
    candidate_numeric_parameters: list[dict[str, Any]] = Field(default_factory=list)
    approved_numeric_parameters: list[dict[str, Any]] = Field(default_factory=list)
    algorithm_default_parameters: list[dict[str, Any]] = Field(default_factory=list)
    evidence_status: str = "NO_EVIDENCE"
    review_warnings: list[str] = Field(default_factory=list)


class AgentContextPackResponse(BaseModel):
    scope: AgentContextScope
    farm: AgentContextFarm | None = None
    field: AgentContextField | None = None
    soil: AgentContextSoil | None = None
    imagery: AgentContextImagery | None = None
    algorithm_results: AgentContextAlgorithmResults | None = None
    variety: AgentContextVariety | None = None
    agent_guardrails: AgentGuardrails
    unavailable_sections: list[str] = Field(default_factory=list)
