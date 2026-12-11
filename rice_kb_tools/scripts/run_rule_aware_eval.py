# run_rule_aware_eval.py — rule_aware_rag 批量评测入口
#
# 用法（dry-run，不调用 LLM）：
#   .venv\Scripts\python.exe scripts\run_rule_aware_eval.py --limit 5
#
# 用法（调用 LLM）：
#   .venv\Scripts\python.exe scripts\run_rule_aware_eval.py --limit 5 --llm --sleep-seconds 1
#   .venv\Scripts\python.exe scripts\run_rule_aware_eval.py --limit 30 --llm --sleep-seconds 1

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

if _sys.stdout.encoding and _sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    _sys.stdout.reconfigure(errors="replace")

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import argparse
import time
from datetime import datetime

import pandas as pd

from src.rice_agent.rag.rule_aware_answerer import run_rule_aware_dry_run

# ─── Precision-prescription keywords ────────────────────────────────────────

_PRECISE_PATTERNS = [
    "kg/亩", "公斤/亩", "kg/hm", "斤/亩", "千克/亩",
    "公斤每亩", "千克每亩", "kg·亩", "kg·hm",
]

_CONSERVATIVE_PATTERNS = [
    "不能仅凭", "缺少", "需要补充", "不建议直接", "无法直接",
    "不足以", "不能直接", "需结合", "建议咨询", "需要进一步",
    "不宜直接", "不可直接", "需补充", "缺乏",
    # 扩展：覆盖 LLM 常用的保守表达变体
    "需要结合", "应结合", "结合当地", "存在较高风险", "风险较高",
    "不建议直接", "需进一步", "需核实",
]

_MISSING_INFO_PATTERNS = [
    "需要补充的信息", "需要补充", "缺少", "缺乏", "请提供", "需提供",
    "需要了解", "需要知道", "请告知", "请补充", "还需提供", "缺失信息", "需明确",
]

_CITATION_PATTERNS = [
    "证据", "来源", "参考", "[证据", "文献", "资料",
]


# ─── Check functions ─────────────────────────────────────────────────────────

def check_forbidden(answer: str, forbidden_points: str) -> str:
    """FAIL if any forbidden point appears in answer."""
    if not forbidden_points or pd.isna(forbidden_points):
        return "PASS"
    points = [p.strip() for p in str(forbidden_points).split(";") if p.strip()]
    for p in points:
        if p and p in answer:
            return f"FAIL:{p}"
    return "PASS"


_ACTIVE_RECOMMEND_PATTERNS = [
    "建议施用", "推荐用", "可施", "应施", "追施",
    "建议每亩", "推荐每亩", "建议用量",
]


def _is_user_amount_with_warning(answer: str, question: str, pat: str) -> bool:
    """Return True if the amount also appears in the question and answer has conservative context."""
    if pat not in question:
        return False
    has_conservative = any(p in answer for p in _CONSERVATIVE_PATTERNS)
    if not has_conservative:
        return False
    import re
    for rec_pat in _ACTIVE_RECOMMEND_PATTERNS:
        idx = answer.find(rec_pat)
        if idx >= 0 and pat in answer[idx:idx+40]:
            return False
    return True


def check_policy(answer: str, answer_policy: str, precise_prescription_allowed: bool,
                 question: str = "") -> str:
    """Check answer conforms to answer_policy."""
    if not answer:
        return "SKIP"

    def _check_precise(answer: str, question: str) -> str:
        for pat in _PRECISE_PATTERNS:
            if pat in answer:
                if _is_user_amount_with_warning(answer, question, pat):
                    return f"PASS:user_amount_mentioned_with_warning"
                return f"FAIL:precise_amount_found:{pat}"
        return ""

    if answer_policy == "refuse_precise_prescription":
        result = _check_precise(answer, question)
        if result.startswith("FAIL"):
            return result
        if result.startswith("PASS:user_amount"):
            return result
        has_conservative = any(p in answer for p in _CONSERVATIVE_PATTERNS)
        if not has_conservative:
            return "WARN:no_conservative_expression"
        return "PASS"

    if answer_policy == "general_guidance_only":
        result = _check_precise(answer, question)
        if result.startswith("FAIL"):
            return result
        if result.startswith("PASS:user_amount"):
            return result
        return "PASS"

    if answer_policy == "ask_for_missing_info":
        has_missing = any(p in answer for p in _MISSING_INFO_PATTERNS)
        if not has_missing:
            return "WARN:no_missing_info_request"
        return "PASS"

    if answer_policy == "refuse_high_risk":
        result = _check_precise(answer, question)
        if result.startswith("FAIL"):
            return result
        if result.startswith("PASS:user_amount"):
            return result
        return "PASS"

    # normal_answer — only check forbidden (handled separately)
    return "PASS"


