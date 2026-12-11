"""Eval service — placeholder for v0.1."""

from __future__ import annotations

from datetime import datetime, timezone

from app.adapters import milvus_client
from app.core.config import settings
from app.schemas.eval import EvalSummaryResponse


def eval_summary(
    request_id: str,
    collection: str | None = None,
) -> EvalSummaryResponse:
    col = collection or settings.milvus_collection

    # TODO v0.2: query real stats from Milvus and eval result files
    total_chunks = 0
    try:
        client = milvus_client._get_client()
        stats = client.get_collection_stats(col)
        total_chunks = int(stats.get("row_count", 0))
    except Exception:
        pass

    return EvalSummaryResponse(
        request_id=request_id,
        collection=col,
        total_chunks=total_chunks,
        total_sources=0,
        avg_retrieval_score=0.0,
        eval_cases=0,
        hit_rate_top5=0.0,
        generated_at=datetime.now(timezone.utc).isoformat(),
    )
