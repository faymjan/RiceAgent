from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


AgentIntent = Literal[
    "general_qa",
    "farm_advice",
    "file_analysis",
    "algorithm_request",
    "result_explanation",
    "data_import_request",
    "web_research_request",
    "variety_parameter_query",
    "sowing_period_query",
    "cultivation_parameter_query",
    "unknown",
]

AgentUsedContext = Literal[
    "rag",
    "farm_context",
    "chat_files",
    "algorithm_context",
]

AgentActionType = Literal["frontend_event", "api_call", "route_link"]
AgentActionRiskLevel = Literal["low", "medium", "high"]
AgentActionId = Literal[
    "upload_file",
    "start_voice_input",
    "generate_import_draft",
    "confirm_import_draft",
    "view_farm_operation_records",
    "view_fertilizer_records",
    "open_farm_context_selector",
    "open_algorithm_task_center",
    "view_algorithm_task",
    "view_algorithm_result",
    "explain_algorithm_result",
    "ask_task_status",
    "back_to_rice_agent",
    "retry_without_rag",
    "retry_with_knowledge_base",
    "switch_to_general_mode",
    "switch_to_thinking_mode",
    "search_web_evidence",
    "upload_reference_file",
    "register_as_source_candidate",
]


class AgentActionTarget(BaseModel):
    route: str | None = None
    api: str | None = None
    event: str | None = None


class AgentAction(BaseModel):
    action_id: AgentActionId
    label: str
    action_type: AgentActionType
    enabled: bool = True
    requires_confirmation: bool = False
    target: AgentActionTarget = Field(default_factory=AgentActionTarget)
    payload: dict[str, Any] = Field(default_factory=dict)
    disabled_reason: str | None = None
    risk_level: AgentActionRiskLevel = "low"
    boundary_note: str = ""


class AgentPlan(BaseModel):
    intent: AgentIntent = "unknown"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    used_context: list[AgentUsedContext] = Field(default_factory=list)
    missing_inputs: list[str] = Field(default_factory=list)
    recommended_next_actions: list[str] = Field(default_factory=list)
    agent_actions: list[AgentAction] = Field(default_factory=list)
    should_ask_clarifying_question: bool = False
    clarifying_question: str | None = None
    answer_strategy: str = ""
    risk_notes: list[str] = Field(default_factory=list)
