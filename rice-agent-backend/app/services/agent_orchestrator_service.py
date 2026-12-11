from __future__ import annotations

import re
from typing import Any

from app.schemas.agent_orchestrator import (
    AgentAction,
    AgentActionId,
    AgentActionTarget,
    AgentIntent,
    AgentPlan,
    AgentUsedContext,
)
from app.schemas.chat_files import ChatFileContext
from app.services import variety_parameter_service


FILE_KEYWORDS = (
    "这个文件", "这个表", "上传的", "报告", "excel", "表格", "pdf", "图片",
    "材料", "帮我分析这个材料", "文件分析",
)
FARM_KEYWORDS = (
    "这个田块", "我的田", "当前农场", "该不该追肥", "长势", "土壤", "农事",
    "当前田块", "本田块", "这块田",
)
ALGORITHM_KEYWORDS = (
    "生成处方图", "调用算法", "发起任务", "遥感追肥", "rgb", "uav", "卫星",
    "生育期预测", "预测生育期", "预测水稻生育期", "算法任务", "追肥处方图", "算法分析",
    "多光谱", "ndvi", "ndre", "sentinel", "抽穗", "成熟", "播种日期", "移栽日期",
)
RESULT_KEYWORDS = (
    "结果是什么意思", "解释结果", "result_id", "任务结果", "算法结果",
    "处方图怎么看", "解释算法", "结果怎么看", "任务怎么样", "任务状态",
    "完成了吗", "刚才那个任务", "解释这个任务", "算法结果出来了吗",
    "处方图生成了吗", "这个结果是什么意思", "算法结果怎么看", "这个任务结果能用吗",
    "处方图怎么看", "task_id", "registry_task_id",
)
DATA_IMPORT_KEYWORDS = (
    "导入系统", "写入记录", "生成施肥记录", "农事记录", "土壤记录",
    "产量记录", "入库", "保存为记录", "把这个草稿导入", "确认写入",
    "导入施肥记录", "导入农事记录", "把这个表导入",
)
WEB_RESEARCH_KEYWORDS = (
    "查一下", "搜一下", "搜索", "联网", "网上", "最新", "近期", "新闻",
    "政策", "预警", "市场价格", "价格", "新规程", "新品种推广", "公开资料",
)
WEB_RECENT_KEYWORDS = ("最新", "近期", "预警", "新闻", "市场价格", "价格", "新规程")


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    lower = text.lower()
    return any(keyword.lower() in lower for keyword in keywords)


def _sanitize_web_query(question: str) -> str:
    value = question.strip()
    value = re.sub(r"\b(?:farm_id|field_id|season_id|task_id|registry_task_id|job_id)\s*[:=：]\s*[A-Za-z0-9_\-]+", "", value, flags=re.I)
    value = re.sub(r"\b(?:farm|field|season|alg_task|chat_file|import_draft)_[A-Za-z0-9_\-]+", "", value, flags=re.I)
    value = re.sub(r"这个田块|当前田块|我的田|本田块|上传文件原文|业务记录原文", "", value)
    value = re.sub(r"\s+", " ", value).strip(" ，,。")
    return value[:180] or "水稻 公开资料"


def _web_scope(question: str) -> str:
    if _contains_any(question, ("政策", "新规程", "补贴", "法规")):
        return "policy"
    if _contains_any(question, ("价格", "市场", "行情")):
        return "market"
    if _contains_any(question, ("天气", "气象", "台风", "降雨", "高温", "寒潮")):
        return "weather"
    if _contains_any(question, ("水稻", "病虫害", "预警", "品种", "栽培", "施肥")):
        return "agriculture"
    return "general"


def _web_freshness(question: str) -> str:
    return "recent" if _contains_any(question, WEB_RECENT_KEYWORDS) else "any"


