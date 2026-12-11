from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from app.core.config import settings
from app.llm import client as llm_client
from app.schemas.agricultural_routing import (
    AgriculturalRoutingRequest,
    AlgorithmEligibilityDecision,
    PlannerAuditMetadata,
)
from app.schemas.search import EvidenceItem
from app.services import agricultural_tool_routing_service as routing
from app.services.rag_service import (
    CitationBindingError,
    _build_evidence_block,
    bind_model_citations,
)
from app.services.auth_context_service import CurrentUserContext


def _provider_response(content: str = '{"status":"ok"}') -> SimpleNamespace:
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content=content),
                finish_reason="stop",
                stop_reason=None,
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=11,
            completion_tokens=7,
            total_tokens=18,
        ),
    )


def _configure_client(monkeypatch) -> None:
    monkeypatch.setattr(settings, "openai_api_key", "test-provider-secret-123456")
    monkeypatch.setattr(settings, "openai_base_url", "https://provider.invalid/v1")
    monkeypatch.setattr(settings, "llm_max_retries", 2)
    monkeypatch.setattr(settings, "llm_retry_backoff_seconds", 0)
    monkeypatch.setattr(settings, "llm_timeout_seconds", 3)


def _evidence(index: int, page: int | None) -> EvidenceItem:
    return EvidenceItem(
        knowledge_id=f"knowledge-{index}",
        topic_no="PDF_KB",
        topic_name="VERSIONED_PDF_KNOWLEDGE",
        source_file=r"C:\private\source.pdf",
        source_title=f"Document {index}",
        section_path=f"section-{index}",
        content=f"Grounded evidence {index}",
        score=1.0,
        document_id=f"document-{index}",
        document_version_id=f"version-{index}",
        chunk_id=f"chunk-{index}",
        page_start=page,
        page_end=page,
        citation_label=f"Document {index} 第{page}页" if page else None,
        citation_resolver_reference=(
            f"/api/knowledge/citations/chunk-{index}" if page else None
        ),
    )


def test_outbound_payload_redacts_secrets_dsns_headers_and_local_paths(monkeypatch):
    _configure_client(monkeypatch)
    raw = (
        r"Authorization: Bearer bearer-secret password=hunter2 "
        r"postgresql://dbuser:dbpass@db.internal/rice "
        r"C:\private\field\raw.tif .runtime/private/source.tif "
        "test-provider-secret-123456"
    )
    inspection = llm_client.inspect_outbound_messages(
        [{"role": "user", "content": raw}]
    )
    serialized = str(inspection.messages)
    for forbidden in (
        "bearer-secret",
        "hunter2",
        "dbpass",
        r"C:\private",
        ".runtime/private",
        "test-provider-secret-123456",
    ):
        assert forbidden not in serialized
    assert inspection.sensitive_data_present_after_sanitization is False
    assert inspection.redaction_counts


def test_configured_provider_proxy_never_captures_loopback_services(monkeypatch):
    monkeypatch.setattr(settings, "http_proxy", "http://proxy.invalid:7890")
    monkeypatch.setattr(settings, "https_proxy", "http://proxy.invalid:7890")
    monkeypatch.setattr(settings, "all_proxy", "")
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)

    llm_client._apply_proxy()

    assert os.environ["HTTP_PROXY"] == "http://proxy.invalid:7890"
    bypass = set(os.environ["NO_PROXY"].split(","))
    assert {"localhost", "127.0.0.1", "0.0.0.0", "::1"} <= bypass


def test_provider_retry_is_bounded_and_metadata_is_returned(monkeypatch):
    _configure_client(monkeypatch)

    class RateLimitFailure(Exception):
        status_code = 429

    create = Mock(side_effect=[RateLimitFailure("do-not-log-body"), _provider_response()])
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    with patch("openai.OpenAI", return_value=fake_client):
        result = llm_client.chat_with_metadata(
            [{"role": "user", "content": "return a small JSON object"}],
            temperature=0,
            max_tokens=50,
        )
    assert result.content == '{"status":"ok"}'
    assert result.attempts == 2
    assert result.retry_count == 1
    assert result.input_tokens == 11
    assert result.output_tokens == 7
    assert create.call_count == 2


def test_provider_auth_failure_is_not_retried(monkeypatch):
    _configure_client(monkeypatch)

    class AuthenticationFailure(Exception):
        status_code = 401

    create = Mock(side_effect=AuthenticationFailure("credential detail"))
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    with patch("openai.OpenAI", return_value=fake_client), pytest.raises(
        llm_client.LLMRequestError
    ) as captured:
        llm_client.chat_with_metadata([{"role": "user", "content": "ping"}])
    assert captured.value.error_type == "provider_auth"
    assert captured.value.attempts == 1
    assert create.call_count == 1
    assert "credential detail" not in str(captured.value)


def test_empty_provider_response_fails_closed(monkeypatch):
    _configure_client(monkeypatch)
    create = Mock(side_effect=[_provider_response("")] * 3)
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    with patch("openai.OpenAI", return_value=fake_client), pytest.raises(
        llm_client.LLMRequestError
    ) as captured:
        llm_client.chat_with_metadata([{"role": "user", "content": "ping"}])
    assert captured.value.error_type == "empty_response"
    assert captured.value.status_code == 200
    assert captured.value.attempts == 3
    assert create.call_count == 3