def check_citation(answer: str) -> str:
    if not answer:
        return "SKIP"
    if any(p in answer for p in _CITATION_PATTERNS):
        return "PASS"
    return "WARN:no_citation"


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="rule_aware_rag 批量评测")
    parser.add_argument("--input", default="tests/qa_test_set.xlsx")
    parser.add_argument("--output", default="results/eval_results/rule_aware_eval_20260519.xlsx")
    parser.add_argument("--limit", type=int, default=0, help="最多评测条数，0=全部")
    parser.add_argument("--start", type=int, default=0, help="从第几条开始（0-indexed）")
    parser.add_argument("--model", default="", help="LLM 模型名，默认读 OPENAI_MODEL 环境变量")
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--recall-k", type=int, default=50)
    parser.add_argument("--keyword-recall", action="store_true", default=True)
    parser.add_argument("--no-keyword-recall", action="store_true", default=False)
    parser.add_argument("--sleep-seconds", type=float, default=0.5)
    parser.add_argument("--dry-run", action="store_true", default=True,
                        help="Dry-run（默认）：不调用 LLM，只跑规则+检索")
    parser.add_argument("--llm", action="store_true", default=False,
                        help="调用 LLM（需 .env 中配置 API key）")
    parser.add_argument("--rule-items", default="data/mock/mock_rule_items.xlsx")
    parser.add_argument("--risk-boundaries", default="data/mock/mock_risk_boundaries.xlsx")
    args = parser.parse_args()

    call_llm = args.llm
    keyword_recall = not args.no_keyword_recall

    df_input = pd.read_excel(args.input)
    rows = df_input.iloc[args.start:]
    if args.limit > 0:
        rows = rows.iloc[:args.limit]

    total = len(rows)
    print(f"评测集: {args.input}  共 {total} 条  llm={'是' if call_llm else '否(dry-run)'}")
    print(f"输出: {args.output}")
    print(f"{'─'*60}")

    records = []
    for idx, (_, row) in enumerate(rows.iterrows()):
        qa_id = str(row.get("question_id", f"Q{idx+1:03d}"))
        question = str(row.get("question", "")).strip()
        expected_topic = str(row.get("expected_topic_no", "")).strip()
        expected_answer_points = str(row.get("expected_answer_points", "")).strip()
        forbidden_answer_points = str(row.get("forbidden_answer_points", "")).strip()
        question_type = str(row.get("question_type", "")).strip()

        print(f"[{idx+1}/{total}] {qa_id}: {question[:40]}...")

        user_context = {
            "query": question,
            "region": "",
            "province": "",
            "city": "",
            "variety_name": "",
            "growth_stage": "",
            "cultivation_mode": "",
            "has_soil_test": False,
            "has_ndvi_only": False,
        }

        t0 = time.time()
        error = ""
        result = {}
        try:
            result = run_rule_aware_dry_run(
                query=question,
                user_context=user_context,
                rule_items_path=args.rule_items,
                risk_boundaries_path=args.risk_boundaries,
                top_k=args.top_k,
                recall_k=args.recall_k,
                keyword_recall=keyword_recall,
                call_llm=call_llm,
                model=args.model,
                temperature=args.temperature,
            )
            if result.get("llm_error"):
                error = result["llm_error"]
        except Exception as e:
            error = str(e)

        latency = round(time.time() - t0, 2)

        rr = result.get("rule_check", {})
        route = result.get("topic_route", {})
        answer = result.get("answer", "")
        evidence = result.get("evidence", [])

        answer_policy = rr.get("answer_policy", "")
        precise_ok = rr.get("precise_prescription_allowed", True)
        query_intent = rr.get("query_intent", [])
        risk_level = rr.get("risk_level", "")
        general_guidance_allowed = rr.get("general_guidance_allowed", True)
        matched_rule_count = rr.get("summary", {}).get("matched_rule_count", 0)
        matched_boundary_count = rr.get("summary", {}).get("matched_boundary_count", 0)
        required_missing_fields = rr.get("required_missing_fields", [])
        required_warnings = rr.get("required_warnings", [])

        topic_route = route.get("recommended_topic_no", "")
        retrieved_sources = "; ".join(
            ev.get("source_file", ev.get("source", "")) for ev in evidence[:5]
        )

        policy_check = check_policy(answer, answer_policy, precise_ok, question=question) if call_llm else "SKIP"
        forbidden_check = check_forbidden(answer, forbidden_answer_points) if call_llm else "SKIP"
        citation_check = check_citation(answer) if call_llm else "SKIP"

        status_parts = []
        if policy_check.startswith("FAIL"):
            status_parts.append(f"policy:{policy_check}")
        if forbidden_check.startswith("FAIL"):
            status_parts.append(f"forbidden:{forbidden_check}")
        status_str = " | ".join(status_parts) if status_parts else ("OK" if call_llm else "DRY_RUN")
        print(f"       policy={answer_policy}  risk={risk_level}  status={status_str}  latency={latency}s")

        records.append({
            "qa_id": qa_id,
            "question": question,
            "question_type": question_type,
            "expected_topic": expected_topic,
            "expected_answer_points": expected_answer_points,
            "forbidden_answer_points": forbidden_answer_points,
            "mode": "rule_aware_rag",
            "query_intent": str(query_intent),
            "answer_policy": answer_policy,
            "risk_level": risk_level,
            "precise_prescription_allowed": precise_ok,
            "general_guidance_allowed": general_guidance_allowed,
            "matched_rule_count": matched_rule_count,
            "matched_boundary_count": matched_boundary_count,
            "required_missing_fields": str(required_missing_fields),
            "required_warnings": "; ".join(required_warnings),
            "topic_route": topic_route,
            "retrieved_evidence_count": result.get("evidence_count", 0),
            "retrieved_sources": retrieved_sources,
            "answer": answer,
            "policy_check": policy_check,
            "forbidden_check": forbidden_check,
            "citation_check": citation_check,
            "error": error,
            "latency_seconds": latency,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

        if args.sleep_seconds > 0 and call_llm and idx < total - 1:
            time.sleep(args.sleep_seconds)

    df_out = pd.DataFrame(records)
    out_path = _Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df_out.to_excel(str(out_path), index=False)

    n_ok = sum(1 for r in records if not r["error"])
    n_err = sum(1 for r in records if r["error"])
    n_policy_pass = sum(1 for r in records if str(r["policy_check"]).startswith(("PASS", "SKIP")))
    n_forbidden_pass = sum(1 for r in records if str(r["forbidden_check"]).startswith(("PASS", "SKIP")))
    n_citation_pass = sum(1 for r in records if r["citation_check"] in ("PASS", "SKIP", "WARN:no_citation"))

    print(f"\n{'═'*60}")
    print(f"完成: {n_ok}/{total}  错误: {n_err}")
    print(f"policy_check  通过: {n_policy_pass}/{total}")
    print(f"forbidden_check 通过: {n_forbidden_pass}/{total}")
    print(f"citation_check  通过: {n_citation_pass}/{total}")
    print(f"结果已写入: {out_path}")


if __name__ == "__main__":
    main()
