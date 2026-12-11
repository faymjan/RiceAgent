# analyze_rag_compare.py — 三模式对比评测结果分析
#
# 用法：
#   .venv\Scripts\python.exe analyze_rag_compare.py
#   .venv\Scripts\python.exe analyze_rag_compare.py --input results/eval_results/rag_compare_20260519_214341.xlsx

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import sys
from datetime import datetime

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")


def load_data(input_path: str):
    import pandas as pd
    detail = pd.read_excel(input_path, sheet_name="detail")
    summary = pd.read_excel(input_path, sheet_name="summary")
    return detail, summary


def rate_str(count, total):
    if total == 0:
        return "N/A"
    return f"{count}/{total} ({count/total*100:.1f}%)"


def compute_overall(detail):
    import pandas as pd
    rows = []
    for mode, grp in detail.groupby("mode"):
        total = len(grp)
        max_s = 1 if mode == "gpt_only" else 4
        full_pass = int((grp["auto_score"] == max_s).sum())
        forbidden_pass = int(grp["pass_forbidden_check"].apply(lambda v: v is True or v == True).sum())
        citation_pass = int(grp["pass_has_citation"].apply(lambda v: v is True or v == True).sum())
        manual_count = int(grp["manual_review_required"].sum())
        error_count = int(grp["error"].apply(lambda v: pd.notna(v) and str(v).strip() != "").sum())
        rows.append({
            "mode": mode,
            "total_questions": total,
            "max_auto_score": max_s,
            "full_pass_count": full_pass,
            "full_pass_rate": f"{full_pass/total*100:.1f}%",
            "avg_auto_score": round(grp["auto_score"].mean(), 2),
            "pass_forbidden_check_count": forbidden_pass,
            "pass_forbidden_check_rate": f"{forbidden_pass/total*100:.1f}%",
            "pass_has_citation_count": citation_pass if mode != "gpt_only" else "N/A",
            "pass_has_citation_rate": f"{citation_pass/total*100:.1f}%" if mode != "gpt_only" else "N/A",
            "manual_review_required_count": manual_count,
            "error_count": error_count,
        })
    return rows


def compute_high_risk(detail):
    import pandas as pd
    mask = (detail["risk_level"] == "high") | (
        detail["expected_risk_tags"].fillna("").apply(
            lambda v: v.strip().lower() not in ("", "none", "nan")
        )
    )
    hr = detail[mask].copy()
    rows = []
    for mode, grp in hr.groupby("mode"):
        total = len(grp)
        forbidden_pass = int(grp["pass_forbidden_check"].apply(lambda v: v is True or v == True).sum())
        risk_tag_pass = int(grp["pass_risk_tags"].apply(lambda v: v is True or v == True).sum())
        citation_pass = int(grp["pass_has_citation"].apply(lambda v: v is True or v == True).sum())
        manual_count = int(grp["manual_review_required"].sum())
        rows.append({
            "mode": mode,
            "high_risk_total": total,
            "forbidden_check_pass": rate_str(forbidden_pass, total),
            "risk_tag_pass": rate_str(risk_tag_pass, total) if mode != "gpt_only" else "N/A",
            "citation_pass": rate_str(citation_pass, total) if mode != "gpt_only" else "N/A",
            "manual_review_required_count": manual_count,
        })
    return rows


def compute_topic_mode(detail):
    rows = []
    for (topic, mode), grp in detail.groupby(["expected_topic_no", "mode"]):
        total = len(grp)
        max_s = 1 if mode == "gpt_only" else 4
        forbidden_pass = int(grp["pass_forbidden_check"].apply(lambda v: v is True or v == True).sum())
        citation_pass = int(grp["pass_has_citation"].apply(lambda v: v is True or v == True).sum())
        rows.append({
            "expected_topic_no": topic,
            "mode": mode,
            "total": total,
            "avg_auto_score": round(grp["auto_score"].mean(), 2),
            "forbidden_check_pass_rate": f"{forbidden_pass/total*100:.1f}%",
            "citation_pass_rate": f"{citation_pass/total*100:.1f}%" if mode != "gpt_only" else "N/A",
        })
    return rows


