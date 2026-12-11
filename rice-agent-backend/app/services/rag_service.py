"""
RAG service — retrieval-augmented generation for rice knowledge Q&A.

Pipeline:
  1. Rule check (keyword-based risk matching).
  2. Intent detection (multi-intent, rule-based).
  3. Retrieve top-k evidence via search_service (real Milvus + BGE embedding),
     with intent-driven topic routing.
  4. Build analysis_summary from observable execution state (NOT model CoT).
  5. Assemble rule-aware prompt with risk constraints injected.
  6. Call LLM via llm.client.chat (OpenAI-compatible, provider set in .env).
  7. answer_validator.validate() handles legacy active-risk safety compliance.
  8. answer_safety_validator validates the final text against context boundaries.
  9. Return structured RuleAwareResponse with llm_status field.
"""

from __future__ import annotations

import logging
import re
import time
from collections import Counter, defaultdict
from dataclasses import asdict
from typing import Any, Optional

from sqlalchemy.exc import OperationalError, ProgrammingError

from app.llm import client as llm_client
from app.llm.prompts import (
    SYSTEM_BASE,
    SYSTEM_HIGH_RISK_ADDON,
    SYSTEM_PESTICIDE_ADDON,
    SYSTEM_VARIETY_ADDON,
    USER_TEMPLATE,
)
from app.schemas.rag import CitationReference, CitationRequirement, RagResponse
from app.schemas.rules import AnalysisSummary, AnswerBoundary, RuleAwareResponse, RuleCheckResponse
from app.schemas.search import EvidenceItem
from app.schemas.web_evidence import WebEvidenceResult
from app.services import (
    agent_context_service,
    agent_orchestrator_service,
    answer_safety_validator,
    answer_validator,
    chat_file_service,
    variety_parameter_service,
)
from app.services.intent_service import detect_intents

logger = logging.getLogger(__name__)


class CitationBindingError(ValueError):
    """Raised when model-authored citations cannot be safely resolved."""


_EVIDENCE_ID_RE = re.compile(r"\[E(\d+)\]", re.IGNORECASE)
_MODEL_AUTHORED_PAGE_RE = re.compile(
    r"(?:第\s*\d+\s*页|\bpages?\s*\d+\b|\bp\.\s*\d+\b)",
    re.IGNORECASE,
)
_PRIVATE_BUSINESS_ID_RE = re.compile(
    r"(?i)\b(?:org|farm|field|asset|task|result)_id\s*[:=]\s*[^\s,;]+"
)
_OUTBOUND_URL_RE = re.compile(r"(?i)\b(?:https?|file)://[^\s\]\[<>'\"]+")

# ── Risk detection (used by /api/rag-answer only) ─────────────────────────────

_REMOTE_SENSING_KEYWORDS = frozenset([
    "ndvi", "遥感", "缺氮", "氮素诊断", "叶绿素指数", "植被指数",
    "归一化植被", "冠层反射", "卫星图像", "无人机图像",
])

_PRESCRIPTION_KEYWORDS = frozenset([
    "施肥量", "追肥量", "用量", "处方", "每亩施", "每公顷施",
    "kg/亩", "kg/ha", "公斤/亩", "公斤/公顷", "施多少",
    "追多少", "用多少肥", "施几公斤",
])

_REGION_WARNING = "本回答为通用建议，需结合当地农技规程调整。"
_FARM_ANALYSIS_HINT = "如需基于具体农场、田块、种植季生成个性化方案，请进入“我的农场智能分析”并选择授权范围。"
_RAG_DEGRADED_WARNING = "知识检索暂时较慢，已先给出通用回答。"
_WEB_EVIDENCE_WARNING = "联网资料仅作为公开参考，不等于正式 Source 入库或正式处方依据。"
_KNOWLEDGE_RETRIEVAL_KEYWORDS = (
    "引用", "资料依据", "知识库", "参考标准", "文献", "技术规程", "规程原文",
    "Source", "source", "来源", "出处", "标准引用", "查资料", "检索",
)
_PRIVATE_ANALYSIS_KEYWORDS = (
    "我的农场", "我的田", "这块田", "当前田块", "这个田块", "本田块", "这个种植季",
    "当前种植季", "处方图", "算法分析", "算法处方", "多光谱", "RGB影像", "RGB 影像",
    "卫星遥感", "遥感处方", "影像处方", "施肥处方", "具体田块", "当前地块",
)
_GENERAL_CULTIVATION_TERMS = (
    "水稻", "粳稻", "稻", "机插秧", "机插", "插秧", "栽培", "高产", "江苏粳稻",
)
_GENERAL_CULTIVATION_ACTION_TERMS = (
    "栽培方案", "怎么种", "怎么管", "管理", "高产方案", "生产方案", "技术方案",
    "基肥", "追肥", "施肥", "肥水", "穗肥", "分蘖肥", "施肥管理",
    "栽培管理", "机插管理", "基肥追肥", "肥料安排", "施肥原则",
    "怎么施肥", "如何施肥",
)
_PRECISE_DOSAGE_TERMS = (
    "每亩", "kg/亩", "kg / 亩", "公斤/亩", "施多少", "追多少", "用量",
    "具体用量", "精确", "直接告诉我",
)
_GENERAL_FERTILIZATION_TERMS = (
    "施肥", "追肥", "基肥", "穗肥", "分蘖肥", "肥水", "肥料",
)

_REGION_KEYWORDS = (
    "江苏", "南京", "浙江", "上海", "安徽", "湖北", "湖南", "江西",
    "四川", "重庆", "广东", "广西", "福建", "山东", "河南", "河北",
    "黑龙江", "吉林", "辽宁", "云南", "贵州", "海南", "北京", "天津",
    "山西", "陕西", "甘肃", "宁夏", "新疆", "内蒙古",
)

_REGION_SENSITIVE_KEYWORDS = (
    "播期", "播种期", "移栽期", "插秧", "机插", "直播", "施肥量",
    "追肥量", "施肥", "追肥", "用肥", "尿素", "药剂", "农药",
    "病虫", "防治", "稻瘟病", "纹枯病", "品种", "适应性", "适宜",
    "处方", "算法处方",
)


def _is_missing_context_table_error(exc: BaseException) -> bool:
    message = " ".join(str(part) for part in (exc, getattr(exc, "orig", ""))).lower()
    return (
        "no such table" in message
        or "does not exist" in message
        or "undefinedtable" in message
        or "不存在" in message
    ) and any(
        table_name in message
        for table_name in (
            "farms",
            "fields",
            "growing_seasons",
            "soil_sample_points",
            "algorithm_tasks",
        )
    )

_GROWTH_STAGE_KEYWORDS = (
    "返青", "分蘖", "拔节", "孕穗", "抽穗", "扬花", "灌浆", "成熟",
    "生育期", "苗期",
)

_FIELD_OBSERVATION_KEYWORDS = (
    "茎蘖", "叶色", "spad", "株高", "苗情", "长势", "密度", "叶龄",
)

_SOIL_KEYWORDS = (
    "土壤", "土检", "土壤检测", "肥力", "有机质", "速效", "碱解氮",
)

_FERTILIZATION_HISTORY_KEYWORDS = (
    "基肥", "分蘖肥", "穗肥", "已施", "前期施肥", "历史施肥", "施肥记录",
)


def _detect_risk_tags(question: str) -> list[str]:
    q = question.lower()
    tags: list[str] = []
    if any(kw in q for kw in _REMOTE_SENSING_KEYWORDS):
        tags.append("remote_sensing_not_direct_prescription")
    if any(kw in q for kw in _PRESCRIPTION_KEYWORDS):
        tags.append("high_risk_prescription")
    return tags


def _infer_region(question: str, explicit_region: Optional[str]) -> tuple[Optional[str], str]:
    if explicit_region and explicit_region.strip():
        return explicit_region.strip(), "provided"
    for keyword in _REGION_KEYWORDS:
        if keyword in question:
            return keyword, "inferred"
    if re.search(r"[\u4e00-\u9fa5]{2,}(省|市|县|区)", question):
        match = re.search(r"[\u4e00-\u9fa5]{2,}(省|市|县|区)", question)
        if match:
            return match.group(0), "inferred"
    return None, "missing"


def _is_region_sensitive_question(
    question: str,
    rule_result: RuleCheckResponse,
    intents: list[str],
) -> bool:
    if any(keyword in question for keyword in _REGION_SENSITIVE_KEYWORDS):
        return True
    if {"fertilization", "pest_disease", "variety", "remote_sensing"} & set(intents):
        return True
    sensitive_tags = {
        "fertilizer_recommendation_requires_local_validation",
        "pesticide_use_requires_local_label_and_expert_check",
        "variety_recommendation_requires_regional_validation",
        "remote_sensing_not_direct_prescription",
        "high_risk_prescription",
    }
    return bool(sensitive_tags & set(rule_result.risk_tags))


def _wants_precise_prescription(question: str, rule_result: RuleCheckResponse) -> bool:
    if any(keyword in question.lower() for keyword in _PRESCRIPTION_KEYWORDS):
        return True
    return bool({"high_risk_prescription", "remote_sensing_not_direct_prescription"} & set(rule_result.risk_tags))


def _contains_any(text: str, keywords: tuple[str, ...]) -> bool:
    lower = text.lower()
    return any(keyword.lower() in lower for keyword in keywords)


def _wants_knowledge_retrieval(question: str) -> bool:
    return _contains_any(question, _KNOWLEDGE_RETRIEVAL_KEYWORDS)


def _wants_private_algorithm_or_field_analysis(question: str) -> bool:
    return _contains_any(question, _PRIVATE_ANALYSIS_KEYWORDS)


def _is_general_scope(
    *,
    context_mode: str | None,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
) -> bool:
    return context_mode in (None, "general") and not any([farm_id, field_id, season_id])


def _is_general_cultivation_plan_fast_path(
    *,
    question: str,
    context_mode: str | None,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
) -> bool:
    if not _is_general_scope(
        context_mode=context_mode,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
    ):
        return False
    if _wants_knowledge_retrieval(question):
        return False
    if _wants_private_algorithm_or_field_analysis(question):
        return False
    if _contains_any(question, _PRECISE_DOSAGE_TERMS):
        return False
    return (
        _contains_any(question, _GENERAL_CULTIVATION_TERMS)
        and _contains_any(question, _GENERAL_CULTIVATION_ACTION_TERMS)
    )


def _is_general_fertilization_question(question: str) -> bool:
    return _contains_any(question, _GENERAL_FERTILIZATION_TERMS)


def _is_missing_private_scope_request(
    *,
    question: str,
    context_mode: str | None,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
) -> bool:
    if _wants_knowledge_retrieval(question):
        return False
    if any([farm_id, field_id, season_id]):
        return False
    if context_mode == "farm":
        return True
    return context_mode in (None, "general") and _wants_private_algorithm_or_field_analysis(question)


