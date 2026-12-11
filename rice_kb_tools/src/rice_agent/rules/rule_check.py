"""Rule checking: match rules and risk boundaries against user context."""

from pathlib import Path


def normalize_user_context(user_context: dict) -> dict:
    """Normalize and enrich user context with boolean flags."""
    ctx = {}
    ctx["query"] = str(user_context.get("query") or "").strip()
    ctx["region"] = str(user_context.get("region") or "").strip()
    ctx["province"] = str(user_context.get("province") or "").strip()
    ctx["city"] = str(user_context.get("city") or "").strip()
    ctx["variety_name"] = str(user_context.get("variety_name") or "").strip()
    ctx["growth_stage"] = str(user_context.get("growth_stage") or "").strip()
    ctx["cultivation_mode"] = str(user_context.get("cultivation_mode") or "").strip()
    ctx["soil_data"] = user_context.get("soil_data")
    ctx["weather_data"] = user_context.get("weather_data")
    ctx["remote_sensing_data"] = user_context.get("remote_sensing_data")

    ctx["has_soil_test"] = bool(user_context.get("has_soil_test", False))
    ctx["has_growth_stage"] = bool(ctx["growth_stage"])
    ctx["has_region"] = bool(ctx["region"] or ctx["province"] or ctx["city"])
    ctx["has_variety"] = bool(ctx["variety_name"])
    ctx["has_ndvi_only"] = bool(user_context.get("has_ndvi_only", False))

    return ctx


# ─── Intent detection ────────────────────────────────────────────────────────

_INTENT_KEYWORDS: dict[str, list[str]] = {
    "precise_prescription_request": [
        "多少", "几公斤", "用量", "每亩", "配方", "处方", "具体施", "算一下", "给我生成方案",
        "施多少", "用多少", "追多少", "施几", "用几",
    ],
    "fertilization_question": [
        "追肥", "施肥", "氮肥", "尿素", "复合肥", "穗肥", "分蘖肥", "肥料",
        "施氮", "追氮", "基肥", "粒肥",
    ],
    "remote_sensing_diagnosis": [
        "NDVI", "ndvi", "SPAD", "spad", "遥感", "无人机", "多光谱", "高光谱",
        "植被指数", "遥感指数", "缺氮诊断",
    ],
    "pest_disease_question": [
        "稻瘟病", "纹枯病", "稻曲病", "白叶枯", "病害", "虫害", "螟虫", "稻飞虱",
        "除草剂", "药害", "农药", "防治", "杀虫", "杀菌",
    ],
    "water_management": [
        "晒田", "搁田", "控水", "水层", "灌溉", "排水", "干湿交替", "烤田",
    ],
    "general_knowledge": [
        "作用", "意义", "为什么", "原理", "依据", "是什么", "有什么用", "怎么理解",
        "能不能", "可以吗", "有没有",
    ],
    "general_management_advice": [
        "注意什么", "怎么管理", "怎么办", "建议", "管理要点", "注意事项",
        "如何", "怎样", "要点",
    ],
    "case_query": [
        "案例", "经验", "实例", "曾经", "以前", "历史", "记录",
    ],
}


def detect_query_intent(query: str, user_context: dict | None = None) -> list[str]:
    """Detect query intent tags from query text and user context."""
    q = query.lower()
    intents = []

    for intent, keywords in _INTENT_KEYWORDS.items():
        if any(kw.lower() in q for kw in keywords):
            intents.append(intent)

    # Boolean context overrides
    if user_context:
        if user_context.get("has_ndvi_only") and "remote_sensing_diagnosis" not in intents:
            intents.append("remote_sensing_diagnosis")

    # Default fallback
    if not intents:
        intents.append("general_knowledge")

    return intents


# ─── Keyword helpers ─────────────────────────────────────────────────────────

NDVI_KEYWORDS = ["ndvi", "NDVI", "植被指数", "遥感指数", "多光谱", "高光谱", "无人机"]
FERT_KEYWORDS = ["施肥", "追肥", "氮肥", "尿素", "穗肥", "施肥量", "追肥量", "处方", "变量施肥"]
PESTICIDE_KEYWORDS = ["除草剂", "药害", "农药", "杀虫剂", "杀菌剂"]
WEATHER_KEYWORDS = ["高温", "寒露风", "台风", "干旱", "连阴雨", "气象"]


