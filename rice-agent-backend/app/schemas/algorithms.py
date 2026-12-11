from __future__ import annotations

import math
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FertilizerPlanRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    region: Optional[str] = None
    variety_name: Optional[str] = None
    cultivation_method: Optional[str] = None
    growth_stage: Optional[str] = None
    target_yield_kg_per_mu: Optional[float] = None
    sowing_date: Optional[str] = None
    seedling_status: Optional[str] = None
    leaf_color: Optional[str] = None
    tiller_count_per_mu: Optional[int] = None
    pest_disease_status: Optional[str] = None
    soil_test: Optional[dict[str, Any]] = None
    ndvi_value: Optional[float] = Field(default=None, ge=0, le=1)
    allow_prescriptive_amounts: bool = False
    field_notes: Optional[str] = None


class CultivationPlanRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    region: Optional[str] = None
    variety_name: Optional[str] = None
    season: Optional[str] = None
    growth_stage: Optional[str] = None
    cultivation_method: Optional[str] = None
    transplanting_method: Optional[str] = None
    sowing_date: Optional[str] = None
    target_yield_kg_per_mu: Optional[float] = None
    field_condition: Optional[str] = None
    water_condition: Optional[str] = None
    seedling_status: Optional[str] = None
    field_notes: Optional[str] = None


class VarietySuitabilityRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    region: Optional[str] = None
    variety_name: Optional[str] = None
    season: Optional[str] = None
    cultivation_method: Optional[str] = None
    crop_system: Optional[str] = None
    target_yield_kg_per_mu: Optional[float] = None
    maturity_requirement: Optional[str] = None
    stress_resistance_requirement: Optional[str] = None
    field_notes: Optional[str] = None


class AlgorithmGatewayRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    dose_control_mode: str = "AUTO"
    min_rate_kg_per_mu: Optional[float] = None
    max_rate_kg_per_mu: Optional[float] = None

    @model_validator(mode="after")
    def validate_dose_control(self) -> "AlgorithmGatewayRequest":
        from app.services.fertilizer_dose_control_service import normalize_dose_control

        normalized = normalize_dose_control(self.model_dump(exclude_unset=True))
        self.dose_control_mode = normalized["dose_control_mode"]
        self.min_rate_kg_per_mu = normalized["min_rate_kg_per_mu"]
        self.max_rate_kg_per_mu = normalized["max_rate_kg_per_mu"]
        return self


class RgbFertilizerByAssetRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    asset_id: str
    fertilizer_type: str = "urea"
    nitrogen_percent: Optional[float] = None
    Ns: float = 100
    DAT: float = 30
    crop_type: str = "rice"
    boundary_asset_id: Optional[str] = None
    dose_control_mode: str = "AUTO"
    min_rate_kg_per_mu: Optional[float] = None
    max_rate_kg_per_mu: Optional[float] = None

    @model_validator(mode="after")
    def validate_dose_control(self) -> "RgbFertilizerByAssetRequest":
        mode = str(self.dose_control_mode or "AUTO").upper()
        if mode not in {"AUTO", "USER_RANGE"}:
            raise ValueError("dose_control_mode must be AUTO or USER_RANGE")
        if mode == "AUTO" and (self.min_rate_kg_per_mu is not None or self.max_rate_kg_per_mu is not None):
            raise ValueError("AUTO requires null min/max dose range")
        if mode == "USER_RANGE":
            if self.min_rate_kg_per_mu is None or self.max_rate_kg_per_mu is None:
                raise ValueError("USER_RANGE requires min/max kg/mu")
            if not all(math.isfinite(value) for value in (self.min_rate_kg_per_mu, self.max_rate_kg_per_mu)):
                raise ValueError("USER_RANGE requires finite min/max kg/mu")
            if self.min_rate_kg_per_mu < 0 or self.min_rate_kg_per_mu > self.max_rate_kg_per_mu:
                raise ValueError("USER_RANGE requires 0 <= min <= max")
        self.dose_control_mode = mode
        return self


class RicePhenologyWeatherInput(BaseModel):
    dates: list[str]
    tmax: list[float]
    tmin: list[float]


class RicePhenologyDatesInput(BaseModel):
    sowing_date: str
    transplanting_date: Optional[str] = None


class RicePhenologyVarietyParams(BaseModel):
    params: list[float]


class RicePhenologyMetadata(BaseModel):
    region: Optional[str] = None
    year: Optional[int] = None
    rice_type: Optional[str] = None
    parameter_status: Optional[str] = "needs_parameter_confirmation"