def test_evidence_prompt_excludes_paths_internal_ids_and_page_locators():
    block = _build_evidence_block([_evidence(1, 4)])
    assert "[E1]" in block
    assert "Grounded evidence 1" in block
    assert "Document 1" in block
    assert r"C:\private" not in block
    assert "chunk-1" not in block
    assert "version-1" not in block
    assert "第4页" not in block


def test_server_resolves_stable_evidence_id_to_document_and_page():
    answer, citations, status = bind_model_citations(
        "关键结论由证据支持 [E1]。",
        [_evidence(1, 4), _evidence(2, 9)],
    )
    assert status == "resolved"
    assert "【E1｜Document 1｜第4页】" in answer
    assert citations[0].chunk_id == "chunk-1"
    assert citations[0].page_start == 4


@pytest.mark.parametrize(
    "answer,error",
    [
        ("模型自行声称在第4页。 [E1]", "model_authored_page_locator"),
        ("模型引用不存在编号 [E3]。", "unresolvable_evidence_id"),
    ],
)
def test_model_cannot_invent_unresolvable_citation(answer, error):
    with pytest.raises(CitationBindingError, match=error):
        bind_model_citations(answer, [_evidence(1, 4), _evidence(2, 9)])


def test_routing_outbound_payload_omits_unscoped_context_records():
    request = AgriculturalRoutingRequest(
        user_query="请制定栽培方案",
        user_id="user-scoped",
        org_id="org-scoped",
        planner_mode="LLM_IF_CONFIGURED",
        context_snapshot={
            "all_users": [{"user_id": "user-other", "password": "not-a-real-secret"}],
            "all_orgs": [{"org_id": "org-other"}],
        },
    )
    decisions = [
        AlgorithmEligibilityDecision(
            algorithm_key="cultivation",
            registered=True,
            enabled_for_real_tasks=True,
            integration_status="REGISTERED",
            availability_status="AVAILABLE",
            permission_allowed=True,
            required_inputs_present=False,
            asset_compatible=True,
            external_dependency_ready=True,
            eligible=False,
            reason_codes=["INPUT_INCOMPLETE"],
        )
    ]
    messages = routing._planner_messages(
        request,
        "CULTIVATION_PLAN",
        [],
        decisions,
    )
    serialized = str(messages)
    assert "user-other" not in serialized
    assert "org-other" not in serialized
    assert "not-a-real-secret" not in serialized


def test_routing_prompt_discloses_exact_deterministic_contract():
    request = AgriculturalRoutingRequest(
        user_query="请预测生育期",
        user_id="user-scoped",
        org_id="org-scoped",
        asset_ids=[],
        requested_task_type="PHENOLOGY_PREDICTION",
    )
    decision = AlgorithmEligibilityDecision(
        algorithm_key="phenology",
        registered=True,
        enabled_for_real_tasks=True,
        integration_status="REGISTERED",
        availability_status="AVAILABLE",
        permission_allowed=True,
        required_inputs_present=False,
        asset_compatible=True,
        external_dependency_ready=True,
        eligible=False,
        reason_codes=["INPUT_INCOMPLETE"],
    )
    messages = routing._planner_messages(
        request,
        "PHENOLOGY_PREDICTION",
        [],
        [decision],
    )
    disclosed = __import__("json").loads(messages[1]["content"])
    contract = disclosed["required_plan_contract"]
    assert disclosed["candidate_algorithms"] == ["phenology"]
    assert contract["candidate_algorithms"] == ["phenology"]
    assert contract["scope"]["asset_ids"] == []
    assert contract["execution_allowed"] is False


def test_structurally_valid_but_unauthorized_llm_plan_falls_back(monkeypatch):
    request = AgriculturalRoutingRequest(
        user_query="水稻分蘖期为什么要控蘖？",
        requested_task_type="KNOWLEDGE_QA",
        execution_preference="PLAN_ONLY",
    )
    invalid = routing.deterministic_plan(request, "KNOWLEDGE_QA", [], [])
    invalid = invalid.model_copy(
        update={"scope": {"farm_id": "invented", "field_id": None}}
    )
    monkeypatch.setattr(
        routing,
        "plan_with_optional_llm",
        lambda *_args, **_kwargs: (
            invalid,
            PlannerAuditMetadata(
                planner_provider="deepseek",
                planner_model="deepseek-v4-flash",
                live_llm_used=True,
                llm_call_attempted=True,
            ),
        ),
    )
    response = routing.prepare_route(
        request,
        current_user=CurrentUserContext(
            user_id="eval-user",
            org_id="eval-org",
            role="org_admin",
            source="isolated_engineering_eval",
        ),
        validate_scope=False,
        assets_override=[],
        persist_trace=False,
    )
    assert response.plan_validation.valid is True
    assert response.plan.scope == {
        "farm_id": None,
        "field_id": None,
        "season_id": None,
        "asset_ids": [],
    }
    assert response.planner.fallback_reason.startswith(
        "llm_plan_validation_rejected:SCOPE_MISMATCH"
    )
