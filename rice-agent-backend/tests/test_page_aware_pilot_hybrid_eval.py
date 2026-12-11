from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from app.schemas.search import EvidenceItem
from app.services import knowledge_service, search_service
from scripts import page_aware_pilot_hybrid_eval as hybrid_eval
from scripts.page_aware_pilot_hybrid_eval import (
    QueryCase,
    build_legacy_source_sha_index,
    evaluate_queries,
    legacy_hits_to_evidence,
    normalize_legacy_source,
    offline_legacy_environment,
    page_aware_hits_to_evidence,
)


SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64


def _trace(source_file: str, sha256: str, status: str = "EXACT_ORIGINAL_FILENAME") -> dict[str, str]:
    return {
        "source_file": source_file,
        "matched_pdf_sha256": sha256,
        "source_mapping_status": status,
    }


def _page_hit(
    *,
    chunk_id: str,
    sha256: str,
    page: int,
    score: float,
    title: str = "水稻文献",
) -> SimpleNamespace:
    return SimpleNamespace(
        chunk_id=chunk_id,
        document_id=f"document-{sha256[0]}",
        document_version_id=f"version-{sha256[0]}",
        title=title,
        page_start=page,
        page_end=page,
        snippet="用于测试的真实页面证据片段",
        retrieval_score=score,
        source_id=None,
        file_sha256=sha256,
        citation_label=f"《{title}》，第{page}页",
        document_access_reference=f"/api/knowledge/documents/{sha256[0]}/file",
        is_ocr_text=False,
        knowledge_status="AVAILABLE",
        version_number=1,
    )


def _legacy_hit(*, knowledge_id: str, source_file: str, score: float) -> EvidenceItem:
    return EvidenceItem(
        knowledge_id=knowledge_id,
        topic_no="专题一",
        topic_name="水稻基础科学与遗传育种",
        source_file=source_file,
        source_title="水稻文献",
        section_path="摘要",
        content="Legacy evidence",
        score=score,
    )


def test_strict_source_index_normalizes_only_complete_exact_keys() -> None:
    rows = [
        _trace("专题一／目录/A.md", SHA_A),
        _trace("专题一\\目录\\A.md", SHA_A),
        _trace("专题二\\B.md", SHA_B),
        _trace("专题二/B.md", SHA_C),
        _trace("专题三\\ignored.md", SHA_C, "NO_PHYSICAL_PDF_MATCH"),
        _trace("专题四\\invalid.md", "not-a-sha"),
    ]

    index = build_legacy_source_sha_index(rows)

    assert normalize_legacy_source(".\\专题一/目录/A.md") == normalize_legacy_source("专题一\\目录\\A.md")
    assert index.resolve("专题一\\目录\\A.md") == (SHA_A, "EXACT_NORMALIZED_SOURCE_FILE")
    assert index.resolve("专题二\\B.md") == (None, "LEGACY_SOURCE_AMBIGUOUS")
    assert index.resolve("B.md") == (None, "LEGACY_SOURCE_UNMAPPED")
    assert index.resolve("") == (None, "LEGACY_SOURCE_EMPTY")
    assert index.rejected_row_count == 2
    assert hybrid_eval._safe_source_reference("专题一/relative.md") == "专题一\\relative.md"
    assert hybrid_eval._safe_source_reference("\\private\\rooted.md") is None
    assert hybrid_eval._safe_source_reference("C:drive-relative.md") is None


def test_evidence_converters_preserve_page_and_legacy_provenance() -> None:
    page = _page_hit(chunk_id="page-chunk", sha256=SHA_A, page=7, score=0.75)
    legacy = _legacy_hit(knowledge_id="legacy-1", source_file="专题一\\A.md", score=0.8)

    page_evidence = page_aware_hits_to_evidence(SimpleNamespace(results=[page]))
    legacy_evidence = legacy_hits_to_evidence(SimpleNamespace(results=[legacy]))

    assert page_evidence[0].topic_no == "PDF_KB"
    assert page_evidence[0].file_sha256 == SHA_A
    assert page_evidence[0].page_start == 7
    assert page_evidence[0].citation_capability == "PAGE_LEVEL"
    assert page_evidence[0].citation_resolver_reference.endswith("/page-chunk")
    assert page_evidence[0].chunk_id == "page-chunk"
    assert legacy_evidence == [legacy]


