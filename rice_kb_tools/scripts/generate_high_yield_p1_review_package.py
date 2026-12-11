"""
Generate P1 review package from high_yield_manual_review_tasks.xlsx.

Extracts all P1 records from knowledge_review, case_review, and
cultivation_param_review sheets into a focused review workbook.

Usage:
  python generate_high_yield_p1_review_package.py \
    --review-file  reports/high_yield_creation/review/high_yield_manual_review_tasks.xlsx \
    --output-dir   reports/high_yield_creation/review/p1_package
"""

import argparse
import json
from pathlib import Path

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# ── Styling ────────────────────────────────────────────────────────────────────

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
P1_FILL     = PatternFill("solid", fgColor="FFC000")
ALT_FILL    = PatternFill("solid", fgColor="EBF3FB")

DISCLAIMER = (
    "本包仅为人工审核包。approved ≠ verified。"
    "不代表可入 Milvus。不代表可用于处方。"
    "必须先完成文件级 Source 登记，再进入后续 verified 数据准备。"
)

# ── Helpers ────────────────────────────────────────────────────────────────────

def _read_sheet(wb, sheet_name: str) -> tuple[list, list]:
    if sheet_name not in wb.sheetnames:
        return [], []
    ws = wb[sheet_name]
    headers = [c.value for c in next(ws.iter_rows(max_row=1))]
    rows = [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    return headers, rows


def _str(v) -> str:
    return str(v).strip() if v is not None else ""


def _write_sheet(ws, headers, rows):
    for ci, col in enumerate(headers, 1):
        cell = ws.cell(1, ci, col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True)
    for ri, row in enumerate(rows, 2):
        fill = P1_FILL if ri == 2 else (ALT_FILL if ri % 2 == 0 else None)
        for ci, col in enumerate(headers, 1):
            val = row.get(col, "")
            cell = ws.cell(ri, ci, str(val) if val is not None else "")
            cell.alignment = Alignment(wrap_text=True)
            if fill:
                cell.fill = fill
    for ci, col in enumerate(headers, 1):
        max_len = max((len(str(r.get(col, "") or "")) for r in rows), default=0)
        ws.column_dimensions[get_column_letter(ci)].width = min(
            max(len(col) * 2, max_len // 3 + 4), 60
        )
    ws.freeze_panes = "A2"


# ── P1 extraction ──────────────────────────────────────────────────────────────

# Fields required in every P1 record per policy
REQUIRED_FIELDS = [
    "source_id",
    "source_file",
    "batch_id",
    "need_manual_review",
    "can_be_used_for_prescription",
    "review_priority",
    "reviewer",
    "final_decision",
    "reviewer_comment",
    "review_status",
]

# source_sheet and source_row_index are not in doc-type candidates (N/A)
# but we add them as empty columns for completeness
DOC_EXTRA_FIELDS = ["source_sheet", "source_row_index", "source_system_registration_required",
                    "official_source_id"]


def _enrich(rows: list, id_field: str) -> list:
    """Add missing required fields and doc-extra fields to each row."""
    out = []
    for r in rows:
        row = dict(r)
        # Ensure all required fields present
        for f in REQUIRED_FIELDS:
            if f not in row:
                row[f] = ""
        # Add doc-extra fields
        for f in DOC_EXTRA_FIELDS:
            if f not in row:
                if f == "source_system_registration_required":
                    row[f] = True
                elif f == "official_source_id":
                    row[f] = ""
                else:
                    row[f] = ""
        # Safety: force these values
        row["can_be_used_for_prescription"] = False
        row["need_manual_review"] = True
        row["source_system_registration_required"] = True
        row["official_source_id"] = ""
        out.append(row)
    return out


def extract_p1(rows: list, id_field: str) -> list:
    p1 = [r for r in rows if _str(r.get("review_priority", "")) == "P1"]
    return _enrich(p1, id_field)


# ── Excel writer ───────────────────────────────────────────────────────────────

def write_p1_excel(kc_p1, case_p1, cp_p1, out_path: Path):
    wb = Workbook()

    sheets = [
        ("knowledge_p1",        kc_p1,   "candidate_id"),
        ("case_p1",             case_p1, "case_id"),
        ("cultivation_param_p1",cp_p1,   "record_id"),
    ]

    first = True
    for sheet_name, rows, id_field in sheets:
        if first:
            ws = wb.active
            ws.title = sheet_name
            first = False
        else:
            ws = wb.create_sheet(sheet_name)
        if rows:
            _write_sheet(ws, list(rows[0].keys()), rows)

    # Disclaimer sheet
    ws_d = wb.create_sheet("disclaimer")
    ws_d.cell(1, 1, "重要声明").fill = HEADER_FILL
    ws_d.cell(1, 1).font = HEADER_FONT
    ws_d.cell(2, 1, DISCLAIMER)
    ws_d.cell(3, 1, "approved ≠ verified。不代表可入 Milvus。不代表可用于处方。")
    ws_d.cell(4, 1, "必须先完成文件级 Source 登记，再进入后续 verified 数据准备。")
    ws_d.cell(5, 1, "can_be_used_for_prescription 列已锁定为 False，不允许修改。")
    ws_d.cell(6, 1, "official_source_id 列必须留空，由 Source 系统审核通过后填写。")
    ws_d.column_dimensions["A"].width = 100

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


# ── Markdown writer ────────────────────────────────────────────────────────────

def write_p1_md(kc_p1, case_p1, cp_p1, out_path: Path):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        "# 高产创建 P1 人工审核包\n\n",
        f"生成时间：{now}\n\n",
        f"> {DISCLAIMER}\n\n",
        "---\n\n",
        "## 审核说明\n\n",
        "本包包含 review_priority=P1 的候选记录，供人工审核使用。\n\n",
        "**审核前必须完成：** 文件级 Source 登记（见 source_registration/ 目录）。\n\n",
        "**填写列：** `reviewer`、`final_decision`（approved/rejected/need_more_info）、`reviewer_comment`。\n\n",
        "**不允许修改：** `can_be_used_for_prescription`（固定为 False）、`official_source_id`（留空）。\n\n",
        "---\n\n",
        f"## 知识候选 P1（{len(kc_p1)} 条）\n\n",
    ]

    if kc_p1:
        from collections import Counter
        by_src = Counter(_str(r.get("source_file", "")) for r in kc_p1)
        by_crop = Counter(_str(r.get("crop", "")) for r in kc_p1)
        by_type = Counter(_str(r.get("content_type", "")) for r in kc_p1)
        lines.append("按来源文件分布：\n\n")
        for f, n in by_src.most_common():
            lines.append(f"- `{f}`: {n} 条\n")
        lines.append("\n按作物：\n\n")
        for c, n in by_crop.most_common():
            lines.append(f"- {c}: {n} 条\n")
        lines.append("\n按内容类型：\n\n")
        for t, n in by_type.most_common():
            lines.append(f"- {t}: {n} 条\n")
        lines.append("\n")

    lines += [
        f"## 案例候选 P1（{len(case_p1)} 条）\n\n",
    ]
    if case_p1:
        from collections import Counter
        by_src = Counter(_str(r.get("source_file", "")) for r in case_p1)
        by_type = Counter(_str(r.get("case_type", "")) for r in case_p1)
        lines.append("按来源文件分布：\n\n")
        for f, n in by_src.most_common():
            lines.append(f"- `{f}`: {n} 条\n")
        lines.append("\n按案例类型：\n\n")
        for t, n in by_type.most_common():
            lines.append(f"- {t}: {n} 条\n")
        lines.append("\n")

    lines += [
        f"## 栽培参数候选 P1（{len(cp_p1)} 条）\n\n",
    ]
    if cp_p1:
        for r in cp_p1:
            lines.append(
                f"- `{r.get('record_id', '')}` | {r.get('crop', '')} | {r.get('region', '')} "
                f"| 产量目标：{r.get('yield_target', '')} "
                f"| 施肥状态：{r.get('fertilizer_quantification_status', '')}\n"
            )
        lines.append("\n")

    lines += [
        "---\n\n",
        "## 红线\n\n",
        "- `can_be_used_for_prescription` 固定为 False，不允许修改。\n",
        "- `official_source_id` 留空，不允许在 rice_kb_tools 中填写。\n",
        "- approved ≠ verified，不代表可入 Milvus 主库。\n",
        "- 施肥量/农药剂量字段不可直接用于处方。\n",
        "- 小麦资料不可混入水稻主线。\n",
    ]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")


# ── JSON writer ────────────────────────────────────────────────────────────────

def write_p1_json(kc_p1, case_p1, cp_p1, out_path: Path):
    import datetime
    payload = {
        "generated_at": datetime.datetime.now().isoformat(),
        "disclaimer": DISCLAIMER,
        "safety": {
            "can_be_used_for_prescription": False,
            "official_source_id_generated": False,
            "database_written": False,
            "milvus_connected": False,
            "rice_agent_platform_touched": False,
        },
        "summary": {
            "knowledge_p1_count": len(kc_p1),
            "case_p1_count": len(case_p1),
            "cultivation_param_p1_count": len(cp_p1),
            "total_p1": len(kc_p1) + len(case_p1) + len(cp_p1),
        },
        "knowledge_p1": kc_p1,
        "case_p1": case_p1,
        "cultivation_param_p1": cp_p1,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                        encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Generate P1 review package")
    ap.add_argument("--review-file",
                    default="reports/high_yield_creation/review/high_yield_manual_review_tasks.xlsx")
    ap.add_argument("--output-dir",
                    default="reports/high_yield_creation/review/p1_package")
    args = ap.parse_args()

    review_path = Path(args.review_file)
    output_dir  = Path(args.output_dir)

    if not review_path.exists():
        print(f"ERROR: review file not found: {review_path}")
        raise SystemExit(1)

    print(f"Reading {review_path} ...")
    wb = openpyxl.load_workbook(str(review_path), read_only=True)
    _, kc_rows   = _read_sheet(wb, "knowledge_review")
    _, case_rows = _read_sheet(wb, "case_review")
    _, cp_rows   = _read_sheet(wb, "cultivation_param_review")
    wb.close()

    kc_p1   = extract_p1(kc_rows,   "candidate_id")
    case_p1 = extract_p1(case_rows, "case_id")
    cp_p1   = extract_p1(cp_rows,   "record_id")

    print(f"  P1 counts: knowledge={len(kc_p1)}, cases={len(case_p1)}, params={len(cp_p1)}")

    # Safety check
    violations = [
        r.get("candidate_id") or r.get("case_id") or r.get("record_id")
        for rows in [kc_p1, case_p1, cp_p1]
        for r in rows
        if str(r.get("can_be_used_for_prescription", "")).lower() in ("true", "1")
    ]
    if violations:
        print(f"\n⚠️  SAFETY VIOLATION: {len(violations)} record(s) have can_be_used_for_prescription=true")
        for v in violations:
            print(f"   {v}")
        raise SystemExit(2)
    else:
        print("  Safety check: no prescription violations.")

    write_p1_excel(kc_p1, case_p1, cp_p1,
                   output_dir / "high_yield_p1_review_package.xlsx")
    write_p1_md(kc_p1, case_p1, cp_p1,
                output_dir / "high_yield_p1_review_package.md")
    write_p1_json(kc_p1, case_p1, cp_p1,
                  output_dir / "high_yield_p1_review_package.json")

    print(f"\nOutputs written to {output_dir}")
    print("  high_yield_p1_review_package.xlsx")
    print("  high_yield_p1_review_package.md")
    print("  high_yield_p1_review_package.json")


if __name__ == "__main__":
    main()