def _algorithm_summary(algorithm_context: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(algorithm_context, dict):
        return {}
    value = algorithm_context.get("algorithm_result_summary")
    return value if isinstance(value, dict) else {}


def _has_algorithm_context(algorithm_context: dict[str, Any] | None) -> bool:
    summary = _algorithm_summary(algorithm_context)
    return bool(summary.get("latest_task_id") or summary.get("result_id") or summary.get("status"))


def _detect_algorithm_key(question: str) -> str | None:
    lower = question.lower()
    if _contains_any(question, ("uav", "无人机", "多光谱", "ndvi", "ndre")):
        return "uav_multispectral_fertilizer_prescription"
    if _contains_any(question, ("卫星", "遥感", "sentinel", "区域追肥", "全域")):
        return "satellite_fertilizer_prescription"
    if _contains_any(question, ("生育期", "抽穗", "分蘖", "成熟", "播种日期", "移栽日期")):
        return "rice_phenology_prediction"
    if _contains_any(question, ("rgb", "近地图像", "追肥处方图", "施肥处方图", "叶色", "冠层图像")):
        return "rgb_fertilizer_prescription"
    if "处方图" in lower or "追肥" in lower or "施肥" in lower:
        return "rgb_fertilizer_prescription"
    return None


def _algorithm_missing_inputs(
    *,
    algorithm_key: str | None,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
    asset_id: str | None,
) -> list[str]:
    missing: list[str] = []
    if not farm_id:
        missing.append("farm_id")
    if not field_id:
        missing.append("field_id")
    if not season_id:
        missing.append("season_id")
    if algorithm_key in {
        "rgb_fertilizer_prescription",
        "uav_multispectral_fertilizer_prescription",
        "satellite_fertilizer_prescription",
    } and not asset_id:
        missing.append("asset_id_or_imagery")
    if algorithm_key == "rice_phenology_prediction":
        missing.append("sowing_or_transplanting_date")
    return missing


def _first_table_file_id(chat_file_context: ChatFileContext | None, file_ids: list[str] | None) -> str | None:
    if chat_file_context:
        for item in chat_file_context.files:
            if item.table_preview:
                return item.file_id
    for file_id in file_ids or []:
        if file_id.startswith("chat_file_"):
            return file_id
    return None


def _action(
    action_id: AgentActionId,
    label: str,
    action_type: str,
    *,
    route: str | None = None,
    api: str | None = None,
    event: str | None = None,
    payload: dict[str, Any] | None = None,
    enabled: bool = True,
    requires_confirmation: bool = False,
    disabled_reason: str | None = None,
    risk_level: str = "low",
    boundary_note: str = "",
) -> AgentAction:
    return AgentAction(
        action_id=action_id,
        label=label,
        action_type=action_type,  # type: ignore[arg-type]
        enabled=enabled,
        requires_confirmation=requires_confirmation,
        target=AgentActionTarget(route=route, api=api, event=event),
        payload=payload or {},
        disabled_reason=disabled_reason,
        risk_level=risk_level,  # type: ignore[arg-type]
        boundary_note=boundary_note,
    )


def _dedupe_actions(actions: list[AgentAction]) -> list[AgentAction]:
    seen: set[str] = set()
    unique: list[AgentAction] = []
    for action in actions:
        key = f"{action.action_id}:{action.target.route}:{action.target.api}:{action.target.event}:{action.payload}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(action)
    return unique


def _build_agent_actions(
    *,
    intent: AgentIntent,
    file_ids: list[str] | None,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
    asset_id: str | None,
    algorithm_task_id: str | None,
    question: str,
    evidence_count: int,
    web_evidence_count: int,
    chat_file_context: ChatFileContext | None,
    algorithm_context: dict[str, Any] | None,
    import_draft_id: str | None,
    import_draft_target_type: str | None,
) -> list[AgentAction]:
    actions: list[AgentAction] = []
    table_file_id = _first_table_file_id(chat_file_context, file_ids)
    summary = _algorithm_summary(algorithm_context)
    latest_task_id = str(summary.get("latest_task_id") or algorithm_task_id or "").strip()
    trusted_result_id = str(summary.get("trusted_result_id") or summary.get("result_id") or "").strip()
    has_trusted_result = bool(summary.get("has_result") and trusted_result_id)
    has_pending_result_summary = bool(summary.get("has_result") and not trusted_result_id and summary.get("result_summary") is not None)
    algorithm_key = _detect_algorithm_key(question)

    if intent == "file_analysis":
        if table_file_id:
            actions.append(_action(
                "generate_import_draft",
                "生成导入草稿",
                "api_call",
                api=f"/api/chat-files/{table_file_id}/import-draft",
                payload={"file_id": table_file_id},
                boundary_note="只生成待复核草稿，不写正式业务表；上传文件仍是 session_upload_only。",
            ))
        else:
            actions.append(_action(
                "upload_file",
                "上传文件",
                "frontend_event",
                event="upload_file",
                boundary_note="上传文件仅用于本次会话分析，不进入 Source 或正式知识库。",
            ))

    elif intent == "data_import_request":
        if import_draft_id and import_draft_target_type in {"farm_operation_record", "fertilizer_record"}:
            actions.append(_action(
                "confirm_import_draft",
                "确认导入正式记录",
                "api_call",
                api=f"/api/chat-file-import-drafts/{import_draft_id}/confirm",
                payload={
                    "draft_id": import_draft_id,
                    "target_type": import_draft_target_type,
                },
                requires_confirmation=True,
                risk_level="medium",
                boundary_note="必须用户显式确认；当前只支持农事记录和施肥记录正式写入。",
            ))
        elif table_file_id:
            actions.append(_action(
                "generate_import_draft",
                "生成导入草稿",
                "api_call",
                api=f"/api/chat-files/{table_file_id}/import-draft",
                payload={"file_id": table_file_id},
                boundary_note="只生成导入草稿，不自动写业务表。",
            ))
        else:
            actions.append(_action(
                "generate_import_draft",
                "生成导入草稿",
                "api_call",
                enabled=False,
                disabled_reason="请先上传 CSV 或 XLSX 表格。",
                boundary_note="只生成导入草稿，不自动写业务表；上传文件不会成为 Source。",
            ))
            actions.append(_action(
                "upload_file",
                "上传表格",
                "frontend_event",
                event="upload_file",
                boundary_note="请先上传 CSV 或 XLSX 表格；文件不会成为 Source。",
            ))
        actions.append(_action(
            "view_farm_operation_records",
            "查看农事记录",
            "route_link",
            route="farm-operations",
            boundary_note="只跳转查看正式业务记录，不根据回答自动生成记录。",
        ))
        actions.append(_action(
            "view_fertilizer_records",
            "查看施肥记录",
            "route_link",
            route="fertilizer-records",
            boundary_note="只跳转查看正式业务记录，不把上传文件当处方依据。",
        ))

    elif intent == "farm_advice":
        if not (farm_id and field_id and season_id):
            actions.append(_action(
                "open_farm_context_selector",
                "选择农场范围",
                "frontend_event",
                event="open_farm_context_selector",
                boundary_note="选择授权农场、田块和种植季后，后端仍会做 data_scope 校验。",
            ))

    elif intent == "algorithm_request":
        action_missing_inputs = _algorithm_missing_inputs(
            algorithm_key=algorithm_key,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
        )
        prefill = {
            "farm_id": farm_id,
            "field_id": field_id,
            "season_id": season_id,
            "source": "rice_agent",
            "question": question,
        }
        if asset_id:
            prefill["asset_id"] = asset_id
        actions.append(_action(
            "open_algorithm_task_center",
            "打开算法任务中心",
            "route_link",
            route="algorithm-tasks",
            payload={
                "algorithm_key": algorithm_key,
                "prefill": prefill,
                "missing_inputs": action_missing_inputs,
            },
            boundary_note="第一版只跳转/引导，不直接提交真实算法任务，也不伪造结果。",
        ))

    elif intent == "result_explanation":
        if latest_task_id:
            actions.append(_action(
                "view_algorithm_task",
                "查看算法任务",
                "route_link",
                route=f"algorithm-tasks:{latest_task_id}",
                payload={"algorithm_task_id": latest_task_id},
                boundary_note="task_id 只代表任务，不等于可信 result_id。",
            ))
            actions.append(_action(
                "ask_task_status",
                "追问任务状态",
                "frontend_event",
                event="ask_task_status",
                payload={"algorithm_task_id": latest_task_id},
                boundary_note="只查询系统侧任务状态；没有可信 result_id 时不能解释为已有结果。",
            ))
        if has_trusted_result:
            actions.append(_action(
                "view_algorithm_result",
                "查看可信结果",
                "route_link",
                route=f"algorithm-tasks:{latest_task_id}" if latest_task_id else "algorithm-tasks",
                payload={
                    "algorithm_task_id": latest_task_id or None,
                    "trusted_result_id": trusted_result_id,
                },
                boundary_note="只解释业务侧 Results Registry 中已有的可信 result_id。",
            ))
            actions.append(_action(
                "explain_algorithm_result",
                "解释可信结果",
                "frontend_event",
                event="explain_algorithm_result",
                payload={
                    "algorithm_task_id": latest_task_id or None,
                    "trusted_result_id": trusted_result_id,
                    "result_review_state": "trusted",
                },
                boundary_note="回到稷元·知稻解释可信结果；不会生成正式处方或业务记录。",
            ))
        elif has_pending_result_summary and latest_task_id:
            actions.append(_action(
                "explain_algorithm_result",
                "解释待复核结果",
                "frontend_event",
                event="explain_algorithm_result",
                payload={
                    "algorithm_task_id": latest_task_id,
                    "trusted_result_id": None,
                    "result_review_state": "pending_review",
                },
                boundary_note="只能解释待复核 result_summary；没有 trusted_result_id 时不能作为正式处方。",
            ))
            actions.append(_action(
                "view_algorithm_result",
                "查看可信结果",
                "route_link",
                route=f"algorithm-tasks:{latest_task_id}",
                enabled=False,
                disabled_reason="暂无可信结果。",
                payload={"algorithm_task_id": latest_task_id, "trusted_result_id": None},
                boundary_note="只有业务侧 Results Registry 中已有可信 result_id 时才能查看可信结果。",
            ))
        elif latest_task_id:
            actions.append(_action(
                "view_algorithm_result",
                "查看可信结果",
                "route_link",
                route=f"algorithm-tasks:{latest_task_id}",
                enabled=False,
                disabled_reason="当前任务尚无可信 result_id。",
                payload={"algorithm_task_id": latest_task_id, "trusted_result_id": None},
                boundary_note="只有业务侧 Results Registry 中已有可信 result_id 时才能查看/解释结果。",
            ))
            actions.append(_action(
                "explain_algorithm_result",
                "解释结果",
                "frontend_event",
                event="explain_algorithm_result",
                enabled=False,
                disabled_reason="当前任务尚无结果摘要或可信 result_id。",
                payload={"algorithm_task_id": latest_task_id, "trusted_result_id": None},
                boundary_note="无结果时只能查看任务状态，不能解释为已有算法结果。",
            ))

    elif intent == "web_research_request":
        query = _sanitize_web_query(question)
        actions.append(_action(
            "search_web_evidence",
            "联网查询公开资料",
            "api_call",
            api="/api/web-evidence/search",
            payload={
                "query": query,
                "scope": _web_scope(question),
                "freshness": _web_freshness(question),
            },
            requires_confirmation=True,
            risk_level="medium",
            boundary_note="联网资料仅作公开参考，不等于正式 Source 或正式处方依据。",
        ))

    elif intent in {"variety_parameter_query", "sowing_period_query", "cultivation_parameter_query"}:
        lookup = variety_parameter_service.variety_parameter_lookup(question)
        if evidence_count == 0:
            actions.append(_action(
                "retry_with_knowledge_base",
                "重试知识库检索",
                "frontend_event",
                event="retry_with_knowledge_base",
                payload={
                    "question_type": lookup.parameter_type,
                    "matched_variety": lookup.matched_variety,
                },
                boundary_note="仅重新尝试知识库检索；没有 evidence 时不会伪造资料依据。",
            ))
            if web_evidence_count > 0:
                actions.append(_action(
                    "register_as_source_candidate",
                    "登记 Source 候选",
                    "frontend_event",
                    event="register_as_source_candidate",
                    enabled=False,
                    disabled_reason="Source 候选登记入口暂未开放；联网资料仍需人工审核后才能入库。",
                    boundary_note="不会自动把联网资料写入 Source 或知识库，必须走候选登记和审核流程。",
                ))
            else:
                actions.append(_action(
                    "search_web_evidence",
                    "联网查询公开资料",
                    "api_call",
                    api="/api/web-evidence/search",
                    payload={
                        "query": _sanitize_web_query(question),
                        "scope": "agriculture",
                        "freshness": "any",
                    },
                    requires_confirmation=True,
                    risk_level="medium",
                    boundary_note="联网资料仅作公开参考，不等于正式 Source 或正式播期依据。",
                ))
            actions.append(_action(
                "upload_reference_file",
                "上传参考资料",
                "frontend_event",
                event="upload_file",
                boundary_note="上传文件仅用于本次会话分析，不进入 Source 或知识库。",
            ))
            if web_evidence_count == 0:
                actions.append(_action(
                    "switch_to_thinking_mode",
                    "切到思考模式",
                    "frontend_event",
                    event="switch_to_thinking_mode",
                    boundary_note="Thinking 会优先尝试精确检索和知识库检索；仍不会自动联网。",
                ))

    if evidence_count == 0 and intent in {"file_analysis", "general_qa", "farm_advice"}:
        actions.append(_action(
            "retry_without_rag",
            "不用知识库重试",
            "frontend_event",
            event="retry_without_rag",
            enabled=False,
            disabled_reason="当前前端尚未开放独立的无 RAG 重试开关。",
            boundary_note="RAG/embedding 不可用时可回到通用问答；不会绕过安全边界。",
        ))
    if intent == "farm_advice" and not (farm_id or field_id or season_id):
        actions.append(_action(
            "switch_to_general_mode",
            "切到通用问答",
            "frontend_event",
            event="switch_to_general_mode",
            boundary_note="通用模式不会读取私有农场、田块或算法结果。",
        ))

    return _dedupe_actions(actions)


def detect_intent(
    *,
    question: str,
    file_ids: list[str] | None = None,
    context_mode: str | None = None,
) -> tuple[AgentIntent, float]:
    if _contains_any(question, DATA_IMPORT_KEYWORDS):
        return "data_import_request", 0.9 if file_ids else 0.86
    if file_ids or _contains_any(question, FILE_KEYWORDS):
        return "file_analysis", 0.92 if file_ids else 0.74
    if _contains_any(question, RESULT_KEYWORDS):
        return "result_explanation", 0.86
    parameter_query_type = variety_parameter_service.classify_parameter_query(question)
    if parameter_query_type != "general" and not _contains_any(question, ("预测", "算法", "处方图", "调用")):
        confidence = 0.88 if variety_parameter_service.extract_variety_name(question) else 0.78
        return parameter_query_type, confidence
    if _contains_any(question, ALGORITHM_KEYWORDS):
        return "algorithm_request", 0.86
    if context_mode == "farm" or _contains_any(question, FARM_KEYWORDS):
        return "farm_advice", 0.78 if context_mode == "farm" else 0.7
    if _contains_any(question, WEB_RESEARCH_KEYWORDS):
        return "web_research_request", 0.82
    if question.strip():
        return "general_qa", 0.62
    return "unknown", 0.0


def _used_context(
    *,
    evidence_count: int,
    context_mode: str | None,
    context_pack_used: bool,
    chat_file_context: ChatFileContext | None,
    algorithm_context: dict[str, Any] | None,
) -> list[AgentUsedContext]:
    used: list[AgentUsedContext] = []
    if evidence_count > 0:
        used.append("rag")
    if context_mode == "farm" or context_pack_used:
        used.append("farm_context")
    if chat_file_context and chat_file_context.files:
        used.append("chat_files")
    if _has_algorithm_context(algorithm_context):
        used.append("algorithm_context")
    return used


def build_agent_plan(
    *,
    question: str,
    file_ids: list[str] | None = None,
    context_mode: str | None = None,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    asset_id: str | None = None,
    algorithm_task_id: str | None = None,
    context_pack_used: bool = False,
    evidence_count: int = 0,
    web_evidence_count: int = 0,
    chat_file_context: ChatFileContext | None = None,
    algorithm_context: dict[str, Any] | None = None,
    import_draft_id: str | None = None,
    import_draft_target_type: str | None = None,
) -> AgentPlan:
    intent, confidence = detect_intent(
        question=question,
        file_ids=file_ids,
        context_mode=context_mode,
    )
    used_context = _used_context(
        evidence_count=evidence_count,
        context_mode=context_mode,
        context_pack_used=context_pack_used,
        chat_file_context=chat_file_context,
        algorithm_context=algorithm_context,
    )
    missing_inputs: list[str] = []
    actions: list[str] = []
    agent_actions: list[AgentAction] = []
    risk_notes: list[str] = []
    clarify: str | None = None

    summary = _algorithm_summary(algorithm_context)
    task_status = str(summary.get("status") or "")
    result_id = summary.get("result_id")
    has_result = bool(summary.get("has_result") and result_id)

    if intent == "file_analysis":
        actions.extend([
            "可继续要求总结文件、检查异常或提取关键字段。",
            "如后续要转为业务记录，请先确认字段含义并进入专门导入确认流程。",
        ])
        if chat_file_context and chat_file_context.missing_file_ids:
            missing_inputs.append("valid_file_id")
            risk_notes.append("部分 file_id 不存在或当前会话不可用。")
        risk_notes.append("上传文件仅用于本次会话分析，不进入 Source 或正式知识库。")
        if chat_file_context and any(item.table_preview for item in chat_file_context.files):
            actions.append("表格字段用于预览分析，转记录前需要人工确认列含义。")

    elif intent == "farm_advice":
        if not season_id:
            missing_inputs.append("season_id_or_growth_stage")
        actions.extend([
            "补充当前生育期、最近施肥时间、土壤检测和田间长势。",
            "没有可信 result_id 时，只能给初步分析或建议发起算法任务。",
        ])
        if not has_result:
            actions.append("如需处方图或数值处方，先发起算法任务并等待可信结果。")
            risk_notes.append("当前不能把农场建议冒充为正式处方。")

    elif intent == "algorithm_request":
        algorithm_key = _detect_algorithm_key(question)
        algorithm_missing_inputs = _algorithm_missing_inputs(
            algorithm_key=algorithm_key,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
        )
        missing_inputs.extend(algorithm_missing_inputs)
        if not farm_id:
            actions.append("先选择授权农场。")
        if not field_id:
            actions.append("先选择授权田块。")
        if not season_id:
            actions.append("先选择种植季。")
        if "asset_id_or_imagery" in algorithm_missing_inputs:
            actions.append("补充 RGB/UAV/卫星影像或 AOI 条件。")
        if "sowing_or_transplanting_date" in algorithm_missing_inputs:
            actions.append("补充播种日期或移栽日期后再做生育期预测。")
        if not algorithm_task_id and not summary.get("latest_task_id"):
            actions.append("请在算法任务中心确认参数后提交；系统不会自动发起算法任务。")
        if task_status in {"queued", "waiting", "running", "pending", "waiting_for_algorithm"}:
            actions.append("任务处理中，等待完成并写入可信 result_id 后再解释结果。")
        if not has_result:
            risk_notes.append("没有可信 result_id，不能声称已有算法结果或正式处方图。")
        risk_notes.append("job_id/task_id 不能替代 result_id。")

    elif intent == "result_explanation":
        has_pending_result_summary = bool(summary.get("has_result") and not summary.get("result_id") and summary.get("result_summary") is not None)
        if not has_result and not has_pending_result_summary:
            missing_inputs.append("trusted_result_id")
            actions.append("选择已完成并写入 Results Registry 的可信 result_id。")
            actions.append("若任务仍在处理中，请等待结果接收后再解释。")
            risk_notes.append("不能把算法任务状态解释成已有可信结果。")
        elif has_pending_result_summary:
            actions.append("只能解释待复核 result_summary；请等待结果登记为可信 result_id 后再作为可信结果解释。")
            risk_notes.append("没有可信 result_id 时，待复核结果不能作为正式处方或执行依据。")
        else:
            actions.append("围绕可信 result_id 解释适用边界、限制和人工复核步骤。")

    elif intent == "data_import_request":
        actions.extend([
            "如果还没有导入草稿，请先生成业务记录导入草稿。",
            "如果草稿类型为农事记录或施肥记录且字段已确认，可由用户点击确认导入。",
            "土壤检测和产量草稿暂不支持正式导入，下一阶段开放。",
            "如果已写入正式记录，可前往农事记录或施肥记录页面查看。",
            "系统不会自动写业务记录，必须用户显式确认。",
        ])
        risk_notes.append("会话文件和自然语言回答不能自动成为正式业务记录。")

    elif intent == "general_qa":
        actions.append("可继续追问栽培管理、品种、病虫害或知识库依据。")

    elif intent == "web_research_request":
        actions.append("点击联网查询公开资料前，需要确认不会上传农场原始数据或文件原文。")
        actions.append("联网资料只作为公开参考；如有长期价值，后续应走 Source 候选登记和审核。")
        risk_notes.append("联网资料是 web_reference_only，不等于 Source、知识库证据或正式处方依据。")

    elif intent in {"variety_parameter_query", "sowing_period_query", "cultivation_parameter_query"}:
        lookup = variety_parameter_service.variety_parameter_lookup(question)
        if lookup.matched_variety:
            actions.append(f"优先检索品种参数：{lookup.matched_variety}。")
        actions.append("先查已核验品种参数表或可引用知识库 evidence，再回答播期、播量、密度等参数。")
        if evidence_count == 0:
            missing_inputs.append("verified_variety_parameter_evidence")
            actions.append("当前没有可引用 evidence 时，只能给待核验分析和下一步核验路径。")
            if web_evidence_count > 0:
                actions.append("已使用联网公开资料时，只能作为 web_reference_only 参考；如有长期价值，应走 Source 候选登记和审核。")
            else:
                actions.append("可由用户确认后联网查询公开资料，联网资料仍仅作参考。")
        risk_notes.append("不得把未核验候选参数表、联网资料或无 evidence 回答作为正式播期依据。")

    else:
        clarify = "你希望我做知识问答、文件分析、农场建议，还是发起/解释算法任务？"
        missing_inputs.append("user_intent")

    should_ask = bool(clarify)
    agent_actions = _build_agent_actions(
        intent=intent,
        file_ids=file_ids,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        asset_id=asset_id,
        algorithm_task_id=algorithm_task_id,
        question=question,
        evidence_count=evidence_count,
        web_evidence_count=web_evidence_count,
        chat_file_context=chat_file_context,
        algorithm_context=algorithm_context,
        import_draft_id=import_draft_id,
        import_draft_target_type=import_draft_target_type,
    )
    strategy_by_intent = {
        "file_analysis": "先总结会话上传文件的可用预览，再说明边界和可继续分析方向。",
        "farm_advice": "结合授权农场上下文给出原则性建议，并提示缺失生产信息。",
        "algorithm_request": "先检查田块、影像、任务和可信 result_id，再引导发起任务或等待结果。",
        "result_explanation": "只解释已登记可信结果；无 result_id 时提示选择结果或等待任务完成。",
        "data_import_request": "只生成导入草稿和确认步骤，不直接写业务库。",
        "web_research_request": "先请求用户确认联网查询，再把公开结果作为临时参考上下文。",
        "variety_parameter_query": "按品种参数查询处理，优先查已核验参数表和可引用知识库证据；无证据时只给待核验路径。",
        "sowing_period_query": "按品种播期查询处理，优先查精确参数和知识库证据；无证据时不编造播期。",
        "cultivation_parameter_query": "按栽培参数查询处理，围绕播量、密度、移栽期或审定区域等具体参数回答。",
        "general_qa": "按通用水稻知识问答处理，必要时使用知识库证据。",
        "unknown": "先澄清用户目标，再选择回答路径。",
    }

    return AgentPlan(
        intent=intent,
        confidence=confidence,
        used_context=used_context,
        missing_inputs=sorted(set(missing_inputs)),
        recommended_next_actions=list(dict.fromkeys(actions))[:5],
        agent_actions=agent_actions,
        should_ask_clarifying_question=should_ask,
        clarifying_question=clarify,
        answer_strategy=strategy_by_intent[intent],
        risk_notes=list(dict.fromkeys(risk_notes)),
    )