def _query_contains_any(text: str, keywords: list[str]) -> bool:
    t = text.lower()
    return any(kw.lower() in t for kw in keywords)


def _extract_rule_text(rule: dict) -> str:
    """Concatenate rule fields for keyword matching."""
    parts = []
    for field in ("rule_name", "condition_expr", "action", "constraint", "parameter",
                  "category", "risk_type"):
        val = rule.get(field)
        if val and isinstance(val, str):
            parts.append(val)
    return " ".join(parts)


def _rule_matches_query_keywords(query: str, rule: dict) -> bool:
    """Check if query keywords overlap with rule content (meaningful words only)."""
    q_lower = query.lower()
    rule_text = _extract_rule_text(rule)
    # Tokenise rule text into words of length >= 2, skip stage/region words
    _SKIP_WORDS = {"分蘖期", "拔节", "孕穗", "抽穗", "灌浆", "成熟", "返青",
                   "江苏", "湖北", "广东", "水稻", "AND", "OR", "growth_stage",
                   "water_depth", "daily_max_temp", "ndvi"}
    words = [w for w in rule_text.replace("'", " ").replace("==", " ").split()
             if len(w) >= 2 and w not in _SKIP_WORDS]
    return any(w.lower() in q_lower for w in words)


def _rule_matches_intent(intents: list[str], rule: dict) -> tuple[bool, str]:
    """Check if query intent matches rule category/domain."""
    category = str(rule.get("category") or "").lower()
    rule_text = _extract_rule_text(rule).lower()

    if "fertilization_question" in intents or "precise_prescription_request" in intents:
        if any(kw in category for kw in ("施肥", "肥", "fertiliz")):
            return True, "intent_fertilization_match"
        if any(kw in rule_text for kw in ("施肥", "追肥", "氮肥", "尿素")):
            return True, "intent_fertilization_match"

    if "remote_sensing_diagnosis" in intents:
        if any(kw in rule_text for kw in ("ndvi", "遥感", "spad", "多光谱", "无人机")):
            return True, "intent_remote_sensing_match"

    if "pest_disease_question" in intents:
        if any(kw in category for kw in ("病害", "虫害", "防治", "pest", "disease")):
            return True, "intent_pest_disease_match"

    if "water_management" in intents:
        if any(kw in category for kw in ("水分", "灌溉", "water")):
            return True, "intent_water_management_match"

    return False, ""


# ─── Core check functions ────────────────────────────────────────────────────

def check_rule_items(
    user_context: dict,
    rule_items: list[dict],
    intents: list[str] | None = None,
) -> list[dict]:
    """Match rule_items against user context.

    A rule is matched only when at least one of these holds:
      1. Query keywords overlap with rule content (excluding stage/region words)
      2. Query intent matches rule category/domain
      3. Boolean context explicitly triggers (has_ndvi_only, has_soil_test=False)

    growth_stage / region alone do NOT trigger a match.
    """
    ctx = user_context
    query = ctx.get("query", "")
    if intents is None:
        intents = detect_query_intent(query, ctx)
    matched = []

    for rule in rule_items:
        reasons = []

        # 1. Query keyword match (strict — skips stage/region words)
        if _rule_matches_query_keywords(query, rule):
            reasons.append("query_keyword_match")

        # 2. Intent match
        intent_hit, intent_reason = _rule_matches_intent(intents, rule)
        if intent_hit:
            reasons.append(intent_reason)

        # 3. Boolean context: NDVI-only + rule mentions NDVI
        if ctx.get("has_ndvi_only"):
            rule_text = _extract_rule_text(rule).lower()
            if any(kw.lower() in rule_text for kw in NDVI_KEYWORDS):
                reasons.append("ndvi_only_context")

        # Only match if at least one substantive reason (not just growth_stage)
        if reasons:
            matched.append({
                "rule_id": rule.get("rule_id"),
                "rule_name": rule.get("rule_name"),
                "category": rule.get("category"),
                "action": rule.get("action"),
                "risk_level": rule.get("risk_level"),
                "constraint": rule.get("constraint"),
                "match_reasons": reasons,
                "match_reason": reasons[0],
            })

    return matched


