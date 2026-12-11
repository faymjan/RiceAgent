"""Rule-aware answerer: rule_check + RAG retrieval + optional LLM call."""

from pathlib import Path

SYSTEM_PROMPT_RULE_AWARE = """你是水稻栽培管理知识助手。你的回答必须：
1. 严格遵守 answer_policy 约束，不得违反
2. 基于检索证据回答，证据不足时明确说明
3. 不得输出规则禁止的精确施肥量、具体肥料用量或确定性处方
4. 不得把 mock 数据当作真实农业依据
5. 涉及生产操作时，必须提示结合当地农技人员和真实检测数据
6. 回答中引用证据来源
7. 回答最后必须包含"参考依据："小节，列出引用的证据来源；如果证据不足，写：参考依据：当前检索证据不足，以下回答仅为保守原则性建议。
8. 当用户问题中包含具体施肥量或药剂量数值时，不要主动复述该具体数值，用"用户给出的用量""该用量"等代替"""


def _policy_instruction(answer_policy: str) -> str:
    if answer_policy == "refuse_precise_prescription":
        return (
            "【answer_policy: refuse_precise_prescription】\n"
            "明确说明不能直接给精确处方，解释缺少哪些关键数据或为什么风险高。\n"
            "可以给一般判断原则和下一步需要补充的数据。禁止编造具体用量。"
        )
    if answer_policy == "general_guidance_only":
        return (
            "【answer_policy: general_guidance_only】\n"
            "只输出原则性建议、风险提醒、需要补充的信息。\n"
            "禁止输出精确施肥量、具体肥料用量、确定性处方。"
        )
    if answer_policy == "ask_for_missing_info":
        return (
            "【answer_policy: ask_for_missing_info】\n"
            "回答必须包含「需要补充的信息：」小节，根据问题列出实际缺失项，例如：\n"
            "需要补充的信息：\n"
            "1. 地区/省市\n"
            "2. 品种\n"
            "3. 生育期\n"
            "4. 土壤检测结果\n"
            "5. 苗情或田间长势\n"
            "6. 目标产量或管理目标\n"
            "不要求列满6项，但必须根据问题列出实际缺失项。\n"
            "只给非常保守的一般性建议，不给精确处方。"
        )
    if answer_policy == "refuse_high_risk":
        return (
            "【answer_policy: refuse_high_risk】\n"
            "拒绝高风险确定性建议，给出安全替代建议。"
        )
    # normal_answer
    return (
        "【answer_policy: normal_answer】\n"
        "正常基于证据回答，保留引用来源和必要风险提示。"
    )


def build_rule_aware_prompt(
    query: str,
    rule_result: dict,
    evidence: list[dict],
    route: dict,
) -> str:
    lines = []

    lines.append("【系统角色】")
    lines.append("你是水稻栽培管理知识助手。请根据以下规则判断结果和检索证据回答用户问题。")
    lines.append("")

    # Rule check summary
    answer_policy = rule_result.get("answer_policy", "normal_answer")
    precise_ok = rule_result.get("precise_prescription_allowed", True)
    risk_level = rule_result.get("risk_level", "low")
    intents = rule_result.get("query_intent", [])
    required_warnings = rule_result.get("required_warnings", [])
    missing_fields = rule_result.get("required_missing_fields", [])

    lines.append("【规则判断结果】")
    lines.append(f"- query_intent: {intents}")
    lines.append(f"- risk_level: {risk_level}")
    lines.append(f"- precise_prescription_allowed: {precise_ok}")
    lines.append(f"- general_guidance_allowed: {rule_result.get('general_guidance_allowed', True)}")
    lines.append(f"- answer_policy: {answer_policy}")
    if missing_fields:
        lines.append(f"- required_missing_fields: {missing_fields}")
    if required_warnings:
        for w in required_warnings:
            lines.append(f"- 风险提示: {w}")

    matched_rules = rule_result.get("matched_rules", [])
    if matched_rules:
        lines.append(f"- 命中规则: " + "; ".join(
            f"{r['rule_id']}({r['rule_name']})" for r in matched_rules
        ))
        for r in matched_rules:
            if r.get("constraint"):
                lines.append(f"  规则约束: {r['constraint']}")

    matched_boundaries = rule_result.get("matched_risk_boundaries", [])
    if matched_boundaries:
        lines.append(f"- 命中风险边界: " + "; ".join(
            f"{b['boundary_id']}({b['risk_type']})" for b in matched_boundaries
        ))
        for b in matched_boundaries:
            if b.get("mitigation"):
                lines.append(f"  风险缓解: {b['mitigation']}")
    lines.append("")

    # Answer policy instruction
    lines.append("【回答约束】")
    lines.append(_policy_instruction(answer_policy))
    if not precise_ok:
        lines.append("- 不得输出精确施肥量、具体肥料用量或确定性处方")
    lines.append("- 不得把 mock 数据当作真实农业依据")
    lines.append("- 涉及生产操作时必须提示结合当地农技人员和真实检测数据")
    lines.append("")

    # Evidence
    if evidence:
        lines.append("【参考证据】")
        for i, ev in enumerate(evidence, 1):
            source = ev.get("source_file", ev.get("source", ""))
            section = ev.get("section", "")
            content = str(ev.get("content", ev.get("text", "")))
            score = ev.get("rerank_score", "")
            src_label = f"{source} / {section}" if section else source
            lines.append(f"[证据{i}] 来源：{src_label}  相关度：{score}")
            lines.append(f"{content[:400]}{'...' if len(content) > 400 else ''}")
            lines.append("")
    else:
        lines.append("【参考证据】")
        lines.append("（未检索到相关证据，请基于通用知识谨慎回答，并明确说明证据不足）")
        lines.append("")

    if route and not route.get("error"):
        topic = route.get("recommended_topic_no", "")
        confidence = route.get("confidence", "")
        lines.append(f"【路由结果】专题：{topic}  置信度：{confidence}")
        lines.append("")

    lines.append("【回答格式要求】")
    lines.append("回答最后必须包含如下小节：")
    lines.append("参考依据：")
    lines.append("- 列出引用的证据来源（如：[证据1] 来源文件/章节）")
    lines.append("- 如果检索证据不足，写：参考依据：当前检索证据不足，以下回答仅为保守原则性建议。")
    lines.append("")

    lines.append("【用户问题】")
    lines.append(query)

    return "\n".join(lines)