def _general_cultivation_plan_answer(question: str, region_value: str | None) -> str:
    region_label = region_value or "当地"
    return (
        f"下面是一份{region_label}粳稻机插秧通用栽培方案，可作为方案初稿或农技咨询参考。\n\n"
        "## 一、品种与茬口安排\n"
        "选择适合当地稻区审定或推广的粳稻品种，重点关注熟期、抗倒伏、抗病性、产量潜力和机插适应性。"
        "前茬收获后及时清沟理墒，秸秆还田或处理要与整地质量配套，保证田面平整、泥浆沉实、排灌通畅。\n\n"
        "## 二、育秧管理\n"
        "采用秧盘育秧或集中育秧，控制播量，培育苗齐、苗壮、根系发达、秧龄适宜的机插秧苗。"
        "机插前注意炼苗和水分管理，避免秧苗过嫩、过老或根系盘结不良。\n\n"
        "## 三、整地与机插\n"
        "大田整地要做到田平、泥活、沟通、沉实。机插时做到浅插、匀插、直插，避免漂秧、漏插和过深插秧。"
        "栽插密度应根据品种分蘖能力、土壤肥力、目标产量和机插规格确定。\n\n"
        "## 四、施肥管理\n"
        "江苏粳稻机插秧施肥宜采用“基肥稳基础、分蘖肥促早发、穗肥看苗调控”的原则。\n\n"
        "1. **基肥**：以培肥地力和满足前期生长为主，磷肥一般以基施为主，氮肥和钾肥可结合整地施入一部分。\n"
        "2. **分蘖肥**：返青后根据苗情及时追施，促进早发分蘖，但要避免过量造成群体过旺。\n"
        "3. **穗肥**：拔节孕穗前后根据叶色、群体大小和目标产量调节，重点服务大穗形成和后期灌浆。\n"
        "4. **钾肥**：可结合基肥和穗肥分次施用，增强抗倒伏和后期灌浆能力。\n"
        "5. **控制原则**：不建议脱离土壤检测、目标产量和当地农技规程直接给出固定施肥量。"
        "实际用量应以测土配方、品种特性、田块肥力和苗情诊断为准。\n\n"
        "## 五、水分管理\n"
        "返青期浅水护苗，分蘖期浅水促蘖，达到适宜群体后及时搁田控蘖，拔节孕穗至抽穗扬花期保持水分稳定，"
        "灌浆后期干湿交替，成熟前适时断水。\n\n"
        "## 六、病虫草害防控\n"
        "机插后重视封闭除草和早期杂草控制。分蘖期至孕穗期重点关注纹枯病、稻瘟病、稻曲病、稻飞虱、螟虫等风险。"
        "用药应依据当地监测预警和农药登记标签，避免盲目加量。\n\n"
        "## 七、田间记录\n"
        "建议记录育秧、插秧、施肥、灌排、病虫防治、异常天气和产量表现，为后续复盘和智能分析提供依据。\n\n"
        "以上是通用农技方案，不是基于具体田块、土壤化验、影像或算法结果生成的正式处方，"
        "也不能替代当地农技人员审核。\n\n"
        f"{_FARM_ANALYSIS_HINT}"
    )


def _missing_private_scope_answer() -> str:
    return (
        "这个问题需要进入“我的农场智能分析”并选择授权范围后才能继续。\n\n"
        "请先选择：\n"
        "- 授权农场\n"
        "- 田块\n"
        "- 种植季\n\n"
        "当前缺少授权范围，系统不会读取私有农场、田块或种植季数据，也不会创建算法任务。"
        "如果涉及施肥处方、处方图、RGB 影像、多光谱或卫星遥感分析，还需要对应影像、土壤数据、田块边界或 AOI 条件。\n\n"
        "当前没有可信分析结果；在没有具体范围和可信 result_id 前，系统不会生成 result_id，"
        "不会把这个问题转成通用回答混淆，也不会给出正式施肥处方。"
    )


def _public_degrade_reason(exc: BaseException) -> str:
    phase = getattr(exc, "phase", "")
    if phase == "embedding_model_missing":
        return "embedding_model_missing"
    if phase == "embedding_load":
        return "embedding_load_timeout"
    if phase == "rag_search":
        return "rag_search_timeout"
    if isinstance(exc, TimeoutError):
        return "rag_timeout"
    return "rag_unavailable"


def _degraded_direct_answer(
    *,
    question: str,
    chat_file_context,
    response_algorithm_context: dict | None,
    parameter_lookup: variety_parameter_service.VarietyParameterLookupResult | None = None,
) -> str:
    if parameter_lookup and parameter_lookup.parameter_type != "general":
        return _degraded_parameter_answer(question=question, parameter_lookup=parameter_lookup)

    parts = [
        "知识检索暂时较慢，系统已先切换为降级回答。",
        "本次未完成知识检索，也不会伪造知识库证据或 source。",
        "下面只能作为通用农技思路或上下文状态说明，涉及正式处方、施肥量、算法结果和业务记录时仍需等待可信数据或人工确认。",
    ]

    if chat_file_context and getattr(chat_file_context, "files", None):
        file_names = [
            getattr(item, "filename", "") or getattr(item, "file_name", "") or getattr(item, "file_id", "")
            for item in chat_file_context.files[:3]
        ]
        file_label = "、".join(name for name in file_names if name)
        parts.append(
            f"已保留本次会话上传文件上下文（{file_label or '已上传文件'}），但上传文件仍是 session_upload_only，不能作为正式处方依据。"
        )

    summary = None
    if isinstance(response_algorithm_context, dict):
        maybe_summary = response_algorithm_context.get("algorithm_result_summary")
        if isinstance(maybe_summary, dict):
            summary = maybe_summary
    if summary:
        task_id = summary.get("latest_task_id")
        status = summary.get("status") or "unknown"
        trusted_result_id = summary.get("trusted_result_id") or summary.get("result_id")
        if trusted_result_id:
            parts.append(f"当前任务 {task_id or ''} 已关联可信 result_id：{trusted_result_id}，仍需按 answer_boundary 判断可解释范围。")
        else:
            parts.append(f"当前任务 {task_id or ''} 状态为 {status}，尚未形成可信 result_id，不能解释为已有正式结果。")

    parts.append(
        "可先按通用原则处理：明确作物生育期、田块范围、近期天气、土壤肥力、苗情长势和历史施肥记录；如果需要精确处方或算法解释，请等待知识检索恢复或进入对应任务/结果页面复核。"
    )
    if question:
        parts.append(f"当前问题：{question[:120]}")
    return "\n\n".join(parts)


def _degraded_parameter_answer(
    *,
    question: str,
    parameter_lookup: variety_parameter_service.VarietyParameterLookupResult,
) -> str:
    variety = parameter_lookup.matched_variety or "该品种"
    query_type = parameter_lookup.parameter_type
    if query_type == "sowing_period_query":
        topic = "适宜播期/播种期/移栽期"
    elif query_type == "cultivation_parameter_query":
        topic = "播量、密度、移栽期或栽培要点"
    else:
        topic = "品种参数"
    return "\n\n".join([
        f"这是一个{variety}的{topic}查询问题。",
        "知识库检索暂时较慢，当前未取得可引用的系统知识库 evidence；本回答不能表述为已完成知识库引用，也不会伪造 Source 或 source_id。",
        f"在没有已核验品种参数表或可引用审定资料前，我不能给出{variety}的正式播期结论，也不能把待核验信息作为生产依据。",
        "建议优先核验：品种审定公告、江苏区域栽培技术规程、系统已审核的品种参数表，或老师提供的参考资料文件。",
        "如果要进一步缩小播期，请补充地区、种植方式（直播/机插/抛秧）、茬口、育秧方式和目标移栽期；我会继续围绕播期问题分析，不会泛化成施肥或土壤模板。",
        "也可以点击“联网查询公开资料”，但联网资料仅作 web_reference_only 公开参考，不等于正式 Source、系统知识库证据或正式播期依据。",
        f"当前问题：{question[:120]}",
    ])


def _response_profile(answer_mode: str | None, legacy_mode: str | None) -> str:
    raw = (legacy_mode or answer_mode or "").strip().lower()
    if raw in {"instant", "fast", "quick"}:
        return "instant"
    if raw in {"max", "pro"}:
        return "max"
    return "thinking"


def _rag_timeout_overrides(profile: str) -> tuple[float | None, float | None]:
    if profile == "max":
        return 18, 14
    return None, None


def _instant_parameter_answer(
    *,
    question: str,
    parameter_lookup: variety_parameter_service.VarietyParameterLookupResult,
) -> str:
    variety = parameter_lookup.matched_variety or "该品种"
    return "\n\n".join([
        f"你问的是{variety}的品种参数/播期问题。",
        "当前为 Instant 快速模式，本次不强制等待知识库检索；我也不会编造适宜播期、审定资料或 Source。",
        f"如果需要回答{variety}的适宜播期，请切换 Thinking 或 MAX，让系统先尝试品种参数精确检索和知识库证据检索。",
        "在没有可引用 evidence 前，只能给核验路径：查品种审定公告、江苏区域栽培规程或系统已审核参数表；也可上传参考文件，或由你确认后联网查询公开资料。",
        f"当前问题：{question[:120]}",
    ])


def _build_web_evidence_prompt_context(results: list[WebEvidenceResult]) -> str:
    if not results:
        return ""
    lines = [
        "\n\n【联网公开资料上下文】",
        "- 以下资料均为 web_reference_only，仅作公开参考；不是 Source 入库资料，不进入知识库，不生成 source_id，不能作为正式处方依据。",
    ]
    for index, item in enumerate(results[:5], 1):
        lines.append(
            f"[web-{index}] 标题：{item.title}\n"
            f"来源：{item.source_name}\n"
            f"URL：{item.url}\n"
            f"可信等级：{item.credibility}\n"
            f"摘要：{item.snippet}"
        )
    lines.append("- 回答中如使用这些资料，必须明确列出标题、来源和 URL，并说明 web_reference_only 边界。")
    return "\n".join(lines)


def _prepend_web_evidence_notice(answer: str, results: list[WebEvidenceResult]) -> str:
    if not results:
        return answer
    sources = "\n".join(
        f"- {item.title}（{item.source_name}）：{item.url}"
        for item in results[:5]
    )
    summaries = "\n".join(
        f"- {item.title}：{item.snippet or '该条公开资料未提供可用摘要。'}"
        for item in results[:5]
    )
    notice = (
        "【联网公开资料边界】\n"
        "本回答使用了联网公开资料作为临时参考；这些资料是 web_reference_only，不等于正式 Source，"
        "不进入知识库，不生成 source_id，也不能直接作为正式处方依据。\n\n"
        f"来源：\n{sources}\n\n"
        f"公开资料摘要（仅供参考）：\n{summaries}\n\n"
        "如果这些公开摘要不足以支撑明确结论，回答只能给出核验路径，不能补写资料中没有的播期、参数或处方量。"
    )
    return f"{notice}\n\n{answer}" if answer else notice


def _missing_fields_for_prescription(
    question: str,
    region_value: Optional[str],
    region_sensitive: bool,
    precise_prescription: bool,
) -> list[str]:
    missing: list[str] = []
    if region_sensitive and not region_value:
        missing.append("region")
    if precise_prescription:
        if not _contains_any(question, _GROWTH_STAGE_KEYWORDS):
            missing.append("growth_stage")
        if not _contains_any(question, _SOIL_KEYWORDS):
            missing.append("soil_test")
        if not _contains_any(question, _FERTILIZATION_HISTORY_KEYWORDS):
            missing.append("fertilization_history")
        if not _contains_any(question, _FIELD_OBSERVATION_KEYWORDS):
            missing.append("field_observation")
    return missing


def _confidence_level(
    *,
    answer_scope: str,
    region_sensitive: bool,
    missing_fields: list[str],
    evidence: list[EvidenceItem],
) -> str:
    if missing_fields or (answer_scope == "general" and region_sensitive):
        return "low"
    if answer_scope == "regional" and len(evidence) >= 2:
        return "high"
    return "medium"


def _can_generate_prescription(
    *,
    precise_prescription: bool,
    missing_fields: list[str],
    rule_result: RuleCheckResponse,
) -> bool:
    if precise_prescription:
        return False
    if missing_fields:
        return False
    if rule_result.blocked_actions:
        return False
    if {"high_risk_prescription", "remote_sensing_not_direct_prescription"} & set(rule_result.risk_tags):
        return False
    return True


def _build_scope_context(
    *,
    answer_scope: str,
    region_status: str,
    region_value: Optional[str],
    confidence_level: str,
    missing_fields: list[str],
    can_generate_prescription: bool,
) -> str:
    region_label = region_value or "未提供"
    missing_label = "、".join(missing_fields) if missing_fields else "无"
    prescription_label = "是" if can_generate_prescription else "否"
    scope_label = "区域化建议" if answer_scope == "regional" else "通用建议"
    return (
        "\n\n【回答范围与区域约束】\n"
        f"- 回答范围：{scope_label}。\n"
        f"- 区域状态：{region_status}，区域：{region_label}。\n"
        f"- 置信度：{confidence_level}。\n"
        f"- 关键缺失字段：{missing_label}。\n"
        f"- 是否允许生成可执行处方：{prescription_label}。\n"
        "- 如果回答范围是通用建议，涉及播期、移栽期、施肥量、药剂、病虫害防控、品种适应性时，"
        f"必须在风险提醒中写明“{_REGION_WARNING}”。\n"
        "- 如果是否允许生成可执行处方为否，不得给出可直接执行的精确施肥处方或算法处方。"
    )


# ── Prompt assembly ───────────────────────────────────────────────────────────

