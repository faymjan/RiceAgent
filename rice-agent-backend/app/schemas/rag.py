from __future__ import annotations

from typing import Literal, Optional
from pydantic import BaseModel, Field

from app.schemas.search import CitationCapability, EvidenceItem, PageProvenanceStatus


CitationRequirement = Literal["SOURCE_LEVEL_OK", "PAGE_LEVEL_REQUIRED"]


class CitationReference(BaseModel):
    evidence_id: str
    source_title: str
    knowledge_id: str | None = None
    document_id: str | None = None
    document_version_id: str | None = None
    chunk_id: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    citation_label: str | None = None
    citation_resolver_reference: str | None = None
    citation_capability: CitationCapability = "NONE"
    page_provenance_status: PageProvenanceStatus = "INVALID"


class RagRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=20)
    topic_no: Optional[str] = None
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK"
    stream: bool = False


class RagResponse(BaseModel):
    request_id: str
    answer: str
    evidence: list[EvidenceItem]       # full evidence items, same schema as /api/search
    risk_tags: list[str]               # e.g. ["remote_sensing_not_direct_prescription"]
    topic_summary: dict[str, int]      # {topic_name: count} of evidence items
    model: str
    tokens_used: int
    truncated: bool = False
    llm_finish_reason: str | None = None
    citations: list[CitationReference] = []
    citation_status: str = "not_evaluated"
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK"
    page_aware_citation_supplement: str = "NOT_REQUIRED"
    page_level_citation_count: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    llm_attempts: int = 0
    llm_retry_count: int = 0
    provider_latency_ms: int = 0
    llm_error_type: str | None = None
    # kept for backward compat with rule-aware-answer which reads .sources
    sources: list[EvidenceItem] = []
