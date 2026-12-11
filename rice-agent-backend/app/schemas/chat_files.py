from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


SOURCE_BOUNDARY = "session_upload_only"


class ChatFileTablePreview(BaseModel):
    columns: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    row_count: int = 0


class ChatFilePublic(BaseModel):
    file_id: str
    filename: str
    content_type: str | None = None
    extension: str
    size_bytes: int
    uploaded_at: str
    source_boundary: Literal["session_upload_only"] = SOURCE_BOUNDARY
    can_be_used_for_formal_prescription: bool = False
    text_preview: str = ""
    table_preview: ChatFileTablePreview | None = None
    summary: str = ""
    warnings: list[str] = Field(default_factory=list)


class ChatFileAnalyzeResponse(ChatFilePublic):
    analysis_status: Literal["available", "limited", "not_found"] = "available"


class ChatFileContextItem(BaseModel):
    file_id: str
    filename: str
    extension: str
    source_boundary: Literal["session_upload_only"] = SOURCE_BOUNDARY
    can_be_used_for_formal_prescription: bool = False
    text_preview: str = ""
    table_preview: ChatFileTablePreview | None = None
    summary: str = ""
    warnings: list[str] = Field(default_factory=list)


class ChatFileContext(BaseModel):
    files: list[ChatFileContextItem] = Field(default_factory=list)
    missing_file_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_boundary: Literal["session_upload_only"] = SOURCE_BOUNDARY
    can_be_used_for_formal_prescription: bool = False


class ChatFileUploadError(BaseModel):
    detail: str
    max_size_bytes: int | None = None
    allowed_extensions: list[str] | None = None


def public_to_context_item(file_record: ChatFilePublic) -> ChatFileContextItem:
    return ChatFileContextItem(**file_record.model_dump())
