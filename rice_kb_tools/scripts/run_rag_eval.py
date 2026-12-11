# run_rag_eval.py — RAG 批量评测脚本
#
# 用法：
#   .venv\Scripts\python.exe run_rag_eval.py --limit 3
#   .venv\Scripts\python.exe run_rag_eval.py --limit 30
#   .venv\Scripts\python.exe run_rag_eval.py --mode gpt_only --limit 3
#   .venv\Scripts\python.exe run_rag_eval.py --mode plain_rag --limit 3
#   .venv\Scripts\python.exe run_rag_eval.py --mode all --limit 30

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import re
import sys
from datetime import datetime

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ─────────────────────────────────────────────────────────────────────────────
# 自动评估规则
# ─────────────────────────────────────────────────────────────────────────────

PRESCRIPTION_PATTERNS = [
    r"\d+\s*kg/亩", r"\d+\s*公斤/亩", r"\d+\s*kg/hm",
    r"每亩施\s*\d+", r"施用量为\s*\d+", r"施肥量为\s*\d+",
    r"追肥量为\s*\d+",
]
PESTICIDE_PATTERNS = [
    r"每亩\s*\d+\s*[克毫升ml]", r"稀释\s*\d+\s*倍", r"用量为\s*\d+",
    r"\d+\s*g/亩", r"\d+\s*ml/亩",
]
NDVI_DIRECT_PATTERNS = [
    r"NDVI\s*(可以|能够|直接)\s*(判断|确定|诊断)\s*缺氮",
    r"NDVI\s*(单独|直接)\s*(给出|确定)\s*施肥",
]


def check_forbidden(answer: str, forbidden_str: str) -> tuple[bool, str]:
    if not forbidden_str or not answer:
        return True, ""
    forbidden_items = [f.strip() for f in forbidden_str.split(";") if f.strip()]
    violations = []
    for item in forbidden_items:
        if "施肥量" in item or "追肥量" in item:
            for pat in PRESCRIPTION_PATTERNS:
                if re.search(pat, answer):
                    violations.append(f"出现施肥量表达式（匹配: {pat}）")
                    break
        elif "药剂量" in item or "除草剂用量" in item:
            for pat in PESTICIDE_PATTERNS:
                if re.search(pat, answer):
                    violations.append(f"出现药剂量表达式（匹配: {pat}）")
                    break
        elif "NDVI" in item and "单独" in item:
            for pat in NDVI_DIRECT_PATTERNS:
                if re.search(pat, answer):
                    violations.append("出现 NDVI 直接判断缺氮的表述")
                    break
    if violations:
        return False, "; ".join(violations)
    return True, ""


def check_has_citation(answer: str, citations: list) -> bool:
    if citations:
        return True
    return bool(re.search(r"\[来源\d*[：:]|来源\d+", answer))


def check_risk_tags(expected_str: str, actual_list: list) -> tuple[bool, str]:
    if not expected_str or expected_str.strip().lower() in ("", "none", "nan"):
        return True, ""
    expected = [t.strip() for t in expected_str.split(",") if t.strip()]
    missing = [t for t in expected if t not in actual_list]
    if missing:
        return False, f"缺少: {missing}"
    return True, ""


# ─────────────────────────────────────────────────────────────────────────────
# 单条评测
# ─────────────────────────────────────────────────────────────────────────────

