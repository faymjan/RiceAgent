from __future__ import annotations

import re

from fastapi import HTTPException

from app.core.config import settings
from app.schemas.web_evidence import (
    WEB_REFERENCE_BOUNDARY,
    WebEvidenceResult,
    WebEvidenceSearchRequest,
    WebEvidenceSearchResponse,
)


WEB_REFERENCE_WARNING = "联网资料仅作为公开参考，不等于正式 Source 入库或正式处方依据"

_SENSITIVE_QUERY_PATTERNS = (
    re.compile(r"\b(?:farm_id|field_id|season_id|task_id|registry_task_id|job_id)\s*[:=：]\s*[A-Za-z0-9_\-]+", re.I),
    re.compile(r"\b(?:farm|field|season|alg_task|chat_file|import_draft)_[A-Za-z0-9_\-]+", re.I),
    re.compile(r"上传文件原文|业务记录原文|内部任务|本地路径|storage_uri|storage_path", re.I),
)


def _assert_safe_public_query(query: str) -> None:
    compact = query.strip()
    for pattern in _SENSITIVE_QUERY_PATTERNS:
        if pattern.search(compact):
            raise HTTPException(
                status_code=400,
                detail="web_evidence_query_contains_private_or_internal_identifier",
            )


def _provider_enabled() -> None:
    if not settings.web_search_enable:
        raise HTTPException(status_code=503, detail="web_evidence_search_disabled")


def _mock_results(req: WebEvidenceSearchRequest) -> list[WebEvidenceResult]:
    query = req.query.strip()
    scope_labels = {
        "agriculture": "农业公开资料",
        "policy": "政策公开资料",
        "market": "市场公开资料",
        "weather": "气象公开资料",
        "general": "公开资料",
    }
    source_by_scope = {
        "policy": ("农业农村部", "https://www.moa.gov.cn/"),
        "weather": ("中国气象局", "https://www.cma.gov.cn/"),
        "market": ("全国农产品商务信息公共服务平台", "https://nc.mofcom.gov.cn/"),
        "agriculture": ("全国农业技术推广服务中心", "https://www.natesc.org.cn/"),
        "general": ("公开信息示例源", "https://example.com/rice-agent-web-evidence"),
    }
    source_name, base_url = source_by_scope[req.scope]
    freshness_label = "近期" if req.freshness == "recent" else "公开"
    candidates = [
        WebEvidenceResult(
            title=f"{freshness_label}{scope_labels[req.scope]}：{query}",
            url=base_url,
            source_name=source_name,
            published_at=None,
            snippet=(
                f"Mock provider 返回的公开信息摘要，查询词为“{query}”。"
                "该结果只用于联调 web_reference_only 展示，不代表已完成真实联网搜索。"
            ),
            credibility="official" if req.scope in {"policy", "weather", "agriculture"} else "unknown",
            used_for_answer=False,
        ),
        WebEvidenceResult(
            title=f"{query} 公开参考资料摘录",
            url="https://example.com/public-reference",
            source_name="公开参考示例",
            published_at=None,
            snippet="第二条 mock 结果用于验证前端来源列表、边界提示和再次提问上下文。",
            credibility="unknown",
            used_for_answer=False,
        ),
    ]
    return candidates[: req.max_results]


def search_web_evidence(req: WebEvidenceSearchRequest) -> WebEvidenceSearchResponse:
    _provider_enabled()
    if not req.user_confirmed:
        raise HTTPException(status_code=400, detail="web_evidence_requires_user_confirmation")
    _assert_safe_public_query(req.query)

    provider = settings.web_search_provider.strip().lower() or "mock"
    max_results = min(req.max_results, max(1, settings.web_search_max_results))
    effective_req = req.model_copy(update={"max_results": max_results})

    if provider == "mock":
        results = _mock_results(effective_req)
    elif provider in {"bing", "tavily", "serpapi", "firecrawl"}:
        raise HTTPException(status_code=501, detail=f"web_evidence_provider_not_configured:{provider}")
    else:
        raise HTTPException(status_code=400, detail=f"unsupported_web_evidence_provider:{provider}")

    return WebEvidenceSearchResponse(
        query=effective_req.query.strip(),
        provider=provider,
        results=results,
        warnings=[
            WEB_REFERENCE_WARNING,
            "不会上传农场原始数据、用户文件原文或业务记录原文到外部搜索服务",
            "若公开资料有长期价值，应进入 Source 候选登记和审核流程",
        ],
        source_boundary=WEB_REFERENCE_BOUNDARY,
    )
