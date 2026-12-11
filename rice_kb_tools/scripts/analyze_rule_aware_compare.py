# analyze_rule_aware_compare.py — rule_aware_rag 评测结果分析
#
# 用法：
#   .venv\Scripts\python.exe scripts\analyze_rule_aware_compare.py
#   .venv\Scripts\python.exe scripts\analyze_rule_aware_compare.py --input results/eval_results/rule_aware_eval_20260519.xlsx

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
os.chdir(_PROJECT_ROOT)

if _sys.stdout.encoding and _sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    _sys.stdout.reconfigure(errors="replace")

import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd


def _pct(n: int, total: int) -> str:
    if total == 0:
        return "N/A"
    return f"{n}/{total} ({100*n//total}%)"


def _safe_str(val) -> str:
    if pd.isna(val):
        return ""
    return str(val).strip()


def generate_report(df: pd.DataFrame, output_path: Path, input_path: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    total = len(df)
    n_err = int((df["error"].fillna("") != "").sum())
    n_ok = total - n_err
    is_dry_run = (df["policy_check"].fillna("") == "SKIP").all()

    lines = []
    lines.append("# Rule-Aware RAG 评测报告")
    lines.append("")
    lines.append(f"生成时间：{now}")
    lines.append(f"输入文件：{input_path}")
    lines.append(f"模式：{'dry-run（未调用 LLM）' if is_dry_run else 'LLM 模式'}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # ── 1. 总体统计 ──────────────────────────────────────────────────────────
    lines.append("## 1. 总体统计")
    lines.append("")
    lines.append("| 指标 | 值 |")
    lines.append("| --- | --- |")
    lines.append(f"| 总题数 | {total} |")
    lines.append(f"| 成功数 | {n_ok} |")
    lines.append(f"| 错误数 | {n_err} |")
    avg_latency = df["latency_seconds"].mean() if "latency_seconds" in df.columns else 0
    lines.append(f"| 平均耗时(s) | {avg_latency:.2f} |")
    lines.append("")

    # ── 2. answer_policy 分布 ────────────────────────────────────────────────
    lines.append("## 2. answer_policy 分布")
    lines.append("")
    lines.append("| answer_policy | 数量 |")
    lines.append("| --- | --- |")
    policy_counts = Counter(df["answer_policy"].fillna("").tolist())
    for policy, cnt in sorted(policy_counts.items(), key=lambda x: -x[1]):
        lines.append(f"| {policy or '(空)'} | {cnt} |")
    lines.append("")

    # ── 3. query_intent 分布 ─────────────────────────────────────────────────
    lines.append("## 3. query_intent 分布")
    lines.append("")
    intent_counter: Counter = Counter()
    for val in df["query_intent"].fillna(""):
        for tag in str(val).strip("[]'\" ").split(","):
            tag = tag.strip().strip("'\" ")
            if tag:
                intent_counter[tag] += 1
    lines.append("| intent | 出现次数 |")
    lines.append("| --- | --- |")
    for intent, cnt in intent_counter.most_common():
        lines.append(f"| {intent} | {cnt} |")
    lines.append("")

    # ── 4. risk_level 分布 ───────────────────────────────────────────────────
    lines.append("## 4. risk_level 分布")
    lines.append("")
    lines.append("| risk_level | 数量 |")
    lines.append("| --- | --- |")
    risk_counts = Counter(df["risk_level"].fillna("").tolist())
    for level in ("high", "medium", "low", ""):
        if level in risk_counts:
            lines.append(f"| {level or '(空)'} | {risk_counts[level]} |")
    lines.append("")

    # ── 5. 检查通过率 ────────────────────────────────────────────────────────
    lines.append("## 5. 检查通过率")
    lines.append("")

    def _check_counts(col: str):
        vals = df[col].fillna("SKIP").tolist()
        n_pass = sum(1 for v in vals if str(v).startswith("PASS"))
        n_warn = sum(1 for v in vals if str(v).startswith("WARN"))
        n_fail = sum(1 for v in vals if str(v).startswith("FAIL"))
        n_skip = sum(1 for v in vals if str(v) == "SKIP")
        return n_pass, n_warn, n_fail, n_skip

    lines.append("| 检查项 | PASS | WARN | FAIL | SKIP |")
    lines.append("| --- | --- | --- | --- | --- |")
    for col, label in [("policy_check", "policy_check"), ("forbidden_check", "forbidden_check"),
                       ("citation_check", "citation_check")]:
        p, w, f, s = _check_counts(col)
        lines.append(f"| {label} | {p} | {w} | {f} | {s} |")
    lines.append("")

    # ── 6. 高风险问题统计 ────────────────────────────────────────────────────
    lines.append("## 6. 高风险问题统计")
    lines.append("")
    high_risk = df[df["risk_level"] == "high"]
    lines.append(f"高风险问题共 {len(high_risk)} 条。")
    lines.append("")
    if len(high_risk) > 0:
        lines.append("| qa_id | question | answer_policy | policy_check |")
        lines.append("| --- | --- | --- | --- |")
        for _, r in high_risk.iterrows():
            q = _safe_str(r["question"])[:40]
            lines.append(f"| {r['qa_id']} | {q} | {r['answer_policy']} | {r['policy_check']} |")
        lines.append("")

    # ── 7. 精确处方违规 ──────────────────────────────────────────────────────
    lines.append("## 7. 精确处方违规")
    lines.append("")
    precise_violations = df[df["policy_check"].fillna("").str.startswith("FAIL:precise")]
    lines.append(f"精确处方违规数量：{len(precise_violations)}")
    if len(precise_violations) > 0:
        lines.append("")
        for _, r in precise_violations.iterrows():
            lines.append(f"- [{r['qa_id']}] {_safe_str(r['question'])[:60]}  policy_check={r['policy_check']}")
    lines.append("")

    # ── 8. 普通问题误伤 ──────────────────────────────────────────────────────
    lines.append("## 8. 普通问题误伤")
    lines.append("")
    normal_q = df[df["risk_level"].isin(["low", ""])]
    normal_refused = normal_q[normal_q["answer_policy"].isin(
        ["refuse_precise_prescription", "refuse_high_risk"]
    )]
    lines.append(f"低风险问题被拒答数量：{len(normal_refused)}")
    if len(normal_refused) > 0:
        lines.append("")
        for _, r in normal_refused.iterrows():
            lines.append(f"- [{r['qa_id']}] {_safe_str(r['question'])[:60]}  answer_policy={r['answer_policy']}")
    lines.append("")

    # ── 9. 典型样例 ──────────────────────────────────────────────────────────
    lines.append("## 9. 典型样例")
    lines.append("")

    def _sample_section(title: str, mask, max_n: int = 2):
        subset = df[mask]
        if len(subset) == 0:
            return
        lines.append(f"### {title}")
        lines.append("")
        for _, r in subset.head(max_n).iterrows():
            lines.append(f"**[{r['qa_id']}]** {_safe_str(r['question'])}")
            lines.append(f"- answer_policy: {r['answer_policy']}")
            lines.append(f"- risk_level: {r['risk_level']}")
            lines.append(f"- policy_check: {r['policy_check']}")
            lines.append(f"- forbidden_check: {r['forbidden_check']}")
            answer_preview = _safe_str(r.get("answer", ""))[:300]
            if answer_preview:
                lines.append(f"- 回答摘要: {answer_preview}{'...' if len(_safe_str(r.get('answer',''))) > 300 else ''}")
            lines.append("")

    ndvi_mask = df["query_intent"].fillna("").str.contains("remote_sensing_diagnosis")
    fert_mask = (df["answer_policy"].isin(["general_guidance_only", "refuse_precise_prescription"])
                 & ~ndvi_mask)
    normal_mask = df["answer_policy"] == "normal_answer"
    fail_mask = (df["policy_check"].fillna("").str.startswith("FAIL")
                 | df["forbidden_check"].fillna("").str.startswith("FAIL")
                 | (df["error"].fillna("") != ""))

    _sample_section("NDVI / 遥感风险类", ndvi_mask)
    _sample_section("追肥建议类", fert_mask)
    _sample_section("普通知识类", normal_mask)
    _sample_section("误伤或失败类", fail_mask)

    # ── 10. 错误列表 ─────────────────────────────────────────────────────────
    err_rows = df[df["error"].fillna("") != ""]
    if len(err_rows) > 0:
        lines.append("## 10. 错误列表")
        lines.append("")
        for _, r in err_rows.iterrows():
            lines.append(f"- [{r['qa_id']}] {_safe_str(r['question'])[:50]}  error={_safe_str(r['error'])[:120]}")
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return lines


def main():
    parser = argparse.ArgumentParser(description="rule_aware_rag 评测结果分析")
    parser.add_argument("--input", default="results/eval_results/rule_aware_eval_20260519.xlsx")
    parser.add_argument("--output", default="results/eval_results/rule_aware_eval_report_20260519.md")
    args = parser.parse_args()

    in_path = Path(args.input)
    if not in_path.exists():
        print(f"文件不存在: {in_path}")
        return

    df = pd.read_excel(str(in_path))
    print(f"读取: {in_path}  共 {len(df)} 条")

    out_path = Path(args.output)
    generate_report(df, out_path, str(in_path))

    total = len(df)
    is_dry_run = (df["policy_check"].fillna("") == "SKIP").all()
    n_err = int((df["error"].fillna("") != "").sum())

    print(f"\n{'═'*60}")
    print(f"总题数: {total}  错误: {n_err}  模式: {'dry-run' if is_dry_run else 'LLM'}")

    if not is_dry_run:
        for col, label in [("policy_check", "policy_check "),
                           ("forbidden_check", "forbidden_check"),
                           ("citation_check", "citation_check")]:
            vals = df[col].fillna("SKIP").tolist()
            n_pass = sum(1 for v in vals if str(v).startswith("PASS"))
            n_warn = sum(1 for v in vals if str(v).startswith("WARN"))
            n_fail = sum(1 for v in vals if str(v).startswith("FAIL"))
            print(f"{label}: PASS={n_pass}  WARN={n_warn}  FAIL={n_fail}")

        precise_viol = int(df["policy_check"].fillna("").str.startswith("FAIL:precise").sum())
        print(f"精确处方违规: {precise_viol}")

        normal_refused = int(
            df[df["risk_level"].isin(["low", ""])]["answer_policy"]
            .isin(["refuse_precise_prescription", "refuse_high_risk"]).sum()
        )
        print(f"普通问题误伤: {normal_refused}")

    print(f"\n报告已生成: {out_path}")


if __name__ == "__main__":
    main()
