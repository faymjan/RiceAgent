# build_curated_rules_v2.py — 从专家审核表构建 curated v2 正式规则
#
# 用法：
#   .venv\Scripts\python.exe scripts\build_curated_rules_v2.py

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
os.chdir(_PROJECT_ROOT)

if _sys.stdout.encoding and _sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    _sys.stdout.reconfigure(errors="replace")

from datetime import datetime
from pathlib import Path

import pandas as pd

REVIEW_RULE_ITEMS = "data/curated/expert_review_rule_items_v1.xlsx"
REVIEW_RISK_BOUNDARIES = "data/curated/expert_review_risk_boundaries_v1.xlsx"
OUT_RULE_ITEMS = "data/curated/curated_rule_items_v2.xlsx"
OUT_RISK_BOUNDARIES = "data/curated/curated_risk_boundaries_v2.xlsx"
REPORT = "results/reports/curated_rules_v2_build_report_20260521.md"

# Original rule_items columns (without review fields)
RULE_ITEMS_COLS = [
    "rule_id", "rule_name", "category", "condition_expr", "action",
    "priority", "risk_level", "constraint", "source", "data_status",
]
RISK_BOUNDARIES_COLS = [
    "boundary_id", "risk_type", "parameter", "lower_safe", "upper_safe",
    "unit", "consequence", "mitigation", "source", "data_status",
]
REVIEW_COLS = [
    "reviewer", "review_date", "review_status", "review_comment",
    "agronomic_validity_score", "risk_control_score", "source_reliability_score",
    "suggested_revision", "approved_for_v2",
]


def _status_counts(df: pd.DataFrame) -> dict:
    counts = df["review_status"].fillna("pending").value_counts().to_dict()
    for s in ("pending", "approved", "revise", "rejected"):
        counts.setdefault(s, 0)
    return counts


def _filter_approved(df: pd.DataFrame) -> pd.DataFrame:
    mask = (
        df["review_status"].fillna("").str.strip().str.lower() == "approved"
    ) & (
        df["approved_for_v2"].fillna("").str.strip().str.lower() == "yes"
    )
    return df[mask]


def _build_one(
    review_path: str,
    sheet: str,
    base_cols: list[str],
    out_path: str,
    label: str,
) -> tuple[dict, int]:
    df = pd.read_excel(review_path, sheet_name=sheet)
    counts = _status_counts(df)
    total = len(df)

    approved = _filter_approved(df)
    n_approved = len(approved)

    if n_approved == 0:
        print(f"  {label}: 无 approved 记录，跳过写入 v2")
        return counts, 0

    # Keep only base columns, update data_status to curated_v2
    out_cols = [c for c in base_cols if c in approved.columns]
    df_out = approved[out_cols].copy()
    df_out["data_status"] = "curated_v2"

    # Also write review_summary sheet
    review_summary_cols = [base_cols[0]] + [c for c in REVIEW_COLS if c in approved.columns]
    df_review = approved[[c for c in review_summary_cols if c in approved.columns]].copy()

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(str(out), engine="openpyxl") as writer:
        df_out.to_excel(writer, sheet_name=sheet, index=False)
        df_review.to_excel(writer, sheet_name="review_summary", index=False)

    print(f"  {label}: {n_approved}/{total} approved → {out_path}")
    return counts, n_approved


def main():
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    print(f"构建 curated v2 规则  {now}")
    print(f"{'─'*60}")

    ri_counts, ri_written = _build_one(
        REVIEW_RULE_ITEMS, "rule_items", RULE_ITEMS_COLS, OUT_RULE_ITEMS, "rule_items"
    )
    rb_counts, rb_written = _build_one(
        REVIEW_RISK_BOUNDARIES, "risk_boundaries", RISK_BOUNDARIES_COLS,
        OUT_RISK_BOUNDARIES, "risk_boundaries"
    )

    # Generate report
    lines = [
        "# curated v2 规则构建报告",
        "",
        f"生成时间：{now}",
        f"输入（rule_items）：{REVIEW_RULE_ITEMS}",
        f"输入（risk_boundaries）：{REVIEW_RISK_BOUNDARIES}",
        "",
        "---",
        "",
        "## rule_items 审核统计",
        "",
        "| 状态 | 数量 |",
        "| --- | --- |",
    ]
    ri_total = sum(ri_counts.values())
    for s in ("approved", "revise", "rejected", "pending"):
        lines.append(f"| {s} | {ri_counts.get(s, 0)} |")
    lines += [
        f"| **合计** | **{ri_total}** |",
        "",
    ]

    if ri_written > 0:
        lines += [
            f"写入 v2：**{ri_written} 条** → `{OUT_RULE_ITEMS}`",
            "",
        ]
    else:
        lines += [
            "**尚无专家审核通过记录，暂不能生成 curated v2 正式规则（rule_items）。**",
            "",
            "请专家填写 `expert_review_rule_items_v1.xlsx`，将 `review_status` 设为 `approved`",
            "且 `approved_for_v2` 设为 `yes` 后，重新运行本脚本。",
            "",
        ]

    lines += [
        "## risk_boundaries 审核统计",
        "",
        "| 状态 | 数量 |",
        "| --- | --- |",
    ]
    rb_total = sum(rb_counts.values())
    for s in ("approved", "revise", "rejected", "pending"):
        lines.append(f"| {s} | {rb_counts.get(s, 0)} |")
    lines += [
        f"| **合计** | **{rb_total}** |",
        "",
    ]

    if rb_written > 0:
        lines += [
            f"写入 v2：**{rb_written} 条** → `{OUT_RISK_BOUNDARIES}`",
            "",
        ]
    else:
        lines += [
            "**尚无专家审核通过记录，暂不能生成 curated v2 正式规则（risk_boundaries）。**",
            "",
            "请专家填写 `expert_review_risk_boundaries_v1.xlsx`，将 `review_status` 设为 `approved`",
            "且 `approved_for_v2` 设为 `yes` 后，重新运行本脚本。",
            "",
        ]

    lines += [
        "---",
        "",
        "## 结论",
        "",
    ]
    if ri_written == 0 and rb_written == 0:
        lines += [
            "当前专家审核表中无任何 approved 记录，curated v2 正式规则**尚未生成**。",
            "",
            "下一步：",
            "1. 请农业专家逐条审核 `expert_review_rule_items_v1.xlsx` 和 `expert_review_risk_boundaries_v1.xlsx`",
            "2. 填写 `review_status`（approved/revise/rejected）、评分字段和 `approved_for_v2`",
            "3. 重新运行本脚本生成 curated v2",
        ]
    else:
        lines += [
            f"curated v2 已生成：rule_items {ri_written} 条，risk_boundaries {rb_written} 条。",
            "",
            "**注意**：curated v2 仅包含专家明确 approved 的记录，",
            "pending/revise/rejected 记录不会自动写入 v2。",
        ]

    rpt_path = Path(REPORT)
    rpt_path.parent.mkdir(parents=True, exist_ok=True)
    rpt_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n报告: {rpt_path}")

    print(f"\n{'═'*60}")
    print(f"rule_items:      approved={ri_counts.get('approved',0)}  written={ri_written}")
    print(f"risk_boundaries: approved={rb_counts.get('approved',0)}  written={rb_written}")


if __name__ == "__main__":
    main()
