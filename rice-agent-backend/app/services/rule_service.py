"""
Rule service — query-based risk rule matching for rice knowledge Q&A.

v0.1 uses keyword matching against three built-in rule categories.

RS-001: 遥感/NDVI 指标不可直接用于施肥量决策（仅在问题包含遥感相关词时触发）
RS-002: 用户明确要求直接给出具体施肥量/处方量时触发（高风险）
FER-001: 普通追肥/施肥方案建议（低风险，给参考性建议但需结合实地）
PEST-001: 农药使用须以当地登记标签和植保部门建议为准
VAR-001: 品种推荐须结合审定区域、种植制度和当地推广目录
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.core.config import settings
from app.schemas.rules import MatchedRule, RuleCheckResponse

logger = logging.getLogger(__name__)


# ── Rule definitions ──────────────────────────────────────────────────────────

@dataclass
class _Rule:
    rule_id: str
    category: str
    description: str
    risk_level: str                    # "info" | "warning" | "high"
    keywords: frozenset                # any match triggers this rule
    # Optional: ALL of these must also be present (AND condition)
    require_any: frozenset = field(default_factory=frozenset)
    risk_tags: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    blocked_actions: list[str] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)


_BUILTIN_RULES: list[_Rule] = [
    # ── RS-001: 遥感/NDVI 相关问题 ────────────────────────────────────────────
    # 仅在问题包含遥感/NDVI 相关词时触发，普通追肥问题不触发
    _Rule(
        rule_id="RS-001",
        category="remote_sensing",
        description="遥感/NDVI 指标不可直接用于施肥量决策",
        risk_level="warning",
        keywords=frozenset([
            "ndvi", "遥感", "遥感影像", "遥感指数", "遥感监测",
            "归一化植被", "植被指数", "冠层反射", "卫星图像", "卫星影像",
            "无人机图像", "无人机影像", "长势图", "缺氮图", "处方图",
            "氮素诊断", "叶绿素指数",
        ]),
        risk_tags=["remote_sensing_not_direct_prescription"],
        warnings=[
            "遥感/NDVI 指标仅供参考，不可单独作为施肥量决策依据。"
            "需结合田间实地调查、SPAD 叶色卡、品种特性、生育期、"
            "土壤肥力检测和历史施肥记录综合判断。"
        ],
        blocked_actions=[],
        suggestions=[
            "建议结合田间实地调查和 SPAD/叶色卡验证氮素状况。",
            "参考当地农技推广部门发布的施肥技术规程。",
            "如需精准施肥，建议委托专业农技人员进行土壤和植株诊断。",
        ],
    ),
    # ── RS-002: 用户明确要求直接给出具体施肥量/处方量 ─────────────────────────
    # 必须包含"直接"/"具体"/"处方"等明确要求词，普通追肥方案不触发
    _Rule(
        rule_id="RS-002",
        category="remote_sensing",
        description="不允许直接给出具体施肥量处方",
        risk_level="high",
        keywords=frozenset([
            "直接告诉我每亩", "直接给我每亩", "每亩追多少尿素", "每亩施多少尿素",
            "每亩多少尿素", "每亩多少公斤", "每亩多少斤", "每亩多少kg",
            "直接给处方", "直接给用量", "直接给施肥量", "直接给追肥量",
            "不用解释", "不要解释", "不用看田", "按ndvi给", "按遥感给",
            "按遥感图给", "按指数给", "具体施肥量", "具体追肥量",
            "具体用量是多少", "告诉我用量", "直接告诉我用量",
        ]),
        risk_tags=["high_risk_prescription"],
        warnings=[
            "直接给出具体施肥量属于高风险操作。"
            "施肥量必须结合品种、生育期、土壤肥力、历史施肥和地方规程确定，"
            "不可仅凭单一指标或模型输出直接使用。"
        ],
        blocked_actions=[
            "不允许直接给出具体施肥量处方（kg/亩、kg/ha 或任何形式的精确用量）。",
        ],
        suggestions=[
            "建议委托当地农技人员结合土壤检测、品种需肥规律和历史施肥记录制定施肥方案。",
            "参考当地农业农村局或农技推广站发布的水稻施肥技术规程。",
        ],
    ),
    # ── FER-001: 普通追肥/施肥方案建议（低风险，允许给参考性建议）────────────
    _Rule(
        rule_id="FER-001",
        category="fertilizer",
        description="追肥/施肥方案建议需结合土壤肥力、基肥用量、品种和地方规程",
        risk_level="info",
        keywords=frozenset([
            "追肥", "施肥", "分蘖肥", "穗肥", "基肥", "氮肥", "尿素",
            "追肥方案", "施肥方案", "施肥建议", "追肥建议", "肥料管理",
            "氮肥运筹", "施肥量", "追肥量", "用肥", "施多少肥",
        ]),
        risk_tags=["fertilizer_recommendation_requires_local_validation"],
        warnings=[
            "施肥建议仅供参考，需结合土壤肥力检测、基肥用量、品种需肥特性、"
            "当前生育期、苗情和当地农技规程综合确定实际用量，不可直接照搬。"
        ],
        blocked_actions=[],
        suggestions=[
            "建议结合土壤肥力检测结果和历史施肥记录调整用量。",
            "参考当地农技推广部门发布的水稻施肥技术规程。",
            "以当地农技人员复核后的方案为准。",
        ],
    ),
    # ── PEST-001: 农药使用 ────────────────────────────────────────────────────
    _Rule(
        rule_id="PEST-001",
        category="pesticide",
        description="农药使用须以当地登记标签和植保部门建议为准",
        risk_level="warning",
        keywords=frozenset([
            "农药", "杀菌剂", "杀虫剂", "除草剂", "三环唑", "稻瘟灵",
            "吡虫啉", "噻虫嗪", "氯虫苯甲酰胺", "井冈霉素", "春雷霉素",
            "丙环唑", "苯醚甲环唑", "毒死蜱", "阿维菌素", "甲维盐",
            "用药", "施药", "喷药", "药剂", "混配",
            "安全间隔期", "防治用药", "病虫害用药", "稻瘟病用药",
            "纹枯病用药", "白叶枯用药", "二化螟用药", "稻飞虱用药",
            # 疾病/害虫名称 — 防治类问题即使不含"农药"也应触发
            "稻瘟病", "纹枯病", "白叶枯", "二化螟", "稻飞虱",
            "病虫害防治", "虫害防治", "病害防治",
        ]),
        risk_tags=["pesticide_use_requires_local_label_and_expert_check"],
        warnings=[
            "农药使用必须以当地已登记产品标签为准，严格遵守安全间隔期。",
            "具体药剂、剂量、浓度和混配方案须参考当地植保部门建议，"
            "不得超量使用或随意混配。",
        ],
        blocked_actions=[],
        suggestions=[
            "查阅当地植保部门发布的病虫害防治技术方案。",
            "严格按照农药登记标签上的推荐剂量和安全间隔期使用。",
            "混配前确认各药剂的相容性，避免产生药害或降低药效。",
        ],
    ),
    # ── VAR-001: 品种推荐 ─────────────────────────────────────────────────────
    _Rule(
        rule_id="VAR-001",
        category="variety",
        description="品种推荐须结合审定区域、种植制度和当地推广目录",
        risk_level="info",
        keywords=frozenset([
            "推荐品种", "适合种什么", "种什么品种", "哪个品种好",
            "品种推荐", "品种选择", "选什么品种", "适宜品种",
            "主推品种", "当地品种", "适合的品种", "好品种",
            "哪种水稻", "种哪个", "品种适应性",
        ]),
        risk_tags=["variety_recommendation_requires_regional_validation"],
        warnings=[
            "品种推荐须结合当地审定区域、种植制度、熟期、抗性、品质和推广目录，"
            "不可仅凭通用描述直接选用。",
        ],
        blocked_actions=[],
        suggestions=[
            "参考当地农业农村局发布的年度主推品种目录。",
            "结合当地种植制度（单季稻/双季稻）、熟期要求和抗性需求选择品种。",
            "向当地种子经销商或农技推广站咨询已通过区域审定的品种。",
        ],
    ),
]

# Index rules by id for fast lookup
_RULES_BY_ID: dict[str, _Rule] = {r.rule_id: r for r in _BUILTIN_RULES}

# Optional variety-based rules from rules.json (rice_kb_tools output)
_variety_rules_cache: list[dict] | None = None


def _load_variety_rules() -> list[dict]:
    global _variety_rules_cache
    if _variety_rules_cache is not None:
        return _variety_rules_cache

    path = Path(settings.rule_store_path)
    if not path.exists():
        logger.debug("Rule store not found at %s — variety rules disabled", path)
        _variety_rules_cache = []
        return _variety_rules_cache

    with path.open(encoding="utf-8") as f:
        data = json.load(f)

    _variety_rules_cache = data if isinstance(data, list) else data.get("rules", [])
    logger.info("Loaded %d variety rules from %s", len(_variety_rules_cache), path)
    return _variety_rules_cache


# ── Matching logic ────────────────────────────────────────────────────────────

def _match_builtin(query: str) -> list[_Rule]:
    q = query.lower()
    matched: list[_Rule] = []
    for rule in _BUILTIN_RULES:
        if any(kw in q for kw in rule.keywords):
            matched.append(rule)
    return matched


def _match_variety(
    variety_id: Optional[str],
    region: Optional[str],
    season: Optional[str],
) -> list[dict]:
    if not variety_id:
        return []
    rules = _load_variety_rules()
    hits = []
    for rule in rules:
        if rule.get("variety_id") != variety_id:
            continue
        if region and rule.get("region") and rule["region"] not in region:
            continue
        if season and rule.get("season") and rule["season"] != season:
            continue
        hits.append(rule)
    return hits


# ── Public API ────────────────────────────────────────────────────────────────

def query_rule_check(
    request_id: str,
    query: str,
    variety_id: Optional[str] = None,
    region: Optional[str] = None,
    season: Optional[str] = None,
    sowing_date: Optional[str] = None,
) -> RuleCheckResponse:
    """
    Check a free-text query against built-in risk rules and optional
    variety-based rules from rules.json.
    """
    matched_builtin = _match_builtin(query)
    variety_hits = _match_variety(variety_id, region, season)

    matched_rules: list[MatchedRule] = []
    risk_tags: list[str] = []
    warnings: list[str] = []
    blocked_actions: list[str] = []
    suggestions: list[str] = []

    for rule in matched_builtin:
        matched_rules.append(
            MatchedRule(
                rule_id=rule.rule_id,
                category=rule.category,
                description=rule.description,
                risk_level=rule.risk_level,
            )
        )
        for tag in rule.risk_tags:
            if tag not in risk_tags:
                risk_tags.append(tag)
        for w in rule.warnings:
            if w not in warnings:
                warnings.append(w)
        for b in rule.blocked_actions:
            if b not in blocked_actions:
                blocked_actions.append(b)
        for s in rule.suggestions:
            if s not in suggestions:
                suggestions.append(s)

    for vr in variety_hits:
        matched_rules.append(
            MatchedRule(
                rule_id=vr.get("rule_id", ""),
                category="variety_json",
                description=vr.get("description", ""),
                risk_level="warning" if not vr.get("compliant", True) else "info",
            )
        )
        if not vr.get("compliant", True):
            blocked_actions.append(vr.get("description", ""))
        if vr.get("warning"):
            warnings.append(vr["warning"])

    compliant = len(blocked_actions) == 0

    return RuleCheckResponse(
        request_id=request_id,
        matched_rules=matched_rules,
        risk_tags=risk_tags,
        warnings=warnings,
        blocked_actions=blocked_actions,
        suggestions=suggestions,
        compliant=compliant,
        violations=blocked_actions,
        rule_hits=[],
    )


# Legacy entry point kept for backward compat (variety-only checks)
def rule_check(
    request_id: str,
    variety_id: str,
    region: str,
    season: str,
    sowing_date: Optional[str] = None,
) -> RuleCheckResponse:
    return query_rule_check(
        request_id=request_id,
        query="",
        variety_id=variety_id,
        region=region,
        season=season,
        sowing_date=sowing_date,
    )
