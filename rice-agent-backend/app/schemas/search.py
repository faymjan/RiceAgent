from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


CitationCapability = Literal["PAGE_LEVEL", "SOURCE_LEVEL_ONLY", "NONE"]
PageProvenanceStatus = Literal["RESOLVED", "UNAVAILABLE_LEGACY", "INVALID"]


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    topic_no: Optional[str] = None       # e.g. "T01" — filter by topic
    risk_control: bool = False            # reserved: attach risk_tags to results


class EvidenceItem(BaseModel):
    knowledge_id: str
    topic_no: str
    topic_name: str
    source_file: str
    source_title: str
    section_path: str
    content: str
    score: float
    risk_tags: list[str] = []            # reserved for rule-aware use
    document_id: str | None = None
    document_version_id: str | None = None
    chunk_id: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    citation_label: str | None = None
    document_access_reference: str | None = None
    source_id: str | None = None
    file_sha256: str | None = None
    is_ocr_text: bool = False
    knowledge_status: str | None = None
    document_version: int | None = None
    citation_resolver_reference: str | None = None
    citation_capability: CitationCapability = "NONE"
    page_provenance_status: PageProvenanceStatus = "INVALID"

    @model_validator(mode="after")
    def classify_citation_capability(self) -> "EvidenceItem":
        """Derive capability only from server-verifiable provenance fields."""

        has_any_page_field = self.page_start is not None or self.page_end is not None
        valid_page_range = (
            isinstance(self.page_start, int)
            and isinstance(self.page_end, int)
            and self.page_start >= 1
            and self.page_end >= self.page_start
        )
        has_page_identity = all(
            str(value or "").strip()
            for value in (
                self.document_id,
                self.document_version_id,
                self.chunk_id,
                self.citation_label,
                self.citation_resolver_reference,
            )
        )
        if valid_page_range and has_page_identity:
            self.citation_capability = "PAGE_LEVEL"
            self.page_provenance_status = "RESOLVED"
        elif has_any_page_field:
            self.citation_capability = "NONE"
            self.page_provenance_status = "INVALID"
        elif str(self.knowledge_id or "").strip() and str(self.source_title or "").strip():
            self.citation_capability = "SOURCE_LEVEL_ONLY"
            self.page_provenance_status = "UNAVAILABLE_LEGACY"
        else:
            self.citation_capability = "NONE"
            self.page_provenance_status = "INVALID"
        return self


class SearchResponse(BaseModel):
    request_id: str
    results: list[EvidenceItem]
    total: int
