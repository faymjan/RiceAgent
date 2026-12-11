from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


class SoilMetricSummary(BaseModel):
    min: Optional[float] = None
    mean: Optional[float] = None
    median: Optional[float] = None
    max: Optional[float] = None
    unit: str = ""


class SoilSummaryResponse(BaseModel):
    farm_id: str
    field_id: Optional[str] = None
    sample_count: int = 0
    matched_count: int = 0
    unmatched_count: int = 0
    ambiguous_count: int = 0
    lon_min: Optional[float] = None
    lon_max: Optional[float] = None
    lat_min: Optional[float] = None
    lat_max: Optional[float] = None
    metrics_summary: dict[str, SoilMetricSummary] = Field(default_factory=dict)


class SoilFarmOption(BaseModel):
    farm_id: str
    farm_name: str
    sample_count: int = 0


class SoilSamplePointResponse(BaseModel):
    id: str
    sample_id: str
    farm_id: str
    field_id: Optional[str] = None
    season_id: Optional[str] = None
    sampled_at: Optional[date] = None
    sample_code: str
    match_status: Literal["matched", "unmatched", "ambiguous"]
    match_note: Optional[str] = None
    raw_code: Optional[str] = None
    admin_code_sample_id: Optional[str] = None
    lon: float
    lat: float
    ph: Optional[float] = None
    organic_matter_g_kg: Optional[float] = None
    alkali_hydrolyzable_n_mg_kg: Optional[float] = None
    available_k_mg_kg: Optional[float] = None
    available_p_mg_kg: Optional[float] = None
    organic_matter: Optional[float] = None
    available_n: Optional[float] = None
    available_p: Optional[float] = None
    available_k: Optional[float] = None
    total_n_g_kg: Optional[float] = None
    total_k_g_kg: Optional[float] = None
    total_p_g_kg: Optional[float] = None
    source_file: Optional[str] = None
    confidence_level: str = "medium"
    need_manual_review: bool = False


class SoilSamplePointListResponse(BaseModel):
    items: list[SoilSamplePointResponse]
    total: int
    limit: int
    offset: int
    sort: Literal["sample_code", "sampled_at_asc", "sampled_at_desc"] = "sample_code"
