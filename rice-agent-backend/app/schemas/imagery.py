from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


class FarmCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_name: str
    region_code: Optional[str] = None
    region_name: Optional[str] = None
    bbox: Optional[dict[str, Any]] = None
    crs: Optional[str] = None


class FarmResponse(FarmCreate):
    model_config = ConfigDict(extra="ignore")

    farm_id: str
    created_at: str
    updated_at: str


class FieldCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str
    field_name: str
    field_code: Optional[str] = None
    area_mu: Optional[float] = None
    bbox: Optional[dict[str, Any]] = None
    crs: Optional[str] = None
    soil_type: Optional[str] = None
    irrigation_type: Optional[str] = None


class FieldResponse(FieldCreate):
    model_config = ConfigDict(extra="ignore")

    field_id: str
    created_at: str
    updated_at: str


class GrowingSeasonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    farm_id: str
    field_id: str
    season_name: Optional[str] = None
    year: int
    crop: str = "rice"
    variety_name: Optional[str] = None
    sowing_date: Optional[str] = None
    transplanting_date: Optional[str] = None
    harvest_date: Optional[str] = None
    target_yield_kg_per_mu: Optional[float] = None


class GrowingSeasonResponse(GrowingSeasonCreate):
    model_config = ConfigDict(extra="ignore")

    cultivation_method: Optional[str] = None

    season_id: str
    created_at: str
    updated_at: str


class ImageryRegistryScopeBindingRequest(BaseModel):
    """Bind an already-authorized platform scope into the imagery registry."""

    model_config = ConfigDict(extra="forbid")

    farm_id: str
    field_id: str
    season_id: str


class ImageryRegistryScopeBindingResponse(BaseModel):
    farm_id: str
    field_id: str
    season_id: str
    created_farm: bool
    created_field: bool
    created_season: bool


class ImageryAssetResponse(BaseModel):
    org_id: str | None = None
    asset_id: str
    farm_id: str
    field_id: str
    season_id: str
    asset_name: str
    crop: str = "rice"
    variety_name: Optional[str] = None
    growth_stage: Optional[str] = None
    capture_date: str
    sensor_type: str = "rgb_uav"
    asset_type: str = "UNKNOWN"
    source_type: str = "UNKNOWN"
    sensor_model: str = "UNKNOWN"
    processing_level: str = "UNKNOWN"
    provenance_status: str = "UNRESOLVED"
    source_origin_status: str = "UNRESOLVED"
    modality_confirmed: bool | None = None
    scientific_validation_status: str = "LIMITED"
    multispectral_composite: bool | None = None
    usage_rights: str = "UNKNOWN"
    file_type: str = "geotiff"
    file_size: int
    file_hash: str
    storage_backend: str = "local"
    storage_path: str
    boundary_path: Optional[str] = None
    bbox: Optional[dict[str, Any]] = None
    crs: Optional[str] = None
    resolution: Optional[dict[str, Any]] = None
    band_info: Optional[dict[str, Any]] = None
    quality_status: str = "pending"
    quality_notes: Optional[str] = None
    analysis_status: str = "not_analyzed"
    duplicate_of_asset_id: Optional[str] = None
    is_duplicate: bool = False
    created_by: Optional[str] = None
    algorithm_task_id: Optional[str] = None
    result_id: Optional[str] = None
    has_algorithm_task: bool = False
    has_result: bool = False
    created_at: str
    updated_at: str


class ImageryAssetPublicResponse(BaseModel):
    asset_id: str
    farm_id: str
    field_id: str
    season_id: str
    asset_name: str
    crop: str = "rice"
    variety_name: Optional[str] = None
    growth_stage: Optional[str] = None
    capture_date: str
    sensor_type: str = "rgb_uav"
    asset_type: str = "UNKNOWN"
    source_type: str = "UNKNOWN"
    sensor_model: str = "UNKNOWN"
    processing_level: str = "UNKNOWN"
    provenance_status: str = "UNRESOLVED"
    source_origin_status: str = "UNRESOLVED"
    modality_confirmed: bool | None = None
    scientific_validation_status: str = "LIMITED"
    multispectral_composite: bool | None = None
    usage_rights: str = "UNKNOWN"
    file_type: str = "geotiff"
    file_size: int
    file_hash: str
    bbox: Optional[dict[str, Any]] = None
    crs: Optional[str] = None
    quality_status: str = "pending"
    analysis_status: str = "not_analyzed"
    duplicate_of_asset_id: Optional[str] = None
    is_duplicate: bool = False
    algorithm_task_id: Optional[str] = None
    result_id: Optional[str] = None
    has_algorithm_task: bool = False
    has_result: bool = False
    created_at: str
    updated_at: str

    @model_validator(mode="after")
    def derive_status_flags(self) -> "ImageryAssetPublicResponse":
        self.has_algorithm_task = bool(self.has_algorithm_task or self.algorithm_task_id)
        self.has_result = bool(self.has_result or self.result_id)
        return self


class ImageryAssetListResponse(BaseModel):
    assets: list[ImageryAssetPublicResponse] = Field(default_factory=list)
    total: int