def _build_evidence_block(items: list[EvidenceItem]) -> str:
    parts = []
    for i, item in enumerate(items, 1):
        safe_title = _safe_evidence_prompt_text(item.source_title)
        safe_topic = _safe_evidence_prompt_text(item.topic_name)
        safe_content = _safe_evidence_prompt_text(item.content)
        parts.append(
            f"[E{i}] 来源标题：{safe_title}\n"
            f"    专题：{safe_topic}\n"
            f"    引用能力：{item.citation_capability}\n"
            f"    内容：{safe_content}"
        )
    return "\n\n".join(parts)


def _safe_evidence_prompt_text(value: object) -> str:
    """Minimize one evidence field before it can enter an LLM payload."""

    inspected = llm_client.inspect_outbound_messages(
        [{"role": "user", "content": str(value or "")}]
    ).messages[0]["content"]
    inspected = _PRIVATE_BUSINESS_ID_RE.sub("[REDACTED_BUSINESS_ID]", inspected)
    return _OUTBOUND_URL_RE.sub("[REDACTED_URL]", inspected)


def _citation_reference(index: int, item: EvidenceItem) -> CitationReference:
    return CitationReference(
        evidence_id=f"E{index}",
        source_title=item.source_title,
        knowledge_id=item.knowledge_id,
        document_id=item.document_id,
        document_version_id=item.document_version_id,
        chunk_id=item.chunk_id,
        page_start=item.page_start,
        page_end=item.page_end,
        citation_label=item.citation_label,
        citation_resolver_reference=item.citation_resolver_reference,
        citation_capability=item.citation_capability,
        page_provenance_status=item.page_provenance_status,
    )


def _citation_render(reference: CitationReference) -> str:
    title = re.sub(r"[\r\n\[\]｜]", " ", reference.source_title).strip()[:180]
    if reference.citation_capability != "PAGE_LEVEL":
        locator = "页码不可用"
    elif reference.page_end in (None, reference.page_start):
        locator = f"第{reference.page_start}页"
    else:
        locator = f"第{reference.page_start}-{reference.page_end}页"
    return f"【{reference.evidence_id}｜{title}｜{locator}】"


def bind_model_citations(
    answer: str,
    evidence: list[EvidenceItem],
    *,
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK",
) -> tuple[str, list[CitationReference], str]:
    """Resolve model evidence IDs to server-owned document/page locators.

    The model is never trusted to author a page locator.  It may emit only
    ``[E#]`` IDs assigned by the server-side prompt assembler.
    """

    if not evidence:
        return answer, [], "no_evidence"
    if _MODEL_AUTHORED_PAGE_RE.search(answer):
        raise CitationBindingError("model_authored_page_locator")
    raw_ids = [int(value) for value in _EVIDENCE_ID_RE.findall(answer)]
    if not raw_ids:
        return answer, [], "missing"
    invalid = sorted({value for value in raw_ids if value < 1 or value > len(evidence)})
    if invalid:
        raise CitationBindingError("unresolvable_evidence_id")
    ordered_ids = list(dict.fromkeys(raw_ids))
    references = [_citation_reference(index, evidence[index - 1]) for index in ordered_ids]
    if any(reference.citation_capability == "NONE" for reference in references):
        raise CitationBindingError("invalid_citation_provenance")
    if citation_requirement == "PAGE_LEVEL_REQUIRED" and any(
        reference.citation_capability != "PAGE_LEVEL"
        or reference.page_provenance_status != "RESOLVED"
        or not reference.citation_resolver_reference
        for reference in references
    ):
        raise CitationBindingError("page_level_citation_required")
    by_id = {reference.evidence_id: reference for reference in references}

    def replace(match: re.Match[str]) -> str:
        evidence_id = f"E{int(match.group(1))}"
        return _citation_render(by_id[evidence_id])

    rendered = _EVIDENCE_ID_RE.sub(replace, answer)
    status = (
        "resolved"
        if all(reference.page_start is not None for reference in references)
        else "resolved_legacy_page_unavailable"
    )
    return rendered, references, status


def _citation_gate_failure_answer() -> str:
    return (
        "模型生成内容的证据引用未通过解析，本次不输出未绑定来源的事实性结论。\n\n"
        "## 当前状态\n"
        "检索证据仍保留在结构化 evidence 字段中，但模型回答未通过 citation gate。\n\n"
        "## 下一步\n"
        "请重试生成；系统只接受可解析的 [E#] 证据编号，并由服务端绑定文档与页码。"
    )


def _page_level_evidence_unavailable_answer() -> str:
    return (
        "PAGE_LEVEL_EVIDENCE_UNAVAILABLE\n\n"
        "当前检索到的旧知识条目缺少可靠页码信息，且只读 Page-aware citation supplement "
        "没有返回可解析的文档与页码证据，因此无法提供页级引用。本次不会猜测页码、伪造 "
        "document_id，或把 Legacy chunk 标识当作页码来源。"
    )


def _pdf_knowledge_evidence(question: str, *, top_k: int, org_id: str | None) -> list[EvidenceItem]:
    if not org_id:
        return []
    try:
        from app.db.session import get_session_factory
        from app.schemas.knowledge import KnowledgeSearchRequest
        from app.services import knowledge_service

        with get_session_factory()() as db:
            result = knowledge_service.search_documents(
                db,
                org_id=org_id,
                request=KnowledgeSearchRequest(query=question, top_k=top_k),
            )
            evidence: list[EvidenceItem] = []
            for hit in result.results:
                try:
                    resolved = knowledge_service.resolve_citation(
                        db,
                        chunk_id=hit.chunk_id,
                        org_id=org_id,
                    )
                except Exception as exc:
                    logger.warning("Page-aware citation resolver rejected chunk %s: %s", hit.chunk_id, exc)
                    continue
                if (
                    resolved.document_id != hit.document_id
                    or resolved.document_version_id != hit.document_version_id
                    or resolved.chunk_id != hit.chunk_id
                    or resolved.page_start != hit.page_start
                    or resolved.page_end != hit.page_end
                    or resolved.file_sha256 != hit.file_sha256
                    or resolved.resolution_status != "RESOLVED"
                ):
                    logger.warning("Page-aware citation metadata mismatch for chunk %s", hit.chunk_id)
                    continue
                evidence.append(EvidenceItem(
                knowledge_id=hit.chunk_id,
                topic_no="PDF_KB",
                topic_name="VERSIONED_PDF_KNOWLEDGE",
                source_file=hit.document_access_reference,
                source_title=hit.title,
                section_path=hit.citation_label,
                content=hit.snippet,
                score=hit.retrieval_score,
                document_id=hit.document_id,
                document_version_id=hit.document_version_id,
                chunk_id=hit.chunk_id,
                page_start=hit.page_start,
                page_end=hit.page_end,
                citation_label=hit.citation_label,
                document_access_reference=hit.document_access_reference,
                citation_resolver_reference=f"/api/knowledge/citations/{hit.chunk_id}",
                source_id=hit.source_id,
                file_sha256=hit.file_sha256,
                is_ocr_text=hit.is_ocr_text,
                knowledge_status=hit.knowledge_status,
                document_version=hit.version_number,
                ))
            return [item for item in evidence if item.citation_capability == "PAGE_LEVEL"]
    except Exception as exc:
        logger.info("Versioned PDF knowledge retrieval unavailable: %s", exc)
        return []


def _merge_evidence(primary: list[EvidenceItem], secondary: list[EvidenceItem], top_k: int) -> list[EvidenceItem]:
    """Fuse retriever ranks without comparing incompatible raw score scales.

    Legacy evidence uses Milvus COSINE scores while Page-aware evidence uses a
    lexical overlap score.  Their raw values are retained on each item for
    diagnostics, but cross-retriever ordering is based on reciprocal rank.
    """

    if top_k <= 0:
        return []
    fused_scores: dict[str, float] = defaultdict(float)
    first_seen: dict[str, int] = {}
    chosen: dict[str, EvidenceItem] = {}
    for source_index, items in enumerate((primary, secondary)):
        for rank, item in enumerate(items, 1):
            identity = item.chunk_id or item.knowledge_id or f"missing:{source_index}:{rank}"
            fused_scores[identity] += 1.0 / rank
            if identity not in chosen:
                chosen[identity] = item
                first_seen[identity] = len(first_seen)
            elif (
                chosen[identity].citation_capability != "PAGE_LEVEL"
                and item.citation_capability == "PAGE_LEVEL"
            ):
                # When both retrievers expose the same identity, retain the
                # citation-capable representation without changing its rank.
                chosen[identity] = item
    ordered = sorted(
        chosen,
        key=lambda identity: (
            -fused_scores[identity],
            0
            if chosen[identity].citation_capability == "PAGE_LEVEL"
            else 1,
            first_seen[identity],
        ),
    )
    return [chosen[identity] for identity in ordered[:top_k]]


def _merge_page_required_evidence(
    primary: list[EvidenceItem],
    supplement: list[EvidenceItem],
    top_k: int,
) -> list[EvidenceItem]:
    """Reserve final citation slots for resolved Page-aware evidence."""

    merged = _merge_evidence(primary, supplement, max(top_k, len(supplement)))
    page_level = [item for item in merged if item.citation_capability == "PAGE_LEVEL"]
    supplemental_context = [
        item for item in merged if item.citation_capability != "PAGE_LEVEL"
    ]
    return (page_level + supplemental_context)[:top_k]


def _retrieve_with_citation_policy(
    primary: list[EvidenceItem],
    *,
    question: str,
    top_k: int,
    org_id: str | None,
    citation_requirement: CitationRequirement,
) -> tuple[list[EvidenceItem], str]:
    if citation_requirement == "PAGE_LEVEL_REQUIRED":
        existing_page = [item for item in primary if item.citation_capability == "PAGE_LEVEL"]
        if existing_page:
            return _merge_page_required_evidence(primary, [], top_k), "NOT_REQUIRED"
        supplement = _pdf_knowledge_evidence(question, top_k=top_k, org_id=org_id)
        status = "PASS" if supplement else "FAIL"
        return _merge_page_required_evidence(primary, supplement, top_k), status

    supplement = _pdf_knowledge_evidence(question, top_k=top_k, org_id=org_id)
    return _merge_evidence(primary, supplement, top_k), "NOT_REQUIRED"


def _build_messages(
    question: str,
    evidence: list[EvidenceItem],
    risk_tags: list[str],
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK",
) -> list[dict]:
    system_content = SYSTEM_BASE
    if citation_requirement == "PAGE_LEVEL_REQUIRED":
        system_content += (
            "\n\n【页级引用约束】\n"
            "本次提供的每个 [E#] 都已由服务端验证并可解析为真实文档页码。"
            "不得声称页码不可用、证据未附页码，或要求用户再从片段推断页码；"
            "只能以 [E#] 引用，服务端会渲染受控页码。"
        )
    if risk_tags:
        system_content += SYSTEM_HIGH_RISK_ADDON

    evidence_block = _build_evidence_block(evidence)
    user_content = USER_TEMPLATE.format(
        evidence_block=evidence_block,
        question=question,
    )
    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


def _build_rule_aware_messages(
    question: str,
    evidence: list[EvidenceItem],
    rule_result: RuleCheckResponse,
    scope_context: str = "",
) -> list[dict]:
    system_content = SYSTEM_BASE

    categories = {r.category for r in rule_result.matched_rules}
    risk_tags = set(rule_result.risk_tags)

    if "remote_sensing_not_direct_prescription" in risk_tags or "high_risk_prescription" in risk_tags:
        system_content += SYSTEM_HIGH_RISK_ADDON
    if "pesticide" in categories:
        system_content += SYSTEM_PESTICIDE_ADDON
    if "variety" in categories:
        system_content += SYSTEM_VARIETY_ADDON

    if rule_result.blocked_actions:
        blocked_str = "\n".join(f"- {b}" for b in rule_result.blocked_actions)
        system_content += f"\n\n【明确禁止的操作】\n{blocked_str}"

    if scope_context:
        system_content += scope_context

    evidence_block = _build_evidence_block(evidence)
    user_content = USER_TEMPLATE.format(
        evidence_block=evidence_block,
        question=question,
    )
    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


# ── Analysis summary builder ──────────────────────────────────────────────────
# Generates an observable execution trace from rule/evidence state.
# This is NOT the model's internal chain-of-thought.

