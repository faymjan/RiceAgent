from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


ChatFileImportDraftTargetType = Literal[
    "auto",
    "fertilizer_record",
    "farm_operation_record",
    "soil_sample_record",
    "yield_record",
    "unknown",
]
ChatFileImportDraftStatus = Literal["draft", "needs_review", "confirmed_written"]
ChatFileImportConfirmStatus = Literal["confirmed_written"]


class ChatFileImportDraftRequest(BaseModel):
    target_type: ChatFileImportDraftTargetType = "auto"
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None


class ChatFileImportDraftResponse(BaseModel):
    draft_id: str
    file_id: str
    target_type: ChatFileImportDraftTargetType
    confidence: float = Field(ge=0.0, le=1.0)
    status: ChatFileImportDraftStatus = "needs_review"
    detected_columns: list[str] = Field(default_factory=list)
    field_mapping: dict[str, str] = Field(default_factory=dict)
    preview_rows: list[dict[str, str]] = Field(default_factory=list)
    missing_required_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    can_write_business_record: bool = False
    requires_user_confirmation: bool = True
    source_boundary: Literal["session_upload_only"] = "session_upload_only"


class ChatFileImportDraftConfirmRequest(BaseModel):
    farm_id: str = Field(..., min_length=1)
    field_id: str = Field(..., min_length=1)
    season_id: str = Field(..., min_length=1)
    rows: list[dict[str, str]] = Field(default_factory=list)
    confirm_write: bool


class ChatFileImportDraftConfirmRowResult(BaseModel):
    row_index: int
    status: Literal["created", "failed", "skipped"]
    created_record_id: str | None = None
    error: str | None = None


class ChatFileImportDraftConfirmResponse(BaseModel):
    draft_id: str
    target_type: ChatFileImportDraftTargetType
    status: ChatFileImportConfirmStatus = "confirmed_written"
    created_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    created_record_ids: list[str] = Field(default_factory=list)
    row_results: list[ChatFileImportDraftConfirmRowResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_boundary: Literal["session_upload_only"] = "session_upload_only"
