from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


WebEvidenceScope = Literal["agriculture", "policy", "market", "weather", "general"]
WebEvidenceFreshness = Literal["recent", "any"]
WebEvidenceCredibility = Literal["official", "academic", "media", "unknown"]
WEB_REFERENCE_BOUNDARY = "web_reference_only"


class WebEvidenceSearchRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=300)
    scope: WebEvidenceScope = "general"
    max_results: int = Field(default=5, ge=1, le=10)
    freshness: WebEvidenceFreshness = "any"
    user_confirmed: bool = False


class WebEvidenceResult(BaseModel):
    title: str
    url: str
    source_name: str
    published_at: str | None = None
    snippet: str
    credibility: WebEvidenceCredibility = "unknown"
    used_for_answer: bool = False


class WebEvidenceSearchResponse(BaseModel):
    query: str
    provider: str
    results: list[WebEvidenceResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    source_boundary: Literal["web_reference_only"] = WEB_REFERENCE_BOUNDARY
