from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


CultivationSamplingStatus = Literal["BOUND_VALID", "MISSING", "INVALID", "AMBIGUOUS"]


class CultivationFieldSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_id: str = Field(min_length=1, max_length=64)
    effective_sampling_point_id: str | None = Field(default=None, max_length=64)


class CultivationExecutionInputs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_yield_kg_per_mu: float | None = Field(default=None, gt=0)
    seed_purity_percent: float | None = Field(default=None, gt=0, le=100)
    germination_rate_percent: float | None = Field(default=None, gt=0, le=100)
    emergence_rate_percent: float | None = Field(default=None, gt=0, le=100)
    thousand_grain_weight_g: float | None = Field(default=None, gt=0)
    optimal_density_plants_m2: float | None = Field(default=None, gt=0)


class CultivationSampleValues(BaseModel):
    ph: float | None = None
    organic_matter_g_kg: float | None = None
    total_n_g_kg: float | None = None
    alkali_hydrolyzable_n_mg_kg: float | None = None
    available_p_mg_kg: float | None = None
    available_k_mg_kg: float | None = None
    total_p_g_kg: float | None = None
    total_k_g_kg: float | None = None


class CultivationSamplingCandidate(BaseModel):
    sampling_point_id: str
    sample_code: str
    sampled_at: str | None = None
    source_file: str | None = None
    confidence_level: str
    need_manual_review: bool
    status: Literal["VALID", "INVALID"]
    blocker_codes: list[str] = Field(default_factory=list)
    values: CultivationSampleValues


class CultivationSamplingOptionsResponse(BaseModel):
    farm_id: str
    field_id: str
    season_id: str
    current_binding_id: str | None = None
    current_sampling_point_id: str | None = None
    candidates: list[CultivationSamplingCandidate] = Field(default_factory=list)


class CultivationSamplingBindingUpsert(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str = Field(min_length=1, max_length=64)
    season_id: str = Field(min_length=1, max_length=64)
    effective_sampling_point_id: str = Field(min_length=1, max_length=64)


class CultivationSamplingBindingResponse(BaseModel):
    binding_id: str
    farm_id: str
    field_id: str
    season_id: str
    effective_sampling_point_id: str
    sample_code: str
    sampled_at: str | None = None
    status: Literal["BOUND_VALID"] = "BOUND_VALID"
    updated_at: str


class CultivationFieldReadiness(BaseModel):
    field_id: str
    field_name: str
    effective_sampling_point_id: str | None = None
    sample_code: str | None = None
    sampled_at: str | None = None
    binding_id: str | None = None
    status: CultivationSamplingStatus
    eligible: bool
    blocker_codes: list[str] = Field(default_factory=list)
    blocker_message: str = ""
    sample_values: CultivationSampleValues | None = None
    algorithm_input_snapshot: dict[str, Any] | None = None


class CultivationBatchPreflight(BaseModel):
    selected_count: int
    ready_count: int
    blocked_count: int
    blocked_fields: list[str] = Field(default_factory=list)
    can_submit: bool
    fields: list[CultivationFieldReadiness] = Field(default_factory=list)


class CultivationChildTaskState(BaseModel):
    field_id: str
    effective_sampling_point_id: str
    registry_task_id: str
    result_id: str | None = None
    status: str
    error_message: str | None = None


class CultivationBatchState(BaseModel):
    batch_id: str
    parent_task_id: str
    farm_id: str
    season_id: str
    status: str
    selected_count: int
    ready_count: int
    blocked_count: int = 0
    can_submit: bool = True
    child_tasks: list[CultivationChildTaskState] = Field(default_factory=list)