def _build_analysis_summary(
    question: str,
    evidence: list[EvidenceItem],
    rule_result: RuleCheckResponse,
    intents: list[str],
) -> AnalysisSummary:
    risk_tags = set(rule_result.risk_tags)
    if "high_risk_prescription" in risk_tags and "remote_sensing_not_direct_prescription" in risk_tags:
        intent = f"用户希望根据遥感/NDVI 指标获得具体施肥量建议。问题：{question[:60]}"
    elif "high_risk_prescription" in risk_tags:
        intent = f"用户希望获得具体施肥量或用药量建议。问题：{question[:60]}"
    elif "remote_sensing_not_direct_prescription" in risk_tags:
        intent = f"用户希望利用遥感/NDVI 指标进行农业决策。问题：{question[:60]}"
    elif "pesticide_use_requires_local_label_and_expert_check" in risk_tags:
        intent = f"用户希望获得病虫害防治用药建议。问题：{question[:60]}"
    elif "variety_recommendation_requires_regional_validation" in risk_tags:
        intent = f"用户希望获得品种推荐建议。问题：{question[:60]}"
    elif "fertilizer_recommendation_requires_local_validation" in risk_tags:
        intent = f"用户希望获得基于地区、品种、生育期和苗情的追肥管理建议。问题：{question[:60]}"
    else:
        intent_labels = {
            "fertilization": "追肥/施肥管理",
            "cultivation": "栽培技术",
            "pest_disease": "病虫害防治",
            "variety": "品种推荐",
            "remote_sensing": "遥感/NDVI 应用",
            "breeding": "遗传育种",
            "smart_agriculture": "智慧农业",
            "policy": "农业政策",
        }
        labels = [intent_labels[i] for i in intents if i in intent_labels]
        if labels:
            intent = f"用户希望获得{'、'.join(labels)}相关建议。问题：{question[:60]}"
        else:
            intent = f"用户希望获得水稻栽培技术建议。问题：{question[:60]}"

    # Risk assessment from matched rules
    risk_assessment: list[str] = []
    for rule in rule_result.matched_rules:
        level_label = {"info": "提示", "warning": "警告", "high": "高风险阻断"}.get(rule.risk_level, rule.risk_level)
        risk_assessment.append(f"命中规则 {rule.rule_id}（{level_label}）：{rule.description}")
    if not risk_assessment:
        risk_assessment.append("未命中高风险规则，问题属于常规栽培技术咨询。")

    # Evidence summary from retrieved items
    topic_counts: dict[str, int] = {}
    for item in evidence:
        topic = item.topic_name or "未知专题"
        topic_counts[topic] = topic_counts.get(topic, 0) + 1

    evidence_summary: list[str] = []
    if evidence:
        for topic, count in topic_counts.items():
            evidence_summary.append(f"已检索专题\"{topic}\"相关证据 {count} 条。")
        top = evidence[0]
        evidence_summary.append(
            f"最相关证据来自《{top.source_title}》，相关度 {top.score:.3f}。"
        )
    else:
        evidence_summary.append("知识库中未检索到相关证据，回答将基于通用知识。")

    # Answer strategy
    if rule_result.blocked_actions:
        answer_strategy = (
            "回答应遵守阻断规则，不直接给出被禁止的具体数值或处方，"
            "而是说明判断流程、所需补充信息和参考依据。"
        )
    elif risk_tags:
        answer_strategy = (
            "回答应在给出技术建议的同时，明确说明风险约束和需要补充的信息，"
            "避免超出参考资料范围的具体量化建议。"
        )
    else:
        answer_strategy = (
            "回答应基于检索到的证据进行归纳总结，"
            "输出结构化的技术建议，包括结论、依据和操作步骤。"
        )

    return AnalysisSummary(
        intent=intent,
        risk_assessment=risk_assessment,
        evidence_summary=evidence_summary,
        answer_strategy=answer_strategy,
    )


# ── Topic summary ─────────────────────────────────────────────────────────────

def _topic_summary(items: list[EvidenceItem]) -> dict[str, int]:
    return dict(Counter(item.topic_name for item in items))


def _get_model_name() -> str:
    return __import__("app.core.config", fromlist=["settings"]).settings.openai_model


def _normalize_markdown_answer(answer: str) -> str:
    """Make model Markdown compact without changing section content."""
    cleaned = "\n".join(line.rstrip() for line in answer.strip().splitlines())
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"\n{2,}(\s*[-*]\s)", r"\n\1", cleaned)
    cleaned = re.sub(r"\n{2,}(\s*\d+\.\s)", r"\n\1", cleaned)
    return cleaned


_ALGORITHM_WAITING_STATUSES = frozenset(
    ["queued", "waiting", "waiting_for_algorithm", "pending", "running", "created", "submitted", "processing"]
)


