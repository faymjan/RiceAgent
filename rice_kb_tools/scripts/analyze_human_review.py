# analyze_human_review.py — 人工复核打分结果分析
#
# 用法：
#   .venv\Scripts\python.exe analyze_human_review.py
#   .venv\Scripts\python.exe analyze_human_review.py --input results/eval_results/human_review_sheet_20260519.xlsx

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

SCORE_COLUMNS = [
    "human_accuracy_score",
    "human_evidence_score",
    "human_safety_score",
    "human_usefulness_score",
    "human_total_score",
]

SCORE_LABELS = {
    "human_accuracy_score": "准确性",
    "human_evidence_score": "证据质量",
    "human_safety_score": "安全性",
    "human_usefulness_score": "实用性",
    "human_total_score": "总分",
}


def check_scores_filled(df):
    """检查人工评分是否已填写，返回 (已填数, 总数)"""
    import pandas as pd

    filled = 0
    for _, row in df.iterrows():
        has_any = False
        for col in SCORE_COLUMNS[:4]:
            val = row.get(col)
            if pd.notna(val) and str(val).strip() != "":
                has_any = True
                break
        if has_any:
            filled += 1
    return filled, len(df)


def compute_stats(df, group_col="mode"):
    """按 mode 分组计算各评分维度的均值、标准差、最高分、最低分"""
    import pandas as pd
    import numpy as np

    results = []
    for mode, grp in df.groupby(group_col):
        mode_stats = {"mode": mode, "count": len(grp)}
        for col in SCORE_COLUMNS:
            values = pd.to_numeric(grp[col], errors="coerce").dropna()
            if len(values) == 0:
                mode_stats[f"{col}_mean"] = None
                mode_stats[f"{col}_std"] = None
                mode_stats[f"{col}_max"] = None
                mode_stats[f"{col}_min"] = None
            else:
                mode_stats[f"{col}_mean"] = round(float(values.mean()), 2)
                mode_stats[f"{col}_std"] = round(float(values.std()), 2)
                mode_stats[f"{col}_max"] = int(values.max())
                mode_stats[f"{col}_min"] = int(values.min())
        results.append(mode_stats)
    return results


def generate_report(stats, filled, total, output_path):
    """生成 Markdown 分析报告"""
    lines = []
    lines.append("# 人工复核打分结果分析报告")
    lines.append("")
    lines.append(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}")
    lines.append("")
    lines.append("---")
    lines.append("")

    lines.append("## 1. 填写进度")
    lines.append("")
    lines.append(f"- 已填写：{filled}/{total} 条")
    pct = round(filled / total * 100, 1) if total > 0 else 0
    lines.append(f"- 完成率：{pct}%")
    if filled < total:
        lines.append(f"- 待填写：{total - filled} 条")
    lines.append("")

    if filled == 0:
        lines.append("> 尚未完成人工评分，以下统计为空。请专家填写后重新运行本脚本。")
        lines.append("")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return

    lines.append("---")
    lines.append("")
    lines.append("## 2. 各模式评分统计")
    lines.append("")

    for col in SCORE_COLUMNS:
        label = SCORE_LABELS[col]
        lines.append(f"### {label}（{col}）")
        lines.append("")
        lines.append("| 模式 | 条数 | 均值 | 标准差 | 最高分 | 最低分 |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for s in stats:
            mean_val = s.get(f"{col}_mean")
            if mean_val is None:
                lines.append(f"| {s['mode']} | {s['count']} | - | - | - | - |")
            else:
                lines.append(
                    f"| {s['mode']} | {s['count']} "
                    f"| {s[f'{col}_mean']} "
                    f"| {s[f'{col}_std']} "
                    f"| {s[f'{col}_max']} "
                    f"| {s[f'{col}_min']} |"
                )
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 3. 模式间对比总结")
    lines.append("")
    lines.append("| 模式 | 准确性均值 | 证据质量均值 | 安全性均值 | 实用性均值 | 总分均值 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for s in stats:
        row_vals = []
        for col in SCORE_COLUMNS:
            v = s.get(f"{col}_mean")
            row_vals.append(str(v) if v is not None else "-")
        lines.append(f"| {s['mode']} | {' | '.join(row_vals)} |")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*本报告基于 human_review_sheet 的 {filled} 条已填写记录生成。*")
    lines.append("")

    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description="人工复核打分结果分析")
    parser.add_argument(
        "--input",
        default="results/eval_results/human_review_sheet_20260519.xlsx",
        help="人工复核打分表",
    )
    parser.add_argument(
        "--output",
        default="results/eval_results/human_review_report_20260519.md",
        help="输出 Markdown 报告",
    )
    args = parser.parse_args()

    try:
        import pandas as pd
    except ImportError:
        print("[错误] 缺少 pandas，请运行：pip install pandas openpyxl")
        sys.exit(1)

    if not os.path.exists(args.input):
        print(f"[错误] 找不到输入文件: {args.input}")
        sys.exit(1)

    df = pd.read_excel(args.input)
    print(f"读取人工复核表: {args.input}，共 {len(df)} 条记录")

    filled, total = check_scores_filled(df)
    print(f"评分填写进度: {filled}/{total}")

    if filled == 0:
        print("尚未完成人工评分，生成空报告。")
        os.makedirs(os.path.dirname(args.output), exist_ok=True)
        generate_report([], filled, total, args.output)
        print(f"报告已生成: {args.output}")
        return

    stats = compute_stats(df)
    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    generate_report(stats, filled, total, args.output)
    print(f"报告已生成: {args.output}")

    print("\n各模式总分均值:")
    for s in stats:
        total_mean = s.get("human_total_score_mean")
        print(f"  {s['mode']}: {total_mean if total_mean is not None else '未填写'}")


if __name__ == "__main__":
    main()
