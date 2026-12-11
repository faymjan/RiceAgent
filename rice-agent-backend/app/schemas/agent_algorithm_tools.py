from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from app.schemas.algorithm_submission import ToolKey, ExecutionFreshness
from app.schemas.agricultural_routing import OrchestrationDecision

from app.schemas.algorithm_registry import (
    AlgorithmTaskLifecycleEvent,
    AlgorithmTaskLifecycleHistoryStatus,
    AlgorithmTaskLifecycleStatus,
)
from app.schemas.cultivation_contract import (
    CultivationBatchPreflight,
    CultivationChildTaskState,
    CultivationExecutionInputs,
    CultivationFieldSelection,
)


AlgorithmCapability = Literal[
    "phenology_prediction",
    "cultivation_plan",
    "fertilizer_prescription_analysis",
]
AgentAlgorithmToolStatus = Literal[
    "ready_to_create_task",
    "data_insufficient",
    "registered_blocked",
    "existing_result_available",
    "existing_task_available",
    "task_failed",
]
AgentAlgorithmTaskStatus = Literal[
    "queued",
    "waiting_for_algorithm",
    "running",
    "finished",
    "result_ingested",
    "failed",
    "cancelled",
    "unknown",
]


class AgentAlgorithmScope(BaseModel):
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    aoi_scope: dict | None = None


class AgentAlgorithmDataAvailability(BaseModel):
    has_rgb_imagery: bool = False
    has_multispectral_imagery: bool = False
    has_satellite_imagery: bool = False
    has_aoi: bool = False
    has_soil_data: bool = False
    has_weather_data: bool = False
    has_cultivation_data: bool = False


class AgentAlgorithmNextAction(BaseModel):
    action_key: str
    title: str
    status: str = "required"
    description: str = ""


class AgentAlgorithmRecommendRequest(BaseModel):
    context_mode: str = "farm"
    capability: AlgorithmCapability
    requested_tool: ToolKey | None = None
    execution_freshness: ExecutionFreshness = 'REUSE_ALLOWED'
    scope: AgentAlgorithmScope = Field(default_factory=AgentAlgorithmScope)
    data_availability: AgentAlgorithmDataAvailability | None = None
    selected_fields: list[CultivationFieldSelection] = Field(default_factory=list, max_length=100)
    cultivation_inputs: CultivationExecutionInputs | None = None


class AgentAlgorithmToolRecommendation(BaseModel):
    capability: AlgorithmCapability
    status: AgentAlgorithmToolStatus
    recommended_algorithm_key: str | None = None
    display_name: str | None = None
    product_capability: str | None = None
    reason: str
    can_create_task: bool = False
    existing_task_id: str | None = None
    existing_result_id: str | None = None
    numeric_result_allowed: bool = False
    review_required: bool = True
    blocked_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    next_actions: list[AgentAlgorithmNextAction] = Field(default_factory=list)
    cultivation_preflight: CultivationBatchPreflight | None = None
    orchestration_decision: OrchestrationDecision | None = None


class AgentAlgorithmCreateTaskRequest(BaseModel):
    context_mode: str = "farm"
    capability: AlgorithmCapability
    algorithm_key: str | None = None
    scope: AgentAlgorithmScope = Field(default_factory=AgentAlgorithmScope)
    data_availability: AgentAlgorithmDataAvailability | None = None
    source: str | None = None
    metadata: dict | None = None
    dose_control_mode: Literal["AUTO", "USER_RANGE"] = "AUTO"
    min_rate_kg_per_mu: float | None = None
    max_rate_kg_per_mu: float | None = None
    selected_fields: list[CultivationFieldSelection] = Field(default_factory=list, max_length=100)
    cultivation_inputs: CultivationExecutionInputs | None = None
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=160)

    @model_validator(mode="after")
    def validate_dose_control(self) -> "AgentAlgorithmCreateTaskRequest":
        if self.dose_control_mode == "AUTO":
            if self.min_rate_kg_per_mu is not None or self.max_rate_kg_per_mu is not None:
                raise ValueError("AUTO requires null min/max dose range")
            return self
        if self.min_rate_kg_per_mu is None or self.max_rate_kg_per_mu is None:
            raise ValueError("USER_RANGE requires min/max kg/mu")
        if not all(math.isfinite(value) for value in (self.min_rate_kg_per_mu, self.max_rate_kg_per_mu)):
            raise ValueError("USER_RANGE requires finite min/max kg/mu")
        if self.min_rate_kg_per_mu < 0 or self.min_rate_kg_per_mu > self.max_rate_kg_per_mu:
            raise ValueError("USER_RANGE requires 0 <= min <= max")
        return self


class AgentAlgorithmCreateTaskResponse(BaseModel):
    registry_task_id: str | None = None
    algorithm_key: str | None = None
    algorithm_id: str | None = None
    status: str
    message: str
    result_id: str | None = None
    numeric_result_allowed: bool = False
    blocked_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    next_actions: list[AgentAlgorithmNextAction] = Field(default_factory=list)
    batch_id: str | None = None
    child_tasks: list[CultivationChildTaskState] = Field(default_factory=list)
    cultivation_preflight: CultivationBatchPreflight | None = None


class AgentAlgorithmTaskState(BaseModel):
    registry_task_id: str
    algorithm_id: str | None = None
    algorithm_key: str | None = None
    status: AgentAlgorithmTaskStatus
    display_status: str
    message: str = ""
    error_message: str | None = None
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    has_result: bool = False
    has_trusted_result: bool = False
    trusted_result_id: str | None = None
    result_summary: dict | str | None = None
    result_detail_path: str | None = None
    result_detail_link: str | None = None
    result_id: str | None = None
    can_explain_result: bool = False
    numeric_result_allowed: bool = False
    review_required: bool = True
    blocked_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    next_actions: list[AgentAlgorithmNextAction] = Field(default_factory=list)
    source: str = "rice_agent"
    current_status: AlgorithmTaskLifecycleStatus | None = None
    lifecycle_history_status: AlgorithmTaskLifecycleHistoryStatus = "LEGACY_INCOMPLETE"
    lifecycle_events: list[AlgorithmTaskLifecycleEvent] = Field(default_factory=list)


class AgentAlgorithmTaskListResponse(BaseModel):
    items: list[AgentAlgorithmTaskState] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0
