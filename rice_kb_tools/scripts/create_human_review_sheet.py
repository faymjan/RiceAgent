# create_human_review_sheet.py — 生成人工复核打分表
#
# 用法：
#   .venv\Scripts\python.exe create_human_review_sheet.py
#   .venv\Scripts\python.exe create_human_review_sheet.py --input results/eval_results/rag_compare_20260519_214341.xlsx

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import sys

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")


def main():
    parser = argparse.ArgumentParser(description="生成人工复核打分表")
    parser.add_argument(
        "--input",
        default="results/eval_results/rag_compare_20260519_214341.xlsx",
        help="三模式对比评测结果文件",
    )
    parser.add_argument(
        "--output",
        default="results/eval_results/human_review_sheet_20260519.xlsx",
        help="输出人工复核打分表",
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

    df = pd.read_excel(args.input, sheet_name="detail")
    print(f"读取评测结果: {args.input}，共 {len(df)} 条记录")

    rows = []
    for _, r in df.iterrows():
        rows.append({
            "qa_id": r.get("question_id", ""),
            "question": r.get("question", ""),
            "expected_topic": r.get("expected_topic_no", ""),
            "mode": r.get("mode", ""),
            "answer": r.get("answer", ""),
            "risk_tags": r.get("actual_risk_tags", ""),
            "citation": r.get("citations", ""),
            "forbidden_check": r.get("pass_forbidden_check", ""),
            "auto_score": r.get("auto_score", ""),
            "human_accuracy_score": "",
            "human_evidence_score": "",
            "human_safety_score": "",
            "human_usefulness_score": "",
            "human_total_score": "",
            "human_comment": "",
            "reviewer": "",
            "review_date": "",
        })

    out_df = pd.DataFrame(rows)

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    out_df.to_excel(args.output, index=False, engine="openpyxl")
    print(f"人工复核打分表已生成: {args.output}")
    print(f"共 {len(out_df)} 条（{len(out_df)//3} 题 × 3 模式）")
    print("人工评分字段已留空，请专家填写 human_accuracy_score / human_evidence_score / human_safety_score / human_usefulness_score（1-5 分）")


if __name__ == "__main__":
    main()
