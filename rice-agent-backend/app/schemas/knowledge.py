from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


KnowledgeStatus = Literal["CANDIDATE", "AVAILABLE", "LIMITED", "REJECTED", "SUPERSEDED"]
IngestionStatus = Literal[
    "UPLOADED", "QUEUED", "PARSING", "CHUNKING", "INDEXING", "SUCCESS",
    "PARTIAL", "OCR_REQUIRED", "FAILED",
]


class KnowledgeDocumentPublic(BaseModel):
    document_id: str
    source_id: str | None = None
    asset_id: str | None = None
    original_file_name: str
    title: str
    document_type: str
    crop: str | None = None
    region: str | None = None
    year: int | None = None
    authors: str | None = None
    publisher_or_organization: str | None = None
    standard_number: str | None = None
    language: str
    knowledge_status: str
    ingestion_status: str
    current_version_id: str | None = None
    file_sha256: str | None = None
    page_count: int = 0
    file_size: int = 0
    mime_type: str | None = None
    parser_type: str | None = None
    parser_version: str | None = None
    ocr_status: str | None = None
    vector_index_status: str | None = None
    version_number: int | None = None
    created_at: datetime
    updated_at: datetime


class KnowledgeUploadResponse(BaseModel):
    duplicate: bool = False
    duplicate_status: str | None = None
    document: KnowledgeDocumentPublic
    ingestion_task_id: str | None = None


class KnowledgeDocumentList(BaseModel):
    total: int
    items: list[KnowledgeDocumentPublic]


class KnowledgeIngestionStatusPublic(BaseModel):
    task_id: str
    document_id: str
    document_version_id: str
    status: str
    progress_percent: int
    current_step: str
    error_code: str | None = None
    error_message: str | None = None
    warnings: list[str] = Field(default_factory=list)
    started_at: datetime | None = None
    finished_at: datetime | None = None


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=50)
    crop: str | None = None
    region: str | None = None
    document_type: str | None = None
    year: int | None = None


class KnowledgeSearchHit(BaseModel):
    document_id: str
    document_version_id: str
    chunk_id: str
    title: str
    page_start: int
    page_end: int
    snippet: str
    retrieval_score: float
    source_id: str | None = None
    file_sha256: str
    citation_label: str
    document_access_reference: str
    is_ocr_text: bool = False
    knowledge_status: str
    version_number: int
    vector_index_status: str


class KnowledgeSearchResponse(BaseModel):
    results: list[KnowledgeSearchHit]
    total: int
    retrieval_mode: str
    live_embedding_status: str


class CitationResolution(BaseModel):
    document_id: str
    document_version_id: str
    chunk_id: str
    title: str
    page_start: int
    page_end: int
    citation_label: str
    document_access_reference: str
    file_sha256: str
    version_number: int
    is_ocr_text: bool
    knowledge_status: str
    resolution_status: str = "RESOLVED"


class AgronomicRuleCreate(BaseModel):
    rule_id: str | None = None
    rule_type: str = Field(..., min_length=1, max_length=100)
    crop: str = Field(default="rice", min_length=1, max_length=80)
    region: str | None = None
    variety_or_group: str | None = None
    planting_mode: str | None = None
    growth_stage: str | None = None
    condition_expression: dict[str, Any] = Field(default_factory=dict)
    recommendation_type: str = Field(..., min_length=1, max_length=100)
    value_min: float | None = None
    value_max: float | None = None
    unit: str | None = None
    rate_basis: str | None = None
    fertilizer_product: str | None = None
    nutrient_percent: float | None = None
    prohibited_conditions: list[str] = Field(default_factory=list)
    warning_text: str | None = None
    source_document_id: str | None = None
    source_document_version_id: str | None = None
    source_page_start: int | None = Field(default=None, ge=1)
    source_page_end: int | None = Field(default=None, ge=1)
    source_chunk_ids: list[str] = Field(default_factory=list)
    effective_from: str | None = None
    effective_to: str | None = None
    extraction_model: str | None = None
    extraction_prompt_version: str | None = None

    @model_validator(mode="after")
    def validate_numeric_rule(self) -> "AgronomicRuleCreate":
        if self.value_min is not None or self.value_max is not None:
            if not self.unit or not self.rate_basis:
                raise ValueError("numeric rules require unit and rate_basis")
        if self.source_page_start and self.source_page_end and self.source_page_end < self.source_page_start:
            raise ValueError("source_page_end must be >= source_page_start")
        return self


class AgronomicRuleReview(BaseModel):
    review_status: Literal["NEEDS_REVIEW", "APPROVED", "REJECTED", "SUPERSEDED"]


class AgronomicRuleVersionPublic(BaseModel):
    rule_id: str
    rule_version_id: str
    rule_version: int
    rule_type: str
    crop: str
    region: str | None = None
    variety_or_group: str | None = None
    planting_mode: str | None = None
    growth_stage: str | None = None
    condition_expression: dict[str, Any]
    recommendation_type: str
    value_min: float | None = None
    value_max: float | None = None
    unit: str | None = None
    rate_basis: str | None = None
    fertilizer_product: str | None = None
    nutrient_percent: float | None = None
    prohibited_conditions: list[str] = Field(default_factory=list)
    warning_text: str | None = None
    source_document_id: str | None = None
    source_document_version_id: str | None = None
    source_page_start: int | None = None
    source_page_end: int | None = None
    source_chunk_ids: list[str] = Field(default_factory=list)
    review_status: str
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    effective_from: str | None = None
    effective_to: str | None = None
    extraction_model: str | None = None
    extraction_prompt_version: str | None = None
    supersedes_rule_version_id: str | None = None
    created_at: datetime


class AgronomicRuleList(BaseModel):
    total: int
    items: list[AgronomicRuleVersionPublic]