def _as_text_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, dict):
        return [str(item) for item in value.values() if item not in (None, "")]
    if isinstance(value, (list, tuple, set)):
        result: list[str] = []
        for item in value:
            if item not in (None, ""):
                result.append(str(item))
        return result
    return [str(value)]


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _extract_algorithm_task_id(question: str) -> str | None:
    patterns = (
        r"\b(?:registry_task_id|algorithm_task_id|task_id)\s*[:=：]\s*([A-Za-z0-9_\-]+)",
        r"\b(alg_task_[A-Za-z0-9_\-]+)\b",
    )
    for pattern in patterns:
        match = re.search(pattern, question or "", flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def _resolve_task_id_from_trusted_result_id(trusted_result_id: str | None) -> str | None:
    result_id = _safe_str(trusted_result_id)
    if not result_id:
        return None
    try:
        from app.adapters import algorithm_registry_store
    except Exception:
        return None
    for result in algorithm_registry_store.load_results().get("results", {}).values():
        if isinstance(result, dict) and _safe_str(result.get("id")) == result_id:
            return _safe_str(result.get("task_id")) or None
    return None


def _algorithm_boundary_notice(
    algorithm_context: dict[str, Any] | None,
    *,
    warnings: list[str],
    blocked_actions: list[str],
) -> str:
    if not algorithm_context:
        return ""
    summary = algorithm_context.get("algorithm_result_summary")
    if not isinstance(summary, dict):
        return ""

    status = str(summary.get("status") or "unknown").lower()
    task_id = summary.get("latest_task_id") or "未登记"
    algorithm_id = summary.get("algorithm_id") or "未登记"
    result_id = str(summary.get("trusted_result_id") or summary.get("result_id") or "").strip()
    has_any_result = bool(summary.get("has_result"))
    has_result = bool(has_any_result and result_id)
    numeric_allowed = summary.get("numeric_result_allowed")
    limitations = _as_text_list(summary.get("limitations")) or _as_text_list(summary.get("warnings")) or warnings
    result_blocked_actions = _as_text_list(summary.get("blocked_actions")) or _as_text_list(summary.get("risk_tags")) or blocked_actions

    lines = ["## 可信结果边界"]
    if has_result:
        lines.extend(
            [
                f"以下基于可信分析结果解释（result_id: {result_id}）。",
                f"结果类型：{algorithm_id}；最近任务：{task_id}；适用范围：当前授权农场、田块、种植季上下文。",
                "limitations：" + ("；".join(limitations[:5]) if limitations else "需结合田间调查、土壤检测、历史管理记录和当地农技规程复核。"),
                "blocked_actions：" + ("、".join(result_blocked_actions[:5]) if result_blocked_actions else "不会自动写入施肥记录、农事记录或产量记录。"),
            ]
        )
        if numeric_allowed is False:
            lines.append("numeric_result_allowed=false：仅限解释性分析，不能作为正式执行处方，也不能新增 kg/亩 执行量。")
        else:
            lines.append("即使 numeric_result_allowed=true，也需要现场复核后再形成正式执行方案。")
        lines.append("本解释不会把算法结果写成施肥记录、农事记录或产量记录，也不代表已执行作业。")
    elif has_any_result and not result_id:
        lines.extend(
            [
                f"当前只有待复核算法结果摘要（task_id: {task_id}；status: {status}），尚未登记为业务侧可信 result_id。",
                "可以解释 result_summary 的含义和局限，但必须说明它只是待复核结果，不能作为正式处方或执行依据。",
                "numeric_result_allowed=false：不能输出正式施肥量、正式处方图结论，也不能写入施肥记录、农事记录或产量记录。",
            ]
        )
        if limitations:
            lines.append("limitations：" + "；".join(limitations[:5]) + "。")
        if result_blocked_actions:
            lines.append("blocked_actions：" + "、".join(result_blocked_actions[:5]) + "。")
    elif status in _ALGORITHM_WAITING_STATUSES:
        lines.extend(
            [
                f"算法任务已创建或正在等待算法结果（task_id: {task_id}；status: {status}）。",
                "当前没有可信分析结果；结果尚未生成，不能冒充已有算法结果，也不能给出正式结论或正式处方。",
                "下一步应等待结果接收并取得可信 result_id 后，再解释结果类型、适用范围、limitations 和 blocked_actions。",
            ]
        )
    else:
        missing_parts = ["可信 result_id"]
        if status == "error":
            missing_parts.append("可用算法结果")
        lines.extend(
            [
                f"当前没有可信分析结果（task_id: {task_id}；status: {status}）。",
                "缺少：" + "、".join(missing_parts) + "。如还未选择范围或上传数据，需补齐农场/田块/种植季、影像、土壤数据或田块边界。",
                "不能冒充已有算法结果，不能生成正式处方，也不能输出正式 kg/亩 执行量。",
                "如用户需要算法分析，应先选择授权农场、田块、种植季并发起分析任务。",
            ]
        )
    return "\n".join(lines)


def _prepend_algorithm_boundary_notice(answer: str, notice: str) -> str:
    if not notice:
        return answer
    if notice in answer:
        return answer
    return _normalize_markdown_answer(f"{notice}\n\n{answer}")


def _normalized_task_status(value: Any) -> str | None:
    status = _safe_str(value).lower()
    if not status:
        return None
    if status in {"queued", "pending"}:
        return "queued"
    if status in {"waiting", "waiting_for_algorithm"}:
        return "waiting"
    if status in {"running", "processing"}:
        return "running"
    if status in {"success", "succeeded", "done", "finished", "complete", "completed", "result_ingested"}:
        return "finished"
    if status in {"failed", "error", "cancelled"}:
        return "failed"
    return status


def _append_unique_text(items: list[str], value: Any) -> None:
    text = _safe_str(value)
    if text and text not in items:
        items.append(text)


def _build_answer_boundary(
    *,
    context_mode: str | None,
    algorithm_context: dict[str, Any] | None,
    numeric_result_allowed: bool,
    blocked_actions: list[str],
    limitations: list[str] | None = None,
) -> AnswerBoundary:
    summary = (
        algorithm_context.get("algorithm_result_summary")
        if isinstance(algorithm_context, dict)
        else None
    )
    if not isinstance(summary, dict):
        summary = {}

    algorithm_task_id = _safe_str(summary.get("latest_task_id")) or None
    algorithm_key = _safe_str(summary.get("algorithm_id")) or None
    trusted_result_id = _safe_str(summary.get("trusted_result_id") or summary.get("result_id")) or None
    has_any_result = bool(summary.get("has_result"))
    has_trusted_result = bool(has_any_result and trusted_result_id)
    task_status = _normalized_task_status(summary.get("status"))
    effective_numeric_allowed = bool(summary.get("numeric_result_allowed")) if summary else bool(numeric_result_allowed)
    review_required = bool(summary.get("review_required")) if summary else False

    merged_blocked: list[str] = []
    for item in blocked_actions:
        _append_unique_text(merged_blocked, item)
    for item in _as_text_list(summary.get("blocked_actions")):
        _append_unique_text(merged_blocked, item)

    merged_limitations: list[str] = []
    for item in limitations or []:
        _append_unique_text(merged_limitations, item)
    for item in _as_text_list(summary.get("limitations")):
        _append_unique_text(merged_limitations, item)

    used_farm_context = context_mode == "farm"
    summary_parts: list[str] = []
    if used_farm_context:
        summary_parts.append("本次回答已使用农场上下文。")
    else:
        summary_parts.append("本次回答未使用私有农场上下文。")

    if task_status in {"queued", "waiting", "running"}:
        summary_parts.append("算法任务尚未完成，当前不能解释为已有结果。")
    elif has_trusted_result:
        summary_parts.append(f"当前存在可信 result_id：{trusted_result_id}。")
    elif has_any_result and algorithm_task_id:
        summary_parts.append("当前只有待复核结果摘要，没有业务侧可信 result_id。")
    elif algorithm_task_id:
        summary_parts.append("当前只有算法任务编号，没有业务侧可信 result_id。")
    else:
        summary_parts.append("当前没有可信算法 result_id。")

    if not effective_numeric_allowed:
        summary_parts.append("numeric_result_allowed=false，不能直接作为正式处方或执行依据。")
    if review_required:
        summary_parts.append("当前结果或任务需要人工复核。")

    if has_trusted_result:
        user_action_hint = "可查看可信结果摘要，并在人工复核和安全边界内解释。"
    elif has_any_result and algorithm_task_id:
        user_action_hint = "可解释待复核结果摘要，但不能作为正式处方或执行依据。"
    elif algorithm_task_id:
        user_action_hint = "请先查看算法任务状态；取得可信 result_id 后再解释结果。"
    elif used_farm_context:
        user_action_hint = "如需算法结果，请先发起或完成可信算法任务。"
    else:
        user_action_hint = "如需个性化分析，请进入我的农场智能分析并选择授权范围。"

    task_path = f"algorithm-tasks:{algorithm_task_id}" if algorithm_task_id else None
    result_path = _safe_str(summary.get("result_detail_path") or summary.get("result_detail_link")) or task_path
    return AnswerBoundary(
        context_mode="farm" if used_farm_context else "general",
        used_farm_context=used_farm_context,
        has_trusted_result=has_trusted_result,
        trusted_result_id=trusted_result_id if has_trusted_result else None,
        algorithm_task_id=algorithm_task_id,
        algorithm_key=algorithm_key,
        task_status=task_status,
        numeric_result_allowed=effective_numeric_allowed,
        review_required=review_required,
        blocked_actions=merged_blocked,
        limitations=merged_limitations,
        boundary_summary=" ".join(summary_parts),
        user_action_hint=user_action_hint,
        links={
            "task_detail_path": task_path,
            "result_detail_path": result_path if has_trusted_result else None,
        },
    )


def _rule_aware_max_tokens(question: str, intents: list[str]) -> int:
    """Use a larger ceiling for complete cultivation/topdressing questions."""
    from app.core.config import settings as _settings

    q = question.lower()
    complete_field_count = sum(
        1
        for keyword in (
            "品种",
            "机插",
            "分蘖",
            "目标产量",
            "茎蘖",
            "spad",
            "叶色",
            "江苏",
            "南京",
        )
        if keyword.lower() in q
    )
    complex_intent = bool({"cultivation", "fertilization"} & set(intents))
    if complex_intent or complete_field_count >= 4:
        return max(int(_settings.openai_max_tokens), 3200)
    return max(int(_settings.openai_max_tokens), 2200)


# ── Public API ────────────────────────────────────────────────────────────────

def rag_answer(
    request_id: str,
    question: str,
    top_k: int = 5,
    topic_no: Optional[str] = None,
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK",
    org_id: str | None = None,
) -> RagResponse:
    from app.services import search_service

    risk_tags = _detect_risk_tags(question)
    intents = detect_intents(question)

    try:
        search_result = search_service.search(
            request_id=request_id,
            query=question,
            top_k=top_k,
            topic_no=topic_no,
            intents=intents,
        )
        evidence = search_result.results
    except Exception as exc:
        logger.warning("Legacy vector search unavailable for rag-answer: %s", exc)
        evidence = []
    evidence, supplement_status = _retrieve_with_citation_policy(
        evidence,
        question=question,
        top_k=top_k,
        org_id=org_id,
        citation_requirement=citation_requirement,
    )

    if risk_tags:
        evidence = [
            item.model_copy(update={"risk_tags": risk_tags})
            for item in evidence
        ]

    page_evidence = [item for item in evidence if item.citation_capability == "PAGE_LEVEL"]
    citations: list[CitationReference] = []
    citation_status = "not_generated" if evidence else "no_evidence"
    if citation_requirement == "PAGE_LEVEL_REQUIRED" and not page_evidence:
        answer = _page_level_evidence_unavailable_answer()
        tokens_used = 0
        model_name = "citation-policy"
        citation_status = "PAGE_LEVEL_EVIDENCE_UNAVAILABLE"
    else:
        messages = _build_messages(
            question,
            evidence,
            risk_tags,
            citation_requirement=citation_requirement,
        )
        try:
            answer, tokens_used = llm_client.chat(messages)
            model_name = _get_model_name()
            answer, citations, citation_status = bind_model_citations(
                answer,
                evidence,
                citation_requirement=citation_requirement,
            )
            if citation_requirement == "PAGE_LEVEL_REQUIRED" and citation_status == "missing":
                answer = _citation_gate_failure_answer()
                citation_status = "rejected:page_level_citation_missing"
        except CitationBindingError as exc:
            answer = _citation_gate_failure_answer()
            tokens_used = 0
            model_name = "citation-policy"
            citation_status = f"rejected:{exc}"
        except RuntimeError as exc:
            logger.warning("LLM not configured: %s", exc)
            answer = (
                "【LLM 未配置】请在 .env 中设置 OPENAI_API_KEY 后重试。\n"
                f"已检索到 {len(evidence)} 条相关资料，可通过 /api/search 查看。"
            )
            tokens_used = 0
            model_name = "unconfigured"

    return RagResponse(
        request_id=request_id,
        answer=answer,
        evidence=evidence,
        risk_tags=risk_tags,
        topic_summary=_topic_summary(evidence),
        model=model_name,
        tokens_used=tokens_used,
        citations=citations,
        citation_status=citation_status,
        citation_requirement=citation_requirement,
        page_aware_citation_supplement=supplement_status,
        page_level_citation_count=sum(
            reference.citation_capability == "PAGE_LEVEL" for reference in citations
        ),
        sources=evidence,
    )


def rule_aware_answer(
    request_id: str,
    question: str,
    variety_id: Optional[str] = None,
    region: Optional[str] = None,
    season: Optional[str] = None,
    top_k: int = 5,
    citation_requirement: CitationRequirement = "SOURCE_LEVEL_OK",
    answer_mode: str | None = None,
    legacy_mode: str | None = None,
    context_mode: str | None = None,
    context_focus: str | None = None,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    asset_id: str | None = None,
    algorithm_task_id: str | None = None,
    trusted_result_id: str | None = None,
    file_ids: list[str] | None = None,
    web_evidence_results: list[WebEvidenceResult] | None = None,
    org_id: str | None = None,
    current_user: object | None = None,
) -> RuleAwareResponse:
    from app.core.config import settings as _settings

    total_started = time.perf_counter()
    intent_started = time.perf_counter()
    scoped_current_user = current_user
    if getattr(current_user, "source", None) == "test_default":
        scoped_current_user = None
    resolved_algorithm_task_id = (
        algorithm_task_id
        or _extract_algorithm_task_id(question)
        or _resolve_task_id_from_trusted_result_id(trusted_result_id)
    )
    effective_context_mode = "farm" if resolved_algorithm_task_id else context_mode
    effective_context_focus = "algorithm_task" if resolved_algorithm_task_id and not context_focus else context_focus

    resolved_context = agent_context_service.resolve_answer_context(
        context_mode=effective_context_mode,
        context_focus=effective_context_focus,
        answer_mode=answer_mode,
        legacy_mode=legacy_mode,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        asset_id=asset_id,
        algorithm_task_id=resolved_algorithm_task_id,
        org_id=org_id,
        current_user=scoped_current_user,
        region=region,
        season=season,
        variety_id=variety_id,
    )
    chat_file_context = chat_file_service.build_chat_file_context(
        file_ids,
        current_user=current_user,
    )
    chat_file_prompt_context = chat_file_service.build_prompt_context(chat_file_context)
    has_chat_file_context = bool(chat_file_context.files or chat_file_context.missing_file_ids)
    web_evidence_context = list(web_evidence_results or [])[:5]
    web_evidence_prompt_context = _build_web_evidence_prompt_context(web_evidence_context)
    has_web_evidence_context = bool(web_evidence_context)
    intents = detect_intents(question)
    response_profile = _response_profile(answer_mode, legacy_mode)
    parameter_lookup = variety_parameter_service.variety_parameter_lookup(question)
    question_type = parameter_lookup.parameter_type
    intent_route_ms = int((time.perf_counter() - intent_started) * 1000)

    if (
        citation_requirement != "PAGE_LEVEL_REQUIRED"
        and not has_chat_file_context
        and not has_web_evidence_context
        and _is_general_cultivation_plan_fast_path(
            question=question,
            context_mode=context_mode,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
        )
    ):
        region_value, region_status = _infer_region(question, resolved_context.region)
        answer = _general_cultivation_plan_answer(question, region_value)
        warnings = [_REGION_WARNING] if _is_general_fertilization_question(question) else []
        rule_result = RuleCheckResponse(
            request_id=request_id,
            matched_rules=[],
            risk_tags=[],
            warnings=warnings,
            blocked_actions=[],
            suggestions=[_FARM_ANALYSIS_HINT],
            compliant=True,
        )
        analysis_summary = AnalysisSummary(
            intent=f"用户希望快速生成通用水稻栽培方案。问题：{question[:60]}",
            risk_assessment=["通用栽培方案快速路径：不调用知识库检索、不发起算法任务、不生成正式施肥处方。"],
            evidence_summary=["本次为通用农技快速回答，未加载 embedding 模型，未检索知识库证据。"],
            answer_strategy="直接给出通用方案框架，并提示如需个性化方案需进入我的农场智能分析选择授权范围。",
        )
        total_ms = int((time.perf_counter() - total_started) * 1000)
        logger.info(
            "rule-aware fast path timing route=general_direct_answer intent_route_ms=%s "
            "algorithm_recommend_ms=0 search_ms=0 embedding_load_ms=0 llm_ms=0 "
            "total_ms=%s degraded=false degrade_reason=none",
            intent_route_ms,
            total_ms,
        )
        return RuleAwareResponse(
            request_id=request_id,
            answer=answer,
            evidence=[],
            matched_rules=[],
            risk_tags=[],
            warnings=warnings,
            blocked_actions=[],
            suggestions=[_FARM_ANALYSIS_HINT],
            model="general-direct-answer",
            tokens_used=0,
            answer_scope="regional" if region_value else "general",
            region_status=region_status,
            confidence_level="medium",
            missing_fields=[],
            can_generate_prescription=False,
            llm_status="fast_path",
            analysis_summary=analysis_summary,
            context_mode=resolved_context.context_mode,
            context_focus=resolved_context.context_focus,
            answer_mode=resolved_context.answer_mode,
            context_pack_used=False,
            context_scope=resolved_context.answer_scope,
            context_guardrails={
                "can_generate_prescription": False,
                "requires_result_id_for_numeric_result": True,
                "blocked_actions": [
                    "no_algorithm_task_created_on_general_fast_path",
                    "no_numeric_prescription_without_farm_scope",
                ],
                "warnings": warnings,
            },
            context_unavailable_sections=[],
            algorithm_context=None,
            answer_boundary=_build_answer_boundary(
                context_mode=resolved_context.context_mode,
                algorithm_context=None,
                numeric_result_allowed=False,
                blocked_actions=[
                    "no_algorithm_task_created_on_general_fast_path",
                    "no_numeric_prescription_without_farm_scope",
                ],
            ),
            agent_plan=agent_orchestrator_service.build_agent_plan(
                question=question,
                file_ids=file_ids,
                context_mode=resolved_context.context_mode,
                farm_id=farm_id,
                field_id=field_id,
                season_id=season_id,
                asset_id=asset_id,
                algorithm_task_id=resolved_algorithm_task_id,
                context_pack_used=False,
                evidence_count=0,
                web_evidence_count=len(web_evidence_context),
                chat_file_context=chat_file_context,
                algorithm_context=None,
            ),
            chat_files=chat_file_context if has_chat_file_context else None,
            soil_summary=None,
            answer_safety_status="safe",
            answer_violations=[],
            intent_route="general_direct_answer",
            question_type=question_type,
            intent_route_ms=intent_route_ms,
            algorithm_recommend_ms=0,
            search_ms=0,
            embedding_load_ms=0,
            total_ms=total_ms,
            rule_check=rule_result,
            sources=[],
        )

    if _is_missing_private_scope_request(
        question=question,
        context_mode=context_mode,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
    ):
        answer = _missing_private_scope_answer()
        rule_result = RuleCheckResponse(
            request_id=request_id,
            matched_rules=[],
            risk_tags=["private_farm_scope_required"],
            warnings=["需要先选择授权农场、田块和种植季。"],
            blocked_actions=[
                "no_algorithm_task_without_authorized_scope",
                "no_result_id_without_algorithm_result",
                "no_numeric_prescription_without_result_id",
            ],
            suggestions=[_FARM_ANALYSIS_HINT],
            compliant=True,
        )
        analysis_summary = AnalysisSummary(
            intent=f"用户请求具体田块或算法处方分析，但未提供授权范围。问题：{question[:60]}",
            risk_assessment=["缺少授权农场、田块、种植季：不调用知识库检索、不发起算法任务、不生成正式处方。"],
            evidence_summary=["未进入 RAG，未加载 embedding 模型，未检索知识库证据。"],
            answer_strategy="提示用户进入我的农场智能分析并选择授权范围后再发起个性化分析。",
        )
        total_ms = int((time.perf_counter() - total_started) * 1000)
        logger.info(
            "rule-aware scope-required timing route=farm_scope_required intent_route_ms=%s "
            "algorithm_recommend_ms=0 search_ms=0 embedding_load_ms=0 llm_ms=0 "
            "total_ms=%s degraded=false degrade_reason=none",
            intent_route_ms,
            total_ms,
        )
        return RuleAwareResponse(
            request_id=request_id,
            answer=answer,
            evidence=[],
            matched_rules=[],
            risk_tags=["private_farm_scope_required"],
            warnings=["需要先选择授权农场、田块和种植季。"],
            blocked_actions=list(rule_result.blocked_actions),
            suggestions=[_FARM_ANALYSIS_HINT],
            model="scope-required",
            tokens_used=0,
            answer_scope="general",
            region_status="missing",
            confidence_level="low",
            missing_fields=["farm_id", "field_id", "season_id"],
            can_generate_prescription=False,
            llm_status="fast_path",
            analysis_summary=analysis_summary,
            context_mode=resolved_context.context_mode,
            context_focus=resolved_context.context_focus,
            answer_mode=resolved_context.answer_mode,
            context_pack_used=False,
            context_scope=resolved_context.answer_scope,
            context_guardrails={
                "can_generate_prescription": False,
                "requires_result_id_for_numeric_result": True,
                "blocked_actions": list(rule_result.blocked_actions),
                "warnings": list(rule_result.warnings),
            },
            context_unavailable_sections=[],
            algorithm_context=None,
            answer_boundary=_build_answer_boundary(
                context_mode=resolved_context.context_mode,
                algorithm_context=None,
                numeric_result_allowed=False,
                blocked_actions=list(rule_result.blocked_actions),
                limitations=list(rule_result.warnings),
            ),
            agent_plan=agent_orchestrator_service.build_agent_plan(
                question=question,
                file_ids=file_ids,
                context_mode=resolved_context.context_mode,
                farm_id=farm_id,
                field_id=field_id,
                season_id=season_id,
                asset_id=asset_id,
                algorithm_task_id=resolved_algorithm_task_id,
                context_pack_used=False,
                evidence_count=0,
                web_evidence_count=len(web_evidence_context),
                chat_file_context=chat_file_context,
                algorithm_context=None,
            ),
            chat_files=chat_file_context if has_chat_file_context else None,
            soil_summary=None,
            answer_safety_status="safe",
            answer_violations=[],
            intent_route="farm_scope_required",
            question_type=question_type,
            intent_route_ms=intent_route_ms,
            algorithm_recommend_ms=0,
            search_ms=0,
            embedding_load_ms=0,
            total_ms=total_ms,
            rule_check=rule_result,
            sources=[],
        )

    from app.services import rule_service

    safe_context = None
    if (
        resolved_context.context_mode == "farm"
        and current_user is not None
        and getattr(current_user, "source", None) != "test_default"
    ):
        try:
            safe_context = agent_context_service.build_safe_context_for_answer(
                current_user=current_user,
                farm_id=resolved_context.farm_id,
                field_id=resolved_context.field_id,
                season_id=resolved_context.season_id,
            )
        except (OperationalError, ProgrammingError) as exc:
            if not _is_missing_context_table_error(exc):
                raise
            logger.warning("Safe context-pack unavailable because local context tables are missing: %s", exc)
    effective_region = resolved_context.region
    effective_season = resolved_context.season
    effective_variety_id = resolved_context.variety_id

    # 1. Rule check
    rule_result = rule_service.query_rule_check(
        request_id=request_id,
        query=question,
        variety_id=effective_variety_id,
        region=effective_region,
        season=effective_season,
    )

    # 2. Intent detection
    logger.info("Detected intents: %s", intents)

    region_value, region_status = _infer_region(question, effective_region)
    geographic_answer_scope = "regional" if region_value else "general"
    response_answer_scope = (
        resolved_context.answer_scope
        if resolved_context.context_mode == "farm"
        else geographic_answer_scope
    )
    region_sensitive = _is_region_sensitive_question(question, rule_result, intents)
    precise_prescription = _wants_precise_prescription(question, rule_result)
    missing_fields = _missing_fields_for_prescription(
        question=question,
        region_value=region_value,
        region_sensitive=region_sensitive,
        precise_prescription=precise_prescription,
    )

    if question_type != "general" and not parameter_lookup.found:
        for field_name in ("verified_variety_parameter_evidence",):
            if field_name not in missing_fields:
                missing_fields.append(field_name)

    if (
        citation_requirement != "PAGE_LEVEL_REQUIRED"
        and response_profile == "instant"
        and question_type != "general"
        and not has_chat_file_context
        and not has_web_evidence_context
    ):
        warnings = list(rule_result.warnings)
        for warning in parameter_lookup.warnings:
            if warning not in warnings:
                warnings.append(warning)
        instant_warning = "当前为 Instant 快速模式，未强制等待知识库检索；品种参数结论需待 evidence 核验。"
        if instant_warning not in warnings:
            warnings.append(instant_warning)
        blocked_actions = list(rule_result.blocked_actions)
        for blocked_action in (
            "禁止编造品种播期参数",
            "禁止把无 evidence 回答作为正式播期依据",
            "禁止把联网资料直接作为正式播期或处方依据",
        ):
            if blocked_action not in blocked_actions:
                blocked_actions.append(blocked_action)
        risk_tags = list(rule_result.risk_tags)
        if "variety_parameter_needs_verification" not in risk_tags:
            risk_tags.append("variety_parameter_needs_verification")
        answer = _instant_parameter_answer(question=question, parameter_lookup=parameter_lookup)
        analysis_summary = AnalysisSummary(
            intent=f"识别为{variety_parameter_service.parameter_query_label(question_type)}：{question[:60]}",
            risk_assessment=[
                "Instant 模式不强制 RAG，不伪造品种播期、审定资料、Source 或 source_id。",
                "没有已核验参数 evidence 前，不能作为正式播期依据。",
            ],
            evidence_summary=[
                "已尝试品种参数精确检索抽象；当前未接入已核验参数表。",
                "本次未加载 embedding，未执行向量知识库检索。",
            ],
            answer_strategy="给出围绕品种参数问题的核验路径，并建议切换 Thinking/MAX 或上传参考资料。",
        )
        total_ms = int((time.perf_counter() - total_started) * 1000)
        logger.info(
            "rule-aware fast path timing route=exact_lookup_no_verified_data intent_route_ms=%s "
            "algorithm_recommend_ms=0 search_ms=0 embedding_load_ms=0 llm_ms=0 "
            "total_ms=%s degraded=false degrade_reason=none",
            intent_route_ms,
            total_ms,
        )
        return RuleAwareResponse(
            request_id=request_id,
            answer=answer,
            evidence=[],
            matched_rules=rule_result.matched_rules,
            risk_tags=risk_tags,
            warnings=warnings,
            blocked_actions=blocked_actions,
            suggestions=[*rule_result.suggestions, "切换 Thinking/MAX 后重试知识库检索。"],
            model="instant-parameter-fallback",
            tokens_used=0,
            answer_scope=response_answer_scope,
            region_status=region_status,
            confidence_level="low",
            missing_fields=missing_fields,
            can_generate_prescription=False,
            llm_status="fast_path",
            analysis_summary=analysis_summary,
            context_mode=resolved_context.context_mode,
            context_focus=resolved_context.context_focus,
            answer_mode=resolved_context.answer_mode,
            context_pack_used=safe_context is not None,
            context_scope=safe_context.context_scope if safe_context is not None else resolved_context.answer_scope,
            context_guardrails=safe_context.context_guardrails if safe_context is not None else None,
            context_unavailable_sections=safe_context.context_unavailable_sections if safe_context is not None else [],
            algorithm_context=resolved_context.algorithm_context,
            answer_boundary=_build_answer_boundary(
                context_mode=resolved_context.context_mode,
                algorithm_context=resolved_context.algorithm_context,
                numeric_result_allowed=False,
                blocked_actions=blocked_actions,
                limitations=warnings,
            ),
            agent_plan=agent_orchestrator_service.build_agent_plan(
                question=question,
                file_ids=file_ids,
                context_mode=resolved_context.context_mode,
                farm_id=resolved_context.farm_id,
                field_id=resolved_context.field_id,
                season_id=resolved_context.season_id,
                asset_id=asset_id,
                algorithm_task_id=resolved_algorithm_task_id,
                context_pack_used=safe_context is not None,
                evidence_count=0,
                web_evidence_count=len(web_evidence_context),
                chat_file_context=chat_file_context,
                algorithm_context=resolved_context.algorithm_context,
            ),
            chat_files=chat_file_context if has_chat_file_context else None,
            web_evidence_results=web_evidence_context,
            web_evidence_used=has_web_evidence_context,
            web_evidence_count=len(web_evidence_context),
            web_evidence_warnings=[_WEB_EVIDENCE_WARNING] if has_web_evidence_context else [],
            source_boundary="web_reference_only" if has_web_evidence_context else None,
            soil_summary=safe_context.soil_summary if safe_context is not None else resolved_context.soil_summary,
            answer_safety_status="safe",
            answer_violations=[],
            intent_route="exact_lookup_no_verified_data",
            question_type=question_type,
            intent_route_ms=intent_route_ms,
            algorithm_recommend_ms=0,
            search_ms=0,
            embedding_load_ms=0,
            llm_ms=0,
            total_ms=total_ms,
            rag_degraded=False,
            degrade_reason=None,
            rule_check=rule_result,
            sources=[],
        )

    # 3. Retrieve evidence with intent-driven topic routing
    search_started = time.perf_counter()
    from app.services import search_service

    rag_degraded = False
    degrade_reason: str | None = None
    embedding_timeout, search_timeout = _rag_timeout_overrides(response_profile)
    try:
        search_result = search_service.search_with_timeout(
            request_id=request_id,
            query=question,
            top_k=top_k,
            intents=intents,
            region=region_value,
            embedding_timeout_seconds=embedding_timeout,
            search_timeout_seconds=search_timeout,
        )
        evidence = search_result.results
    except Exception as exc:
        search_ms = int((time.perf_counter() - search_started) * 1000)
        if not getattr(_settings, "rule_aware_enable_degraded_fallback", True):
            raise
        rag_degraded = True
        degrade_reason = _public_degrade_reason(exc)
        evidence = []
        logger.warning(
            "rule-aware RAG degraded request_id=%s reason=%s elapsed_ms=%s",
            request_id,
            degrade_reason,
            search_ms,
        )
    else:
        search_ms = int((time.perf_counter() - search_started) * 1000)

    evidence, supplement_status = _retrieve_with_citation_policy(
        evidence,
        question=question,
        top_k=top_k,
        org_id=org_id,
        citation_requirement=citation_requirement,
    )

    confidence_level = _confidence_level(
        answer_scope=geographic_answer_scope,
        region_sensitive=region_sensitive,
        missing_fields=missing_fields,
        evidence=evidence,
    )
    if question_type != "general" and not evidence:
        confidence_level = "low"
    can_generate_prescription = _can_generate_prescription(
        precise_prescription=precise_prescription,
        missing_fields=missing_fields,
        rule_result=rule_result,
    )
    if safe_context is not None:
        can_generate_prescription = (
            can_generate_prescription
            and bool(safe_context.context_guardrails.get("can_generate_prescription"))
        )
    farm_context_prompt = safe_context.prompt_context if safe_context is not None else resolved_context.prompt_context
    scope_context = _build_scope_context(
        answer_scope=geographic_answer_scope,
        region_status=region_status,
        region_value=region_value,
        confidence_level=confidence_level,
        missing_fields=missing_fields,
        can_generate_prescription=can_generate_prescription,
    ) + farm_context_prompt + chat_file_prompt_context + web_evidence_prompt_context

    warnings = list(rule_result.warnings)
    blocked_actions = list(rule_result.blocked_actions)
    response_risk_tags = list(rule_result.risk_tags)
    if has_chat_file_context:
        for warning in chat_file_context.warnings:
            warning_text = str(warning)
            if warning_text and warning_text not in warnings:
                warnings.append(warning_text)
        file_boundary_warning = "会话上传文件仅用于本次分析，不进入 Source、知识库或业务记录，不能作为正式处方依据。"
        if file_boundary_warning not in warnings:
            warnings.append(file_boundary_warning)
        for file_blocked_action in (
            "禁止把会话上传文件当作 Source 登记资料",
            "禁止把会话上传文件当作业务记录、算法结果或正式处方依据。",
        ):
            if file_blocked_action not in blocked_actions:
                blocked_actions.append(file_blocked_action)
    if has_web_evidence_context:
        if _WEB_EVIDENCE_WARNING not in warnings:
            warnings.append(_WEB_EVIDENCE_WARNING)
        for web_blocked_action in (
            "禁止把联网资料当作正式 Source",
            "禁止把联网资料写入知识库或生成 source_id",
            "禁止把联网资料直接作为正式施肥处方依据",
        ):
            if web_blocked_action not in blocked_actions:
                blocked_actions.append(web_blocked_action)
        web_tag = "web_reference_only"
        if web_tag not in response_risk_tags:
            response_risk_tags.append(web_tag)
    if question_type != "general":
        for warning in parameter_lookup.warnings:
            if warning not in warnings:
                warnings.append(warning)
        parameter_warning = "当前未取得可引用的系统知识库 evidence，品种参数结论需待核验。"
        if not evidence and parameter_warning not in warnings:
            warnings.append(parameter_warning)
        for parameter_blocked_action in (
            "禁止编造品种播期参数",
            "禁止把无 evidence 回答作为正式播期依据",
        ):
            if parameter_blocked_action not in blocked_actions:
                blocked_actions.append(parameter_blocked_action)
        parameter_tag = "variety_parameter_needs_verification"
        if not evidence and parameter_tag not in response_risk_tags:
            response_risk_tags.append(parameter_tag)
    if safe_context is not None:
        for warning in safe_context.context_guardrails.get("warnings") or []:
            warning_text = str(warning)
            if warning_text and warning_text not in warnings:
                warnings.append(warning_text)
        for action in safe_context.context_guardrails.get("blocked_actions") or []:
            action_text = str(action)
            if action_text and action_text not in blocked_actions:
                blocked_actions.append(action_text)
        for section in safe_context.context_unavailable_sections:
            warning_text = f"context_section_unavailable:{section}"
            if warning_text not in warnings:
                warnings.append(warning_text)
    algorithm_result_id: str | None = None
    used_result_ids: list[str] = []
    algorithm_numeric_result_allowed = can_generate_prescription
    algorithm_result_mode = "none"
    response_algorithm_context = (
        resolved_context.algorithm_context
        if resolved_algorithm_task_id
        else (safe_context.algorithm_context if safe_context is not None else resolved_context.algorithm_context)
    )
    response_soil_summary = safe_context.soil_summary if safe_context is not None else resolved_context.soil_summary
    if response_algorithm_context:
        maybe_summary = response_algorithm_context.get("algorithm_result_summary")
        if isinstance(maybe_summary, dict):
            algorithm_result_id = maybe_summary.get("result_id")
            if maybe_summary.get("has_result") and algorithm_result_id:
                used_result_ids.append(str(algorithm_result_id))
                algorithm_result_mode = "with_result"
            else:
                algorithm_result_mode = "without_result"
            algorithm_numeric_result_allowed = bool(maybe_summary.get("numeric_result_allowed"))
            for warning in maybe_summary.get("warnings") or []:
                warning_text = str(warning)
                if warning_text and warning_text not in warnings:
                    warnings.append(warning_text)
            for risk_tag in maybe_summary.get("risk_tags") or []:
                tag_text = str(risk_tag)
                if tag_text and tag_text not in response_risk_tags:
                    response_risk_tags.append(tag_text)
            if maybe_summary.get("numeric_result_allowed") is False:
                safety_warning = "算法结果可用于辅助判断，但不能直接作为可执行施肥量。"
                if safety_warning not in warnings:
                    warnings.append(safety_warning)
                safety_tag = "algorithm_result_not_direct_prescription"
                if safety_tag not in response_risk_tags:
                    response_risk_tags.append(safety_tag)
    if geographic_answer_scope == "general" and region_sensitive and _REGION_WARNING not in warnings:
        warnings.append(_REGION_WARNING)

    # 4. Build analysis summary from observable state (not model CoT)
    analysis_summary = _build_analysis_summary(question, evidence, rule_result, intents)
    if question_type != "general":
        analysis_summary.intent = (
            f"识别为{variety_parameter_service.parameter_query_label(question_type)}：{question[:60]}"
        )
        analysis_summary.answer_strategy = (
            "先尝试品种参数精确检索，再按回答模式进入知识库检索；无 evidence 时只给待核验分析。"
        )
        if not evidence:
            analysis_summary.evidence_summary = [
                "品种参数精确检索未命中已核验数据，未使用候选参数表生成正式结论。",
                *analysis_summary.evidence_summary,
            ]
    if rag_degraded and not evidence and citation_requirement != "PAGE_LEVEL_REQUIRED":
        if _RAG_DEGRADED_WARNING not in warnings:
            warnings.append(_RAG_DEGRADED_WARNING)
        degraded_tag = "rag_degraded_fallback"
        if degraded_tag not in response_risk_tags:
            response_risk_tags.append(degraded_tag)
        analysis_summary.evidence_summary = [
            "知识检索超时或暂不可用，本次未返回知识库 evidence，未伪造知识依据。",
            *analysis_summary.evidence_summary,
        ]
        answer = _degraded_direct_answer(
            question=question,
            chat_file_context=chat_file_context,
            response_algorithm_context=response_algorithm_context,
            parameter_lookup=parameter_lookup,
        )
        algorithm_boundary_notice = _algorithm_boundary_notice(
            response_algorithm_context,
            warnings=warnings,
            blocked_actions=blocked_actions,
        )
        answer = _prepend_algorithm_boundary_notice(answer, algorithm_boundary_notice)
        answer = _prepend_web_evidence_notice(answer, web_evidence_context)
        safety_validation = answer_safety_validator.validate_answer_safety(
            answer_text=answer,
            user_question=question,
            intent=intents,
            triggered_rules=[r.model_dump() for r in rule_result.matched_rules],
            risk_tags=response_risk_tags,
            warnings=warnings,
            blocked_actions=blocked_actions,
            can_generate_prescription=can_generate_prescription,
            numeric_result_allowed=algorithm_numeric_result_allowed,
            result_id=algorithm_result_id,
            used_result_ids=used_result_ids,
            context_mode=resolved_context.context_mode,
            context_focus=resolved_context.context_focus,
            algorithm_result_mode=algorithm_result_mode,
            retrieval_evidence=evidence,
        )
        answer_safety_status = "safe"
        if not safety_validation.is_safe:
            answer_safety_status = "sanitized"
            answer = _normalize_markdown_answer(safety_validation.sanitized_answer or "")
            answer = _prepend_algorithm_boundary_notice(answer, algorithm_boundary_notice)
            answer = _prepend_web_evidence_notice(answer, web_evidence_context)
            for warning in safety_validation.added_warnings:
                if warning not in warnings:
                    warnings.append(warning)
            for action in safety_validation.added_blocked_actions:
                if action not in blocked_actions:
                    blocked_actions.append(action)
        safety_validation_payload = asdict(safety_validation)
        for violation in safety_validation_payload.get("violations", []):
            violation["matched_text"] = None
        total_ms = int((time.perf_counter() - total_started) * 1000)
        embedding_load_ms = search_service.last_embedding_load_ms()
        retrieval_profile = search_service.last_profile()
        logger.info(
            "rule-aware timing route=direct_or_degraded_answer question_type=%s intent_route_ms=%s "
            "algorithm_recommend_ms=0 search_ms=%s embedding_load_ms=%s encode_ms=%s "
            "milvus_search_ms=%s cache_hit=%s llm_ms=0 total_ms=%s degraded=true degrade_reason=%s",
            question_type,
            intent_route_ms,
            search_ms,
            embedding_load_ms,
            retrieval_profile.encode_ms,
            retrieval_profile.milvus_search_ms,
            retrieval_profile.cache_hit,
            total_ms,
            degrade_reason,
        )
        return RuleAwareResponse(
            request_id=request_id,
            answer=answer,
            evidence=evidence,
            matched_rules=rule_result.matched_rules,
            risk_tags=response_risk_tags,
            warnings=warnings,
            blocked_actions=blocked_actions,
            suggestions=rule_result.suggestions,
            model="degraded-fallback",
            tokens_used=0,
            answer_scope=response_answer_scope,
            region_status=region_status,
            confidence_level=confidence_level,
            missing_fields=missing_fields,
            can_generate_prescription=can_generate_prescription,
            llm_status="fallback_used",
            analysis_summary=analysis_summary,
            context_mode=resolved_context.context_mode,
            context_focus=resolved_context.context_focus,
            answer_mode=resolved_context.answer_mode,
            context_pack_used=safe_context is not None,
            context_scope=safe_context.context_scope if safe_context is not None else resolved_context.answer_scope,
            context_guardrails=safe_context.context_guardrails if safe_context is not None else None,
            context_unavailable_sections=safe_context.context_unavailable_sections if safe_context is not None else [],
            algorithm_context=response_algorithm_context,
            answer_boundary=_build_answer_boundary(
                context_mode=resolved_context.context_mode,
                algorithm_context=response_algorithm_context,
                numeric_result_allowed=algorithm_numeric_result_allowed,
                blocked_actions=blocked_actions,
                limitations=warnings,
            ),
            agent_plan=agent_orchestrator_service.build_agent_plan(
                question=question,
                file_ids=file_ids,
                context_mode=resolved_context.context_mode,
                farm_id=resolved_context.farm_id,
                field_id=resolved_context.field_id,
                season_id=resolved_context.season_id,
                asset_id=asset_id,
                algorithm_task_id=resolved_algorithm_task_id,
                context_pack_used=safe_context is not None,
                evidence_count=len(evidence),
                web_evidence_count=len(web_evidence_context),
                chat_file_context=chat_file_context,
                algorithm_context=response_algorithm_context,
            ),
            chat_files=chat_file_context if has_chat_file_context else None,
            web_evidence_results=web_evidence_context,
            web_evidence_used=has_web_evidence_context,
            web_evidence_count=len(web_evidence_context),
            web_evidence_warnings=[_WEB_EVIDENCE_WARNING] if has_web_evidence_context else [],
            source_boundary="web_reference_only" if has_web_evidence_context else None,
            soil_summary=response_soil_summary,
            safety_validation=safety_validation_payload,
            answer_safety_status=answer_safety_status,
            answer_violations=[v.violation_type for v in safety_validation.violations],
            intent_route="direct_or_degraded_answer",
            question_type=question_type,
            intent_route_ms=intent_route_ms,
            algorithm_recommend_ms=0,
            search_ms=search_ms,
            embedding_load_ms=embedding_load_ms,
            llm_ms=0,
            total_ms=total_ms,
            rag_degraded=True,
            degrade_reason=degrade_reason,
            rule_check=rule_result,
            sources=evidence,
        )

    # 5. Build rule-aware prompt and call LLM
    messages = _build_rule_aware_messages(question, evidence, rule_result, scope_context=scope_context)

    matched_rule_ids = [r.rule_id for r in rule_result.matched_rules]

    llm_status: str
    llm_ms = 0
    truncated = False
    llm_finish_reason: str | None = None
    citations: list[CitationReference] = []
    citation_status = "no_evidence" if not evidence else "not_generated"
    input_tokens = 0
    output_tokens = 0
    llm_attempts = 0
    llm_retry_count = 0
    provider_latency_ms = 0
    llm_error_type: str | None = None
    page_evidence = [item for item in evidence if item.citation_capability == "PAGE_LEVEL"]
    if citation_requirement == "PAGE_LEVEL_REQUIRED" and not page_evidence:
        llm_status = "fallback_used"
        answer = _page_level_evidence_unavailable_answer()
        tokens_used = 0
        model_name = "citation-policy"
        citation_status = "PAGE_LEVEL_EVIDENCE_UNAVAILABLE"
        citation_warning = "当前没有可解析的 Page-aware evidence；页级回答已 fail closed。"
        if citation_warning not in warnings:
            warnings.append(citation_warning)
        if "page_level_evidence_unavailable" not in response_risk_tags:
            response_risk_tags.append("page_level_evidence_unavailable")
    elif not _settings.openai_api_key:
        llm_status = "missing_api_key"
        answer = (
            "当前大模型服务未配置或调用失败，以下仅为规则检查与知识库证据结果。\n\n"
            "请在后端 .env 文件中配置 OPENAI_API_KEY 后重启服务，以获得 LLM 润色后的完整回答。\n\n"
            f"**规则检查结果**：命中 {len(rule_result.matched_rules)} 条规则，"
            f"风险标签：{', '.join(rule_result.risk_tags) if rule_result.risk_tags else '无'}。\n\n"
            f"**知识库检索**：已检索到 {len(evidence)} 条相关证据。"
        )
        if geographic_answer_scope == "general" and region_sensitive:
            answer += f"\n\n**风险提醒**：{_REGION_WARNING}"
        tokens_used = 0
        model_name = "unconfigured"
    else:
        llm_started = time.perf_counter()
        try:
            llm_result = llm_client.chat_with_metadata(
                messages,
                max_tokens=_rule_aware_max_tokens(question, intents),
            )
            answer = llm_result.content
            tokens_used = llm_result.tokens
            input_tokens = int(getattr(llm_result, "input_tokens", 0) or 0)
            output_tokens = int(getattr(llm_result, "output_tokens", 0) or 0)
            llm_attempts = int(getattr(llm_result, "attempts", 1) or 1)
            llm_retry_count = max(0, llm_attempts - 1)
            provider_latency_ms = int(
                getattr(llm_result, "provider_latency_ms", 0) or 0
            )
            truncated = llm_result.truncated
            llm_finish_reason = llm_result.finish_reason or llm_result.stop_reason
            model_name = _get_model_name()
            llm_status = "configured"

            # 6. answer_validator has final authority for legacy active-risk rules.
            val_result = answer_validator.validate(
                answer=answer,
                risk_tags=response_risk_tags,
                matched_rule_ids=matched_rule_ids,
            )
            if not val_result.valid:
                logger.warning(
                    "answer_validator rejected answer: %s", val_result.violations
                )
            answer = _normalize_markdown_answer(val_result.final_answer)
            try:
                answer, citations, citation_status = bind_model_citations(
                    answer,
                    evidence,
                    citation_requirement=citation_requirement,
                )
            except CitationBindingError as exc:
                citation_status = f"rejected:{exc}"
                answer = _citation_gate_failure_answer()
                citation_warning = (
                    "模型证据引用未通过 citation gate；未输出未绑定来源的事实性结论。"
                )
                if citation_warning not in warnings:
                    warnings.append(citation_warning)
                citation_tag = "citation_grounding_gate_triggered"
                if citation_tag not in response_risk_tags:
                    response_risk_tags.append(citation_tag)
            if citation_status == "missing" and any(
                item.page_start is not None for item in evidence
            ):
                answer = _citation_gate_failure_answer()
                citation_warning = (
                    "模型未返回可解析的 [E#] 引用；Page-aware 回答已 fail closed。"
                )
                if citation_warning not in warnings:
                    warnings.append(citation_warning)
                citation_tag = "citation_grounding_gate_triggered"
                if citation_tag not in response_risk_tags:
                    response_risk_tags.append(citation_tag)

        except Exception as exc:
            logger.warning("LLM call failed: %s", exc)
            exc_str = str(exc)
            if "OPENAI_API_KEY" in exc_str or "not set" in exc_str:
                llm_status = "missing_api_key"
                model_name = "unconfigured"
            else:
                llm_status = "request_failed"
                model_name = _get_model_name()
            llm_error_type = str(
                getattr(exc, "error_type", exc.__class__.__name__)
            )
            llm_attempts = int(getattr(exc, "attempts", 0) or 0)
            llm_retry_count = max(0, llm_attempts - 1)
            provider_latency_ms = int(
                getattr(exc, "provider_latency_ms", 0) or 0
            )
            answer = (
                "当前大模型服务未配置或调用失败，以下仅为规则检查与知识库证据结果。\n\n"
                f"错误类型：{llm_error_type}。\n\n"
                f"**规则检查结果**：命中 {len(rule_result.matched_rules)} 条规则，"
                f"风险标签：{', '.join(rule_result.risk_tags) if rule_result.risk_tags else '无'}。\n\n"
                f"**知识库检索**：已检索到 {len(evidence)} 条相关证据。"
            )
            if geographic_answer_scope == "general" and region_sensitive:
                answer += f"\n\n**风险提醒**：{_REGION_WARNING}"
            tokens_used = 0
            truncated = False
            llm_finish_reason = None
        finally:
            llm_ms = int((time.perf_counter() - llm_started) * 1000)

    algorithm_boundary_notice = _algorithm_boundary_notice(
        response_algorithm_context,
        warnings=warnings,
        blocked_actions=blocked_actions,
    )
    answer = _prepend_algorithm_boundary_notice(answer, algorithm_boundary_notice)
    answer = _prepend_web_evidence_notice(answer, web_evidence_context)

    # 7. Answer Safety Validator catches unsafe text against contextual boundaries.
    safety_validation = answer_safety_validator.validate_answer_safety(
        answer_text=answer,
        user_question=question,
        intent=intents,
        triggered_rules=[r.model_dump() for r in rule_result.matched_rules],
        risk_tags=response_risk_tags,
        warnings=warnings,
        blocked_actions=blocked_actions,
        can_generate_prescription=can_generate_prescription,
        numeric_result_allowed=algorithm_numeric_result_allowed,
        result_id=algorithm_result_id,
        used_result_ids=used_result_ids,
        context_mode=resolved_context.context_mode,
        context_focus=resolved_context.context_focus,
        algorithm_result_mode=algorithm_result_mode,
        retrieval_evidence=evidence,
    )
    answer_safety_status = "safe"
    if not safety_validation.is_safe:
        answer_safety_status = "sanitized"
        answer = _normalize_markdown_answer(safety_validation.sanitized_answer or "")
        citations = []
        if citation_status.startswith("resolved"):
            citation_status = "removed_by_answer_safety"
        answer = _prepend_algorithm_boundary_notice(answer, algorithm_boundary_notice)
        answer = _prepend_web_evidence_notice(answer, web_evidence_context)
        for warning in safety_validation.added_warnings:
            if warning not in warnings:
                warnings.append(warning)
        for action in safety_validation.added_blocked_actions:
            if action not in blocked_actions:
                blocked_actions.append(action)
        safety_tag = "answer_safety_validator_triggered"
        if safety_tag not in response_risk_tags:
            response_risk_tags.append(safety_tag)
    safety_validation_payload = asdict(safety_validation)
    for violation in safety_validation_payload.get("violations", []):
        violation["matched_text"] = None

    total_ms = int((time.perf_counter() - total_started) * 1000)
    embedding_load_ms = search_service.last_embedding_load_ms()
    retrieval_profile = search_service.last_profile()
    logger.info(
        "rule-aware timing route=rag_rule_aware question_type=%s intent_route_ms=%s algorithm_recommend_ms=0 "
        "search_ms=%s embedding_load_ms=%s encode_ms=%s milvus_search_ms=%s cache_hit=%s "
        "llm_ms=%s total_ms=%s degraded=false degrade_reason=none",
        question_type,
        intent_route_ms,
        search_ms,
        embedding_load_ms,
        retrieval_profile.encode_ms,
        retrieval_profile.milvus_search_ms,
        retrieval_profile.cache_hit,
        llm_ms,
        total_ms,
    )

    return RuleAwareResponse(
        request_id=request_id,
        answer=answer,
        evidence=evidence,
        matched_rules=rule_result.matched_rules,
        risk_tags=response_risk_tags,
        warnings=warnings,
        blocked_actions=blocked_actions,
        suggestions=rule_result.suggestions,
        model=model_name,
        tokens_used=tokens_used,
        truncated=truncated,
        llm_finish_reason=llm_finish_reason,
        citations=citations,
        citation_status=citation_status,
        citation_requirement=citation_requirement,
        page_aware_citation_supplement=supplement_status,
        page_level_citation_count=sum(
            reference.citation_capability == "PAGE_LEVEL" for reference in citations
        ),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        llm_attempts=llm_attempts,
        llm_retry_count=llm_retry_count,
        provider_latency_ms=provider_latency_ms,
        llm_error_type=llm_error_type,
        answer_scope=response_answer_scope,
        region_status=region_status,
        confidence_level=confidence_level,
        missing_fields=missing_fields,
        can_generate_prescription=can_generate_prescription,
        llm_status=llm_status,
        analysis_summary=analysis_summary,
        context_mode=resolved_context.context_mode,
        context_focus=resolved_context.context_focus,
        answer_mode=resolved_context.answer_mode,
        context_pack_used=safe_context is not None,
        context_scope=safe_context.context_scope if safe_context is not None else resolved_context.answer_scope,
        context_guardrails=safe_context.context_guardrails if safe_context is not None else None,
        context_unavailable_sections=safe_context.context_unavailable_sections if safe_context is not None else [],
        algorithm_context=response_algorithm_context,
        answer_boundary=_build_answer_boundary(
            context_mode=resolved_context.context_mode,
            algorithm_context=response_algorithm_context,
            numeric_result_allowed=algorithm_numeric_result_allowed,
            blocked_actions=blocked_actions,
            limitations=warnings,
        ),
        agent_plan=agent_orchestrator_service.build_agent_plan(
            question=question,
            file_ids=file_ids,
            context_mode=resolved_context.context_mode,
            farm_id=resolved_context.farm_id,
            field_id=resolved_context.field_id,
            season_id=resolved_context.season_id,
            asset_id=asset_id,
            algorithm_task_id=resolved_algorithm_task_id,
            context_pack_used=safe_context is not None,
            evidence_count=len(evidence),
            web_evidence_count=len(web_evidence_context),
            chat_file_context=chat_file_context,
            algorithm_context=response_algorithm_context,
        ),
        chat_files=chat_file_context if has_chat_file_context else None,
        web_evidence_results=web_evidence_context,
        web_evidence_used=has_web_evidence_context,
        web_evidence_count=len(web_evidence_context),
        web_evidence_warnings=[_WEB_EVIDENCE_WARNING] if has_web_evidence_context else [],
        source_boundary="web_reference_only" if has_web_evidence_context else None,
        soil_summary=response_soil_summary,
        safety_validation=safety_validation_payload,
        answer_safety_status=answer_safety_status,
        answer_violations=[v.violation_type for v in safety_validation.violations],
        intent_route="rag_rule_aware",
        question_type=question_type,
        intent_route_ms=intent_route_ms,
        algorithm_recommend_ms=0,
        search_ms=search_ms,
        embedding_load_ms=embedding_load_ms,
        llm_ms=llm_ms,
        total_ms=total_ms,
        rag_degraded=rag_degraded,
        degrade_reason=degrade_reason,
        rule_check=rule_result,
        sources=evidence,
    )