class RicePhenologyRequest(BaseModel):
    """水稻生育期预测请求。通过 algorithm_hub 路由到 rice-phenology-algorithm 服务。"""
    weather: RicePhenologyWeatherInput
    dates: RicePhenologyDatesInput
    variety_params: RicePhenologyVarietyParams
    metadata: Optional[RicePhenologyMetadata] = None


class UnifiedAlgorithmTaskRequest(BaseModel):
    """Create a task against one of the five canonical business algorithms."""

    model_config = ConfigDict(extra="forbid")

    algorithm_key: str
    farm_id: Optional[str] = None
    field_id: Optional[str] = None
    season_id: Optional[str] = None
    asset_id: Optional[str] = None
    boundary_asset_id: Optional[str] = None
    dose_control_mode: str = "AUTO"
    min_rate_kg_per_mu: Optional[float] = None
    max_rate_kg_per_mu: Optional[float] = None

    @model_validator(mode="after")
    def validate_dose_control(self) -> "UnifiedAlgorithmTaskRequest":
        mode = str(self.dose_control_mode or "AUTO").upper()
        if mode not in {"AUTO", "USER_RANGE"}:
            raise ValueError("dose_control_mode must be AUTO or USER_RANGE")
        if mode == "AUTO" and (self.min_rate_kg_per_mu is not None or self.max_rate_kg_per_mu is not None):
            raise ValueError("AUTO requires null min/max dose range")
        if mode == "USER_RANGE":
            if self.min_rate_kg_per_mu is None or self.max_rate_kg_per_mu is None:
                raise ValueError("USER_RANGE requires min/max kg/mu")
            if not all(math.isfinite(value) for value in (self.min_rate_kg_per_mu, self.max_rate_kg_per_mu)):
                raise ValueError("USER_RANGE requires finite min/max kg/mu")
            if self.min_rate_kg_per_mu < 0 or self.min_rate_kg_per_mu > self.max_rate_kg_per_mu:
                raise ValueError("USER_RANGE requires 0 <= min <= max")
        # Normalizing a default must not mark it as caller-supplied. Otherwise
        # a nested USER_RANGE conflicts with a top-level AUTO the caller omitted.
        object.__setattr__(self, 'dose_control_mode', mode)
        return self
    source_mode: str = "uploaded_asset"
    execution_mode: str = "real"
    inputs: dict[str, Any] = Field(default_factory=dict)


class UnifiedAlgorithmResultEnvelope(BaseModel):
    task_id: str
    external_task_id: Optional[str] = None
    result_id: Optional[str] = None
    algorithm_key: str
    native_algorithm_id: str
    algorithm_version: str
    handoff_commit: str
    runtime_source_identity: dict[str, Any] = Field(default_factory=dict)
    execution_mode: str = "real"
    integration_status: str
    status: str
    input_snapshot: dict[str, Any] = Field(default_factory=dict)
    raw_response: dict[str, Any] | None = None
    summary: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    confidence: Any = None
    warnings: list[str] = Field(default_factory=list)
    artifacts: list[dict[str, Any]] = Field(default_factory=list)
    error: dict[str, Any] | None = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


class AlgorithmResponse(BaseModel):
    request_id: str
    algorithm: str
    version: str = "gateway-v0.2"
    status: str
    task_id: Optional[str] = None
    registry_task_id: Optional[str] = None
    result_id: Optional[str] = None
    has_result: bool = False
    pct: int = Field(default=0, ge=0, le=100)
    message: str = ""
    download_urls: list[str] = []
    real_algorithm_connected: bool
    summary: str
    numeric_result_allowed: bool = False
    input_summary: dict[str, Any] = {}
    answer: str = ""
    plan_summary: str = ""
    management_suggestions: list[str] = []
    stage_diagnosis: str = ""
    water_management: list[str] = []
    fertilizer_management_principles: list[str] = []
    suitability_level: str = ""
    suitability_reasons: list[str] = []
    required_checks: list[str] = []
    risk_tags: list[str] = []
    warnings: list[str] = []
    blocked_actions: list[str] = []
    blocked_outputs: list[str] = []
    required_field_checks: list[str] = []
    mock_result: dict[str, Any] = {}
    raw: dict[str, Any] | None = None


class AlgorithmHealthService(BaseModel):
    key: str
    name: str
    base_url: str
    online: bool
    latency_ms: int | None = None
    message: str
    raw: dict[str, Any] | None = None
    integration_status: Optional[str] = None
    availability_status: Optional[str] = None
    blocker_code: Optional[str] = None


class AlgorithmHealthResponse(BaseModel):
    status: str = "ok"
    services: list[AlgorithmHealthService]
