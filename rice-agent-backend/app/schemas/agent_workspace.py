from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.schemas.algorithm_registry import AlgorithmResultFilePublicRecord, AlgorithmTaskLifecycleEvent
from app.schemas.imagery import FarmResponse, FieldResponse, GrowingSeasonResponse


class WorkspaceAsset(BaseModel):
    asset_id: str
    asset_name: str
    asset_kind: str
    capture_date: str | None = None
    sensor_type: str | None = None
    status: str
    eligibility: str
    eligibility_reason: str
    has_result: bool = False


class WorkspaceResult(BaseModel):
    result_id: str
    task_id: str
    algorithm_id: str | None = None
    algorithm_key: str | None = None
    status: str
    created_at: str | None = None
    summary: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    files: list[AlgorithmResultFilePublicRecord] = Field(default_factory=list)


class WorkspaceTask(BaseModel):
    task_id: str
    algorithm_id: str
    algorithm_key: str | None = None
    status: str
    message: str = ""
    created_at: str | None = None
    lifecycle_history_status: str = "LEGACY_INCOMPLETE"
    lifecycle_events: list[AlgorithmTaskLifecycleEvent] = Field(default_factory=list)


class AgentWorkspaceContextResponse(BaseModel):
    farms: list[FarmResponse] = Field(default_factory=list)
    fields: list[FieldResponse] = Field(default_factory=list)
    seasons: list[GrowingSeasonResponse] = Field(default_factory=list)
    current_farm: FarmResponse | None = None
    current_field: FieldResponse | None = None
    current_season: GrowingSeasonResponse | None = None
    assets: list[WorkspaceAsset] = Field(default_factory=list)
    recent_results: list[WorkspaceResult] = Field(default_factory=list)
    recent_tasks: list[WorkspaceTask] = Field(default_factory=list)
