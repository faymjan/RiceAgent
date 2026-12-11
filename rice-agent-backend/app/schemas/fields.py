from __future__ import annotations

from typing import Optional

from pydantic import BaseModel

from app.schemas.soil import SoilSummaryResponse


class FieldListItem(BaseModel):
    id: str
    farm_id: str
    field_code: Optional[str] = None
    name: str
    area_mu: Optional[float] = None
    centroid_lon: Optional[float] = None
    centroid_lat: Optional[float] = None
    has_boundary: bool = False
    need_manual_review: bool = False


class FieldListResponse(BaseModel):
    items: list[FieldListItem]
    total: int
    limit: int
    offset: int


class FieldDetailResponse(FieldListItem):
    org_id: str
    boundary_geojson: Optional[str] = None
    source_file: Optional[str] = None
    source_layer: Optional[str] = None
    soil_summary: SoilSummaryResponse
    created_at: str
    updated_at: str
