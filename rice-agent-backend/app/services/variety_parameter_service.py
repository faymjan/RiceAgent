from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Literal


ParameterQueryType = Literal[
    "variety_parameter_query",
    "sowing_period_query",
    "cultivation_parameter_query",
    "general",
]


_VARIETY_PATTERN = re.compile(
    r"(?P<name>(?:南|淮|武|常|苏|泗|华|扬|镇|宁|盐|连|徐|粳|梗)[粳梗稻糯]?\s*[- ]?\s*\d{2,4}(?:号)?)",
    re.I,
)

_SOWING_TERMS = ("适宜播期", "播期", "播种期", "播种日期", "什么时候播", "何时播", "移栽期", "移栽日期")
_CULTIVATION_PARAMETER_TERMS = ("播量", "用种量", "密度", "栽插密度", "每亩穴数", "基本苗", "栽培要点", "适宜区域", "审定")
_VARIETY_TERMS = ("品种", "南粳", "南梗", "淮粳", "淮梗", "苏粳", "苏梗")


@dataclass(slots=True)
class VarietyParameterLookupResult:
    matched_variety: str | None = None
    parameter_type: ParameterQueryType = "general"
    records: list[dict] = field(default_factory=list)
    evidence: list = field(default_factory=list)
    found: bool = False
    needs_verification: bool = True
    warnings: list[str] = field(default_factory=list)

    def to_prompt_context(self) -> str:
        if not self.matched_variety or not self.found:
            return ""
        return (
            "\n\n【品种参数精确检索结果】\n"
            f"- 匹配品种：{self.matched_variety}\n"
            f"- 参数类型：{self.parameter_type}\n"
            "- 当前结果必须来自已核验参数表或可引用 Source；不得使用未核验候选表生成正式参数。"
        )


def normalize_variety_name(value: str | None) -> str | None:
    if not value:
        return None
    text = unicodedata.normalize("NFKC", value).strip()
    text = re.sub(r"\s+", "", text)
    return text or None


def extract_variety_name(question: str) -> str | None:
    match = _VARIETY_PATTERN.search(question or "")
    if not match:
        return None
    return normalize_variety_name(match.group("name"))


def classify_parameter_query(question: str) -> ParameterQueryType:
    text = question or ""
    variety = extract_variety_name(text)
    if any(term in text for term in _SOWING_TERMS):
        return "sowing_period_query"
    if any(term in text for term in _CULTIVATION_PARAMETER_TERMS):
        return "cultivation_parameter_query"
    if variety or any(term in text for term in _VARIETY_TERMS):
        return "variety_parameter_query"
    return "general"


def is_parameter_query(question: str) -> bool:
    return classify_parameter_query(question) != "general"


def parameter_query_label(query_type: ParameterQueryType) -> str:
    labels = {
        "variety_parameter_query": "品种参数查询",
        "sowing_period_query": "品种播期查询",
        "cultivation_parameter_query": "栽培参数查询",
        "general": "通用问答",
    }
    return labels.get(query_type, "通用问答")


def variety_parameter_lookup(question: str) -> VarietyParameterLookupResult:
    query_type = classify_parameter_query(question)
    variety = extract_variety_name(question)
    if query_type == "general":
        return VarietyParameterLookupResult(parameter_type="general", needs_verification=False)

    # P4-Perf-B only wires the exact lookup abstraction. The repo currently has
    # candidate parameter exports, but they are pending review and must not be
    # promoted to answer evidence or production parameters here.
    warnings = [
        "当前未接入已核验品种参数表；未使用候选参数表生成正式播期或栽培参数。",
    ]
    return VarietyParameterLookupResult(
        matched_variety=variety,
        parameter_type=query_type,
        records=[],
        evidence=[],
        found=False,
        needs_verification=True,
        warnings=warnings,
    )
