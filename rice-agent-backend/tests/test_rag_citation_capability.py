from __future__ import annotations

import re
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from app.schemas.search import EvidenceItem
from app.services import rag_service


LEGACY_IDS = (
    "K_T2_005141",
    "K_T1_015210",
    "K_T1_015219",
    "K_T1_019105",
    "K_T1_014513",
)


def _legacy(knowledge_id: str = LEGACY_IDS[0]) -> EvidenceItem:
    return EvidenceItem(
        knowledge_id=knowledge_id,
        topic_no="专题二",
        topic_name="水稻生产",
        source_file="legacy/source.md",
        source_title="Legacy source",
        section_path="section",
        content="Legacy evidence text",
        score=0.9,
    )


def _page(knowledge_id: str = "kb_chunk_1", page: int = 7) -> EvidenceItem:
    return EvidenceItem(
        knowledge_id=knowledge_id,
        topic_no="PDF_KB",
        topic_name="VERSIONED_PDF_KNOWLEDGE",
        source_file="/api/knowledge/documents/kb_doc_1/file",
        source_title="Governed PDF",
        section_path=f"Governed PDF 第{page}页",
        content="Resolved page-aware evidence text",
        score=0.6,
        document_id="kb_doc_1",
        document_version_id="kb_ver_1",
        chunk_id=knowledge_id,
        page_start=page,
        page_end=page,
        citation_label=f"《Governed PDF》，第{page}页",
        citation_resolver_reference=f"/api/knowledge/citations/{knowledge_id}",
    )


def test_real_legacy_five_are_source_level_only_without_fabrication() -> None:
    evidence = [_legacy(knowledge_id) for knowledge_id in LEGACY_IDS]

    assert {item.citation_capability for item in evidence} == {"SOURCE_LEVEL_ONLY"}
    assert {item.page_provenance_status for item in evidence} == {"UNAVAILABLE_LEGACY"}
    assert all(item.document_id is None for item in evidence)
    assert all(item.page_start is None and item.page_end is None for item in evidence)


def test_caller_cannot_promote_legacy_by_claiming_page_level() -> None:
    item = _legacy().model_copy(
        update={"citation_capability": "PAGE_LEVEL", "page_provenance_status": "RESOLVED"}
    )
    reparsed = EvidenceItem.model_validate(item.model_dump())

    assert reparsed.citation_capability == "SOURCE_LEVEL_ONLY"
    assert reparsed.page_provenance_status == "UNAVAILABLE_LEGACY"


def test_partial_or_unresolved_page_metadata_is_invalid() -> None:
    item = EvidenceItem(
        **_legacy().model_dump(exclude={"page_start", "citation_capability", "page_provenance_status"}),
        page_start=3,
    )

    assert item.citation_capability == "NONE"
    assert item.page_provenance_status == "INVALID"


def test_resolved_page_aware_evidence_is_page_level() -> None:
    item = _page()

    assert item.citation_capability == "PAGE_LEVEL"
    assert item.page_provenance_status == "RESOLVED"


def test_page_required_binding_rejects_legacy_but_source_level_remains_compatible() -> None:
    rendered, references, status = rag_service.bind_model_citations("事实 [E1]", [_legacy()])
    assert "页码不可用" in rendered
    assert references[0].citation_capability == "SOURCE_LEVEL_ONLY"
    assert status == "resolved_legacy_page_unavailable"

    with pytest.raises(rag_service.CitationBindingError, match="page_level_citation_required"):
        rag_service.bind_model_citations(
            "事实 [E1]",
            [_legacy()],
            citation_requirement="PAGE_LEVEL_REQUIRED",
        )


def test_final_binding_rejects_unresolved_page_metadata() -> None:
    invalid = EvidenceItem(
        **_legacy().model_dump(exclude={"page_start", "citation_capability", "page_provenance_status"}),
        page_start=2,
    )
    with pytest.raises(rag_service.CitationBindingError, match="invalid_citation_provenance"):
        rag_service.bind_model_citations("事实 [E1]", [invalid])


def test_hybrid_page_required_reserves_page_citation_slot() -> None:
    merged = rag_service._merge_page_required_evidence(
        [_legacy(f"legacy-{index}") for index in range(5)],
        [_page()],
        3,
    )

    assert merged[0].citation_capability == "PAGE_LEVEL"
    assert sum(item.citation_capability == "PAGE_LEVEL" for item in merged) == 1


def test_supplement_runs_only_when_primary_lacks_page_evidence() -> None:
    with patch.object(rag_service, "_pdf_knowledge_evidence", return_value=[_page()]) as supplement:
        evidence, status = rag_service._retrieve_with_citation_policy(
            [_legacy()],
            question="question",
            top_k=3,
            org_id="org-a",
            citation_requirement="PAGE_LEVEL_REQUIRED",
        )
    assert supplement.call_count == 1
    assert status == "PASS"
    assert evidence[0].citation_capability == "PAGE_LEVEL"

    with patch.object(rag_service, "_pdf_knowledge_evidence") as supplement:
        evidence, status = rag_service._retrieve_with_citation_policy(
            [_page()],
            question="question",
            top_k=3,
            org_id="org-a",
            citation_requirement="PAGE_LEVEL_REQUIRED",
        )
    supplement.assert_not_called()
    assert status == "NOT_REQUIRED"
    assert evidence[0].citation_capability == "PAGE_LEVEL"