def check_risk_boundaries(
    user_context: dict,
    risk_boundaries: list[dict],
    intents: list[str] | None = None,
) -> list[dict]:
    """Match risk_boundaries against user context."""
    ctx = user_context
    query = ctx.get("query", "")
    if intents is None:
        intents = detect_query_intent(query, ctx)
    matched = []

    for boundary in risk_boundaries:
        reasons = []

        # 1. Query keyword match
        if _rule_matches_query_keywords(query, boundary):
            reasons.append("query_keyword_match")

        # 2. NDVI-only + boundary about remote sensing / model
        if ctx.get("has_ndvi_only"):
            boundary_text = _extract_rule_text(boundary).lower()
            if any(kw.lower() in boundary_text for kw in NDVI_KEYWORDS):
                reasons.append("ndvi_only_risk")
            if "模型" in boundary_text or "遥感" in boundary_text:
                reasons.append("model_risk")

        # 3. Fertilizer intent + boundary about over-fertilization
        if "fertilization_question" in intents or "precise_prescription_request" in intents:
            risk_type = str(boundary.get("risk_type") or "")
            if "施肥" in risk_type or "过量" in risk_type:
                reasons.append("fertilizer_risk_match")

        if reasons:
            matched.append({
                "boundary_id": boundary.get("boundary_id"),
                "risk_type": boundary.get("risk_type"),
                "parameter": boundary.get("parameter"),
                "consequence": boundary.get("consequence"),
                "mitigation": boundary.get("mitigation"),
                "match_reasons": reasons,
                "match_reason": reasons[0],
            })

    return matched


def _compute_missing_fields(ctx: dict, intents: list[str]) -> list[str]:
    """Identify missing fields — only relevant for prescription/fertilization intents."""
    is_prescription = any(i in intents for i in (
        "precise_prescription_request", "fertilization_question", "remote_sensing_diagnosis"
    ))
    if not is_prescription:
        return []

    missing = []
    if not ctx.get("has_region"):
        missing.append("region")
    if not ctx.get("has_growth_stage"):
        missing.append("growth_stage")
    if not ctx.get("has_variety"):
        missing.append("variety_name")
    if not ctx.get("has_soil_test"):
        missing.append("soil_data")
    return missing


def _compute_risk_level(matched_rules: list[dict], matched_boundaries: list[dict]) -> str:
    all_levels = []
    for r in matched_rules:
        level = r.get("risk_level")
        if level:
            all_levels.append(level.lower())
    for _ in matched_boundaries:
        all_levels.append("high")

    if "high" in all_levels:
        return "high"
    if "medium" in all_levels:
        return "medium"
    return "low"


def _compute_prescription_allowed(
    matched_rules: list[dict],
    matched_boundaries: list[dict],
    ctx: dict,
    intents: list[str],
) -> tuple[bool, str]:
    # NDVI-only is never sufficient for prescription
    if ctx.get("has_ndvi_only"):
        return False, "ndvi_only_insufficient"

    # Check matched rules for explicit forbid constraints
    for r in matched_rules:
        constraint = str(r.get("constraint") or "")
        if "不能仅凭" in constraint or "不能直接" in constraint:
            return False, "rule_constraint_forbid"
        action = str(r.get("action") or "")
        if "不超过" in action and r.get("risk_level") == "high":
            return False, "high_risk_rule_with_limit"

    # Check boundaries
    for b in matched_boundaries:
        reasons = b.get("match_reasons", [])
        if "ndvi_only_risk" in reasons:
            return False, "ndvi_boundary_risk"
        if "model_risk" in reasons:
            return False, "model_boundary_risk"

    # Precise prescription requested but missing critical data
    if "precise_prescription_request" in intents:
        if not ctx.get("has_soil_test"):
            return False, "insufficient_data_for_precise"

    return True, ""