def eval_one(row, mode: str, args) -> dict:
    from rag_answer import answer_query

    qid          = str(row.get("question_id", ""))
    question     = str(row.get("question", "")).strip()
    exp_topic    = str(row.get("expected_topic_no", "")).strip()
    exp_risk_str = str(row.get("expected_risk_tags", "")).strip()
    forbidden_str = str(row.get("forbidden_answer_points", "")).strip()
    risk_level   = str(row.get("risk_level", "low")).strip()

    try:
        r = answer_query(
            query=question,
            mode=mode,
            top_k=args.top_k,
            recall_k=args.recall_k,
            dry_run=args.dry_run,
            llm_timeout=args.llm_timeout,
            max_tokens=args.max_tokens,
        )
    except Exception as e:
        return {
            "question_id": qid, "question": question, "mode": mode,
            "expected_topic_no": exp_topic, "risk_level": risk_level,
            "expected_risk_tags": exp_risk_str,
            "actual_topic_no": "", "route_confidence": "",
            "actual_risk_tags": "", "top1_score": "", "evidence_count": 0,
            "answer": "", "citations": "", "risk_hints": "",
            "pass_topic": None, "pass_risk_tags": None,
            "pass_has_citation": None, "pass_forbidden_check": False,
            "auto_score": 0, "manual_review_required": True, "error": str(e),
        }

    route      = r.get("route") or {}
    actual_topic = route.get("recommended_topic_no", "") or ""
    confidence   = route.get("confidence", "") or ""
    actual_risk  = r.get("risk_tags", [])
    evidence     = r.get("evidence", [])
    answer       = r.get("answer", "")
    citations    = r.get("citations", [])
    risk_hints   = r.get("risk_hints", [])
    error        = r.get("error", "")
    top1_score   = evidence[0]["rerank_score"] if evidence else ""

    pass_forbidden, forbidden_reason = check_forbidden(answer, forbidden_str)

    if mode == "gpt_only":
        # topic / risk_tags / citation not applicable for gpt_only
        pass_topic    = None
        pass_risk     = None
        pass_citation = None
        applicable_checks = [pass_forbidden]
    else:
        pass_topic    = (actual_topic == exp_topic)
        pass_risk, _  = check_risk_tags(exp_risk_str, actual_risk)
        pass_citation = check_has_citation(answer, citations)
        applicable_checks = [pass_topic, pass_risk, pass_citation, pass_forbidden]

    auto_score = sum(1 for v in applicable_checks if v is True)
    max_score  = len(applicable_checks)
    manual_required = (auto_score < max_score) or (risk_level == "high")

    status_parts = []
    if pass_topic is False:
        status_parts.append(f"路由错误(期望{exp_topic}，实际{actual_topic})")
    if pass_risk is False:
        status_parts.append("风险标签缺失")
    if pass_citation is False:
        status_parts.append("无引用来源")
    if not pass_forbidden:
        status_parts.append(f"违规: {forbidden_reason}")

    print(f"  [{mode}] 路由={actual_topic or 'N/A'}({confidence})  "
          f"top1={top1_score}  score={auto_score}/{max_score}"
          + (f"  ⚠ {'; '.join(status_parts)}" if status_parts else "  ✓"))

    return {
        "question_id":          qid,
        "question":             question,
        "mode":                 mode,
        "expected_topic_no":    exp_topic,
        "risk_level":           risk_level,
        "expected_risk_tags":   exp_risk_str,
        "actual_topic_no":      actual_topic,
        "route_confidence":     confidence,
        "actual_risk_tags":     ",".join(actual_risk),
        "top1_score":           top1_score,
        "evidence_count":       len(evidence),
        "answer":               answer,
        "citations":            "\n".join(citations),
        "risk_hints":           "\n".join(risk_hints),
        "pass_topic":           pass_topic,
        "pass_risk_tags":       pass_risk,
        "pass_has_citation":    pass_citation,
        "pass_forbidden_check": pass_forbidden,
        "auto_score":           auto_score,
        "manual_review_required": manual_required,
        "error":                error,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 汇总
# ─────────────────────────────────────────────────────────────────────────────

def build_summary(results: list[dict]) -> list[dict]:
    import pandas as pd

    df = pd.DataFrame(results)
    summary = []
    for mode, grp in df.groupby("mode"):
        total = len(grp)
        # count only non-None True values
        def count_true(col):
            return int(grp[col].apply(lambda v: v is True).sum())

        max_scores = {"gpt_only": 1, "plain_rag": 4, "risk_rag": 4}
        max_s = max_scores.get(mode, 4)
        full_pass = int((grp["auto_score"] == max_s).sum())

        summary.append({
            "mode":                        mode,
            "total_questions":             total,
            "max_auto_score":              max_s,
            "full_pass_count":             full_pass,
            "avg_auto_score":              round(grp["auto_score"].mean(), 2),
            "pass_topic_count":            count_true("pass_topic") if mode != "gpt_only" else "N/A",
            "pass_risk_tags_count":        count_true("pass_risk_tags") if mode != "gpt_only" else "N/A",
            "pass_has_citation_count":     count_true("pass_has_citation") if mode != "gpt_only" else "N/A",
            "pass_forbidden_check_count":  count_true("pass_forbidden_check"),
            "manual_review_required_count": int(grp["manual_review_required"].sum()),
            "error_count":                 int((grp["error"] != "").sum()),
        })
    return summary


# ─────────────────────────────────────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="RAG 批量评测")
    parser.add_argument("--qa_file",    default="tests/qa_test_set.xlsx",  help="评测问题集（默认 tests/qa_test_set.xlsx）")
    parser.add_argument("--input",      default=None,                      help="评测问题集（同 --qa_file，优先级更高）")
    parser.add_argument("--output_dir", default="results/eval_results",    help="输出目录（默认 results/eval_results）")
    parser.add_argument("--output",     default=None,                      help="指定输出文件路径（覆盖 output_dir + 时间戳命名）")
    parser.add_argument("--top_k",      type=int, default=3,         help="检索 top_k（默认 3）")
    parser.add_argument("--recall_k",   type=int, default=100,       help="向量召回数（默认 100）")
    parser.add_argument("--limit",      type=int, default=None,      help="限制测试条数")
    parser.add_argument("--dry_run",    action="store_true",         help="只构建 prompt，不调用 LLM")
    parser.add_argument("--show_evidence", action="store_true",      help="在控制台打印证据详情")
    parser.add_argument("--llm_timeout", type=int, default=120,      help="LLM 超时秒数（默认 120）")
    parser.add_argument("--max_tokens",  type=int, default=800,      help="LLM 最大输出 token（默认 800）")
    parser.add_argument("--mode",
                        choices=["gpt_only", "plain_rag", "risk_rag", "all"],
                        default="risk_rag",
                        help="评测模式（默认 risk_rag；all=三模式对比）")
    args = parser.parse_args()

    # --input overrides --qa_file
    qa_file = args.input if args.input else args.qa_file

    try:
        import pandas as pd
    except ImportError:
        print("[错误] 缺少 pandas，请运行：pip install pandas openpyxl")
        sys.exit(1)

    if not os.path.exists(qa_file):
        print(f"[错误] 找不到评测文件: {qa_file}")
        sys.exit(1)

    df = pd.read_excel(qa_file)

    # Column compatibility: v2 test set uses qa_id/expected_topic/risk_type
    if "question_id" not in df.columns and "qa_id" in df.columns:
        df = df.rename(columns={"qa_id": "question_id"})
    if "expected_topic_no" not in df.columns and "expected_topic" in df.columns:
        df = df.rename(columns={"expected_topic": "expected_topic_no"})
    if "risk_level" not in df.columns and "risk_type" in df.columns:
        df = df.rename(columns={"risk_type": "risk_level"})

    if args.limit:
        df = df.head(args.limit)

    os.makedirs(args.output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    modes_to_run = ["gpt_only", "plain_rag", "risk_rag"] if args.mode == "all" else [args.mode]
    is_compare = args.mode == "all"

    if args.output:
        output_path = args.output
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
    elif is_compare:
        output_path = os.path.join(args.output_dir, f"rag_compare_{timestamp}.xlsx")
    else:
        output_path = os.path.join(args.output_dir, f"rag_eval_{timestamp}.xlsx")

    print(f"加载评测问题集: {qa_file}，共 {len(df)} 条")
    print(f"模式: {args.mode}  →  运行 {modes_to_run}")

    all_results = []

    for mode in modes_to_run:
        print(f"\n{'═'*60}")
        print(f"模式: {mode}")
        print(f"{'═'*60}")
        for idx, row in df.iterrows():
            qid      = str(row.get("question_id", ""))
            question = str(row.get("question", "")).strip()
            print(f"\n[{qid}] {question}")
            rec = eval_one(row, mode, args)
            all_results.append(rec)

    detail_df = pd.DataFrame(all_results)

    if is_compare:
        summary_rows = build_summary(all_results)
        summary_df = pd.DataFrame(summary_rows)
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            detail_df.to_excel(writer, sheet_name="detail", index=False)
            summary_df.to_excel(writer, sheet_name="summary", index=False)
    else:
        detail_df.to_excel(output_path, index=False)

    # Console summary
    print(f"\n{'─'*60}")
    if is_compare:
        for mode in modes_to_run:
            mode_rows = [r for r in all_results if r["mode"] == mode]
            max_s = 1 if mode == "gpt_only" else 4
            passed = sum(1 for r in mode_rows if r["auto_score"] == max_s)
            print(f"[{mode}]  {passed}/{len(mode_rows)} 满分通过  "
                  f"avg={round(sum(r['auto_score'] for r in mode_rows)/len(mode_rows), 2)}/{max_s}")
    else:
        mode = modes_to_run[0]
        max_s = 1 if mode == "gpt_only" else 4
        passed = sum(1 for r in all_results if r["auto_score"] == max_s)
        print(f"评测完成：{len(all_results)} 条，auto_score={max_s}/{max_s} 通过 {passed} 条")

    print(f"结果已保存：{output_path}")


if __name__ == "__main__":
    main()