def test_supplement_accepts_only_resolver_confirmed_metadata() -> None:
    hit = SimpleNamespace(
        document_id="kb_doc_1",
        document_version_id="kb_ver_1",
        chunk_id="kb_chunk_1",
        title="Governed PDF",
        page_start=7,
        page_end=7,
        snippet="supported",
        retrieval_score=0.5,
        source_id=None,
        file_sha256="abc",
        citation_label="《Governed PDF》，第7页",
        document_access_reference="/api/knowledge/documents/kb_doc_1/file",
        is_ocr_text=False,
        knowledge_status="AVAILABLE",
        version_number=1,
    )
    fake_db = Mock()
    fake_context = Mock()
    fake_context.__enter__ = Mock(return_value=fake_db)
    fake_context.__exit__ = Mock(return_value=False)
    factory = Mock(return_value=fake_context)
    mismatched = SimpleNamespace(**{**hit.__dict__, "page_start": 8, "resolution_status": "RESOLVED"})

    with patch("app.db.session.get_session_factory", return_value=factory), patch(
        "app.services.knowledge_service.search_documents",
        return_value=SimpleNamespace(results=[hit]),
    ), patch("app.services.knowledge_service.resolve_citation", return_value=mismatched):
        assert rag_service._pdf_knowledge_evidence("question", top_k=3, org_id="org-a") == []


def test_page_required_legacy_only_fails_closed_without_llm_call() -> None:
    search_response = SimpleNamespace(results=[_legacy()])
    with patch("app.services.search_service.search", return_value=search_response), patch.object(
        rag_service, "_pdf_knowledge_evidence", return_value=[]
    ), patch.object(rag_service.llm_client, "chat") as chat:
        response = rag_service.rag_answer(
            "request-1",
            "需要页级引用",
            citation_requirement="PAGE_LEVEL_REQUIRED",
            org_id="org-a",
        )

    chat.assert_not_called()
    assert response.citation_status == "PAGE_LEVEL_EVIDENCE_UNAVAILABLE"
    assert response.page_aware_citation_supplement == "FAIL"
    assert response.page_level_citation_count == 0
    assert "PAGE_LEVEL_EVIDENCE_UNAVAILABLE" in response.answer


def test_page_required_page_aware_path_binds_real_server_locator() -> None:
    search_response = SimpleNamespace(results=[_legacy()])
    with patch("app.services.search_service.search", return_value=search_response), patch.object(
        rag_service, "_pdf_knowledge_evidence", return_value=[_page()]
    ), patch.object(rag_service.llm_client, "chat", return_value=("支持事实 [E1]", 12)):
        response = rag_service.rag_answer(
            "request-2",
            "需要页级引用",
            citation_requirement="PAGE_LEVEL_REQUIRED",
            org_id="org-a",
        )

    assert response.citation_status == "resolved"
    assert response.page_aware_citation_supplement == "PASS"
    assert response.page_level_citation_count == 1
    assert response.citations[0].document_id == "kb_doc_1"
    assert response.citations[0].page_start == 7


def test_page_required_rejects_llm_answer_without_evidence_id() -> None:
    with patch(
        "app.services.search_service.search",
        return_value=SimpleNamespace(results=[]),
    ), patch.object(rag_service, "_pdf_knowledge_evidence", return_value=[_page()]), patch.object(
        rag_service.llm_client,
        "chat",
        return_value=("未输出证据编号的回答", 9),
    ):
        response = rag_service.rag_answer(
            "request-missing-citation",
            "需要页级引用",
            citation_requirement="PAGE_LEVEL_REQUIRED",
            org_id="org-a",
        )

    assert response.citation_status == "rejected:page_level_citation_missing"
    assert response.page_level_citation_count == 0
    assert "证据引用未通过解析" in response.answer


def test_deepseek_evidence_payload_uses_only_safe_fields() -> None:
    block = rag_service._build_evidence_block([_page()])

    assert "[E1]" in block
    assert "Governed PDF" in block
    assert "Resolved page-aware evidence text" in block
    for forbidden in (
        "kb_doc_1",
        "kb_ver_1",
        "kb_chunk_1",
        "/api/knowledge",
        "file_sha256",
        "page_start",
    ):
        assert forbidden not in block


def test_deepseek_evidence_payload_excludes_private_ids_urls_and_paths() -> None:
    unsafe = _page().model_copy(
        update={
            "content": (
                r"org_id=org-secret farm_id=farm-secret field_id=field-secret "
                r"asset_id=asset-secret task_id=task-secret result_id=result-secret "
                r"C:\private\raw.tif https://internal.example/download"
            )
        }
    )
    messages = rag_service._build_messages("safe question", [unsafe], [])

    from app.llm import client as llm_client

    sanitized = llm_client.inspect_outbound_messages(messages)
    payload = " ".join(message["content"] for message in sanitized.messages)
    assert not re.search(r"(?:org|farm|field|asset|task|result)-secret", payload)
    assert r"C:\private" not in payload
    assert "internal.example/download" not in payload


def test_page_required_rule_aware_request_does_not_use_general_fast_path() -> None:
    with patch(
        "app.services.search_service.search_with_timeout",
        return_value=SimpleNamespace(results=[_legacy()]),
    ), patch.object(rag_service, "_pdf_knowledge_evidence", return_value=[]), patch.object(
        rag_service.llm_client, "chat_with_metadata"
    ) as chat:
        response = rag_service.rule_aware_answer(
            "request-3",
            "请生成一份通用水稻栽培方案并给出页级引用",
            citation_requirement="PAGE_LEVEL_REQUIRED",
            org_id="org-a",
        )

    chat.assert_not_called()
    assert response.intent_route == "rag_rule_aware"
    assert response.citation_status == "PAGE_LEVEL_EVIDENCE_UNAVAILABLE"
    assert response.citation_requirement == "PAGE_LEVEL_REQUIRED"