def test_offline_environment_is_process_local_and_restored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HF_HUB_OFFLINE", "prior")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:8080")
    monkeypatch.delenv("TOKENIZERS_PARALLELISM", raising=False)

    with offline_legacy_environment("C:/models/bge"):
        assert os.environ["HF_HUB_OFFLINE"] == "1"
        assert os.environ["TRANSFORMERS_OFFLINE"] == "1"
        assert os.environ["RAG_MODEL_LOCAL_ONLY"] == "true"
        assert os.environ["RAG_MODEL_LOCAL_PATH"].endswith("models\\bge") or os.environ[
            "RAG_MODEL_LOCAL_PATH"
        ].endswith("models/bge")
        assert os.environ["TOKENIZERS_PARALLELISM"] == "false"
        assert "HTTP_PROXY" not in os.environ
        assert os.environ["NO_PROXY"] == "127.0.0.1,localhost"

    assert os.environ["HF_HUB_OFFLINE"] == "prior"
    assert os.environ["HTTP_PROXY"] == "http://proxy.invalid:8080"
    assert "TOKENIZERS_PARALLELISM" not in os.environ

    monkeypatch.delenv("RAG_MODEL_LOCAL_ONLY", raising=False)
    monkeypatch.delenv("RAG_MODEL_LOCAL_PATH", raising=False)
    with offline_legacy_environment():
        assert "RAG_MODEL_LOCAL_ONLY" not in os.environ
        assert "RAG_MODEL_LOCAL_PATH" not in os.environ


