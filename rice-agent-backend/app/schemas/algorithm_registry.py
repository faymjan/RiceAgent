from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AlgorithmServiceRecord(BaseModel):
    algorithm_id: str
    name: str
    base_url: str | None = None
    status: str = "unknown"
    source: str = "fallback"
    raw: dict[str, Any] | None = None
    updated_at: str


class AlgorithmServicesResponse(BaseModel):
    status: str
    source: str
    services: list[AlgorithmServiceRecord] = Field(default_factory=list)
    updated_at: str
    message: str = ""


AlgorithmTaskLifecycleStatus = Literal[
    "CREATED", "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED",
    "SUBMITTING", "WAITING_REMOTE", "OUTCOME_UNCONFIRMED"
]
AlgorithmTaskLifecycleHistoryStatus = Literal[
    "IN_PROGRESS", "COMPLETE", "LEGACY_INCOMPLETE", "INVALID"
]


class AlgorithmTaskLifecycleEvent(BaseModel):
    event_id: str
    task_id: str
    status: AlgorithmTaskLifecycleStatus
    occurred_at: str
    source: str
    actor_type: str = "SYSTEM"
    reason: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class AlgorithmTaskRecord(BaseModel):
    task_id: str
    algorithm_id: str
    algorithm_key: str | None = None
    native_algorithm_id: str | None = None
    algorithm_version: str | None = None
    downstream_task_id: str | None = None
    external_task_id: str | None = None
    status: str = "queued"
    pct: int = Field(default=0, ge=0, le=100)
    message: str = ""
    source_system: str = "rice-agent-backend"
    source_module: str = ""
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    parent_task_id: str | None = None
    batch_id: str | None = None
    sampling_point_id: str | None = None
    asset_id: str | None = None
    created_by: str | None = None
    org_id: str | None = None
    raw_request_json: dict[str, Any] | None = None
    raw_progress_json: dict[str, Any] | None = None
    created_at: str
    started_at: str | None = None
    finished_at: str | None = None
    error_message: str | None = None
    numeric_result_allowed: bool = False
    execution_mode: str = "real"
    integration_status: str | None = None
    blocker_code: str | None = None
    input_snapshot: dict[str, Any] | None = None
    raw_response: dict[str, Any] | None = None
    runtime_source_identity: dict[str, Any] | None = None
    current_status: AlgorithmTaskLifecycleStatus | None = None
    lifecycle_history_status: AlgorithmTaskLifecycleHistoryStatus = "LEGACY_INCOMPLETE"
    lifecycle_events: list[AlgorithmTaskLifecycleEvent] = Field(default_factory=list)


class AlgorithmTaskListItem(AlgorithmTaskRecord):
    has_result: bool = False


class AlgorithmTaskListResponse(BaseModel):
    items: list[AlgorithmTaskListItem] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0


class AlgorithmResultFileRecord(BaseModel):
    id: str
    task_id: str
    result_id: str
    file_type: str
    file_name: str
    storage_path: str | None = None
    download_url: str | None = None
    file_size: int | None = None
    checksum: str | None = None
    artifact_role: str | None = None
    unit: str | None = None
    rate_semantics: str | None = None
    crs: str | None = None
    nodata: float | None = None
    dji_package_layout: str | None = None
    created_at: str


class AlgorithmResultFilePublicRecord(BaseModel):
    id: str
    file_id: str
    file_type: str
    file_name: str
    size_bytes: int | None = None
    file_size: int | None = None
    checksum: str | None = None
    artifact_role: str | None = None
    unit: str | None = None
    rate_semantics: str | None = None
    crs: str | None = None
    nodata: float | None = None
    dji_package_layout: str | None = None
    created_at: str
    proxy_download_url: str | None = None
    availability: str = "unknown"
    status: str = "unknown"


class AlgorithmResultRecord(BaseModel):
    id: str
    task_id: str
    algorithm_id: str
    algorithm_version: str | None = None
    status: str = "finished"
    result_summary_json: dict[str, Any] | None = None
    metrics_json: dict[str, Any] | None = None
    quality_json: dict[str, Any] | None = None
    warnings_json: list[str] = Field(default_factory=list)
    risk_tags_json: list[str] = Field(default_factory=list)
    numeric_result_allowed: bool = False
    metadata_path: str | None = None
    raw_metadata_json: dict[str, Any] | None = None
    algorithm_key: str | None = None
    native_algorithm_id: str | None = None
    external_task_id: str | None = None
    handoff_commit: str | None = None
    runtime_source_identity: dict[str, Any] | None = None
    execution_mode: str = "real"
    integration_status: str | None = None
    input_snapshot: dict[str, Any] | None = None
    raw_response: dict[str, Any] | None = None
    summary: dict[str, Any] | None = None
    metrics: dict[str, Any] | None = None
    confidence: Any = None
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    started_at: str | None = None
    completed_at: str | None = None
    created_at: str
    updated_at: str
    scientific_validity: Literal[
        "VALID", "INVALIDATED", "VALIDITY_REVIEW_REQUIRED", "NOT_APPLICABLE"
    ] | None = None
    invalidation_reason: str | None = None
    recompute_required: bool = False
    superseded_by_algorithm_commit: str | None = None
    validity_evidence: str | None = None


class AlgorithmResultResponse(BaseModel):
    task_id: str
    algorithm_id: str | None = None
    status: str
    message: str = ""
    numeric_result_allowed: bool = False
    result: AlgorithmResultRecord | None = None
    result_files: list[AlgorithmResultFilePublicRecord] = Field(default_factory=list)
    cached: bool = False


class AlgorithmResultFileListResponse(BaseModel):
    task_id: str
    result_id: str
    status: str = "finished"
    files: list[AlgorithmResultFilePublicRecord] = Field(default_factory=list)
