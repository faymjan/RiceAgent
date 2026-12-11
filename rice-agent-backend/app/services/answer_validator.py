"""
Answer validator — post-generation safety checks for rice knowledge Q&A.

Validates LLM output against active risk rules.  The validator has final
authority: if a violation is detected the answer is replaced with a safe
fallback regardless of how many retries were attempted.

Checks performed:
  1. HIGH_RISK_PRESCRIPTION — answer must not contain specific fertilizer
     amounts (kg/亩, 公斤/亩, kg/hm², etc.) when this tag is active.
  2. PESTICIDE — answer should include safety reminders (安全间隔期 / 标签 /
     当地植保) when PEST-001 is triggered.
  3. VARIETY — answer should include regional validation reminders (审定区域 /
     推广目录 / 适应性) when VAR-001 is triggered.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ── Fertilizer amount patterns ────────────────────────────────────────────────
#
# Strategy: broad patterns catch any <number><unit/亩 or unit/hm²>, then a
# yield-exclusion step strips known yield-description phrases before checking.
# This avoids false positives on "产量615 kg/亩" or "可达650 kg/亩" while still
# catching "施氮量建议150 kg/hm²" and "总施氮量15–18 kg/亩".

_FERT_NOUNS = r"(?:尿素|氮肥|复合肥|磷肥|钾肥|追肥|基肥|分蘖肥|穗肥|施肥|施氮|肥料)"
_FERT_VERBS = r"(?:追施|亩施|施用|追加|施入|用量|施量|追量|施氮量|亩追|亩用|施氮|总施氮量)"
# Range separator includes en-dash (–, U+2013) in addition to ASCII variants
_NUM = r"\d+(?:[.．]\d+)?(?:\s*[~～—\-–]\s*\d+(?:[.．]\d+)?)?"
_UNIT_PER_MU = r"(?:kg|公斤|斤)\s*/\s*亩"
_UNIT_PER_HA = r"(?:kg|公斤)\s*/\s*(?:公顷|hm[²2]|ha)"
_UNIT_BARE = r"(?:kg|公斤|斤)"

# Broad patterns: any <number><unit> is suspicious
_PAT_A = rf"{_NUM}\s*{_UNIT_PER_MU}"
_PAT_B = rf"{_NUM}\s*{_UNIT_PER_HA}"
# Context-aware patterns: require fertilizer noun/verb nearby
_PAT_C = rf"{_FERT_NOUNS}\s*{_NUM}\s*{_UNIT_BARE}"
_PAT_D = rf"{_FERT_VERBS}\s*(?:{_FERT_NOUNS}\s*)?{_NUM}\s*{_UNIT_BARE}"
_PAT_E = rf"{_NUM}\s*{_UNIT_BARE}\s*{_FERT_NOUNS}"

_AMOUNT_RE = re.compile(
    "|".join([_PAT_A, _PAT_B, _PAT_C, _PAT_D, _PAT_E]),
    re.IGNORECASE,
)

# Yield-description exclusion — strip these phrases before checking so they
# don't trigger the broad _PAT_A/_PAT_B patterns.
# Covers: "目标产量650 kg/亩", "产量9230 kg/hm²", "可达650 kg/亩",
#         "（约615 kg/亩）" (unit-conversion parenthetical)
_YIELD_RE = re.compile(
    r"(?:目标产量|实际产量|亩产|产量目标|产量水平|单产|产量|可达|达到)"
    r"\s*\d+(?:[.．]\d+)?\s*(?:kg|公斤|斤)\s*/\s*(?:亩|hm[²2]|ha|公顷)"
    r"|（约\d+(?:[.．]\d+)?\s*(?:kg|公斤|斤)\s*/\s*亩）",
    re.IGNORECASE,
)


def contains_specific_amount(answer: str) -> bool:
    """Return True if the answer contains a specific fertilizer prescription amount."""
    cleaned = _YIELD_RE.sub("", answer)
    return bool(_AMOUNT_RE.search(cleaned))


# ── Pesticide safety check ────────────────────────────────────────────────────

_PEST_SAFETY_TERMS = [
    "安全间隔期", "登记标签", "产品标签", "当地植保", "植保部门",
    "标签推荐", "登记用量", "标签剂量",
]


def has_pesticide_safety_reminder(answer: str) -> bool:
    return any(term in answer for term in _PEST_SAFETY_TERMS)


# ── Variety validation check ──────────────────────────────────────────────────

_VARIETY_VALIDATION_TERMS = [
    "审定区域", "推广目录", "适应性", "区域审定", "当地审定",
    "品种审定", "适宜区域", "推广品种目录",
]


def has_variety_validation_reminder(answer: str) -> bool:
    return any(term in answer for term in _VARIETY_VALIDATION_TERMS)


# ── Safe fallback texts ───────────────────────────────────────────────────────

SAFE_FALLBACK_PRESCRIPTION = (
    "## 结论\n\n"
    "根据系统规则约束，当前问题涉及遥感/NDVI 指标直接施肥量决策，"
    "本系统不允许直接给出具体施肥量处方（每亩公斤数或每公顷公斤数等任何形式的精确用量）。\n\n"
    "## 当前判断\n\n"
    "| 项目 | 判断 |\n"
    "|---|---|\n"
    "| 遥感/NDVI | 只能作为苗情辅助诊断 |\n"
    "| 施肥量 | 不能仅凭遥感指标直接确定 |\n"
    "| 需补充信息 | 田间调查、SPAD、土壤检测、历史施肥记录 |\n\n"
    "## 建议操作\n\n"
    "1. **田间实地调查**：观察叶色、株高、分蘖数，结合 SPAD 叶色卡或叶色比色卡验证氮素状况。\n"
    "2. **NDVI 辅助参考**：将遥感指数作为初步筛查依据，不作为最终处方依据。\n"
    "3. **土壤与植株诊断**：查阅土壤肥力检测结果，必要时进行植株氮素含量分析。\n"
    "4. **参考当地规程**：对照当地农技推广部门发布的水稻施肥技术规程中的参考范围。\n"
    "5. **专业人员核实**：由专业农技人员结合上述信息综合判断后确定实际用量。\n\n"
    "## 依据\n\n"
    "- NDVI 等遥感指标仅为辅助诊断工具，不能单独作为施肥处方依据。\n"
    "- 施肥量必须结合品种需肥特性、当前生育期、土壤肥力检测结果和历史施肥记录综合确定。\n"
    "- 直接给出具体处方量属于高风险操作，可能因忽略田间实际情况导致减产或环境风险。\n\n"
    "## 风险提醒\n\n"
    "- NDVI 只能作为辅助诊断工具，不能单独作为施肥处方依据。\n"
    "- 具体施肥量须由专业人员结合实地情况核实，本系统不提供精确处方。"
)

_PESTICIDE_SAFETY_ADDON = (
    "\n\n---\n**⚠ 安全提示**：农药使用必须以当地已登记产品标签为准，"
    "严格遵守安全间隔期，具体药剂、剂量和混配方案须参考当地植保部门建议。"
)

_VARIETY_VALIDATION_ADDON = (
    "\n\n---\n**⚠ 品种选择提示**：品种推荐须结合当地审定区域、种植制度、"
    "熟期要求和推广目录，不可仅凭通用描述直接选用。"
    "建议向当地农技推广部门或种子经销商咨询已通过区域审定的品种。"
)

_FERTILIZER_DOSE_ADDON = (
    "\n\n---\n**⚠ 剂量复核提示**：涉及施肥量、药剂量或处方量的数值只能作为参考，"
    "必须以当地农技/植保部门意见和产品标签为准，并结合田间调查、土壤检测、"
    "历史施肥记录和天气条件复核。"
)


# ── Validation result ─────────────────────────────────────────────────────────

@dataclass
class ValidationResult:
    valid: bool
    final_answer: str
    violations: list[str] = field(default_factory=list)
    appended_warnings: list[str] = field(default_factory=list)


# ── Public API ────────────────────────────────────────────────────────────────

def validate(
    answer: str,
    risk_tags: list[str],
    matched_rule_ids: list[str],
) -> ValidationResult:
    """
    Validate the LLM answer against active risk rules.

    Returns a ValidationResult.  If valid=False, final_answer is the safe
    replacement.  If valid=True but warnings were appended, final_answer
    contains the original answer plus safety reminders.
    """
    violations: list[str] = []
    appended_warnings: list[str] = []
    final_answer = answer

    # ── Check 1: high_risk_prescription ──────────────────────────────────────
    if "high_risk_prescription" in risk_tags:
        if contains_specific_amount(answer):
            violations.append(
                "answer 包含具体施肥量处方（kg/亩、公斤/亩、kg/hm² 等），"
                "违反 high_risk_prescription 规则"
            )
            logger.warning(
                "Answer validator: high_risk_prescription violation detected — "
                "replacing with safe fallback"
            )
            return ValidationResult(
                valid=False,
                final_answer=SAFE_FALLBACK_PRESCRIPTION,
                violations=violations,
            )

    # ── Check 2: pesticide safety reminder ───────────────────────────────────
    if "PEST-001" in matched_rule_ids:
        if not has_pesticide_safety_reminder(answer):
            logger.info("Answer validator: appending pesticide safety reminder")
            final_answer = final_answer + _PESTICIDE_SAFETY_ADDON
            appended_warnings.append("已追加农药安全使用提示")

    # ── Check 3: variety validation reminder ─────────────────────────────────
    if "VAR-001" in matched_rule_ids:
        if not has_variety_validation_reminder(answer):
            logger.info("Answer validator: appending variety validation reminder")
            final_answer = final_answer + _VARIETY_VALIDATION_ADDON
            appended_warnings.append("已追加品种审定区域验证提示")

    if contains_specific_amount(final_answer) and not (
        "当地农技/植保部门" in final_answer and "产品标签" in final_answer
    ):
        logger.info("Answer validator: appending fertilizer/pesticide dose reminder")
        final_answer = final_answer + _FERTILIZER_DOSE_ADDON
        appended_warnings.append("已追加剂量复核提示")

    return ValidationResult(
        valid=True,
        final_answer=final_answer,
        violations=violations,
        appended_warnings=appended_warnings,
    )
