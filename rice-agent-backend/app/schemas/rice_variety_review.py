from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class RiceVarietyReviewScope(str, Enum):
    VARIETY_IDENTITY = "VARIETY_IDENTITY"
    VARIETY_ALIAS = "VARIETY_ALIAS"
    APPROVAL_METADATA = "APPROVAL_METADATA"
    DESCRIPTIVE_CHARACTERISTICS = "DESCRIPTIVE_CHARACTERISTICS"
    AGRONOMIC_NUMERIC_QUERY = "AGRONOMIC_NUMERIC_QUERY"
    CULTIVATION_ALGORITHM_DEFAULT = "CULTIVATION_ALGORITHM_DEFAULT"
    CONFLICT_RULE_INPUT = "CONFLICT_RULE_INPUT"


class RiceVarietyReviewDecisionValue(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    NEEDS_MORE_EVIDENCE = "NEEDS_MORE_EVIDENCE"
    SUPERSEDED = "SUPERSEDED"


class RiceVarietyEvidenceStatus(str, Enum):
    NO_EVIDENCE = "NO_EVIDENCE"
    EXCEL_ONLY = "EXCEL_ONLY"
    DOCUMENT_LINKED = "DOCUMENT_LINKED"
    PAGE_VERIFIED = "PAGE_VERIFIED"
    EXPERT_CONFIRMED = "EXPERT_CONFIRMED"


class RiceVarietyReviewDecisionCreate(BaseModel):
    target_entity_type: str = Field(min_length=1, max_length=80)
    target_entity_id: str = Field(min_length=1, max_length=128)
    review_scope: RiceVarietyReviewScope
    decision: RiceVarietyReviewDecisionValue
    review_batch_id: str | None = None
    review_comment: str | None = None
    evidence_status: RiceVarietyEvidenceStatus = RiceVarietyEvidenceStatus.NO_EVIDENCE
    source_raw_row_ids: list[str] = Field(default_factory=list)
    source_document_id: str | None = None
    source_document_version_id: str | None = None
    source_page_start: int | None = Field(default=None, ge=1)
    source_page_end: int | None = Field(default=None, ge=1)
    source_chunk_ids: list[str] = Field(default_factory=list)
    file_sha256: str | None = None
    citation_label: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    original_value: dict[str, Any] = Field(default_factory=dict)
    revised_value: dict[str, Any] = Field(default_factory=dict)
    revised_unit: str | None = None
    review_metadata: dict[str, Any] = Field(default_factory=dict)
    actor_type: str = "HUMAN"
    is_engineering_fixture: bool = False
    engineering_fixture_markers: list[str] = Field(default_factory=list)


class RiceVarietyReviewDecisionPublic(BaseModel):
    review_decision_id: str
    variety_id: str
    target_entity_type: str
    target_entity_id: str
    review_scope: str
    decision: str
    reviewer_id: str
    reviewed_at: datetime
    review_comment: str | None = None
    evidence_status: str
    evidence_link_id: str | None = None
    supersedes_review_decision_id: str | None = None
    is_engineering_fixture: bool = False

