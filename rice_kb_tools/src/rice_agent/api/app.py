# ⚠️  边界说明：本文件是正式 API 服务原型，应迁移到 rice-agent-backend 项目。
# rice_kb_tools 只负责知识库构建、入库和评测工具，不作为正式后端服务运行。
# 详见 src/rice_agent/api/BOUNDARY_NOTICE.md

"""FastAPI application — Rice KB API v1（原型，待迁移至 rice-agent-backend）。"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root and scripts/ are on sys.path before any local imports
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_SCRIPTS_DIR = _PROJECT_ROOT / "scripts"
for _p in (str(_PROJECT_ROOT), str(_SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from src.rice_agent.api.schemas import (
    EvalSummaryResponse,
    EvidenceItem,
    HealthResponse,
    RagAnswerRequest,
    RagAnswerResponse,
    RouteResult,
    RuleAwareAnswerRequest,
    RuleAwareAnswerResponse,
    RuleCheckRequest,
    RuleCheckResponse,
    SearchRequest,
    SearchResponse,
)
from src.rice_agent.api import service

# ─────────────────────────────────────────────────────────────────────────────
# App
# ─────────────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Rice KB API",
    description="水稻知识库 RAG 检索与规则感知问答服务",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _to_route(route_raw: dict | None) -> RouteResult | None:
    if not route_raw:
        return None
    return RouteResult(
        recommended_topic_no=route_raw.get("recommended_topic_no"),
        recommended_topic_name=route_raw.get("recommended_topic_name", ""),
        confidence=route_raw.get("confidence", ""),
        risk_tags=route_raw.get("risk_tags", []),
        also_consider_topics=route_raw.get("also_consider_topics", []),
        matched_rules=route_raw.get("matched_rules", {}),
        reason=route_raw.get("reason", ""),
    )


def _to_evidence_list(raw: list[dict]) -> list[EvidenceItem]:
    items = []
    for e in raw:
        items.append(EvidenceItem(
            rank=int(e.get("rank", 0)),
            knowledge_id=str(e.get("knowledge_id", "")),
            topic_no=str(e.get("topic_no", "")),
            topic_name=str(e.get("topic_name", "")),
            source_title=str(e.get("source_title", "")),
            section_path=str(e.get("section_path", "")),
            section_title=str(e.get("section_title", "")),
            content=str(e.get("content", "")),
            rerank_score=float(e.get("rerank_score", 0.0)),
            candidate_source=str(e.get("candidate_source", "")),
            can_be_used_for_prescription=str(e.get("can_be_used_for_prescription", "")),
            reliability_level=str(e.get("reliability_level", "")),
        ))
    return items


# ─────────────────────────────────────────────────────────────────────────────
# Routes
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/health", response_model=HealthResponse, summary="服务健康检查")
def health() -> HealthResponse:
    data = service.get_health()
    return HealthResponse(
        status=data.get("status", "ok"),
        milvus_connected=data.get("milvus_connected", False),
        collection=data.get("collection", ""),
        total_count=data.get("total_count", 0),
        topic_counts=data.get("topic_counts", {}),
        timestamp=data.get("timestamp", ""),
    )


@app.post("/api/search", response_model=SearchResponse, summary="向量检索（不调用 LLM）")
def search(req: SearchRequest) -> SearchResponse:
    res = service.do_search(
        query=req.query,
        top_k=req.top_k,
        auto_topic_route=req.auto_topic_route,
        recall_k=req.recall_k,
        keyword_recall=req.keyword_recall,
        diversify=req.diversify,
    )
    if not res["ok"]:
        return SearchResponse(query=req.query, error=res["error"])

    data = res["data"]
    return SearchResponse(
        query=req.query,
        route=_to_route(data.get("route")),
        evidence=_to_evidence_list(data.get("evidence", [])),
        risk_tags=data.get("risk_tags", []),
        risk_hints=data.get("risk_hints", []),
    )


@app.post("/api/rag-answer", response_model=RagAnswerResponse, summary="RAG 问答（默认不调用 LLM）")
def rag_answer(req: RagAnswerRequest) -> RagAnswerResponse:
    res = service.do_rag_answer(
        query=req.query,
        top_k=req.top_k,
        llm=req.llm,
        mode=req.mode,
        recall_k=req.recall_k,
        evidence_threshold=req.evidence_threshold,
    )
    if not res["ok"]:
        return RagAnswerResponse(query=req.query, mode=req.mode, error=res["error"])

    data = res["data"]
    return RagAnswerResponse(
        query=req.query,
        mode=data.get("mode", req.mode),
        answer=data.get("answer", ""),
        route=_to_route(data.get("route")),
        evidence=_to_evidence_list(data.get("evidence", [])),
        risk_tags=data.get("risk_tags", []),
        risk_hints=data.get("risk_hints", []),
        citations=data.get("citations", []),
        llm_called=data.get("llm_called", False),
        error=data.get("error", ""),
    )


@app.post("/api/rule-check", response_model=RuleCheckResponse, summary="规则检查（不调用 LLM）")
def rule_check(req: RuleCheckRequest) -> RuleCheckResponse:
    ctx = req.user_context.model_dump()
    res = service.do_rule_check(query=req.query, user_context=ctx)
    if not res["ok"]:
        return RuleCheckResponse(query=req.query, error=res["error"])

    data = res["data"]
    return RuleCheckResponse(
        query=req.query,
        query_intent=data.get("query_intent", []),
        risk_level=data.get("risk_level", ""),
        answer_policy=data.get("answer_policy", ""),
        precise_prescription_allowed=data.get(
            "precise_prescription_allowed",
            data.get("prescription_allowed", True),
        ),
        general_guidance_allowed=data.get("general_guidance_allowed", True),
        matched_rules=data.get("matched_rules", []),
        matched_risk_boundaries=data.get("matched_risk_boundaries", []),
        required_missing_fields=data.get("required_missing_fields", []),
        required_warnings=data.get("required_warnings", []),
        summary=data.get("summary", {}),
    )


@app.post(
    "/api/rule-aware-answer",
    response_model=RuleAwareAnswerResponse,
    summary="规则感知 RAG 问答（默认不调用 LLM）",
)
def rule_aware_answer(req: RuleAwareAnswerRequest) -> RuleAwareAnswerResponse:
    ctx = req.user_context.model_dump()
    res = service.do_rule_aware_answer(
        query=req.query,
        user_context=ctx,
        top_k=req.top_k,
        llm=req.llm,
        recall_k=req.recall_k,
    )
    if not res["ok"]:
        return RuleAwareAnswerResponse(query=req.query, error=res["error"])

    data = res["data"]

    # Extract risk_warnings from rule_check required_warnings
    rule_check_data = data.get("rule_check", {})
    risk_warnings = rule_check_data.get("required_warnings", [])

    # Normalise evidence — rule_aware_answerer uses slightly different field names
    raw_evidence = data.get("evidence", [])
    normalised: list[dict] = []
    for i, e in enumerate(raw_evidence, 1):
        normalised.append({
            "rank": i,
            "knowledge_id": e.get("knowledge_id", ""),
            "topic_no": e.get("topic_no", ""),
            "topic_name": e.get("topic_name", ""),
            "source_title": e.get("source_title", e.get("source_file", "")),
            "section_path": e.get("section_path", e.get("section", "")),
            "section_title": e.get("section_title", ""),
            "content": e.get("content", e.get("text", ""))[:800],
            "rerank_score": float(e.get("rerank_score", 0.0)),
            "candidate_source": e.get("candidate_source", ""),
            "can_be_used_for_prescription": e.get("can_be_used_for_prescription", ""),
            "reliability_level": e.get("reliability_level", ""),
        })

    answer_text = data.get("answer", "") or data.get("prompt", "")

    return RuleAwareAnswerResponse(
        query=req.query,
        answer=answer_text,
        route=_to_route(data.get("topic_route")),
        rule_check=rule_check_data,
        evidence=_to_evidence_list(normalised),
        risk_warnings=risk_warnings,
        llm_called=data.get("llm_called", False),
        error=data.get("llm_error", "") or "",
    )


@app.get("/api/eval-summary", response_model=EvalSummaryResponse, summary="评测摘要（静态读取，不重跑）")
def eval_summary() -> EvalSummaryResponse:
    data = service.get_eval_summary()
    from src.rice_agent.api.schemas import EvalMetrics
    return EvalSummaryResponse(
        source_file=data["source_file"],
        total_questions=data["total_questions"],
        metrics=EvalMetrics(**data["metrics"]),
        answer_policy_distribution=data["answer_policy_distribution"],
        note=data["note"],
    )