def test_evaluate_queries_uses_real_service_boundaries_and_scores_metrics(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cases = [
        QueryCase(case_id="q-a", query="A 文献问题", gold_sha256=SHA_A, gold_page=2),
        QueryCase(case_id="q-b", query="B 文献问题", gold_sha256=SHA_B, gold_page=5),
    ]
    page_responses = {
        "A 文献问题": [
            _page_hit(chunk_id="pa-a", sha256=SHA_A, page=2, score=0.90),
        ],
        "B 文献问题": [
            _page_hit(chunk_id="pa-b-wrong-page", sha256=SHA_B, page=4, score=0.90),
            _page_hit(chunk_id="pa-b-gold-page", sha256=SHA_B, page=5, score=0.80),
        ],
    }
    legacy_responses = {
        "A 文献问题": [
            _legacy_hit(knowledge_id="legacy-a", source_file="专题一\\A.md", score=0.80),
        ],
        "B 文献问题": [
            _legacy_hit(knowledge_id="legacy-wrong", source_file="专题一\\C.md", score=0.95),
            _legacy_hit(knowledge_id="legacy-b", source_file="专题一\\B.md", score=0.85),
        ],
    }

    def fake_page_search(db, *, org_id, request):
        assert db == "isolated-db"
        assert org_id == "pilot-org"
        return SimpleNamespace(results=page_responses[request.query])

    def fake_legacy_search(*, request_id, query, top_k):
        assert request_id.startswith("page-aware-pilot-")
        assert top_k == 5
        return SimpleNamespace(results=legacy_responses[query])

    monkeypatch.setattr(knowledge_service, "search_documents", fake_page_search)
    monkeypatch.setattr(search_service, "search", fake_legacy_search)

    result = evaluate_queries(
        "isolated-db",
        "pilot-org",
        cases,
        [
            _trace("专题一\\A.md", SHA_A),
            _trace("专题一\\B.md", SHA_B),
            _trace("专题一\\C.md", SHA_C),
        ],
    )

    assert result["status"] == "PASS"
    assert result["page_aware"]["metrics"]["document"]["recall_at"] == {
        "1": 1.0,
        "3": 1.0,
        "5": 1.0,
    }
    assert result["page_aware"]["metrics"]["page"]["hit_at"] == {
        "1": 0.5,
        "3": 1.0,
        "5": 1.0,
    }
    assert result["page_aware"]["metrics"]["page"]["mrr"] == pytest.approx(0.75)
    assert result["legacy"]["metrics"]["document"]["recall_at"]["1"] == 0.5
    assert result["legacy"]["metrics"]["document"]["mrr"] == pytest.approx(0.75)
    assert result["legacy"]["metrics"]["page"]["mrr"] is None
    assert result["hybrid"]["metrics"]["document"]["recall_at"]["1"] == 1.0
    assert result["hybrid"]["metrics"]["page"]["hit_at"] == {
        "1": 0.5,
        "3": 1.0,
        "5": 1.0,
    }
    assert result["hybrid"]["metrics"]["page"]["mrr"] == pytest.approx(2 / 3)
    assert result["hybrid"]["source_distribution"]["rank_one_count"] == {"PAGE_AWARE": 2}
    assert result["hybrid"]["merge_policy"] == "RECIPROCAL_RANK_FUSION_BY_RETRIEVER_RANK"
    assert result["hybrid"]["tie_break_policy"] == "CITATION_CAPABLE_THEN_FIRST_SEEN"
    assert result["hybrid"]["merge_latency_ms"]["count"] == 2
    assert result["hybrid"]["end_to_end_retrieval_latency_ms"]["count"] == 2
    assert result["hybrid"]["end_to_end_retrieval_latency_ms"]["mean"] >= result["hybrid"][
        "merge_latency_ms"
    ]["mean"]
    assert result["hybrid"]["merge_loss_count"] == 0
    assert result["legacy"]["calls_attempted"] == 2


def test_legacy_failure_blocks_legacy_and_hybrid_but_page_aware_continues(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cases = [
        QueryCase(case_id="q-a", query="A", gold_sha256=SHA_A, gold_page=2),
        QueryCase(case_id="q-b", query="B", gold_sha256=SHA_B, gold_page=3),
    ]
    page_calls: list[str] = []
    legacy_calls: list[str] = []

    def fake_page_search(db, *, org_id, request):
        page_calls.append(request.query)
        sha, page = (SHA_A, 2) if request.query == "A" else (SHA_B, 3)
        return SimpleNamespace(
            results=[_page_hit(chunk_id=f"page-{request.query}", sha256=sha, page=page, score=0.9)]
        )

    def unavailable_legacy(*, request_id, query, top_k):
        legacy_calls.append(query)
        raise TimeoutError("local Milvus unavailable")

    monkeypatch.setattr(knowledge_service, "search_documents", fake_page_search)
    monkeypatch.setattr(search_service, "search", unavailable_legacy)

    result = evaluate_queries("isolated-db", "pilot-org", cases, [])

    assert page_calls == ["A", "B"]
    assert legacy_calls == ["A"]
    assert result["status"] == "PARTIAL"
    assert result["page_aware"]["status"] == "PASS"
    assert result["page_aware"]["metrics"]["page"]["hit_at"]["1"] == 1.0
    assert result["legacy"]["status"] == "BLOCKED"
    assert result["legacy"]["metrics"] is None
    assert result["legacy"]["block"] == {"case_id": "q-a", "error_type": "TimeoutError"}
    assert result["legacy"]["calls_attempted"] == 1
    assert result["hybrid"]["status"] == "BLOCKED_LEGACY_UNAVAILABLE"
    assert result["hybrid"]["metrics"] is None
    assert "LEGACY_RETRIEVAL_ERROR" in result["cases"][0]["failure_codes"]
    assert "LEGACY_SKIPPED_AFTER_BLOCK" in result["cases"][1]["failure_codes"]


def test_top_k_must_cover_all_reported_cutoffs() -> None:
    case = QueryCase(case_id="q", query="query", gold_sha256=SHA_A, gold_page=1)
    with pytest.raises(ValueError, match="between 5 and 20"):
        evaluate_queries(object(), "org", [case], [], top_k=3, enable_legacy=False)