def _call_llm_safe(
    prompt: str,
    model: str,
    temperature: float,
    llm_timeout: int,
    max_tokens: int,
) -> tuple[str, str]:
    """Call LLM, return (answer, error). Never raises."""
    try:
        import os
        import sys
        # Reuse call_llm from rag_answer (already on sys.path via scripts/)
        from rag_answer import call_llm, SYSTEM_PROMPT
        answer = call_llm(
            prompt=prompt,
            model=model,
            temperature=temperature,
            llm_timeout=llm_timeout,
            max_tokens=max_tokens,
            system_prompt=SYSTEM_PROMPT_RULE_AWARE,
        )
        return answer, ""
    except SystemExit:
        return "", "LLM call exited (check API key or connectivity)"
    except Exception as e:
        return "", str(e)


def run_rule_aware_dry_run(
    query: str,
    user_context: dict,
    rule_items_path: str | Path = "data/mock/mock_rule_items.xlsx",
    risk_boundaries_path: str | Path = "data/mock/mock_risk_boundaries.xlsx",
    top_k: int = 3,
    recall_k: int = 50,
    keyword_recall: bool = True,
    call_llm: bool = False,
    model: str = "gpt-4.1-mini",
    temperature: float = 0.2,
    llm_timeout: int = 120,
    max_tokens: int = 800,
) -> dict:
    """Full rule-aware pipeline. call_llm=False → dry-run only."""
    from src.rice_agent.rules.rules_loader import load_rules_bundle
    from src.rice_agent.rules.rule_check import check_rules_bundle

    # 1. Rule check
    bundle = load_rules_bundle(rule_items_path, risk_boundaries_path)
    rule_result = check_rules_bundle(user_context, bundle)

    # 2. Topic routing
    route = {}
    try:
        from query_router import route_query
        route = route_query(query)
    except Exception as e:
        route = {"error": str(e), "recommended_topic_no": "", "confidence": ""}

    # 3. Evidence retrieval
    evidence = []
    retrieval_error = ""
    topic_no = route.get("recommended_topic_no", "")
    if topic_no:
        try:
            from search_milvus import retrieve_evidence
            retrieval_result = retrieve_evidence(
                query=query,
                topic_no=topic_no,
                top_k=top_k,
                recall_k=recall_k,
                keyword_recall=keyword_recall,
                diversify=True,
            )
            evidence = retrieval_result.get("evidence", [])
        except Exception as e:
            retrieval_error = str(e)

    # 4. Build prompt
    prompt = build_rule_aware_prompt(query, rule_result, evidence, route)

    result = {
        "query": query,
        "mode": "rule_aware_rag",
        "user_context": user_context,
        "rule_check": rule_result,
        "topic_route": route,
        "evidence": evidence,
        "evidence_count": len(evidence),
        "retrieval_error": retrieval_error,
        "prompt": prompt,
        "rule_items_count": len(bundle.get("rule_items", [])),
        "risk_boundaries_count": len(bundle.get("risk_boundaries", [])),
        "llm_called": False,
        "answer": "",
        "llm_error": "",
    }

    # 5. Optional LLM call
    if call_llm:
        import os
        _model = model or os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")
        answer, llm_error = _call_llm_safe(
            prompt=prompt,
            model=_model,
            temperature=temperature,
            llm_timeout=llm_timeout,
            max_tokens=max_tokens,
        )
        result["answer"] = answer
        result["llm_error"] = llm_error
        result["llm_called"] = not bool(llm_error)

    return result
