from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


FertilizerSourceType = Literal["manual", "imported", "algorithm_referenced", "expert_reviewed"]
FollowedRecommendation = Literal["yes", "partial", "no", "unknown"]


class FertilizerApplicationRecordCreate(BaseModel):
    farm_id: str = Field(..., min_length=1)
    field_id: str = Field(..., min_length=1)
    season_id: Optional[str] = None
    crop: str = "rice"
    crop_stage: Optional[str] = None
    application_date: date
    fertilizer_stage: str = Field(..., min_length=1)
    title: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = None
    fertilizer_name: str = Field(..., min_length=1, max_length=200)
    fertilizer_type: Optional[str] = None
    nutrient_type: Optional[str] = None
    application_method: Optional[str] = None
    amount_value: Optional[float] = Field(None, ge=0)
    amount_unit: Optional[str] = None
    area_applied_mu: Optional[float] = Field(None, ge=0)
    total_amount: Optional[float] = Field(None, ge=0)
    operator_name: Optional[str] = None
    weather_condition: Optional[str] = None
    field_condition: Optional[str] = None
    notes: Optional[str] = None
    related_algorithm_task_id: Optional[str] = None
    related_result_id: Optional[str] = None
    related_operation_id: Optional[str] = None
    followed_recommendation: FollowedRecommendation = "unknown"
    deviation_reason: Optional[str] = None
    source_type: FertilizerSourceType = "manual"
    confidence_level: str = "medium"
    review_status: str = "draft"


class FertilizerApplicationRecordUpdate(BaseModel):
    season_id: Optional[str] = None
    crop: Optional[str] = None
    crop_stage: Optional[str] = None
    application_date: Optional[date] = None
    fertilizer_stage: Optional[str] = None
    title: Optional[str] = Field(None, max_length=200)
    description: Optional[str] = None
    fertilizer_name: Optional[str] = Field(None, min_length=1, max_length=200)
    fertilizer_type: Optional[str] = None
    nutrient_type: Optional[str] = None
    application_method: Optional[str] = None
    amount_value: Optional[float] = Field(None, ge=0)
    amount_unit: Optional[str] = None
    area_applied_mu: Optional[float] = Field(None, ge=0)
    total_amount: Optional[float] = Field(None, ge=0)
    operator_name: Optional[str] = None
    weather_condition: Optional[str] = None
    field_condition: Optional[str] = None
    notes: Optional[str] = None
    related_algorithm_task_id: Optional[str] = None
    related_result_id: Optional[str] = None
    related_operation_id: Optional[str] = None
    followed_recommendation: Optional[FollowedRecommendation] = None
    deviation_reason: Optional[str] = None
    source_type: Optional[FertilizerSourceType] = None
    confidence_level: Optional[str] = None
    review_status: Optional[str] = None


class FertilizerApplicationRecordOut(BaseModel):
    fertilizer_record_id: str
    org_id: str
    farm_id: str
    field_id: str
    season_id: Optional[str] = None
    crop: str
    crop_stage: Optional[str] = None
    application_date: date
    fertilizer_stage: str
    title: Optional[str] = None
    description: Optional[str] = None
    fertilizer_name: str
    fertilizer_type: Optional[str] = None
    nutrient_type: Optional[str] = None
    application_method: Optional[str] = None
    amount_value: Optional[float] = None
    amount_unit: Optional[str] = None
    area_applied_mu: Optional[float] = None
    total_amount: Optional[float] = None
    operator_name: Optional[str] = None
    weather_condition: Optional[str] = None
    field_condition: Optional[str] = None
    notes: Optional[str] = None
    related_algorithm_task_id: Optional[str] = None
    related_result_id: Optional[str] = None
    related_operation_id: Optional[str] = None
    followed_recommendation: str
    deviation_reason: Optional[str] = None
    source_type: str
    confidence_level: str
    review_status: str
    created_by: str
    created_at: str
    updated_by: Optional[str] = None
    updated_at: str
    deleted_at: Optional[str] = None


class FertilizerApplicationRecordListResponse(BaseModel):
    items: list[FertilizerApplicationRecordOut]
    total: int
    limit: int
    offset: int
