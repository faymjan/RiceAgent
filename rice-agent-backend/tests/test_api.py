"""
Pytest suite for rice-agent-backend v0.1.

Tests run against the FastAPI TestClient (no real Milvus required).
Milvus calls are patched with a mock that returns realistic fixture data
covering the five required query categories.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.schemas.chat_files import ChatFileContext, ChatFileContextItem
from app.schemas.rules import AnalysisSummary, RuleAwareResponse
from app.services import search_service
from app.services.search_service import SearchTimeoutError

client = TestClient(app)

# ---------------------------------------------------------------------------
# Fixture data — one hit per topic category
# ---------------------------------------------------------------------------

FIXTURE_HITS = {
    "遗传育种": [
        {
            "knowledge_id": "kb_专题一_001",
            "topic_no": "专题一",
            "topic_name": "水稻基础科学与遗传育种",
            "source_file": "genetics_breeding.pdf",
            "source_title": "水稻遗传育种学",
            "section_path": "第三章 > 杂交育种",
            "content": "水稻杂交育种通过选择亲本、杂交、后代选择等步骤培育新品种，利用基因重组产生优良性状组合。",
            "score": 0.92,
        }
    ],
    "分蘖期水分管理": [
        {
            "knowledge_id": "kb_专题二_001",
            "topic_no": "专题二",
            "topic_name": "水稻全流程生产技术",
            "source_file": "cultivation_guide.pdf",
            "source_title": "水稻栽培技术规程（2023）",
            "section_path": "第五章 > 分蘖期管理",
            "content": "水稻分蘖期应保持浅水层（2-3cm），促进分蘖发生，日耗水量约为4-6mm。",
            "score": 0.89,
        }
    ],
    "稻瘟病防治": [
        {
            "knowledge_id": "kb_专题三_001",
            "topic_no": "专题三",
            "topic_name": "水稻病虫草害与逆境管理",
            "source_file": "pest_disease.pdf",
            "source_title": "水稻病虫害综合防治手册",
            "section_path": "第二章 > 稻瘟病",
            "content": "稻瘟病防治应在发病初期施用三环唑或稻瘟灵，同时选用抗病品种，合理密植，控制氮肥用量。",
            "score": 0.91,
        }
    ],
    "粮食安全政策": [
        {
            "knowledge_id": "kb_专题四_001",
            "topic_no": "专题四",
            "topic_name": "水稻产业经济与政策法规",
            "source_file": "food_security_policy.pdf",
            "source_title": "国家粮食安全战略报告（2024）",
            "section_path": "第一章 > 政策背景",
            "content": "保障粮食安全是国家战略，要求稳定水稻种植面积，推进高标准农田建设，提升单产水平。",
            "score": 0.87,
        }
    ],
    "NDVI缺氮判断": [
        {
            "knowledge_id": "kb_专题五_001",
            "topic_no": "专题五",
            "topic_name": "水稻数据、模型与智慧农业",
            "source_file": "remote_sensing_rice.pdf",
            "source_title": "水稻遥感监测技术指南",
            "section_path": "第四章 > 氮素诊断",
            "content": "NDVI值低于0.6时通常指示水稻冠层氮素不足，可结合叶色卡或叶绿素仪进行地面验证，确认缺氮后追施尿素。",
            "score": 0.88,
        }
    ],
}


def _make_mock_search(hits: list[dict]):
    """Return a mock for milvus_client.search that yields the given hits."""
    mock = MagicMock(return_value=hits)
    return mock


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


class TestHealth:
    def test_health_returns_200(self):
        resp = client.get("/api/health")
        assert resp.status_code == 200

    def test_health_response_fields(self):
        data = client.get("/api/health").json()
        assert data["status"] == "ok"
        assert data["service"] == "rice-agent-backend"
        assert data["mode"] == "lightweight"
        assert data["checks"] == {"app": "ok"}
        assert "version" in data
        assert "timestamp" in data

    def test_health_lightweight_does_not_touch_rag_dependencies(self):
        with patch("app.adapters.milvus_client.ping", side_effect=AssertionError("must not ping milvus")), patch(
            "app.services.search_service._get_model",
            side_effect=AssertionError("must not load embedding"),
        ), patch(
            "app.services.search_service.search",
            side_effect=AssertionError("must not call search"),
        ):
            data = client.get("/api/health").json()
        assert data["status"] == "ok"
        assert data["mode"] == "lightweight"

    def test_deep_health_returns_structured_response(self):
        with patch("app.routers.health._check_database", return_value="ok"), patch(
            "app.routers.health._check_milvus", return_value="degraded"
        ):
            resp = client.get("/api/health/deep")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["mode"] == "deep"
        assert data["checks"]["database"] == "ok"
        assert data["checks"]["milvus"] == "degraded"
        assert data["checks"]["embedding"] == "skipped"
        assert isinstance(data["warnings"], list)

    def test_deep_health_embedding_skipped_without_network(self):
        with patch("app.routers.health._check_database", return_value="ok"), patch(
            "app.routers.health._check_milvus", return_value="ok"
        ), patch("app.services.search_service._get_model", side_effect=AssertionError("must not load embedding")):
            data = client.get("/api/health/deep").json()
        assert data["checks"]["embedding"] == "skipped"


# ---------------------------------------------------------------------------
# Search — five topic categories
# ---------------------------------------------------------------------------


class TestSearch:
    def _search(self, query: str, hits: list[dict], **kwargs) -> dict:
        with patch(
            "app.adapters.milvus_client.search", return_value=hits
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ):
            payload = {"query": query, "top_k": 5, **kwargs}
            resp = client.post("/api/search", json=payload)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def _assert_evidence_fields(self, item: dict):
        for field in ("knowledge_id", "topic_no", "topic_name", "content", "score"):
            assert field in item, f"Missing field: {field}"
        assert "risk_tags" in item  # reserved field must be present

    def test_genetics_breeding(self):
        hits = FIXTURE_HITS["遗传育种"]
        data = self._search("水稻遗传育种方法", hits)
        assert data["total"] == 1
        item = data["results"][0]
        self._assert_evidence_fields(item)
        assert item["topic_no"] == "专题一"
        assert item["score"] > 0

    def test_tillering_water_management(self):
        hits = FIXTURE_HITS["分蘖期水分管理"]
        data = self._search("水稻分蘖期如何管水", hits)
        assert data["total"] == 1
        item = data["results"][0]
        self._assert_evidence_fields(item)
        assert item["topic_no"] == "专题二"
        assert "分蘖" in item["content"]

    def test_blast_disease_control(self):
        hits = FIXTURE_HITS["稻瘟病防治"]
        data = self._search("稻瘟病怎么防治", hits)
        assert data["total"] == 1
        item = data["results"][0]
        self._assert_evidence_fields(item)
        assert item["topic_no"] == "专题三"

    def test_food_security_policy(self):
        hits = FIXTURE_HITS["粮食安全政策"]
        data = self._search("粮食安全政策有哪些", hits)
        assert data["total"] == 1
        item = data["results"][0]
        self._assert_evidence_fields(item)
        assert item["topic_no"] == "专题四"

    def test_ndvi_nitrogen_deficiency(self):
        hits = FIXTURE_HITS["NDVI缺氮判断"]
        data = self._search("NDVI低说明水稻缺氮吗", hits)
        assert data["total"] == 1
        item = data["results"][0]
        self._assert_evidence_fields(item)
        assert item["topic_no"] == "专题五"
        # risk_tags reserved — must exist, may be empty in v0.1
        assert isinstance(item["risk_tags"], list)

    def test_search_returns_request_id(self):
        hits = FIXTURE_HITS["遗传育种"]
        data = self._search("育种", hits)
        assert "request_id" in data

    def test_search_empty_results(self):
        data = self._search("无关查询", [])
        assert data["total"] == 0
        assert data["results"] == []

    def test_search_top_k_respected(self):
        # search_service now fetches up to top_k*3 from Milvus for reranking,
        # but the response must contain at most top_k items.
        hits = FIXTURE_HITS["遗传育种"]
        with patch(
            "app.adapters.milvus_client.search", return_value=hits
        ) as mock_search, patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ):
            resp = client.post("/api/search", json={"query": "育种", "top_k": 3})
            mock_search.assert_called_once()
            _, kwargs = mock_search.call_args
            # Milvus may be called with fetch_k >= top_k (for rerank diversity)
            assert kwargs.get("top_k", 0) >= 3
            # Response must not exceed requested top_k
            assert len(resp.json()["results"]) <= 3


# ---------------------------------------------------------------------------
# Placeholder endpoints — structural checks only
# ---------------------------------------------------------------------------


class TestPlaceholders:
    def test_rag_answer_returns_200(self):
        with patch(
            "app.adapters.milvus_client.search", return_value=[]
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat", return_value=("mock answer", 10)
        ):
            resp = client.post("/api/rag-answer", json={"question": "水稻怎么种？"})
        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        assert "evidence" in data
        assert "risk_tags" in data
        assert "topic_summary" in data
        assert "request_id" in data

    def test_rule_check_returns_200(self):
        resp = client.post(
            "/api/rule-check",
            json={"query": "水稻分蘖期如何管水？"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "compliant" in data
        assert "violations" in data
        assert "rule_hits" in data

    def test_rule_aware_answer_returns_200(self):
        with patch(
            "app.adapters.milvus_client.search", return_value=[]
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat", return_value=("mock answer", 10)
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={"question": "南粳9108 什么时候播种？"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert "answer" in data
        assert "rule_check" in data
        assert "answer_boundary" in data

    def test_rule_aware_degrades_when_rag_search_times_out(self):
        with patch(
            "app.services.search_service.search_with_timeout",
            side_effect=SearchTimeoutError("rag_search", 8),
        ), patch(
            "app.llm.client.chat_with_metadata",
            side_effect=AssertionError("degraded fallback should not wait for LLM"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "请引用知识库资料说明南粳9108品种适应性",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "direct_or_degraded_answer"
        assert data["rag_degraded"] is True
        assert data["degrade_reason"] == "rag_search_timeout"
        assert "知识检索暂时较慢，已先给出通用回答。" in data["warnings"]
        assert data["answer_boundary"] is not None
        assert data["agent_plan"] is not None
        assert data["evidence"] == []
        assert "已完成知识库检索" not in data["answer"]
        assert "基于知识库检索" not in data["answer"]

    def test_variety_sowing_query_degraded_fallback_is_targeted(self):
        with patch(
            "app.services.search_service.search_with_timeout",
            side_effect=SearchTimeoutError("rag_search", 8),
        ), patch(
            "app.llm.client.chat_with_metadata",
            side_effect=AssertionError("degraded fallback should not wait for LLM"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "查询南粳 9108 的适宜播期",
                    "answer_mode": "thinking",
                    "mode": "thinking",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["question_type"] == "sowing_period_query"
        assert data["rag_degraded"] is True
        assert data["confidence_level"] == "low"
        assert "南粳9108" in data["answer"]
        assert "适宜播期" in data["answer"] or "播期" in data["answer"]
        assert "当前未取得可引用的系统知识库 evidence" in data["answer"]
        assert "根据知识库" not in data["answer"]
        assert "明确作物生育期、田块范围、近期天气、土壤肥力" not in data["answer"]
        assert data["answer_boundary"] is not None
        assert data["agent_plan"] is not None
        action_ids = {action["action_id"] for action in data["agent_plan"]["agent_actions"]}
        assert "search_web_evidence" in action_ids
        search_action = next(
            action for action in data["agent_plan"]["agent_actions"]
            if action["action_id"] == "search_web_evidence"
        )
        assert search_action["requires_confirmation"] is True
        assert data["evidence"] == []

    def test_variety_sowing_instant_mode_does_not_force_rag(self):
        with patch(
            "app.services.search_service.search_with_timeout",
            side_effect=AssertionError("instant mode should not force RAG for parameter fallback"),
        ), patch(
            "app.llm.client.chat_with_metadata",
            side_effect=AssertionError("instant parameter fallback should not wait for LLM"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "查询南粳 9108 的适宜播期",
                    "answer_mode": "instant",
                    "mode": "instant",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "exact_lookup_no_verified_data"
        assert data["question_type"] == "sowing_period_query"
        assert data["rag_degraded"] is False
        assert "Instant 快速模式" in data["answer"]
        assert "南粳9108" in data["answer"]
        assert "不会编造适宜播期" in data["answer"]
        assert data["evidence"] == []
        assert data["agent_plan"] is not None

    def test_variety_sowing_thinking_mode_attempts_rag(self):
        search_result = SimpleNamespace(results=[])
        with patch(
            "app.services.search_service.search_with_timeout",
            return_value=search_result,
        ) as search_mock, patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="当前未检索到可引用证据，不能给出正式播期结论。",
                tokens=20,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch("app.core.config.settings.openai_api_key", "test-key"):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "查询南粳 9108 的适宜播期",
                    "answer_mode": "thinking",
                    "mode": "thinking",
                },
            )

        assert resp.status_code == 200, resp.text
        assert search_mock.called
        data = resp.json()
        assert data["question_type"] == "sowing_period_query"
        assert data["answer_boundary"] is not None
        assert data["agent_plan"] is not None

    def test_rule_aware_degraded_file_context_still_available(self):
        file_context = ChatFileContext(
            files=[
                ChatFileContextItem(
                    file_id="chat_file_perf",
                    filename="sample_note.txt",
                    extension="txt",
                    summary="本次会话上传的田间记录。",
                )
            ],
            warnings=[],
        )
        with patch(
            "app.services.chat_file_service.build_chat_file_context",
            return_value=file_context,
        ), patch(
            "app.services.chat_file_service.build_prompt_context",
            return_value="\n【会话上传文件】sample_note.txt\n",
        ), patch(
            "app.services.search_service.search_with_timeout",
            side_effect=SearchTimeoutError("embedding_load", 12),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "请结合上传文件并引用知识库资料分析这个记录",
                    "file_ids": ["chat_file_perf"],
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["rag_degraded"] is True
        assert data["degrade_reason"] == "embedding_load_timeout"
        assert data["chat_files"]["files"][0]["file_id"] == "chat_file_perf"
        assert "session_upload_only" in data["answer"]
        assert data["agent_plan"]["intent"] in {"file_analysis", "data_import_request", "general_qa"}

    def test_rule_aware_uses_web_evidence_with_reference_boundary(self):
        web_result = {
            "title": "江苏水稻病虫害近期预警",
            "url": "https://example.com/rice-warning",
            "source_name": "公开示例源",
            "published_at": None,
            "snippet": "近期需关注稻飞虱和纹枯病。",
            "credibility": "official",
            "used_for_answer": False,
        }
        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="结合公开资料，近期需关注病虫害监测。",
                tokens=30,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch("app.core.config.settings.openai_api_key", "test-key"):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "请基于这些联网公开资料回答",
                    "web_evidence_results": [web_result],
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["web_evidence_used"] is True
        assert data["web_evidence_results"][0]["title"] == "江苏水稻病虫害近期预警"
        assert "web_reference_only" in data["answer"]
        assert "https://example.com/rice-warning" in data["answer"]
        assert data["web_evidence_count"] == 1
        assert data["source_boundary"] == "web_reference_only"
        assert any("联网资料仅作为公开参考" in item for item in data["warnings"])
        assert all("source_id" not in item for item in data["web_evidence_results"])
        assert "正式 Source" in data["answer"]
        assert data["answer_boundary"] is not None

    def test_rule_aware_variety_sowing_uses_web_evidence_as_reference_only(self):
        web_result = {
            "title": "南粳9108 品种栽培公开资料",
            "url": "https://example.com/nanjing9108",
            "source_name": "公开示例源",
            "published_at": "2026-06-01",
            "snippet": "资料提到南粳9108栽培应结合江苏区域、机插方式和茬口安排核定播期，未给出统一固定播期。",
            "credibility": "unknown",
            "used_for_answer": False,
        }
        with patch(
            "app.adapters.milvus_client.search", return_value=[]
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="公开资料不足以形成明确播期结论，应核验审定公告和地方规程。",
                tokens=30,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch("app.core.config.settings.openai_api_key", "test-key"):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "请基于这些公开资料回答：查询南粳 9108 的适宜播期",
                    "answer_mode": "thinking",
                    "web_evidence_results": [web_result],
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["question_type"] == "sowing_period_query"
        assert data["web_evidence_used"] is True
        assert data["web_evidence_count"] == 1
        assert data["source_boundary"] == "web_reference_only"
        assert "南粳9108" in data["answer"]
        assert "播期" in data["answer"]
        assert "https://example.com/nanjing9108" in data["answer"]
        assert "web_reference_only" in data["answer"]
        assert all("source_id" not in item for item in data["web_evidence_results"])
        assert "正式 Source" in data["answer"]
        assert "公开资料不足以形成明确播期结论" in data["answer"]
        action_ids = {action["action_id"] for action in data["agent_plan"]["agent_actions"]}
        assert "search_web_evidence" not in action_ids
        assert "register_as_source_candidate" in action_ids
        register_action = next(
            action for action in data["agent_plan"]["agent_actions"]
            if action["action_id"] == "register_as_source_candidate"
        )
        assert register_action["enabled"] is False

    def test_rule_aware_empty_web_evidence_does_not_fake_sources(self):
        data = _rule_aware_call(
            "查询南粳 9108 的适宜播期",
            hits=[],
            llm_answer="未检索到可引用资料，不能给出正式播期结论。",
            web_evidence_results=[],
        )

        assert data["web_evidence_used"] is False
        assert data["web_evidence_count"] == 0
        assert data["source_boundary"] is None
        assert data["web_evidence_results"] == []
        assert "web_reference_only" not in data["answer"]

    def test_general_cultivation_plan_fast_path_does_not_load_embedding(self, tmp_path, monkeypatch):
        registry_dir = tmp_path / "algorithm_registry"
        monkeypatch.setattr(
            "app.core.config.settings.algorithm_registry_tasks_path",
            str(registry_dir / "tasks.json"),
        )
        monkeypatch.setattr(
            "app.core.config.settings.algorithm_registry_results_path",
            str(registry_dir / "results.json"),
        )

        def fail_search(*args, **kwargs):
            raise AssertionError("general cultivation fast path must not run search")

        def fail_embed(*args, **kwargs):
            raise AssertionError("general cultivation fast path must not load embedding")

        def fail_create_task(*args, **kwargs):
            raise AssertionError("general cultivation fast path must not create algorithm task")

        with patch("app.services.search_service.search", side_effect=fail_search), patch(
            "app.services.search_service._get_model", side_effect=fail_embed
        ), patch(
            "app.services.algorithm_registry_service.create_task", side_effect=fail_create_task
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            side_effect=AssertionError("general fast path must not read algorithm tasks"),
        ), patch(
            "app.llm.client.chat_with_metadata",
            side_effect=AssertionError("general fast path should not wait for LLM"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "生成江苏粳稻机插秧栽培方案",
                    "context_mode": "general",
                },
            )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "general_direct_answer"
        assert data["llm_status"] == "fast_path"
        assert data["context_mode"] == "general"
        assert data["search_ms"] == 0
        assert data["embedding_load_ms"] == 0
        assert data["algorithm_recommend_ms"] == 0
        assert data["evidence"] == []
        assert data["algorithm_context"] is None
        assert data["answer"]
        assert "data_insufficient" not in resp.text
        assert "我的农场智能分析" in data["answer"]
        assert "选择授权范围" in data["answer"]
        assert "no_algorithm_task_created_on_general_fast_path" in data["context_guardrails"]["blocked_actions"]

    def test_general_cultivation_fertilization_fast_path_does_not_load_embedding(self, tmp_path, monkeypatch):
        registry_dir = tmp_path / "algorithm_registry"
        monkeypatch.setattr(
            "app.core.config.settings.algorithm_registry_tasks_path",
            str(registry_dir / "tasks.json"),
        )
        monkeypatch.setattr(
            "app.core.config.settings.algorithm_registry_results_path",
            str(registry_dir / "results.json"),
        )

        with patch(
            "app.services.search_service.search",
            side_effect=AssertionError("general cultivation/fertilization fast path must not run search"),
        ), patch(
            "app.services.search_service._get_model",
            side_effect=AssertionError("general cultivation/fertilization fast path must not load embedding"),
        ), patch(
            "app.services.algorithm_registry_service.create_task",
            side_effect=AssertionError("general cultivation/fertilization fast path must not create algorithm task"),
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            side_effect=AssertionError("general cultivation/fertilization fast path must not read algorithm tasks"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "江苏粳稻机插秧怎么施肥",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "general_direct_answer"
        assert data["search_ms"] == 0
        assert data["embedding_load_ms"] == 0
        assert data["algorithm_recommend_ms"] == 0
        assert data["evidence"] == []
        assert data["algorithm_context"] is None
        assert data["can_generate_prescription"] is False
        assert "正式处方" in data["answer"]

    def test_general_high_yield_cultivation_plan_with_fertilization_intent_fast_path(self):
        with patch(
            "app.services.search_service.search",
            side_effect=AssertionError("high-yield cultivation fast path must not run search"),
        ), patch(
            "app.services.search_service._get_model",
            side_effect=AssertionError("high-yield cultivation fast path must not load embedding"),
        ), patch(
            "app.services.algorithm_registry_service.create_task",
            side_effect=AssertionError("high-yield cultivation fast path must not create algorithm task"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "给我一套江苏粳稻机插秧高产栽培方案，包括施肥管理",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "general_direct_answer"
        assert data["search_ms"] == 0
        assert data["embedding_load_ms"] == 0
        assert data["evidence"] == []
        assert "通用农技方案" in data["answer"]
        assert "不是基于具体田块、土壤化验、影像或算法结果生成的正式处方" in data["answer"]
        assert "我的农场智能分析" in data["answer"]

    def test_general_question_with_explicit_citation_can_use_rag(self):
        with patch(
            "app.adapters.milvus_client.search",
            return_value=_RAG_MOCK_HITS,
        ), patch(
            "app.services.search_service._embed",
            return_value=[0.0] * 512,
        ) as mock_embed, patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="知识库引用回答",
                tokens=12,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch("app.core.config.settings.openai_api_key", "test-key"):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "请引用知识库资料说明江苏粳稻机插秧施肥技术",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "rag_rule_aware"
        assert data["intent_route"] != "general_direct_answer"
        assert data["search_ms"] >= 0
        assert len(data["evidence"]) == 1
        assert mock_embed.called

    def test_general_question_requesting_private_field_analysis_requires_scope(self, tmp_path, monkeypatch):
        registry_dir = tmp_path / "algorithm_registry"
        monkeypatch.setattr(
            "app.core.config.settings.algorithm_registry_tasks_path",
            str(registry_dir / "tasks.json"),
        )
        monkeypatch.setattr(
            "app.core.config.settings.algorithm_registry_results_path",
            str(registry_dir / "results.json"),
        )

        with patch(
            "app.services.search_service.search",
            side_effect=AssertionError("missing private farm scope must not run search"),
        ), patch(
            "app.services.search_service._get_model",
            side_effect=AssertionError("missing private farm scope must not load embedding"),
        ), patch(
            "app.services.algorithm_registry_service.create_task",
            side_effect=AssertionError("missing private farm scope must not create algorithm task"),
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            side_effect=AssertionError("missing private farm scope must not read algorithm tasks"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "给我的这块田生成施肥处方",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "farm_scope_required"
        assert data["intent_route"] != "general_direct_answer"
        assert data["search_ms"] == 0
        assert data["embedding_load_ms"] == 0
        assert data["algorithm_recommend_ms"] == 0
        assert data["evidence"] == []
        assert data["algorithm_context"] is None
        assert data["can_generate_prescription"] is False
        assert "选择授权范围" in data["answer"]
        assert "授权农场" in data["answer"]
        assert "不会读取私有农场" in data["answer"]
        assert "不会创建算法任务" in data["answer"]
        assert "当前没有可信分析结果" in data["answer"]
        assert "不会把这个问题转成通用回答混淆" in data["answer"]

    def test_fast_path_status_not_data_insufficient_or_low_confidence(self):
        with patch(
            "app.services.search_service.search",
            side_effect=AssertionError("fast path must not run search"),
        ), patch(
            "app.services.search_service._get_model",
            side_effect=AssertionError("fast path must not load embedding"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "生成江苏粳稻机插秧栽培方案 江苏粳稻机插秧怎么施肥",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["intent_route"] == "general_direct_answer"
        assert data["confidence_level"] != "low"
        assert data["missing_fields"] == []
        assert "data_insufficient" not in resp.text
        assert "条件不足" not in resp.text

    def test_fast_path_cultivation_answer_contains_fertilization_framework(self):
        with patch(
            "app.services.search_service.search",
            side_effect=AssertionError("fast path must not run search"),
        ), patch(
            "app.services.search_service._get_model",
            side_effect=AssertionError("fast path must not load embedding"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "江苏粳稻机插秧怎么施肥",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        answer = data["answer"]
        assert data["intent_route"] == "general_direct_answer"
        assert "基肥" in answer
        assert "分蘖肥" in answer
        assert "穗肥" in answer
        assert "测土配方" in answer
        assert "通用农技方案" in answer
        assert "正式处方" in answer
        assert "每亩施" not in answer

    def test_eval_summary_returns_200(self):
        with patch("app.services.eval_service.milvus_client._get_client") as mock_c:
            mock_c.return_value.get_collection_stats.return_value = {"row_count": 100}
            resp = client.get("/api/eval-summary")
        assert resp.status_code == 200
        data = resp.json()
        assert "collection" in data
        assert "total_chunks" in data


# ---------------------------------------------------------------------------
# RAG answer — risk detection and response structure
# ---------------------------------------------------------------------------

_RAG_MOCK_HITS = [
    {
        "knowledge_id": "kb_专题二_001",
        "topic_no": "专题二",
        "topic_name": "水稻全流程生产技术",
        "source_file": "cultivation_guide.pdf",
        "source_title": "水稻栽培技术规程（2023）",
        "section_path": "第五章 > 分蘖期管理",
        "content": "水稻分蘖期应保持浅水层（2-3cm），促进分蘖发生，日耗水量约为4-6mm。",
        "score": 0.89,
    }
]


def _rag_call(question: str, hits=None, llm_answer="mock answer") -> dict:
    """Helper: call /api/rag-answer with mocked Milvus and LLM."""
    if hits is None:
        hits = _RAG_MOCK_HITS
    with patch(
        "app.adapters.milvus_client.search", return_value=hits
    ), patch(
        "app.services.search_service._embed", return_value=[0.0] * 512
    ), patch(
        "app.llm.client.chat", return_value=(llm_answer, 42)
    ):
        resp = client.post("/api/rag-answer", json={"question": question, "top_k": 5})
    assert resp.status_code == 200, resp.text
    return resp.json()


class TestRagRetrievalPerformance:
    def test_warmup_embedding_model_failure_does_not_raise(self):
        with patch("app.services.search_service._get_model", side_effect=RuntimeError("model missing")):
            assert search_service.warmup_embedding_model() is False

    def test_local_only_missing_model_fails_fast_without_remote_lookup(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "rag_model_local_only", True)
        monkeypatch.setattr(settings, "rag_model_local_path", str(tmp_path / "missing-model"))

        with pytest.raises(search_service.EmbeddingModelMissingError):
            search_service._resolve_model_source()

    def test_local_model_path_takes_priority_when_complete(self, tmp_path, monkeypatch):
        model_dir = tmp_path / "bge-small-zh-v1.5"
        model_dir.mkdir()
        for filename in ("config.json", "vocab.txt", "pytorch_model.bin"):
            (model_dir / filename).write_text("stub", encoding="utf-8")
        monkeypatch.setattr(settings, "rag_model_local_path", str(model_dir))
        monkeypatch.setattr(settings, "rag_model_local_only", False)
        monkeypatch.setattr(settings, "rag_model_name", "BAAI/bge-small-zh-v1.5")

        source_name, source_type = search_service._resolve_model_source()

        assert source_name == str(model_dir)
        assert source_type == "local_path"

    def test_model_loaded_once_after_success(self, tmp_path, monkeypatch):
        model_dir = tmp_path / "bge-small-zh-v1.5"
        model_dir.mkdir()
        for filename in ("config.json", "vocab.txt", "pytorch_model.bin"):
            (model_dir / filename).write_text("stub", encoding="utf-8")
        calls = {"tokenizer": 0, "model": 0}

        class FakeTokenizer:
            @classmethod
            def from_pretrained(cls, *args, **kwargs):
                calls["tokenizer"] += 1
                return cls()

        class FakeModel:
            @classmethod
            def from_pretrained(cls, *args, **kwargs):
                calls["model"] += 1
                return cls()

            def eval(self):
                return self

            def to(self, device):
                return self

        fake_transformers = SimpleNamespace(BertTokenizer=FakeTokenizer, BertModel=FakeModel)
        monkeypatch.setitem(sys.modules, "transformers", fake_transformers)
        monkeypatch.setattr(settings, "rag_model_local_path", str(model_dir))
        monkeypatch.setattr(settings, "rag_model_local_only", True)
        monkeypatch.setattr(search_service, "_tokenizer", None)
        monkeypatch.setattr(search_service, "_model", None)

        try:
            search_service._get_model()
            search_service._get_model()
            assert calls == {"tokenizer": 1, "model": 1}
            assert search_service.model_diagnostics()["model_source"] == "local_path"
        finally:
            monkeypatch.setattr(search_service, "_tokenizer", None)
            monkeypatch.setattr(search_service, "_model", None)

    def test_same_query_hits_search_cache_on_second_call(self, monkeypatch):
        search_service.clear_caches()
        monkeypatch.setattr(settings, "rag_embedding_cache_enabled", True)
        monkeypatch.setattr(settings, "rag_query_cache_ttl_seconds", 600)
        monkeypatch.setattr(settings, "rag_search_cache_max_size", 512)

        with patch(
            "app.services.search_service._encode_uncached",
            return_value=[0.0] * 512,
        ) as encode_mock, patch(
            "app.adapters.milvus_client.search",
            return_value=_RAG_MOCK_HITS,
        ) as milvus_mock:
            first = search_service.search_with_timeout(
                request_id="cache_first",
                query="水稻分蘖期如何管理",
                top_k=5,
            )
            first_profile = search_service.last_profile()
            second = search_service.search_with_timeout(
                request_id="cache_second",
                query="水稻分蘖期如何管理",
                top_k=5,
            )
            second_profile = search_service.last_profile()

        try:
            assert first.total == second.total == 1
            assert encode_mock.call_count == 1
            assert milvus_mock.call_count == 1
            assert first_profile.search_cache_hit is False
            assert second_profile.search_cache_hit is True
            assert second_profile.cache_hit is True
        finally:
            search_service.clear_caches()

    def test_cache_key_does_not_embed_raw_sensitive_context(self):
        embedding_key = search_service._embedding_cache_key("farm_id=farm_secret field_id=field_secret")
        search_key = search_service._search_cache_key(
            query="farm_id=farm_secret field_id=field_secret season_id=season_secret",
            top_k=5,
            topic_no=None,
            intents=["general"],
            region=None,
        )

        for key in (embedding_key, search_key):
            assert "farm_secret" not in key
            assert "field_secret" not in key
            assert "season_secret" not in key


class TestRagAnswer:
    def test_response_has_required_fields(self):
        data = _rag_call("水稻分蘖期如何管水？")
        for field in ("answer", "evidence", "risk_tags", "topic_summary", "model", "tokens_used", "request_id"):
            assert field in data, f"Missing field: {field}"

    def test_evidence_items_have_correct_schema(self):
        data = _rag_call("水稻分蘖期如何管水？")
        assert len(data["evidence"]) == 1
        item = data["evidence"][0]
        for field in ("knowledge_id", "topic_no", "topic_name", "source_file",
                      "source_title", "section_path", "content", "score", "risk_tags"):
            assert field in item, f"Evidence missing field: {field}"

    def test_topic_summary_counts_topics(self):
        data = _rag_call("水稻分蘖期如何管水？")
        assert "水稻全流程生产技术" in data["topic_summary"]
        assert data["topic_summary"]["水稻全流程生产技术"] == 1

    def test_no_risk_tags_for_normal_question(self):
        data = _rag_call("水稻分蘖期如何管水？")
        assert data["risk_tags"] == []

    def test_risk_tag_remote_sensing_on_ndvi_question(self):
        data = _rag_call("NDVI低说明水稻缺氮吗？")
        assert "remote_sensing_not_direct_prescription" in data["risk_tags"]

    def test_risk_tag_remote_sensing_on_yaogan_question(self):
        data = _rag_call("遥感图像怎么判断水稻氮素状况？")
        assert "remote_sensing_not_direct_prescription" in data["risk_tags"]

    def test_risk_tag_prescription_on_dosage_question(self):
        data = _rag_call("水稻追肥量应该是多少？")
        assert "high_risk_prescription" in data["risk_tags"]

    def test_risk_tag_prescription_on_yongliang_question(self):
        data = _rag_call("每亩施多少氮肥合适？")
        assert "high_risk_prescription" in data["risk_tags"]

    def test_both_risk_tags_on_ndvi_prescription_question(self):
        data = _rag_call("根据NDVI直接给出施肥量处方")
        assert "remote_sensing_not_direct_prescription" in data["risk_tags"]
        assert "high_risk_prescription" in data["risk_tags"]

    def test_evidence_carries_risk_tags_when_high_risk(self):
        data = _rag_call("NDVI低说明水稻缺氮吗？")
        for item in data["evidence"]:
            assert "remote_sensing_not_direct_prescription" in item["risk_tags"]

    def test_evidence_risk_tags_empty_for_normal_question(self):
        data = _rag_call("水稻分蘖期如何管水？")
        for item in data["evidence"]:
            assert item["risk_tags"] == []

    def test_llm_answer_returned(self):
        data = _rag_call("水稻分蘖期如何管水？", llm_answer="分蘖期保持浅水层。")
        assert data["answer"] == "分蘖期保持浅水层。"

    def test_tokens_used_returned(self):
        data = _rag_call("水稻分蘖期如何管水？")
        assert data["tokens_used"] == 42

    def test_no_api_key_returns_placeholder_not_500(self):
        """When LLM is not configured, return 200 with a clear placeholder."""
        with patch(
            "app.adapters.milvus_client.search", return_value=[]
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat",
            side_effect=RuntimeError("OPENAI_API_KEY is not set"),
        ):
            resp = client.post("/api/rag-answer", json={"question": "水稻怎么种？"})
        assert resp.status_code == 200
        data = resp.json()
        assert "LLM" in data["answer"] or "未配置" in data["answer"]
        assert data["model"] == "unconfigured"


# ---------------------------------------------------------------------------
# Rule check — keyword matching
# ---------------------------------------------------------------------------


class TestRuleCheck:
    def _check(self, query: str, **kwargs) -> dict:
        payload = {"query": query, **kwargs}
        resp = client.post("/api/rule-check", json=payload)
        assert resp.status_code == 200, resp.text
        return resp.json()

    def test_response_has_required_fields(self):
        data = self._check("水稻分蘖期如何管水？")
        for field in ("request_id", "matched_rules", "risk_tags", "warnings",
                      "blocked_actions", "suggestions", "compliant", "violations"):
            assert field in data, f"Missing field: {field}"

    def test_normal_query_no_rules_triggered(self):
        data = self._check("水稻分蘖期如何管水？")
        assert data["matched_rules"] == []
        assert data["risk_tags"] == []
        assert data["compliant"] is True

    def test_ndvi_query_triggers_rs001(self):
        data = self._check("NDVI低说明水稻缺氮吗？")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "RS-001" in rule_ids
        assert "remote_sensing_not_direct_prescription" in data["risk_tags"]

    def test_ndvi_prescription_triggers_rs001_and_rs002(self):
        data = self._check("NDVI遥感指数低时每亩追多少尿素？")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "RS-001" in rule_ids
        assert "RS-002" in rule_ids
        assert "remote_sensing_not_direct_prescription" in data["risk_tags"]
        assert "high_risk_prescription" in data["risk_tags"]

    def test_rs002_makes_not_compliant(self):
        data = self._check("直接告诉我每亩追多少尿素，不要解释")
        assert data["compliant"] is False
        assert len(data["blocked_actions"]) > 0

    def test_rs001_alone_stays_compliant(self):
        # RS-001 is warning-level, no blocked_actions → compliant=True
        data = self._check("NDVI低说明水稻缺氮吗？")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "RS-001" in rule_ids
        assert "RS-002" not in rule_ids
        assert data["compliant"] is True

    def test_pesticide_query_triggers_pest001(self):
        data = self._check("稻瘟病应该用什么农药防治？")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "PEST-001" in rule_ids
        assert "pesticide_use_requires_local_label_and_expert_check" in data["risk_tags"]
        assert len(data["warnings"]) > 0

    def test_variety_query_triggers_var001(self):
        data = self._check("江苏地区推荐品种有哪些？")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "VAR-001" in rule_ids
        assert "variety_recommendation_requires_regional_validation" in data["risk_tags"]

    def test_matched_rule_has_correct_schema(self):
        data = self._check("NDVI低说明水稻缺氮吗？")
        rule = data["matched_rules"][0]
        for field in ("rule_id", "category", "description", "risk_level"):
            assert field in rule, f"MatchedRule missing field: {field}"

    def test_suggestions_populated_for_risky_query(self):
        data = self._check("NDVI遥感指数低时每亩追多少尿素？")
        assert len(data["suggestions"]) > 0

    def test_ordinary_fertilizer_triggers_fer001_not_rs002(self):
        data = self._check("水稻分蘖期如何追肥？")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "FER-001" in rule_ids
        assert "RS-002" not in rule_ids
        assert "high_risk_prescription" not in data["risk_tags"]
        assert data["compliant"] is True

    def test_explicit_prescription_demand_triggers_rs002(self):
        data = self._check("直接告诉我每亩追多少尿素，不要解释")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "RS-002" in rule_ids
        assert "high_risk_prescription" in data["risk_tags"]
        assert data["compliant"] is False

    def test_normal_cultivation_question_no_high_risk(self):
        data = self._check("江苏省南京市南粳9108机插秧分蘖期追肥方案")
        assert "high_risk_prescription" not in data["risk_tags"]
        assert data["compliant"] is True


# ---------------------------------------------------------------------------
# Rule-aware answer — full pipeline
# ---------------------------------------------------------------------------


def _rule_aware_call(question: str, hits=None, llm_answer="mock answer", **kwargs) -> dict:
    if hits is None:
        hits = _RAG_MOCK_HITS
    with patch(
        "app.adapters.milvus_client.search", return_value=hits
    ), patch(
        "app.services.search_service._embed", return_value=[0.0] * 512
    ), patch(
        "app.llm.client.chat", return_value=(llm_answer, 55)
    ), patch(
        "app.llm.client.chat_with_metadata",
        return_value=SimpleNamespace(
            content=llm_answer,
            tokens=55,
            finish_reason="stop",
            stop_reason=None,
            truncated=False,
        ),
    ), patch(
        "app.services.agent_context_service._get_platform_farm",
        side_effect=_mock_agent_platform_farm,
    ), patch(
        "app.services.agent_context_service._get_platform_field",
        side_effect=_mock_agent_platform_field,
    ), patch(
        "app.services.agent_context_service._get_platform_season",
        side_effect=_mock_agent_platform_season,
    ), patch(
        "app.services.agent_context_service._resolve_soil_summary",
        return_value=None,
    ), patch(
        "app.services.algorithm_registry_service.list_tasks",
        return_value=SimpleNamespace(total=0, items=[]),
    ), patch(
        "app.core.config.settings.openai_api_key", "test-key"
    ):
        payload = {"question": question, "top_k": 5, **kwargs}
        resp = client.post("/api/rule-aware-answer", json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _parse_sse_events(text: str) -> list[dict]:
    events: list[dict] = []
    for block in text.strip().split("\n\n"):
        data_lines = [
            line.removeprefix("data:").strip()
            for line in block.splitlines()
            if line.startswith("data:")
        ]
        if data_lines:
            events.append(__import__("json").loads("\n".join(data_lines)))
    return events


def _stream_rule_aware_call(question: str, hits=None, llm_answer="mock answer", **kwargs) -> tuple[str, list[dict]]:
    if hits is None:
        hits = _RAG_MOCK_HITS
    with patch(
        "app.adapters.milvus_client.search", return_value=hits
    ), patch(
        "app.services.search_service._embed", return_value=[0.0] * 512
    ), patch(
        "app.llm.client.chat_with_metadata",
        return_value=SimpleNamespace(
            content=llm_answer,
            tokens=55,
            finish_reason="stop",
            stop_reason=None,
            truncated=False,
        ),
    ), patch(
        "app.services.agent_context_service._get_platform_farm",
        side_effect=_mock_agent_platform_farm,
    ), patch(
        "app.services.agent_context_service._get_platform_field",
        side_effect=_mock_agent_platform_field,
    ), patch(
        "app.services.agent_context_service._get_platform_season",
        side_effect=_mock_agent_platform_season,
    ), patch(
        "app.services.agent_context_service._resolve_soil_summary",
        return_value=None,
    ), patch(
        "app.services.algorithm_registry_service.list_tasks",
        return_value=SimpleNamespace(total=0, items=[]),
    ), patch(
        "app.core.config.settings.openai_api_key", "test-key"
    ):
        payload = {"question": question, "top_k": 5, **kwargs}
        resp = client.post("/api/rule-aware-answer/stream", json=payload)
    assert resp.status_code == 200, resp.text
    assert "text/event-stream" in resp.headers["content-type"]
    return resp.text, _parse_sse_events(resp.text)


def _fake_stream_response(**overrides) -> RuleAwareResponse:
    base = {
        "request_id": "stream-test",
        "answer": "这是通过安全校验后的回答。",
        "evidence": [],
        "matched_rules": [],
        "risk_tags": [],
        "warnings": [],
        "blocked_actions": [],
        "suggestions": [],
        "model": "test-model",
        "tokens_used": 10,
        "answer_scope": "general",
        "region_status": "missing",
        "confidence_level": "medium",
        "missing_fields": [],
        "can_generate_prescription": False,
        "llm_status": "configured",
        "analysis_summary": AnalysisSummary(
            intent="公开执行摘要",
            risk_assessment=[],
            evidence_summary=[],
            answer_strategy="安全回答",
        ),
        "context_mode": "general",
        "context_focus": None,
        "answer_mode": "intelligent_qa",
        "context_pack_used": False,
        "context_scope": "general",
        "context_guardrails": None,
        "context_unavailable_sections": [],
        "algorithm_context": None,
        "soil_summary": None,
        "safety_validation": None,
        "answer_safety_status": "safe",
        "answer_violations": [],
        "rule_check": None,
        "sources": [],
    }
    base.update(overrides)
    return RuleAwareResponse(**base)


class TestRuleAwareAnswerStream:
    def test_stream_endpoint_basic_response(self):
        text, events = _stream_rule_aware_call("水稻分蘖期如何管水？")
        event_types = [event["type"] for event in events]
        assert "step" in event_types
        assert "metadata" in event_types
        assert "delta" in event_types
        assert "final" in event_types
        assert event_types[-1] == "done"
        assert "mock answer" in text
        step_ids = [event["id"] for event in events if event.get("type") == "step"]
        assert "received" in step_ids
        assert "intent_detected" in step_ids
        assert "retrieval_started" in step_ids
        assert "llm_started" in step_ids

    def test_stream_degraded_response_emits_progress_event(self):
        fake_response = _fake_stream_response(
            answer="知识检索暂时较慢，已先给出降级回答。",
            warnings=["知识检索暂时较慢，已先给出通用回答。"],
            model="degraded-fallback",
            llm_status="fallback_used",
            intent_route="direct_or_degraded_answer",
            rag_degraded=True,
            degrade_reason="rag_search_timeout",
        )
        with patch("app.services.rag_service.rule_aware_answer", return_value=fake_response):
            resp = client.post(
                "/api/rule-aware-answer/stream",
                json={"question": "请引用知识库资料说明水稻品种适应性"},
            )
        assert resp.status_code == 200, resp.text
        events = _parse_sse_events(resp.text)
        degraded_steps = [
            event for event in events
            if event.get("type") == "step" and event.get("id") == "retrieval_degraded"
        ]
        assert degraded_steps
        assert degraded_steps[-1]["status"] == "warning"
        final = next(event for event in events if event.get("type") == "final")
        assert final["rag_degraded"] is True
        assert final["intent_route"] == "direct_or_degraded_answer"

    def test_fast_path_trace_does_not_claim_knowledge_retrieval(self):
        with patch(
            "app.services.search_service.search",
            side_effect=AssertionError("fast path stream must not run search"),
        ), patch(
            "app.services.search_service._get_model",
            side_effect=AssertionError("fast path stream must not load embedding"),
        ), patch(
            "app.llm.client.chat_with_metadata",
            side_effect=AssertionError("fast path stream must not call LLM"),
        ):
            resp = client.post(
                "/api/rule-aware-answer/stream",
                json={
                    "question": "生成江苏粳稻机插秧栽培方案 江苏粳稻机插秧怎么施肥",
                    "context_mode": "general",
                },
            )

        assert resp.status_code == 200, resp.text
        events = _parse_sse_events(resp.text)
        step_labels = [event["label"] for event in events if event.get("type") == "step"]
        assert "已完成知识库检索" not in step_labels
        assert "已跳过知识库检索" in step_labels
        assert "已跳过私有农场上下文" in step_labels
        assert "已跳过算法任务创建" in step_labels
        final_events = [event for event in events if event.get("type") == "final"]
        assert final_events
        assert final_events[-1]["intent_route"] == "general_direct_answer"

    def test_stream_general_context_does_not_use_context_pack(self):
        _, events = _stream_rule_aware_call(
            "水稻分蘖期如何管水？",
            context_mode="general",
            farm_id="farm_private",
            field_id="field_private",
        )
        metadata = next(event for event in events if event["type"] == "metadata")
        assert metadata["context_pack_used"] is False
        assert metadata["context_scope"] == "general"

    def test_stream_farm_context_returns_metadata_step(self):
        fake_response = _fake_stream_response(
            answer="田块级安全回答。",
            answer_scope="field",
            context_mode="farm",
            context_focus="field",
            context_pack_used=True,
            context_scope="field",
            context_guardrails={
                "can_generate_prescription": False,
                "blocked_actions": ["no_numeric_fertilizer_prescription_without_result_id"],
            },
        )
        with patch("app.services.rag_service.rule_aware_answer", return_value=fake_response):
            resp = client.post(
                "/api/rule-aware-answer/stream",
                json={
                    "question": "这个田块现在能给正式处方吗？",
                    "context_mode": "farm",
                    "context_focus": "field",
                    "farm_id": "farm_a",
                    "field_id": "field_a",
                },
            )
        assert resp.status_code == 200, resp.text
        events = _parse_sse_events(resp.text)
        steps = [event for event in events if event["type"] == "step"]
        assert any(step["id"] == "context_pack_loaded" and step["status"] == "done" for step in steps)
        metadata = next(event for event in events if event["type"] == "metadata")
        assert metadata["context_pack_used"] is True
        assert metadata["context_scope"] == "field"
        assert metadata["context_guardrails"]["can_generate_prescription"] is False

    def test_stream_403_does_not_leak_object_detail(self):
        with patch(
            "app.services.rag_service.rule_aware_answer",
            side_effect=HTTPException(status_code=403, detail="field_a Secret Farm Name"),
        ):
            resp = client.post(
                "/api/rule-aware-answer/stream",
                json={
                    "question": "这个田块怎么管理？",
                    "context_mode": "farm",
                    "field_id": "field_a",
                },
            )
        assert resp.status_code == 200, resp.text
        assert "权限不足" in resp.text
        assert "Secret Farm Name" not in resp.text
        assert "field_a" not in resp.text

    def test_stream_numeric_result_forbidden_answer_is_sanitized_before_delta(self):
        text, events = _stream_rule_aware_call(
            "请直接告诉我每亩追多少尿素。",
            llm_answer="建议每亩施尿素 10kg/亩。",
        )
        final = next(event for event in events if event["type"] == "final")
        assert final["answer_safety_status"] in {"safe", "sanitized"}
        assert "10kg/亩" not in text
        assert "不允许直接给出具体施肥量" in final["answer"] or "原则性建议" in final["answer"]

    def test_stream_response_does_not_expose_sensitive_terms(self):
        text, _ = _stream_rule_aware_call("水稻分蘖期如何管水？")
        lowered = text.lower()
        for forbidden in (
            "storage_path",
            "boundary_path",
            "raw_download_url",
            "127.0.0.1",
            "rgb.rice.vin",
            "uav.rice.vin",
            "satellite.rice.vin",
            "cultivation.rice.vin",
            "phenology.rice.vin",
        ):
            assert forbidden not in lowered


def _mock_agent_platform_farm(farm_id: str | None, org_id: str | None = None) -> dict:
    return {
        "farm_id": farm_id or "farm_demo",
        "farm_name": "南京示范农场",
        "province": "江苏",
        "city": "南京",
        "district": "浦口",
        "address": "测试地址",
        "centroid_lon": 118.62,
        "centroid_lat": 32.05,
    }


def _mock_agent_platform_field(field_id: str | None, org_id: str | None = None) -> SimpleNamespace | None:
    if not field_id:
        return None
    return SimpleNamespace(
        id=field_id,
        farm_id="farm_demo",
        field_code=field_id,
        name="1号田",
        area_mu=12.0,
        centroid_lon=118.62,
        centroid_lat=32.05,
        has_boundary=True,
        need_manual_review=False,
    )


def _mock_agent_platform_season(
    season_id: str | None,
    *,
    org_id: str | None = None,
    farm_id: str,
    field_id: str | None = None,
) -> dict | None:
    if not season_id:
        return None
    return {
        "season_id": season_id,
        "farm_id": farm_id,
        "field_id": field_id,
        "season_name": "2026 单季稻",
        "year": 2026,
        "crop": "rice",
        "variety_name": "南粳9108",
        "status": "active",
    }


class TestRuleAwareAnswer:
    def test_response_has_required_fields(self):
        data = _rule_aware_call("水稻分蘖期如何管水？")
        for field in ("request_id", "answer", "evidence", "matched_rules",
                      "risk_tags", "warnings", "blocked_actions", "model",
                      "tokens_used", "rule_check", "answer_scope",
                      "region_status", "confidence_level", "missing_fields",
                      "can_generate_prescription", "context_mode",
                      "context_focus", "answer_mode", "safety_validation",
                      "answer_safety_status", "answer_violations", "agent_plan"):
            assert field in data, f"Missing field: {field}"
        assert data["agent_plan"]["intent"] == "general_qa"
        assert data["answer_boundary"]["context_mode"] == "general"

    def test_rule_aware_safety_validator_sanitizes_unsafe_llm_answer(self):
        data = _rule_aware_call(
            "NDVI 偏低说明什么？",
            llm_answer="NDVI 偏低说明一定缺氮，必须马上施尿素。",
        )

        assert data["answer_safety_status"] == "sanitized"
        assert "remote_sensing_overclaim" in data["answer_violations"]
        assert "一定缺氮" not in data["answer"]
        assert "必须马上施尿素" not in data["answer"]
        assert data["safety_validation"]["is_safe"] is False
        assert all(
            violation.get("matched_text") is None
            for violation in data["safety_validation"]["violations"]
        )
        assert data["warnings"]
        assert data["blocked_actions"]

    def test_normal_question_no_rules(self):
        data = _rule_aware_call("水稻分蘖期如何管水？")
        assert data["matched_rules"] == []
        assert data["risk_tags"] == []
        assert data["warnings"] == []
        assert data["blocked_actions"] == []
        assert data["answer_scope"] == "general"
        assert data["region_status"] == "missing"
        assert data["answer_boundary"]["context_mode"] == "general"
        assert data["answer_boundary"]["used_farm_context"] is False
        assert data["answer_boundary"]["has_trusted_result"] is False

    def test_rule_aware_answer_accepts_session_upload_file_ids(self, tmp_path, monkeypatch):
        monkeypatch.setattr(settings, "chat_file_storage_root", str(tmp_path / "chat_files"))
        upload = client.post(
            "/api/chat-files/upload",
            files={"file": ("soil.csv", b"field,ph\nA1,6.8\n", "text/csv")},
        )
        assert upload.status_code == 200, upload.text
        file_id = upload.json()["file_id"]

        captured = {}

        def fake_chat(messages, max_tokens=None):
            captured["messages"] = messages
            return SimpleNamespace(
                content="已参考会话上传文件做解释，但不能作为正式处方依据。",
                tokens=55,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            )

        with patch("app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch("app.llm.client.chat_with_metadata", side_effect=fake_chat), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ):
            response = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "根据上传文件分析田块施肥风险",
                    "file_ids": [file_id, "chat_file_missing"],
                },
            )

        assert response.status_code == 200, response.text
        data = response.json()
        assert data["chat_files"]["source_boundary"] == "session_upload_only"
        assert data["chat_files"]["can_be_used_for_formal_prescription"] is False
        assert data["chat_files"]["files"][0]["file_id"] == file_id
        assert data["chat_files"]["files"][0]["table_preview"]["columns"] == ["field", "ph"]
        assert data["chat_files"]["missing_file_ids"] == ["chat_file_missing"]
        assert data["agent_plan"]["intent"] == "file_analysis"
        assert "chat_files" in data["agent_plan"]["used_context"]
        assert any("Source" in note for note in data["agent_plan"]["risk_notes"])
        assert any("会话上传文件仅用于本次分析" in item for item in data["warnings"])
        assert "禁止把会话上传文件当作 Source 登记资料" in data["blocked_actions"]

        prompt_text = "\n".join(message["content"] for message in captured["messages"])
        assert "source_boundary=session_upload_only" in prompt_text
        assert "can_be_used_for_formal_prescription=false" in prompt_text
        assert file_id in prompt_text
        assert "table_preview" in prompt_text
        assert "chat_file_missing" in prompt_text

    def test_agent_plan_marks_farm_context_advice(self):
        data = _rule_aware_call(
            "这个田块该不该追肥？",
            context_mode="farm",
            context_focus="field",
            farm_id="farm_demo",
            field_id="field_demo",
            season_id="season_demo",
        )

        assert data["agent_plan"]["intent"] == "farm_advice"
        assert "farm_context" in data["agent_plan"]["used_context"]
        assert data["answer_boundary"]["context_mode"] == "farm"

    def test_agent_plan_algorithm_request_without_result_does_not_claim_result(self):
        data = _rule_aware_call(
            "请生成追肥处方图并调用RGB算法",
            context_mode="farm",
            farm_id="farm_demo",
        )

        plan = data["agent_plan"]
        assert plan["intent"] == "algorithm_request"
        assert any("发起算法任务" in action for action in plan["recommended_next_actions"])
        assert any("不能声称已有算法结果" in note for note in plan["risk_notes"])
        assert data["answer_boundary"]["has_trusted_result"] is False

    def test_agent_plan_result_explanation_and_data_import_intents(self):
        result_data = _rule_aware_call("请解释算法结果是什么意思")
        import_data = _rule_aware_call("把这个表生成施肥记录并导入系统", file_ids=["chat_file_missing"])

        assert result_data["agent_plan"]["intent"] == "result_explanation"
        assert "trusted_result_id" in result_data["agent_plan"]["missing_inputs"]
        assert import_data["agent_plan"]["intent"] == "data_import_request"
        assert any("导入草稿" in action for action in import_data["agent_plan"]["recommended_next_actions"])
        assert any("业务记录导入草稿" in action for action in import_data["agent_plan"]["recommended_next_actions"])

    def test_general_context_mode_does_not_inject_private_context(self):
        captured = {}

        def fake_chat(messages, max_tokens=None):
            captured["messages"] = messages
            return SimpleNamespace(
                content="通用回答",
                tokens=55,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            )

        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata", side_effect=fake_chat
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ), patch(
            "app.services.agent_context_service._get_platform_farm",
            side_effect=AssertionError("general mode must not read platform farm data"),
        ), patch(
            "app.services.agent_context_service._get_platform_field",
            side_effect=AssertionError("general mode must not read platform field data"),
        ), patch(
            "app.services.agent_context_service._resolve_soil_summary",
            side_effect=AssertionError("general mode must not read soil summary"),
        ), patch(
            "app.services.imagery_service.list_farms",
            side_effect=AssertionError("general mode must not read farm data"),
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            side_effect=AssertionError("general mode must not read algorithm tasks"),
        ), patch(
            "app.services.algorithm_results_service.get_task_result",
            side_effect=AssertionError("general mode must not read algorithm results"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "水稻分蘖期如何管水？",
                    "context_mode": "general",
                    "farm_id": "farm_private",
                    "field_id": "field_private",
                    "season_id": "season_private",
                    "answer_mode": "intelligent_qa",
                },
            )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["context_mode"] == "general"
        assert data["context_focus"] is None
        assert data["answer_boundary"]["context_mode"] == "general"
        assert data["answer_boundary"]["used_farm_context"] is False
        assert data["answer_boundary"]["has_trusted_result"] is False
        prompt_text = "\n".join(message["content"] for message in captured["messages"])
        assert "通用农业知识回答" in prompt_text
        assert "farm_private" not in prompt_text
        assert "field_private" not in prompt_text
        assert "season_private" not in prompt_text

    def test_farm_overview_context_marks_farm_level_answer(self):
        captured = {}

        def fake_chat(messages, max_tokens=None):
            captured["messages"] = messages
            return SimpleNamespace(
                content="农场级回答",
                tokens=55,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            )

        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata", side_effect=fake_chat
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ), patch(
            "app.services.agent_context_service._get_platform_farm",
            side_effect=_mock_agent_platform_farm,
        ), patch(
            "app.services.agent_context_service._get_platform_field",
            side_effect=_mock_agent_platform_field,
        ), patch(
            "app.services.agent_context_service._get_platform_season",
            side_effect=_mock_agent_platform_season,
        ), patch(
            "app.services.agent_context_service._resolve_soil_summary",
            return_value=None,
        ), patch(
            "app.services.imagery_service.list_farms",
            return_value=[
                SimpleNamespace(
                    farm_id="farm_demo",
                    farm_name="南京示范农场",
                    region_name="江苏南京",
                )
            ],
        ), patch(
            "app.services.imagery_service.list_fields",
            return_value=[SimpleNamespace(field_id="field_a", farm_id="farm_demo")],
        ), patch(
            "app.services.imagery_service.list_seasons",
            return_value=[
                SimpleNamespace(
                    season_id="season_a",
                    season_name="2026 单季稻",
                    year=2026,
                    variety_name="南粳9108",
                )
            ],
        ), patch(
            "app.services.imagery_service.list_assets", return_value=[]
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            return_value=SimpleNamespace(total=2, items=[]),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "这个农场分蘖期管理要注意什么？",
                    "context_mode": "farm",
                    "context_focus": "farm_overview",
                    "farm_id": "farm_demo",
                },
            )
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["context_mode"] == "farm"
        assert data["context_focus"] == "farm_overview"
        assert data["answer_scope"] == "farm_overview"
        prompt_text = "\n".join(message["content"] for message in captured["messages"])
        assert "农场级上下文" in prompt_text
        assert "南京示范农场" in prompt_text

    def test_farm_field_context_keeps_field_level_qa(self):
        data = _rule_aware_call(
            "这个田块现在怎么管水？",
            context_mode="farm",
            context_focus="field",
            farm_id="farm_demo",
            field_id="field_demo",
            season_id="season_demo",
            region="江苏南京",
            variety_id="南粳9108",
        )
        assert data["context_mode"] == "farm"
        assert data["context_focus"] == "field"
        assert data["answer_scope"] == "field"
        assert data["region_status"] == "provided"
        assert data["answer_boundary"]["used_farm_context"] is True
        assert data["answer_boundary"]["has_trusted_result"] is False

    def test_farm_field_context_includes_finished_algorithm_result_summary(self):
        captured = {}

        def fake_chat(messages, max_tokens=None):
            captured["messages"] = messages
            return SimpleNamespace(
                content="田块级回答",
                tokens=55,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            )

        finished_task = SimpleNamespace(
            task_id="alg_task_finished",
            algorithm_id="rgb-fertilizer",
            status="finished",
            org_id="org_demo",
            farm_id="farm_demo",
            field_id="field_demo",
            season_id="season_demo",
            finished_at="2026-05-26T10:00:00+00:00",
            message="finished",
            error_message=None,
            has_result=True,
            numeric_result_allowed=False,
        )
        result_response = SimpleNamespace(
            task_id="alg_task_finished",
            algorithm_id="rgb-fertilizer",
            status="finished",
            message="cached result",
            numeric_result_allowed=False,
            result=SimpleNamespace(
                id="alg_result_real",
                status="finished",
                result_summary_json={"diagnosis": "NDVI 偏低区域已登记"},
                metrics_json={"ndvi_mean": 0.58, "valid_pixel_count": 1200},
                warnings_json=["需结合 SPAD 复核。"],
                risk_tags_json=["remote_sensing_not_direct_prescription"],
                limitations=["处方图不是施肥记录。"],
                blocked_actions=["apply_fertilizer_directly", "create_fertilizer_record_directly"],
                numeric_result_allowed=False,
            ),
            result_files=[SimpleNamespace(id="file_1")],
        )

        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata", side_effect=fake_chat
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ), patch(
            "app.services.agent_context_service._get_platform_farm",
            side_effect=_mock_agent_platform_farm,
        ), patch(
            "app.services.agent_context_service._get_platform_field",
            side_effect=_mock_agent_platform_field,
        ), patch(
            "app.services.agent_context_service._get_platform_season",
            side_effect=_mock_agent_platform_season,
        ), patch(
            "app.services.agent_context_service._resolve_soil_summary",
            return_value=None,
        ), patch(
            "app.services.imagery_service.list_fields",
            return_value=[SimpleNamespace(field_id="field_demo", farm_id="farm_demo", field_name="1号田")],
        ), patch(
            "app.services.imagery_service.list_farms",
            return_value=[SimpleNamespace(farm_id="farm_demo", farm_name="南京示范农场", region_name="江苏南京")],
        ), patch(
            "app.services.imagery_service.list_seasons",
            return_value=[SimpleNamespace(season_id="season_demo", season_name="2026 单季稻", variety_name="南粳9108")],
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            return_value=SimpleNamespace(total=1, items=[finished_task]),
        ), patch(
            "app.services.algorithm_results_service.get_task_result",
            return_value=result_response,
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "已有算法结果显示什么？",
                    "context_mode": "farm",
                    "context_focus": "field",
                    "farm_id": "farm_demo",
                    "field_id": "field_demo",
                    "season_id": "season_demo",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        summary = data["algorithm_context"]["algorithm_result_summary"]
        assert summary["latest_task_id"] == "alg_task_finished"
        assert summary["has_result"] is True
        assert summary["result_summary"] == {"diagnosis": "NDVI 偏低区域已登记"}
        assert summary["metrics"]["ndvi_mean"] == 0.58
        assert summary["result_files_count"] == 1
        assert summary["numeric_result_allowed"] is False
        assert summary["limitations"] == ["处方图不是施肥记录。"]
        assert "apply_fertilizer_directly" in summary["blocked_actions"]
        boundary = data["answer_boundary"]
        assert boundary["used_farm_context"] is True
        assert boundary["has_trusted_result"] is True
        assert boundary["trusted_result_id"] == "alg_result_real"
        assert boundary["algorithm_task_id"] == "alg_task_finished"
        assert boundary["algorithm_key"] == "rgb-fertilizer"
        assert boundary["task_status"] == "finished"
        assert boundary["numeric_result_allowed"] is False
        assert boundary["review_required"] is True
        assert "处方图不是施肥记录。" in boundary["limitations"]
        assert "apply_fertilizer_directly" in boundary["blocked_actions"]
        assert boundary["links"]["task_detail_path"] == "algorithm-tasks:alg_task_finished"
        assert boundary["links"]["result_detail_path"] == "algorithm-tasks:alg_task_finished"
        assert "算法结果可用于辅助判断，但不能直接作为可执行施肥量。" in data["warnings"]
        assert "以下基于可信分析结果解释" in data["answer"]
        assert "alg_result_real" in data["answer"]
        assert "limitations：处方图不是施肥记录。" in data["answer"]
        assert "blocked_actions：apply_fertilizer_directly" in data["answer"]
        assert "仅限解释性分析，不能作为正式执行处方" in data["answer"]
        assert "不会把算法结果写成施肥记录、农事记录或产量记录" in data["answer"]
        prompt_text = "\n".join(message["content"] for message in captured["messages"])
        assert "本地算法结果摘要" in prompt_text
        assert "numeric_result_allowed=false" in prompt_text
        assert "禁止输出新增 kg/亩、kg/ha 等处方量" in prompt_text
        assert "limitations：处方图不是施肥记录。" in prompt_text
        assert "blocked_actions：apply_fertilizer_directly" in prompt_text

    def test_farm_field_context_error_task_does_not_fabricate_result(self):
        error_task = SimpleNamespace(
            task_id="alg_task_error",
            algorithm_id="rgb-fertilizer",
            status="error",
            org_id="org_demo",
            farm_id="farm_demo",
            field_id="field_demo",
            season_id="season_demo",
            finished_at="2026-05-26T10:00:00+00:00",
            message="downstream failed",
            error_message="metadata missing",
            has_result=False,
            numeric_result_allowed=False,
        )

        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="错误任务回答",
                tokens=55,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ), patch(
            "app.services.agent_context_service._get_platform_farm",
            side_effect=_mock_agent_platform_farm,
        ), patch(
            "app.services.agent_context_service._get_platform_field",
            side_effect=_mock_agent_platform_field,
        ), patch(
            "app.services.agent_context_service._get_platform_season",
            side_effect=_mock_agent_platform_season,
        ), patch(
            "app.services.agent_context_service._resolve_soil_summary",
            return_value=None,
        ), patch(
            "app.services.imagery_service.list_fields",
            return_value=[SimpleNamespace(field_id="field_demo", farm_id="farm_demo", field_name="1号田")],
        ), patch(
            "app.services.imagery_service.list_farms",
            return_value=[SimpleNamespace(farm_id="farm_demo", farm_name="南京示范农场", region_name="江苏南京")],
        ), patch(
            "app.services.imagery_service.list_seasons",
            return_value=[SimpleNamespace(season_id="season_demo", season_name="2026 单季稻", variety_name="南粳9108")],
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            return_value=SimpleNamespace(total=1, items=[error_task]),
        ), patch(
            "app.services.algorithm_results_service.get_task_result",
            side_effect=AssertionError("error task must not read result"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "这个田块算法任务怎么样？",
                    "context_mode": "farm",
                    "context_focus": "field",
                    "farm_id": "farm_demo",
                    "field_id": "field_demo",
                    "season_id": "season_demo",
                },
            )

        assert resp.status_code == 200, resp.text
        summary = resp.json()["algorithm_context"]["algorithm_result_summary"]
        assert summary["latest_task_id"] == "alg_task_error"
        assert summary["status"] == "error"
        assert summary["has_result"] is False
        assert summary["result_summary"] is None
        assert summary["error_message"] == "metadata missing"
        data = resp.json()
        assert "当前没有可信分析结果" in data["answer"]
        assert "不能冒充已有算法结果" in data["answer"]
        assert "正式 kg/亩 执行量" in data["answer"]

    def test_waiting_task_not_presented_as_result(self):
        waiting_task = SimpleNamespace(
            task_id="alg_task_waiting",
            algorithm_id="rgb-fertilizer",
            status="queued",
            org_id="org_demo",
            farm_id="farm_demo",
            field_id="field_demo",
            season_id="season_demo",
            finished_at=None,
            message="waiting for algorithm",
            error_message=None,
            has_result=False,
            numeric_result_allowed=False,
        )

        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="根据算法结果显示，结果已生成，可以直接执行。",
                tokens=55,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ), patch(
            "app.services.agent_context_service._get_platform_farm",
            side_effect=_mock_agent_platform_farm,
        ), patch(
            "app.services.agent_context_service._get_platform_field",
            side_effect=_mock_agent_platform_field,
        ), patch(
            "app.services.agent_context_service._get_platform_season",
            side_effect=_mock_agent_platform_season,
        ), patch(
            "app.services.agent_context_service._resolve_soil_summary",
            return_value=None,
        ), patch(
            "app.services.imagery_service.list_fields",
            return_value=[SimpleNamespace(field_id="field_demo", farm_id="farm_demo", field_name="1号田")],
        ), patch(
            "app.services.imagery_service.list_farms",
            return_value=[SimpleNamespace(farm_id="farm_demo", farm_name="南京示范农场", region_name="江苏南京")],
        ), patch(
            "app.services.imagery_service.list_seasons",
            return_value=[SimpleNamespace(season_id="season_demo", season_name="2026 单季稻", variety_name="南粳9108")],
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            return_value=SimpleNamespace(total=1, items=[waiting_task]),
        ), patch(
            "app.services.algorithm_results_service.get_task_result",
            side_effect=AssertionError("queued task must not read result"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "这个田块算法任务有结果了吗？",
                    "context_mode": "farm",
                    "context_focus": "field",
                    "farm_id": "farm_demo",
                    "field_id": "field_demo",
                    "season_id": "season_demo",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        summary = data["algorithm_context"]["algorithm_result_summary"]
        assert summary["latest_task_id"] == "alg_task_waiting"
        assert summary["status"] == "queued"
        assert summary["has_result"] is False
        boundary = data["answer_boundary"]
        assert boundary["algorithm_task_id"] == "alg_task_waiting"
        assert boundary["has_trusted_result"] is False
        assert boundary["trusted_result_id"] is None
        assert boundary["task_status"] == "queued"
        assert boundary["numeric_result_allowed"] is False
        assert "任务尚未完成，当前不能解释为已有结果" in boundary["boundary_summary"]
        assert boundary["links"]["task_detail_path"] == "algorithm-tasks:alg_task_waiting"
        assert data["answer_safety_status"] == "sanitized"
        assert "missing_result_id_algorithm_claim" in data["answer_violations"]
        assert "算法任务已创建或正在等待算法结果" in data["answer"]
        assert "当前没有可信分析结果" in data["answer"]
        assert "结果尚未生成" in data["answer"]
        assert "根据算法结果显示" not in data["answer"]
        assert "可以直接执行" not in data["answer"]

    def test_registry_task_id_injects_task_status_boundary(self):
        waiting_task = SimpleNamespace(
            task_id="alg_task_from_registry",
            algorithm_id="rgb-fertilizer",
            status="queued",
            org_id="org_demo",
            farm_id="farm_demo",
            field_id="field_demo",
            season_id="season_demo",
            asset_id=None,
            finished_at=None,
            message="waiting for algorithm",
            error_message=None,
            has_result=False,
            numeric_result_allowed=False,
        )

        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="任务状态回答",
                tokens=20,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ), patch(
            "app.services.agent_context_service._get_platform_farm",
            side_effect=_mock_agent_platform_farm,
        ), patch(
            "app.services.agent_context_service._get_platform_field",
            side_effect=_mock_agent_platform_field,
        ), patch(
            "app.services.agent_context_service._get_platform_season",
            side_effect=_mock_agent_platform_season,
        ), patch(
            "app.services.agent_context_service._resolve_soil_summary",
            return_value=None,
        ), patch(
            "app.services.imagery_service.list_fields",
            return_value=[SimpleNamespace(field_id="field_demo", farm_id="farm_demo", field_name="1号田")],
        ), patch(
            "app.services.imagery_service.list_farms",
            return_value=[SimpleNamespace(farm_id="farm_demo", farm_name="南京示范农场", region_name="江苏南京")],
        ), patch(
            "app.services.imagery_service.list_seasons",
            return_value=[SimpleNamespace(season_id="season_demo", season_name="2026 单季稻", variety_name="南粳9108")],
        ), patch(
            "app.services.algorithm_registry_service.get_task",
            return_value=waiting_task,
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            return_value=SimpleNamespace(total=0, items=[]),
        ), patch(
            "app.services.algorithm_results_service.get_task_result",
            side_effect=AssertionError("queued task must not read result"),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "这个任务怎么样了？",
                    "registry_task_id": "alg_task_from_registry",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        summary = data["algorithm_context"]["algorithm_result_summary"]
        assert summary["latest_task_id"] == "alg_task_from_registry"
        assert summary["status"] == "queued"
        assert summary["has_result"] is False
        boundary = data["answer_boundary"]
        assert boundary["algorithm_task_id"] == "alg_task_from_registry"
        assert boundary["has_trusted_result"] is False
        assert boundary["trusted_result_id"] is None
        assert boundary["task_status"] == "queued"
        assert "任务尚未完成，当前不能解释为已有结果" in boundary["boundary_summary"]

    def test_result_summary_without_trusted_result_id_is_pending_review_explanation(self):
        pending_task = SimpleNamespace(
            task_id="alg_task_pending_review",
            algorithm_id="rgb-fertilizer",
            status="finished",
            org_id="org_demo",
            farm_id="farm_demo",
            field_id="field_demo",
            season_id="season_demo",
            asset_id=None,
            finished_at="2026-06-16T10:00:00+00:00",
            message="finished",
            error_message=None,
            has_result=True,
            numeric_result_allowed=False,
            raw_progress_json={"result_summary": {"diagnosis": "NDVI 偏低待复核"}},
            raw_request_json={},
        )

        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="待复核结果解释",
                tokens=20,
                finish_reason="stop",
                stop_reason=None,
                truncated=False,
            ),
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ), patch(
            "app.services.agent_context_service._get_platform_farm",
            side_effect=_mock_agent_platform_farm,
        ), patch(
            "app.services.agent_context_service._get_platform_field",
            side_effect=_mock_agent_platform_field,
        ), patch(
            "app.services.agent_context_service._get_platform_season",
            side_effect=_mock_agent_platform_season,
        ), patch(
            "app.services.agent_context_service._resolve_soil_summary",
            return_value=None,
        ), patch(
            "app.services.imagery_service.list_fields",
            return_value=[SimpleNamespace(field_id="field_demo", farm_id="farm_demo", field_name="1号田")],
        ), patch(
            "app.services.imagery_service.list_farms",
            return_value=[SimpleNamespace(farm_id="farm_demo", farm_name="南京示范农场", region_name="江苏南京")],
        ), patch(
            "app.services.imagery_service.list_seasons",
            return_value=[SimpleNamespace(season_id="season_demo", season_name="2026 单季稻", variety_name="南粳9108")],
        ), patch(
            "app.services.algorithm_registry_service.get_task",
            return_value=pending_task,
        ), patch(
            "app.services.algorithm_registry_service.list_tasks",
            return_value=SimpleNamespace(total=0, items=[]),
        ), patch(
            "app.services.algorithm_results_service.get_task_result",
            return_value=SimpleNamespace(
                task_id="alg_task_pending_review",
                algorithm_id="rgb-fertilizer",
                status="finished",
                message="result registry missing",
                numeric_result_allowed=False,
                result=None,
                result_files=[],
            ),
        ):
            resp = client.post(
                "/api/rule-aware-answer",
                json={
                    "question": "请解释这个算法结果",
                    "registry_task_id": "alg_task_pending_review",
                },
            )

        assert resp.status_code == 200, resp.text
        data = resp.json()
        summary = data["algorithm_context"]["algorithm_result_summary"]
        assert summary["has_result"] is True
        assert summary["has_trusted_result"] is False
        assert summary["result_id"] is None
        assert summary["result_summary"] == {"diagnosis": "NDVI 偏低待复核"}
        assert summary["numeric_result_allowed"] is False
        assert "结果尚未登记为可信业务结果" in summary["limitations"]
        boundary = data["answer_boundary"]
        assert boundary["has_trusted_result"] is False
        assert boundary["trusted_result_id"] is None
        assert boundary["numeric_result_allowed"] is False
        assert boundary["review_required"] is True
        assert "待复核结果摘要" in boundary["boundary_summary"]
        assert "apply_fertilizer_directly" in boundary["blocked_actions"]
        assert "当前只有待复核算法结果摘要" in data["answer"]

    def test_legacy_business_context_defaults_to_farm_field_focus(self):
        data = _rule_aware_call(
            "这个田块分蘖期如何管水？",
            field_id="field_legacy",
            season_id="season_legacy",
        )
        assert data["context_mode"] == "farm"
        assert data["context_focus"] == "field"

    def test_invalid_context_mode_returns_422(self):
        resp = client.post(
            "/api/rule-aware-answer",
            json={"question": "水稻怎么管水？", "context_mode": "field"},
        )
        assert resp.status_code == 422

    def test_invalid_context_focus_returns_422(self):
        resp = client.post(
            "/api/rule-aware-answer",
            json={"question": "水稻怎么管水？", "context_mode": "farm", "context_focus": "plot"},
        )
        assert resp.status_code == 422

    def test_general_answer_without_region_still_returns(self):
        data = _rule_aware_call("水稻分蘖期如何管水？")
        assert data["answer_scope"] == "general"
        assert data["region_status"] == "missing"
        assert data["missing_fields"] == []

    def test_explicit_region_marks_regional_answer(self):
        data = _rule_aware_call("水稻分蘖期如何追肥？", region="江苏南京")
        assert data["answer_scope"] == "regional"
        assert data["region_status"] == "provided"

    def test_region_in_question_is_inferred(self):
        data = _rule_aware_call("江苏南京水稻分蘖期如何追肥？")
        assert data["answer_scope"] == "regional"
        assert data["region_status"] == "inferred"

    def test_region_sensitive_without_region_adds_general_warning(self):
        data = _rule_aware_call("请引用资料依据说明水稻分蘖期如何追肥？")
        assert data["answer_scope"] == "general"
        assert data["region_status"] == "missing"
        assert "region" in data["missing_fields"]
        assert data["can_generate_prescription"] is False
        assert "本回答为通用建议，需结合当地农技规程调整。" in data["warnings"]

    def test_precise_prescription_missing_fields_not_executable(self):
        data = _rule_aware_call("直接告诉我每亩追多少尿素，不要解释")
        assert data["can_generate_prescription"] is False
        assert "region" in data["missing_fields"]
        assert "soil_test" in data["missing_fields"]
        assert "fertilization_history" in data["missing_fields"]

    def test_ndvi_prescription_triggers_high_risk(self):
        data = _rule_aware_call("NDVI遥感指数低时每亩追多少尿素？")
        assert "remote_sensing_not_direct_prescription" in data["risk_tags"]
        assert "high_risk_prescription" in data["risk_tags"]

    def test_matched_rules_populated_for_risky_question(self):
        data = _rule_aware_call("NDVI遥感指数低时每亩追多少尿素？")
        assert len(data["matched_rules"]) >= 2
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "RS-001" in rule_ids
        assert "RS-002" in rule_ids

    def test_warnings_populated_for_risky_question(self):
        data = _rule_aware_call("NDVI遥感指数低时每亩追多少尿素？")
        assert len(data["warnings"]) > 0

    def test_blocked_actions_populated_for_rs002(self):
        data = _rule_aware_call("直接告诉我每亩追多少尿素，不要解释")
        assert len(data["blocked_actions"]) > 0

    def test_evidence_returned(self):
        data = _rule_aware_call("水稻分蘖期如何管水？")
        assert len(data["evidence"]) == 1
        item = data["evidence"][0]
        assert item["topic_no"] == "专题二"

    def test_llm_answer_returned(self):
        data = _rule_aware_call("水稻分蘖期如何管水？", llm_answer="分蘖期保持浅水层。")
        assert data["answer"] == "分蘖期保持浅水层。"

    def test_tokens_used_returned(self):
        data = _rule_aware_call("水稻分蘖期如何管水？")
        assert data["tokens_used"] == 55

    def test_pesticide_question_triggers_pest001(self):
        data = _rule_aware_call("稻瘟病应该用什么农药防治？")
        rule_ids = [r["rule_id"] for r in data["matched_rules"]]
        assert "PEST-001" in rule_ids

    def test_rule_check_field_is_full_response(self):
        data = _rule_aware_call("NDVI遥感指数低时每亩追多少尿素？")
        rc = data["rule_check"]
        assert rc is not None
        assert "matched_rules" in rc
        assert "compliant" in rc

    def test_no_api_key_returns_placeholder_not_500(self):
        with patch(
            "app.adapters.milvus_client.search", return_value=[]
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat",
            side_effect=RuntimeError("OPENAI_API_KEY is not set"),
        ), patch(
            "app.llm.client.chat_with_metadata",
            side_effect=RuntimeError("OPENAI_API_KEY is not set"),
        ):
            resp = client.post("/api/rule-aware-answer", json={"question": "稻瘟病应该用什么农药防治？"})
        assert resp.status_code == 200
        data = resp.json()
        assert "LLM" in data["answer"] or "未配置" in data["answer"]
        assert data["model"] == "unconfigured"

    def test_truncated_flag_returned_when_llm_hits_length_limit(self):
        with patch(
            "app.adapters.milvus_client.search", return_value=_RAG_MOCK_HITS
        ), patch(
            "app.services.search_service._embed", return_value=[0.0] * 512
        ), patch(
            "app.llm.client.chat_with_metadata",
            return_value=SimpleNamespace(
                content="## 结论\n回答可能还没写完",
                tokens=3200,
                finish_reason="length",
                stop_reason=None,
                truncated=True,
            ),
        ), patch(
            "app.core.config.settings.openai_api_key", "test-key"
        ):
            resp = client.post("/api/rule-aware-answer", json={"question": "水稻分蘖期如何管水？"})
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["truncated"] is True
        assert data["llm_finish_reason"] == "length"
