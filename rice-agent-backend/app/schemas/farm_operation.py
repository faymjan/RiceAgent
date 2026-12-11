from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


FarmOperationSourceType = Literal["manual", "imported", "algorithm_suggested", "expert_reviewed"]


class FarmOperationRecordCreate(BaseModel):
    farm_id: str = Field(..., min_length=1)
    field_id: str = Field(..., min_length=1)
    season_id: Optional[str] = None
    crop: str = "rice"
    crop_stage: Optional[str] = None
    operation_type: str = Field(..., min_length=1)
    operation_date: date
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    operation_method: Optional[str] = None
    materials_used: Optional[str] = None
    target_problem: Optional[str] = None
    observed_condition: Optional[str] = None
    weather_condition: Optional[str] = None
    area_affected_mu: Optional[float] = Field(None, ge=0)
    operator_name: Optional[str] = None
    attachments_summary: Optional[str] = None
    source_type: FarmOperationSourceType = "manual"
    related_algorithm_task_id: Optional[str] = None
    related_result_id: Optional[str] = None
    related_source_id: Optional[str] = None
    confidence_level: str = "unreviewed"
    review_status: str = "pending"


class FarmOperationRecordUpdate(BaseModel):
    season_id: Optional[str] = None
    crop: Optional[str] = None
    crop_stage: Optional[str] = None
    operation_type: Optional[str] = None
    operation_date: Optional[date] = None
    title: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = None
    operation_method: Optional[str] = None
    materials_used: Optional[str] = None
    target_problem: Optional[str] = None
    observed_condition: Optional[str] = None
    weather_condition: Optional[str] = None
    area_affected_mu: Optional[float] = Field(None, ge=0)
    operator_name: Optional[str] = None
    attachments_summary: Optional[str] = None
    source_type: Optional[FarmOperationSourceType] = None
    related_algorithm_task_id: Optional[str] = None
    related_result_id: Optional[str] = None
    related_source_id: Optional[str] = None
    confidence_level: Optional[str] = None
    review_status: Optional[str] = None


class FarmOperationRecordOut(BaseModel):
    operation_id: str
    org_id: str
    farm_id: str
    field_id: str
    season_id: Optional[str] = None
    crop: str
    crop_stage: Optional[str] = None
    operation_type: str
    operation_date: date
    title: str
    description: Optional[str] = None
    operation_method: Optional[str] = None
    materials_used: Optional[str] = None
    target_problem: Optional[str] = None
    observed_condition: Optional[str] = None
    weather_condition: Optional[str] = None
    area_affected_mu: Optional[float] = None
    operator_name: Optional[str] = None
    attachments_summary: Optional[str] = None
    source_type: str
    related_algorithm_task_id: Optional[str] = None
    related_result_id: Optional[str] = None
    related_source_id: Optional[str] = None
    confidence_level: str
    review_status: str
    created_by: str
    created_at: str
    updated_by: Optional[str] = None
    updated_at: str


class FarmOperationRecordListResponse(BaseModel):
    items: list[FarmOperationRecordOut]
    total: int
    limit: int
    offset: int
