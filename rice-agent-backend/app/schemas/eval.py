from __future__ import annotations

from typing import Optional
from pydantic import BaseModel


class EvalSummaryResponse(BaseModel):
    request_id: str
    collection: str
    total_chunks: int
    total_sources: int
    avg_retrieval_score: float
    eval_cases: int
    hit_rate_top5: float
    generated_at: str