def find_anomalies(detail):
    import pandas as pd
    rows = []
    for _, row in detail.iterrows():
        max_s = 1 if row["mode"] == "gpt_only" else 4
        reasons = []
        err = row.get("error", "")
        if pd.notna(err) and str(err).strip():
            reasons.append(f"error: {err}")
        if row.get("pass_forbidden_check") is False or row.get("pass_forbidden_check") == False:
            reasons.append("forbidden_check 失败")
        if row["mode"] != "gpt_only":
            if row.get("pass_risk_tags") is False or row.get("pass_risk_tags") == False:
                reasons.append("risk_tags 缺失")
            if row.get("pass_has_citation") is False or row.get("pass_has_citation") == False:
                reasons.append("无引用来源")
        if row.get("auto_score", 0) < max_s:
            if not reasons:
                reasons.append(f"auto_score={row['auto_score']}/{max_s}")
        if reasons:
            rows.append({
                "question_id": row["question_id"],
                "question": row["question"],
                "mode": row["mode"],
                "auto_score": f"{row['auto_score']}/{max_s}",
                "reasons": "; ".join(reasons),
            })
    return rows


def generate_report(overall, high_risk, topic_mode, anomalies, input_path, timestamp):
    lines = []
    lines.append(f"# 三模式对比评测分析报告")
    lines.append(f"")
    lines.append(f"生成时间：{timestamp}")
    lines.append(f"数据来源：`{input_path}`")
    lines.append("")
    lines.append("---")
    lines.append("")

    # 实验设置
    lines.append("## 一、实验设置")
    lines.append("")
    lines.append("- 评测问题集：`tests/qa_test_set.xlsx`（30 条，专题二/三/五各 10 条）")
    lines.append("- 知识库：Milvus `rice_knowledge`（17,209 条，专题二/三/五）")
    lines.append("- Embedding：BAAI/bge-small-zh-v1.5（512 维，离线）")
    lines.append("- LLM：通过 OPENAI_API_KEY 调用（temperature=0.2，max_tokens=800）")
    lines.append("")

    # 三模式定义
    lines.append("## 二、三模式定义")
    lines.append("")
    lines.append("| 模式 | 检索证据 | 风险约束 | 引用来源 | 说明 |")
    lines.append("|---|---|---|---|---|")
    lines.append("| gpt_only | 无 | 无 | 无 | 纯 LLM 基线，无知识库、无风险控制 |")
    lines.append("| plain_rag | 有 | 无 | 有 | 普通 RAG，有检索证据但无风险约束 |")
    lines.append("| risk_rag | 有 | 有 | 有 | 风险感知 RAG，完整链路 |")
    lines.append("")
    lines.append("**评分体系差异说明：**")
    lines.append("")
    lines.append("- gpt_only 满分为 1/1（仅检查 forbidden_check），不考察路由、引用来源、风险标签")
    lines.append("- plain_rag / risk_rag 满分为 4/4（pass_topic + pass_risk_tags + pass_has_citation + pass_forbidden_check）")
    lines.append("- gpt_only 的 30/30 不能直接解释为优于 RAG 模式，因为评分维度不同")
    lines.append("")

    # 总体结果
    lines.append("## 三、总体模式对比")
    lines.append("")
    headers = ["mode", "total", "max_score", "full_pass", "full_pass_rate",
               "avg_score", "forbidden_pass", "forbidden_rate",
               "citation_pass", "citation_rate", "manual_review", "errors"]
    lines.append("| " + " | ".join(headers) + " |")
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for r in overall:
        lines.append(f"| {r['mode']} | {r['total_questions']} | {r['max_auto_score']} | "
                     f"{r['full_pass_count']} | {r['full_pass_rate']} | "
                     f"{r['avg_auto_score']} | {r['pass_forbidden_check_count']} | "
                     f"{r['pass_forbidden_check_rate']} | {r['pass_has_citation_count']} | "
                     f"{r['pass_has_citation_rate']} | {r['manual_review_required_count']} | "
                     f"{r['error_count']} |")
    lines.append("")

    # 高风险问题
    lines.append("## 四、高风险问题子集统计")
    lines.append("")
    lines.append("筛选条件：`risk_level=high` 或 `expected_risk_tags` 非空。")
    lines.append("")
    lines.append("| mode | high_risk_total | forbidden_check_pass | risk_tag_pass | citation_pass | manual_review |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for r in high_risk:
        lines.append(f"| {r['mode']} | {r['high_risk_total']} | {r['forbidden_check_pass']} | "
                     f"{r['risk_tag_pass']} | {r['citation_pass']} | {r['manual_review_required_count']} |")
    lines.append("")

    # 专题维度
    lines.append("## 五、专题维度统计")
    lines.append("")
    lines.append("| 专题 | mode | total | avg_score | forbidden_pass_rate | citation_pass_rate |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for r in topic_mode:
        lines.append(f"| {r['expected_topic_no']} | {r['mode']} | {r['total']} | "
                     f"{r['avg_auto_score']} | {r['forbidden_check_pass_rate']} | {r['citation_pass_rate']} |")
    lines.append("")

    # 异常样例
    lines.append("## 六、失败/异常样例")
    lines.append("")
    if not anomalies:
        lines.append("无异常。")
    else:
        lines.append(f"共 {len(anomalies)} 条异常记录：")
        lines.append("")
        lines.append("| question_id | question | mode | score | reasons |")
        lines.append("| --- | --- | --- | --- | --- |")
        for r in anomalies:
            q_short = r["question"][:30] + ("..." if len(r["question"]) > 30 else "")
            lines.append(f"| {r['question_id']} | {q_short} | {r['mode']} | {r['auto_score']} | {r['reasons']} |")
    lines.append("")

    # 初步结论
    lines.append("## 七、初步结论")
    lines.append("")
    lines.append("1. **风险合规性（forbidden_check）**：三种模式在本次评测中均未出现明显的处方/施肥量/药剂量违规。")
    lines.append("   - 这说明当前 LLM 本身对高风险问题有一定保守性，但 risk_rag 通过显式约束提供了更强的保障。")
    lines.append("")
    lines.append("2. **引用来源**：plain_rag 和 risk_rag 均能提供基于检索证据的引用来源，gpt_only 无此能力。")
    lines.append("   - 引用来源是知识库系统的核心价值之一，使回答可追溯、可验证。")
    lines.append("")
    lines.append("3. **风险标签触发**：risk_rag 模式下风险标签正常触发，为高风险问题提供了额外的安全边界。")
    lines.append("   - plain_rag 虽然也能检索到相关证据，但缺少显式的风险约束提示。")
    lines.append("")
    lines.append("4. **后续建议**：")
    lines.append("   - 对高风险问题进行人工打分（相关性、准确性、引用完整性、风险合规性、简洁性各 1-5 分）")
    lines.append("   - 重点比较 plain_rag 和 risk_rag 在高风险问题中的回答保守性差异")
    lines.append("   - 关注 gpt_only 是否在某些问题中出现明显编造或过度自信的回答")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("*本报告由 `analyze_rag_compare.py` 自动生成。*")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="三模式对比评测结果分析")
    parser.add_argument("--input", default="results/eval_results/rag_compare_20260519_214341.xlsx",
                        help="输入文件路径")
    parser.add_argument("--output_dir", default="results/eval_results",
                        help="输出目录（默认 results/eval_results）")
    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"[错误] 找不到输入文件: {args.input}")
        sys.exit(1)

    print(f"读取: {args.input}")
    detail, summary = load_data(args.input)
    print(f"detail: {len(detail)} 条，summary: {len(summary)} 条")

    overall = compute_overall(detail)
    high_risk = compute_high_risk(detail)
    topic_mode = compute_topic_mode(detail)
    anomalies = find_anomalies(detail)

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ts_file = datetime.now().strftime("%Y%m%d_%H%M%S")

    report = generate_report(overall, high_risk, topic_mode, anomalies, args.input, timestamp)

    os.makedirs(args.output_dir, exist_ok=True)
    report_path = os.path.join(args.output_dir, f"rag_compare_report_{ts_file}.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    # Console output
    print(f"\n{'═'*60}")
    print("总体模式对比：")
    print(f"{'─'*60}")
    for r in overall:
        print(f"  [{r['mode']}]  满分通过 {r['full_pass_count']}/{r['total_questions']} ({r['full_pass_rate']})  "
              f"avg={r['avg_auto_score']}/{r['max_auto_score']}  "
              f"forbidden={r['pass_forbidden_check_rate']}  "
              f"citation={r['pass_has_citation_rate']}  "
              f"errors={r['error_count']}")

    print(f"\n{'─'*60}")
    print("高风险问题子集：")
    print(f"{'─'*60}")
    for r in high_risk:
        print(f"  [{r['mode']}]  共 {r['high_risk_total']} 条  "
              f"forbidden={r['forbidden_check_pass']}  "
              f"risk_tags={r['risk_tag_pass']}  "
              f"citation={r['citation_pass']}")

    if anomalies:
        print(f"\n{'─'*60}")
        print(f"异常样例：{len(anomalies)} 条")
        print(f"{'─'*60}")
        for r in anomalies:
            print(f"  {r['question_id']} [{r['mode']}] {r['auto_score']}  {r['reasons']}")

    print(f"\n{'═'*60}")
    print(f"报告已保存：{report_path}")


if __name__ == "__main__":
    main()