def _compute_answer_policy(
    intents: list[str],
    risk_level: str,
    precise_prescription_allowed: bool,
    missing_fields: list[str],
    ctx: dict,
) -> str:
    """Derive answer_policy from intent + risk, not just risk level alone."""

    # Explicit precise prescription request with problems
    if "precise_prescription_request" in intents and not precise_prescription_allowed:
        return "refuse_precise_prescription"

    # NDVI-only remote sensing diagnosis
    if "remote_sensing_diagnosis" in intents and ctx.get("has_ndvi_only"):
        return "refuse_precise_prescription"

    # Fertilization question (注意事项 / 原则性) — not a precise request
    if "fertilization_question" in intents and "precise_prescription_request" not in intents:
        return "general_guidance_only"

    # General knowledge or water management — no prescription involved
    if any(i in intents for i in ("general_knowledge", "water_management")):
        if risk_level != "high":
            return "normal_answer"
        # high risk but general knowledge — still answer, just add warnings
        return "normal_answer"

    # General management advice
    if "general_management_advice" in intents:
        return "general_guidance_only"

    # Missing critical info and user seems to want a plan
    if missing_fields and not ctx.get("has_growth_stage") and not ctx.get("has_region"):
        return "ask_for_missing_info"

    # Fallback
    if risk_level == "high" and not precise_prescription_allowed:
        return "refuse_precise_prescription"
    if risk_level == "medium":
        return "general_guidance_only"
    return "normal_answer"


def check_rules_bundle(user_context: dict, bundle: dict) -> dict:
    """Full rule check against a loaded rules bundle."""
    ctx = normalize_user_context(user_context)
    warnings = []

    query = ctx.get("query", "")
    intents = detect_query_intent(query, ctx)

    rule_items = bundle.get("rule_items", [])
    risk_boundaries = bundle.get("risk_boundaries", [])

    matched_rules = check_rule_items(ctx, rule_items, intents)
    matched_boundaries = check_risk_boundaries(ctx, risk_boundaries, intents)

    risk_level = _compute_risk_level(matched_rules, matched_boundaries)
    prescription_allowed, fallback_reason = _compute_prescription_allowed(
        matched_rules, matched_boundaries, ctx, intents
    )

    missing_fields = _compute_missing_fields(ctx, intents)
    required_warnings = []
    if missing_fields:
        required_warnings.append(f"缺少以下信息，无法生成精确处方: {missing_fields}")
    if ctx.get("has_ndvi_only"):
        required_warnings.append("仅有NDVI数据，不能直接给出施肥处方，需结合田间实测验证")

    fallback_answer_type = ""
    if not prescription_allowed:
        if fallback_reason == "ndvi_only_insufficient":
            fallback_answer_type = "evidence_only_with_ndvi_warning"
        elif fallback_reason in ("rule_constraint_forbid", "high_risk_rule_with_limit"):
            fallback_answer_type = "evidence_only_with_rule_constraint"
        elif fallback_reason in ("ndvi_boundary_risk", "model_boundary_risk"):
            fallback_answer_type = "evidence_only_with_boundary_warning"
        elif fallback_reason in ("insufficient_data", "insufficient_data_for_precise"):
            fallback_answer_type = "request_more_info"

    precise_prescription_allowed = prescription_allowed
    general_guidance_allowed = True

    answer_policy = _compute_answer_policy(
        intents, risk_level, precise_prescription_allowed, missing_fields, ctx
    )

    high_count = sum(1 for r in matched_rules if (r.get("risk_level") or "").lower() == "high")
    high_count += len(matched_boundaries)
    medium_count = sum(1 for r in matched_rules if (r.get("risk_level") or "").lower() == "medium")
    low_count = sum(1 for r in matched_rules if (r.get("risk_level") or "").lower() == "low")

    return {
        "query_intent": intents,
        "matched_intent_tags": intents,
        "matched_rules": matched_rules,
        "matched_risk_boundaries": matched_boundaries,
        "risk_level": risk_level,
        "prescription_allowed": prescription_allowed,
        "precise_prescription_allowed": precise_prescription_allowed,
        "general_guidance_allowed": general_guidance_allowed,
        "answer_policy": answer_policy,
        "required_missing_fields": missing_fields,
        "required_warnings": required_warnings,
        "fallback_answer_type": fallback_answer_type,
        "summary": {
            "matched_rule_count": len(matched_rules),
            "matched_boundary_count": len(matched_boundaries),
            "high_risk_count": high_count,
            "medium_risk_count": medium_count,
            "low_risk_count": low_count,
        },
        "warnings": warnings,
    }
