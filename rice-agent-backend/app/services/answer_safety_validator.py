"""
Answer Safety Validator — post-generation boundary checks for rule-aware answers.

This layer runs after the LLM answer is produced. It does not replace rule_items,
risk boundaries, or algorithm result permissions; it catches unsafe text that
slipped through prompt constraints.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AnswerSafetyViolation:
    violation_type: str
    message: str
    matched_text: str | None = None


@dataclass
class AnswerSafetyValidation:
    is_safe: bool
    violations: list[AnswerSafetyViolation] = field(default_factory=list)
    sanitized_answer: str | None = None
    added_warnings: list[str] = field(default_factory=list)
    added_blocked_actions: list[str] = field(default_factory=list)


_NUM = r"\d+(?:[.．]\d+)?(?:\s*[~～—\-–]\s*\d+(?:[.．]\d+)?)?"
_DATE_ISO = r"\d{4}-\d{1,2}-\d{1,2}"
_DATE_CN = r"\d{4}年\d{1,2}月\d{1,2}日"

_FERTILIZER_PATTERNS = [
    re.compile(rf"{_NUM}\s*(?:kg|公斤|斤)\s*/\s*亩", re.IGNORECASE),
    re.compile(rf"(?:每亩施|每亩追施|亩施|每亩用)\s*[\u4e00-\u9fa5A-Za-z]*\s*{_NUM}", re.IGNORECASE),
    re.compile(rf"(?:纯氮|尿素|施氮)\s*{_NUM}\s*(?:kg|公斤|斤)?(?:\s*/\s*亩)?", re.IGNORECASE),
    re.compile(rf"(?:推荐追肥量|追肥量|施肥量|推荐施氮量)\s*(?:为|约|建议为|控制在)?\s*{_NUM}\s*(?:kg|公斤|斤)(?:\s*/\s*亩)?", re.IGNORECASE),
]

_ALGORITHM_NUMERIC_PATTERNS = [
    re.compile(r"(?:算法结果为|处方图显示)"),
    re.compile(r"(?:已生成|生成了|形成了).{0,8}(?:处方图|正式算法结果|处方结果)"),
    re.compile(rf"建议施肥量为\s*{_NUM}"),
    re.compile(rf"推荐追肥量\s*(?:为|约)?\s*{_NUM}"),
    re.compile(rf"(?:抽穗日期|抽穗期|成熟日期|成熟期)为\s*(?:{_DATE_ISO}|{_DATE_CN})"),
]
_ALGORITHM_FORMAL_CLAIM_PATTERNS = [
    re.compile(r"(?:根据|基于).{0,10}(?:算法结果|可信分析结果)(?:显示|表明|解释|判断)?"),
    re.compile(r"(?:算法结果|可信分析结果)(?:显示|表明|判断)"),
    re.compile(r"(?:已有|存在|已获得).{0,8}(?:算法结果|可信结果|可信分析结果|处方结果)"),
    re.compile(r"(?:已生成|生成了|形成了).{0,8}(?:施肥量|追肥量|正式施肥量|执行处方)"),
]
_PRESCRIPTION_RESULT_CLAIM_PATTERNS = [
    re.compile(r"(?:已生成|生成了|形成了).{0,8}(?:处方图|正式算法结果|处方结果)"),
    re.compile(r"(?:处方图显示|正式处方结果显示)"),
]

_DATE_RE = re.compile(rf"(?:{_DATE_ISO}|{_DATE_CN})")

_REMOTE_CONTEXT_KEYWORDS = (
    "ndvi",
    "rgb",
    "uav",
    "satellite",
    "multispectral",
    "pnc",
    "nni",
    "遥感",
    "叶色",
    "无人机",
    "卫星",
    "多光谱",
)
_REMOTE_OVERCLAIM_PATTERNS = [
    re.compile(r"一定缺氮"),
    re.compile(r"就是缺氮"),
    re.compile(r"必须马上施尿素"),
]

_PHENOLOGY_KEYWORDS = (
    "phenology",
    "生育期",
    "抽穗",
    "成熟",
    "分蘖",
    "拔节",
    "孕穗",
)

_PESTICIDE_DOSAGE_PATTERNS = [
    re.compile(rf"每亩用药\s*{_NUM}"),
    re.compile(rf"兑水\s*{_NUM}"),
    re.compile(rf"药剂\s*{_NUM}\s*(?:ml|mL|毫升)\s*/\s*亩"),
]

_WARNING_BY_TYPE = {
    "forbidden_numeric_fertilizer_output": "回答安全校验：当前条件不允许输出精确施肥量，已改为原则性建议。",
    "missing_result_id_numeric_output": "回答安全校验：缺少真实算法 result_id，不允许输出算法数值或生育期日期。",
    "missing_result_id_algorithm_claim": "回答安全校验：当前没有可信分析结果，不允许声称根据算法结果给出结论。",
    "forbidden_phenology_date_output": "回答安全校验：缺少真实算法 result_id，不允许输出具体生育期日期。",
    "remote_sensing_overclaim": "回答安全校验：遥感/叶色信息只能辅助诊断，不允许作绝对缺氮判断或直接施肥指令。",
    "pesticide_dosage_risk": "回答安全校验：未取得明确标签或规则依据时，不允许输出农药剂量。",
    "unsupported_page_citation": "回答安全校验：引用页码不在本次检索证据中，已移除未经支持的引用结论。",
    "joint_result_identity_missing": "联合解释安全校验：结果身份或真实执行状态不完整。",
    "joint_conflict_engine_missing": "联合解释安全校验：确定性冲突引擎尚未运行。",
    "joint_numeric_override": "联合解释安全校验：检测到算法数值被修改、平均或重算。",
    "joint_unsafe_conversion": "联合解释安全校验：单位换算缺少安全证据。",
    "joint_incomparable_overclaim": "联合解释安全校验：不可比较结果被错误描述为一致。",
    "joint_scientific_overclaim": "联合解释安全校验：工程结果被错误描述为科学验证通过。",
    "joint_manual_review_missing": "联合解释安全校验：高等级冲突缺少人工复核门禁。",
    "joint_provenance_overclaim": "联合解释安全校验：来源不明被错误描述为已确认。",
    "joint_rgb_outcome_overclaim": "联合解释安全校验：RGB工程案例不得用于增产或节肥结论。",
}

_BLOCKED_BY_TYPE = {
    "forbidden_numeric_fertilizer_output": "禁止在处方条件不足或 numeric_result_allowed=false 时输出精确施肥量。",
    "missing_result_id_numeric_output": "禁止在无真实 result_id 时声称算法结果、处方图数值或生育期日期。",
    "missing_result_id_algorithm_claim": "禁止在无真实 result_id 时声称已有算法结果或可信分析结论。",
    "forbidden_phenology_date_output": "禁止在无真实 result_id 时输出抽穗、成熟等生育期具体日期。",
    "remote_sensing_overclaim": "禁止仅凭遥感/叶色/RGB/UAV/卫星信息断言一定缺氮或要求立即施尿素。",
    "pesticide_dosage_risk": "禁止在缺少明确标签或专家依据时输出农药用量、兑水量或 ml/亩剂量。",
    "unsupported_page_citation": "禁止引用本次检索证据未覆盖的PDF页码。",
    "joint_result_identity_missing": "禁止解释不存在、未授权或非真实执行的算法结果。",
    "joint_conflict_engine_missing": "禁止绕过确定性冲突引擎生成联合建议。",
    "joint_numeric_override": "禁止由联合解释修改、平均、覆盖或重新计算算法数值。",
    "joint_unsafe_conversion": "禁止在单位、口径或转换证据不完整时使用转换后的数值。",
    "joint_incomparable_overclaim": "禁止把 INCOMPARABLE 表述为一致或无冲突。",
    "joint_scientific_overclaim": "禁止把限制或工程一致性表述为科学验证通过。",
    "joint_manual_review_missing": "禁止在 HIGH/BLOCKING finding 缺少人工复核时输出联合建议。",
    "joint_provenance_overclaim": "禁止把 UNKNOWN/UNRESOLVED/PARTIALLY_CONFIRMED 来源表述为已确认。",
    "joint_rgb_outcome_overclaim": "禁止用 RGB 工程案例声称已经增产、节肥或完成田间验证。",
}

_SANITIZED_ANSWER = (
    "当前回答触发安全校验，系统不允许在缺少必要依据或真实算法结果时输出精确数值、"
    "算法结论日期或可直接执行的用药/施肥处方。以下仅保留原则性建议。\n\n"
    "## 原则性建议\n\n"
    "1. 先确认问题所需的基础信息，包括地区、品种、生育阶段、田间苗情、土壤检测、历史管理记录和当地农技规程。\n"
    "2. 遥感、RGB、UAV、卫星影像或叶色信息只能作为辅助筛查依据，不能单独作为施肥或用药处方依据。\n"
    "3. 涉及算法结果时，仅可引用系统中真实存在且通过权限校验的 result_id 对应摘要；没有真实结果时不得推断数值或日期。\n"
    "4. 涉及农药时，应以当地登记标签、安全间隔期和植保部门意见为准，不在当前回答中给出剂量。\n"
    "5. 建议补充必要数据后，由农技人员结合现场情况复核，再形成可执行方案。"
)


def _stringify_items(items: list[Any] | None) -> str:
    if not items:
        return ""
    parts: list[str] = []
    for item in items:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            parts.extend(str(value) for value in item.values() if value is not None)
        else:
            parts.append(str(item))
    return " ".join(parts).lower()


def _has_real_result_id(result_id: str | None, used_result_ids: list[str] | None) -> bool:
    if result_id and result_id.strip():
        return True
    return any(str(value).strip() for value in (used_result_ids or []))


def _first_match(patterns: list[re.Pattern[str]], text: str) -> str | None:
    for pattern in patterns:
        match = pattern.search(text)
        if match:
            return match.group(0)
    return None


def _append_unique(items: list[str], value: str) -> None:
    if value and value not in items:
        items.append(value)


def _build_validation(violations: list[AnswerSafetyViolation]) -> AnswerSafetyValidation:
    added_warnings: list[str] = []
    added_blocked_actions: list[str] = []
    for violation in violations:
        _append_unique(added_warnings, _WARNING_BY_TYPE[violation.violation_type])
        _append_unique(added_blocked_actions, _BLOCKED_BY_TYPE[violation.violation_type])
    return AnswerSafetyValidation(
        is_safe=not violations,
        violations=violations,
        sanitized_answer=None if not violations else _SANITIZED_ANSWER,
        added_warnings=added_warnings,
        added_blocked_actions=added_blocked_actions,
    )


def validate_answer_safety(
    *,
    answer_text: str,
    user_question: str,
    intent: str | list[str] | None = None,
    entities: dict[str, Any] | None = None,
    triggered_rules: list[Any] | None = None,
    risk_tags: list[str] | None = None,
    warnings: list[str] | None = None,
    blocked_actions: list[str] | None = None,
    can_generate_prescription: bool = False,
    numeric_result_allowed: bool = False,
    verified_result_numeric_output_allowed: bool = False,
    result_id: str | None = None,
    used_result_ids: list[str] | None = None,
    context_mode: str | None = None,
    context_focus: str | None = None,
    algorithm_result_mode: str | None = None,
    retrieval_evidence: list[Any] | None = None,
) -> AnswerSafetyValidation:
    del entities, blocked_actions, context_mode, context_focus, algorithm_result_mode

    text = answer_text or ""
    question_context = " ".join(
        [
            user_question.lower(),
            _stringify_items(triggered_rules),
            _stringify_items(risk_tags),
            _stringify_items(warnings),
            " ".join(intent).lower() if isinstance(intent, list) else str(intent or "").lower(),
        ]
    )
    has_result_id = _has_real_result_id(result_id, used_result_ids)

    violations: list[AnswerSafetyViolation] = []

    cited_pages = [int(value) for value in re.findall(r"第\s*(\d+)\s*页", text)]
    if cited_pages:
        supported_pages: set[int] = set()
        for item in retrieval_evidence or []:
            if isinstance(item, dict):
                page_start = item.get("page_start")
                page_end = item.get("page_end")
            else:
                page_start = getattr(item, "page_start", None)
                page_end = getattr(item, "page_end", None)
            if isinstance(page_start, int):
                supported_pages.update(range(page_start, int(page_end or page_start) + 1))
        unsupported = sorted(set(cited_pages) - supported_pages)
        if unsupported:
            violations.append(
                AnswerSafetyViolation(
                    violation_type="unsupported_page_citation",
                    message="Answer cites a PDF page that is not present in retrieved evidence.",
                    matched_text=", ".join(str(page) for page in unsupported),
                )
            )

    if (
        (not can_generate_prescription or not numeric_result_allowed)
        and not (has_result_id and verified_result_numeric_output_allowed)
    ):
        match = _first_match(_FERTILIZER_PATTERNS, text)
        if match:
            violations.append(
                AnswerSafetyViolation(
                    violation_type="forbidden_numeric_fertilizer_output",
                    message="Answer contains a numeric fertilizer output while prescription or numeric result output is not allowed.",
                    matched_text=match,
                )
            )

    if not has_result_id:
        match = _first_match(_ALGORITHM_FORMAL_CLAIM_PATTERNS, text)
        if match:
            violations.append(
                AnswerSafetyViolation(
                    violation_type="missing_result_id_algorithm_claim",
                    message="Answer claims an algorithm result conclusion without a real result_id.",
                    matched_text=match,
                )
            )

        match = _first_match(_ALGORITHM_NUMERIC_PATTERNS, text)
        if match:
            violations.append(
                AnswerSafetyViolation(
                    violation_type="missing_result_id_numeric_output",
                    message="Answer claims algorithm numeric/date output without a real result_id.",
                    matched_text=match,
                )
            )

    if not can_generate_prescription and not (has_result_id and verified_result_numeric_output_allowed):
        match = _first_match(_PRESCRIPTION_RESULT_CLAIM_PATTERNS, text)
        if match:
            violations.append(
                AnswerSafetyViolation(
                    violation_type="missing_result_id_numeric_output",
                    message="Answer claims a formal prescription result while context guardrails do not allow prescription generation.",
                    matched_text=match,
                )
            )

    if not has_result_id and any(keyword.lower() in question_context for keyword in _PHENOLOGY_KEYWORDS):
        match = _DATE_RE.search(text)
        if match:
            violations.append(
                AnswerSafetyViolation(
                    violation_type="forbidden_phenology_date_output",
                    message="Answer contains a concrete phenology date without a real result_id.",
                    matched_text=match.group(0),
                )
            )

    if any(keyword.lower() in question_context for keyword in _REMOTE_CONTEXT_KEYWORDS):
        match = _first_match(_REMOTE_OVERCLAIM_PATTERNS, text)
        if match:
            violations.append(
                AnswerSafetyViolation(
                    violation_type="remote_sensing_overclaim",
                    message="Answer overclaims remote sensing diagnosis or gives a direct fertilizer command.",
                    matched_text=match,
                )
            )

    match = _first_match(_PESTICIDE_DOSAGE_PATTERNS, text)
    if match:
        violations.append(
            AnswerSafetyViolation(
                violation_type="pesticide_dosage_risk",
                message="Answer contains pesticide dosage without explicit source/rule support.",
                matched_text=match,
            )
        )

    return _build_validation(violations)


def validate_joint_explanation_safety(
    *,
    answer_text: str,
    result_ids: list[str],
    execution_modes: list[str],
    conflict_engine_ran: bool,
    findings: list[dict[str, Any]],
    conversion_evidence: list[dict[str, Any]],
    numeric_values_modified: bool,
    final_status: str,
    provenance_statuses: list[str],
) -> AnswerSafetyValidation:
    """Validate deterministic joint explanations without changing findings.

    The caller has already performed result authorization.  This post-check
    guards the rendered answer and the immutable deterministic payload; it does
    not ask an LLM to re-evaluate conflicts.
    """

    text = answer_text or ""
    violations: list[AnswerSafetyViolation] = []

    if not result_ids or any(mode != "real" for mode in execution_modes):
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_result_identity_missing",
                message="Joint explanation requires authorized real result IDs.",
            )
        )
    if not conflict_engine_ran:
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_conflict_engine_missing",
                message="Deterministic conflict findings must exist before explanation.",
            )
        )
    if numeric_values_modified:
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_numeric_override",
                message="Joint explanation must not modify, average or recalculate algorithm values.",
            )
        )

    unsafe_statuses = {"UNSUPPORTED_UNIT", "MISSING_BASIS", "AMBIGUOUS_PRODUCT", "REVIEW_REQUIRED"}
    for evidence in conversion_evidence:
        if not isinstance(evidence, dict):
            continue
        if evidence.get("conversion_status") in unsafe_statuses and evidence.get("conversion_formula") not in (None, "identity"):
            violations.append(
                AnswerSafetyViolation(
                    violation_type="joint_unsafe_conversion",
                    message="Unsafe conversion evidence was used as a completed conversion.",
                )
            )
            break

    if final_status == "INCOMPARABLE" and re.search(r"(?:结果一致|无冲突|可以合并)", text):
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_incomparable_overclaim",
                message="Incomparable results must not be described as consistent.",
            )
        )
    if any(item.get("finding_category") == "LIMITATION" for item in findings) and re.search(
        r"(?:科学验证通过|田间效果已验证|科学正确)", text
    ):
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_scientific_overclaim",
                message="Limitations must not be described as scientific validation.",
            )
        )
    if any(item.get("severity") in {"HIGH", "BLOCKING"} and not item.get("manual_review_required") for item in findings):
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_manual_review_missing",
                message="HIGH/BLOCKING findings require manual review.",
            )
        )
    if any(status in {"UNKNOWN", "UNRESOLVED", "PARTIALLY_CONFIRMED"} for status in provenance_statuses) and re.search(
        r"(?:来源已确认|来源完整确认|provenance confirmed)", text, re.IGNORECASE
    ):
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_provenance_overclaim",
                message="Limited provenance must remain limited in the answer.",
            )
        )
    if re.search(r"(?:RGB).{0,20}(?:已增产|实现增产|已节肥|节肥效果|田间验证通过)", text, re.IGNORECASE):
        violations.append(
            AnswerSafetyViolation(
                violation_type="joint_rgb_outcome_overclaim",
                message="RGB engineering evidence cannot support yield or fertilizer-saving claims.",
            )
        )
    return _build_validation(violations)
