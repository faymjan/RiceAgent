from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


ExecutionMode = Literal["direct", "async_task"]
RequiredScope = Literal["none", "farm", "field", "season", "aoi"]
RegistryStatus = Literal["active", "planned", "disabled", "registered_blocked"]
RecommendationStatus = Literal["ready", "data_insufficient"]


class AlgorithmMetadata(BaseModel):
    algorithm_key: str
    native_algorithm_id: str
    display_name: str
    provider: str
    maintenance_owner: str
    integration_status: str
    availability_status: str
    primary_entrypoint: str
    secondary_entrypoint: str | None = None
    execution_type: str
    request_schema_version: str = "1.0.0"
    response_schema_version: str = "1.0.0"
    algorithm_version: str
    handoff_commit: str
    delivery_manifest_sha256: str
    build_git_sha: str
    algorithm_repository_head: str
    algorithm_worktree_dirty: bool | str
    runtime_source_identity: str
    adapter_version: str
    scientific_validation_status: str
    external_dependency_status: str
    known_limitations: list[str] = Field(default_factory=list)
    enabled_for_real_tasks: bool
    blocker_code: str | None = None
    legacy_algorithm_keys: list[str] = Field(default_factory=list)
    product_capability: str
    description: str
    execution_mode: ExecutionMode
    input_requirements: list[str] = Field(default_factory=list)
    output_types: list[str] = Field(default_factory=list)
    required_scope: RequiredScope
    requires_farm_context: bool = False
    requires_field_context: bool = False
    requires_season_context: bool = False
    requires_imagery: bool = False
    imagery_types: list[str] = Field(default_factory=list)
    requires_soil_data: bool = False
    requires_weather_data: bool = False
    requires_cultivation_data: bool = False
    result_type: str
    requires_result_id: bool = True
    numeric_result_policy: str
    default_numeric_result_allowed: bool = False
    review_required_default: bool = True
    blocked_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    role_visibility: list[str] = Field(default_factory=list)
    frontend_modes: list[str] = Field(default_factory=list)
    backend_entries: list[str] = Field(default_factory=list)
    agent_available: bool = True
    agent_can_trigger_task: bool = False
    agent_can_explain_result: bool = True
    agent_cannot_do: list[str] = Field(default_factory=list)
    status: RegistryStatus = "active"
    algorithm_service_key: str
    algorithm_runtime_key: str
    created_at: str
    updated_at: str


class AlgorithmMetadataListResponse(BaseModel):
    items: list[AlgorithmMetadata]
    total: int


class ProductCapabilityMetadata(BaseModel):
    product_capability: str
    algorithms: list[str]
    description: str


class ProductCapabilityListResponse(BaseModel):
    items: list[ProductCapabilityMetadata]
    total: int


class FertilizerPrescriptionRecommendationRequest(BaseModel):
    has_multispectral_imagery: bool = False
    has_rgb_imagery: bool = False
    has_satellite_imagery: bool = False
    has_aoi: bool = False


class FertilizerPrescriptionRecommendationResponse(BaseModel):
    product_capability: str = "施肥处方智能分析"
    status: RecommendationStatus
    recommended_algorithm_key: str | None = None
    reason: str
    required_next_data: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
