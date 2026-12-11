"""Read-only evidence verification for the minimal governed Page-aware batch."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import select

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import KnowledgeChunk, KnowledgeDocument
from app.db.session import get_session_factory
from app.services import knowledge_service, rag_service
from app.core.config import settings
from app.llm import client as llm_client


LIVE_QUERY = "《Hadi 等 - 2021 - The role of phosphate solubilizing bacteria from rhizosphere of 》中“hest”与“proteoly”涉及哪一页？"
NO_EVIDENCE_QUERY = "quantum entanglement evidence outside this five document corpus"


def _structural_rag(query: str, org_id: str) -> dict[str, Any]:
    previous = rag_service.llm_client.chat
    rag_service.llm_client.chat = lambda _messages: ("答案依据 [E1]。", 0)
    try:
        response = rag_service.rag_answer(
            "minimal-page-aware-structural",
            query,
            top_k=5,
            citation_requirement="PAGE_LEVEL_REQUIRED",
            org_id=org_id,
        )
    finally:
        rag_service.llm_client.chat = previous
    return {
        "supplement": response.page_aware_citation_supplement,
        "page_level_citation_count": response.page_level_citation_count,
        "citation_status": response.citation_status,
        "citations": [item.model_dump() for item in response.citations],
        "answer": response.answer,
    }


def verify(*, batch_id: str, org_id: str, live: bool) -> dict[str, Any]:
    db = get_session_factory()()
    try:
        documents = list(
            db.scalars(
                select(KnowledgeDocument)
                .where(KnowledgeDocument.org_id == org_id, KnowledgeDocument.source_id == batch_id)
                .order_by(KnowledgeDocument.document_id)
            )
        )
        chunks = list(
            db.scalars(
                select(KnowledgeChunk)
                .where(KnowledgeChunk.document_id.in_([item.document_id for item in documents]))
                .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index)
            )
        ) if documents else []
        chunks_by_document = {
            document.document_id: [chunk for chunk in chunks if chunk.document_id == document.document_id]
            for document in documents
        }
        resolutions: list[dict[str, Any]] = []
        resolved_chunk_ids: set[str] = set()
        resolver_rejections = 0

        def _accept_first_resolvable(candidates: list[KnowledgeChunk]) -> bool:
            nonlocal resolver_rejections
            for candidate in candidates:
                if candidate.chunk_id in resolved_chunk_ids:
                    continue
                try:
                    resolution = knowledge_service.resolve_citation(
                        db, chunk_id=candidate.chunk_id, org_id=org_id
                    ).model_dump()
                except Exception:
                    # A resolver rejection remains a rejection; it is never
                    # converted into a citation or used to infer page data.
                    resolver_rejections += 1
                    continue
                resolutions.append(resolution)
                resolved_chunk_ids.add(candidate.chunk_id)
                return True
            return False

        # First obtain a real resolvable citation from every governed document.
        for document in documents:
            _accept_first_resolvable(chunks_by_document[document.document_id])
        # Then extend the structural audit to ten resolvable samples if possible.
        for chunk in chunks:
            if len(resolutions) >= 10:
                break
            _accept_first_resolvable([chunk])
    finally:
        db.close()

    page_evidence = rag_service._pdf_knowledge_evidence(LIVE_QUERY, top_k=5, org_id=org_id)
    structural = _structural_rag(LIVE_QUERY, org_id)
    no_evidence = rag_service.rag_answer(
        "minimal-page-aware-no-evidence",
        NO_EVIDENCE_QUERY,
        top_k=5,
        citation_requirement="PAGE_LEVEL_REQUIRED",
        org_id=org_id,
    )
    report: dict[str, Any] = {
        "batch_id": batch_id,
        "ready_documents": len(documents),
        "ready_document_statuses": [(item.document_id, item.knowledge_status, item.ingestion_status) for item in documents],
        "page_provenance": {
            "chunks": len(chunks),
            "valid": sum(item.page_start >= 1 and item.page_end >= item.page_start for item in chunks),
            "complete": len(chunks) == sum(item.page_start >= 1 and item.page_end >= item.page_start for item in chunks),
        },
        "resolver_sample": resolutions,
        "resolver_sample_document_count": len({item["document_id"] for item in resolutions}),
        "resolver_rejections_before_sample_completion": resolver_rejections,
        "page_evidence": [item.model_dump() for item in page_evidence],
        "structural_page_required": structural,
        "no_evidence": {
            "supplement": no_evidence.page_aware_citation_supplement,
            "citation_status": no_evidence.citation_status,
            "tokens_used": no_evidence.tokens_used,
            "answer": no_evidence.answer,
        },
    }
    if live:
        audit_events: list[dict[str, Any]] = []
        llm_client.set_call_audit_sink(audit_events.append)
        try:
            response = rag_service.rag_answer(
                "minimal-page-aware-live",
                LIVE_QUERY,
                top_k=5,
                citation_requirement="PAGE_LEVEL_REQUIRED",
                org_id=org_id,
            )
        finally:
            llm_client.set_call_audit_sink(None)
        report["deepseek_live"] = {
            "model": response.model,
            "tokens_used": response.tokens_used,
            "input_tokens": response.input_tokens,
            "output_tokens": response.output_tokens,
            "provider_latency_ms": response.provider_latency_ms,
            "llm_error_type": response.llm_error_type,
            "supplement": response.page_aware_citation_supplement,
            "page_level_citation_count": response.page_level_citation_count,
            "citation_status": response.citation_status,
            "citations": [item.model_dump() for item in response.citations],
            "answer": response.answer,
            "outbound_audit": audit_events,
        }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--org-id", default="org_demo")
    parser.add_argument("--live", action="store_true")
    parser.add_argument(
        "--disable-configured-proxy",
        action="store_true",
        help="Clear proxy configuration in this process only; never edits .env.",
    )
    args = parser.parse_args()
    if args.disable_configured_proxy:
        settings.http_proxy = ""
        settings.https_proxy = ""
        settings.all_proxy = ""
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
            os.environ.pop(name, None)
    print(json.dumps(verify(batch_id=args.batch_id, org_id=args.org_id, live=args.live), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
