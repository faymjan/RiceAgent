import asyncio
import json
import time
import uuid

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.agent_context import AgentContextPackResponse
from app.schemas.rag import RagRequest, RagResponse
from app.schemas.rules import RuleAwareRequest, RuleAwareResponse, RuleAwareStreamRequest
from app.services import agent_context_service, auth_context_service, rag_service, variety_parameter_service

router = APIRouter()


@router.post("/rag-answer", response_model=RagResponse)
def rag_answer(
    req: RagRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> RagResponse:
    return rag_service.rag_answer(
        request_id=str(uuid.uuid4()),
        question=req.question,
        top_k=req.top_k,
        topic_no=req.topic_no,
        citation_requirement=req.citation_requirement,
        org_id=current_user.org_id,
    )


@router.post("/rule-aware-answer", response_model=RuleAwareResponse)
def rule_aware_answer(
    req: RuleAwareRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> RuleAwareResponse:
    algorithm_task_id = req.algorithm_task_id or req.registry_task_id
    return rag_service.rule_aware_answer(
        request_id=str(uuid.uuid4()),
        question=req.question,
        variety_id=req.variety_id,
        region=req.region,
        season=req.season,
        top_k=req.top_k,
        citation_requirement=req.citation_requirement,
        answer_mode=req.answer_mode,
        legacy_mode=req.mode,
        context_mode=req.context_mode,
        context_focus=req.context_focus,
        farm_id=req.farm_id,
        field_id=req.field_id,
        season_id=req.season_id,
        asset_id=req.asset_id,
        algorithm_task_id=algorithm_task_id,
        trusted_result_id=req.trusted_result_id,
        file_ids=req.file_ids,
        web_evidence_results=req.web_evidence_results,
        org_id=current_user.org_id,
        current_user=current_user,
    )


def _sse_payload(event: str, payload: dict) -> str:
    data = {"type": event, **payload}
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def _safe_error_message(exc: BaseException) -> str:
    if isinstance(exc, StarletteHTTPException):
        if exc.status_code == 403:
            return "权限不足，无法访问该农场、田块、任务或结果。"
        if exc.status_code == 404:
            return "请求的资源不存在或当前账号不可见。"
        return "请求无法完成，请检查参数或稍后重试。"
    return "服务处理异常，请稍后重试。"


def _answer_chunks(answer: str, size: int = 80) -> list[str]:
    if not answer:
        return []
    chunks: list[str] = []
    current = ""
    for part in answer.splitlines(keepends=True):
        if len(current) + len(part) <= size:
            current += part
        else:
            if current:
                chunks.append(current)
            while len(part) > size:
                chunks.append(part[:size])
                part = part[size:]
            current = part
    if current:
        chunks.append(current)
    return chunks


def _stream_step(step_id: str, status: str, label: str, detail: str | None = None) -> str:
    payload = {"id": step_id, "status": status, "label": label}
    if detail:
        payload["detail"] = detail
    return _sse_payload("step", payload)


async def _rule_aware_stream_events(
    *,
    req: RuleAwareStreamRequest,
    current_user: auth_context_service.CurrentUserContext,
):
    request_id = str(uuid.uuid4())
    started = time.monotonic()
    is_farm_context = req.context_mode == "farm" or bool(req.farm_id or req.field_id or req.season_id)
    parameter_query_type = variety_parameter_service.classify_parameter_query(req.resolved_question)
    if parameter_query_type != "general":
        intent_detail = (
            f"识别为{variety_parameter_service.parameter_query_label(parameter_query_type)}，"
            "会先尝试品种参数精确检索，再按模式决定是否进入知识库检索。"
        )
    else:
        intent_detail = "将判断通用回答、知识库检索或农场分析路径。"

    yield _stream_step("received", "done", "已收到问题")
    yield _stream_step("intent_detected", "done", "已识别问题类型", intent_detail)
    yield _stream_step("scope_checked", "running", "正在检查数据权限")
    if is_farm_context:
        yield _stream_step("context_pack_loaded", "running", "正在加载农场/田块安全上下文")
        yield _stream_step("algorithm_context_checked", "running", "正在检查算法任务与 result_id")
    else:
        yield _stream_step("context_pack_loaded", "done", "通用问答不加载私有农场上下文")
    yield _stream_step("retrieval_started", "running", "正在检索知识库")
    yield _stream_step("rules_checked", "running", "正在应用规则边界")
    yield _stream_step("llm_started", "running", "正在生成回答")
    yield _stream_step("answer_generating", "running", "正在生成回答")

    def _call_answer() -> RuleAwareResponse:
        algorithm_task_id = req.algorithm_task_id or req.registry_task_id
        return rag_service.rule_aware_answer(
            request_id=request_id,
            question=req.resolved_question,
            variety_id=req.variety_id,
            region=req.region,
            season=req.season,
            top_k=req.top_k,
            citation_requirement=req.citation_requirement,
            answer_mode=req.answer_mode,
            legacy_mode=req.mode,
            context_mode=req.context_mode,
            context_focus=req.context_focus,
            farm_id=req.farm_id,
            field_id=req.field_id,
            season_id=req.season_id,
            asset_id=req.asset_id,
            algorithm_task_id=algorithm_task_id,
            trusted_result_id=req.trusted_result_id,
            file_ids=req.file_ids,
            web_evidence_results=req.web_evidence_results,
            org_id=current_user.org_id,
            current_user=current_user,
        )

    task = asyncio.create_task(asyncio.to_thread(_call_answer))
    heartbeat_index = 0
    slow_retrieval_notice_sent = False
    while not task.done():
        await asyncio.sleep(1.5)
        heartbeat_index += 1
        elapsed_ms = int((time.monotonic() - started) * 1000)
        message = "仍在处理，请稍候。"
        if elapsed_ms >= 10_000:
            message = "知识检索较慢，请稍候；也可以切换 Instant 模式快速回答。"
            if not slow_retrieval_notice_sent:
                slow_retrieval_notice_sent = True
                yield _stream_step(
                    "retrieval_degraded",
                    "warning",
                    "知识检索较慢，准备降级",
                    "如果检索超时，系统会明确标记 degraded；品种参数问题会先返回待核验分析，不伪造知识库证据。",
                )
        yield _sse_payload(
            "heartbeat",
            {
                "elapsed_ms": elapsed_ms,
                "message": message,
                "sequence": heartbeat_index,
            },
        )

    try:
        response = task.result()
    except Exception as exc:
        status_code = getattr(exc, "status_code", 500)
        yield _stream_step("scope_checked", "error", "权限或资源检查未通过")
        yield _sse_payload(
            "error",
            {
                "message": _safe_error_message(exc),
                "status_code": status_code,
            },
        )
        yield _sse_payload("done", {})
        return

    yield _stream_step("scope_checked", "done", "已完成权限检查")
    is_general_direct = response.intent_route == "general_direct_answer"
    is_scope_required = response.intent_route == "farm_scope_required"
    is_degraded = bool(getattr(response, "rag_degraded", False))

    if response.context_pack_used:
        yield _stream_step("context_pack_loaded", "done", "已加载安全上下文")
        yield _stream_step("algorithm_context_checked", "done", "已检查算法任务与 result_id")
    else:
        context_label = "已跳过私有农场上下文" if is_general_direct else "通用问答不加载私有农场上下文"
        if is_scope_required:
            context_label = "缺少授权范围，未加载私有农场上下文"
        yield _stream_step("context_pack_loaded", "done", context_label)
        algorithm_label = "已跳过算法任务创建" if (is_general_direct or is_scope_required) else "通用问答不使用私有算法结果"
        yield _stream_step("algorithm_context_checked", "done", algorithm_label)
    if is_degraded:
        yield _stream_step(
            "retrieval_degraded",
            "warning",
            "知识检索较慢，已切换为降级回答",
            "本次不声称已完成知识库检索；品种参数类回答只作为待核验分析，不伪造 Source。",
        )
        retrieval_label = (
            "知识检索超时，已降级为待核验品种参数分析"
            if parameter_query_type != "general"
            else "知识检索超时，已降级为通用回答"
        )
        retrieval_status = "warning"
    else:
        retrieval_label = "已跳过知识库检索" if (is_general_direct or is_scope_required) else "已完成知识库检索"
        retrieval_status = "done"
    yield _stream_step("retrieval_started", retrieval_status, retrieval_label)
    yield _stream_step("rules_checked", "done", "已应用规则边界")
    yield _stream_step("llm_started", "done", "已生成回答" if not is_degraded else "已生成降级回答")
    yield _stream_step("answer_generating", "done", "已生成候选回答")
    yield _stream_step("answer_validating", "done", "已完成安全校验")

    response_payload = response.model_dump(mode="json")
    yield _sse_payload(
        "metadata",
        {
            "context_pack_used": response.context_pack_used,
            "context_scope": response.context_scope,
            "context_guardrails": response.context_guardrails,
            "context_unavailable_sections": response.context_unavailable_sections,
            "answer_boundary": response.answer_boundary.model_dump(mode="json") if response.answer_boundary else None,
            "agent_plan": response.agent_plan.model_dump(mode="json") if response.agent_plan else None,
            "chat_files": response.chat_files.model_dump(mode="json") if response.chat_files else None,
            "web_evidence_results": [item.model_dump(mode="json") for item in response.web_evidence_results],
            "web_evidence_used": response.web_evidence_used,
            "web_evidence_warnings": response.web_evidence_warnings,
            "answer_safety_status": response.answer_safety_status,
            "answer_violations": response.answer_violations,
            "rag_degraded": response.rag_degraded,
            "degrade_reason": response.degrade_reason,
        },
    )

    for chunk in _answer_chunks(response.answer):
        yield _sse_payload("delta", {"text": chunk})
        await asyncio.sleep(0)

    yield _sse_payload("final", response_payload)
    yield _stream_step("completed", "done", "回答完成")
    yield _sse_payload("done", {})


@router.post("/rule-aware-answer/stream")
async def rule_aware_answer_stream(
    req: RuleAwareStreamRequest,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> StreamingResponse:
    return StreamingResponse(
        _rule_aware_stream_events(req=req, current_user=current_user),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/agent/context-pack", response_model=AgentContextPackResponse)
def agent_context_pack(
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    variety_id: str | None = None,
    include_soil: bool = True,
    include_imagery: bool = True,
    include_algorithm_results: bool = True,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> AgentContextPackResponse:
    return agent_context_service.build_context_pack(
        current_user=current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        variety_id=variety_id,
        include_soil=include_soil,
        include_imagery=include_imagery,
        include_algorithm_results=include_algorithm_results,
    )
