"""
Generate Source registration package for high-yield creation documents.

Classifies all 7 source files into three categories:
  1. Ready to register — submit to Source system manually
  2. OCR pending — image-only, register after OCR
  3. Hold / low priority — not urgent

Usage:
  python generate_high_yield_source_registration_package.py \
    --review-file  reports/high_yield_creation/review/high_yield_manual_review_tasks.xlsx \
    --registry-file output/candidates/high_yield_creation/source_registry_candidate.xlsx \
    --output-dir   reports/high_yield_creation/source_registration
"""

import argparse
import json
from pathlib import Path

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# ── Styling ────────────────────────────────────────────────────────────────────

HEADER_FILL  = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT  = Font(bold=True, color="FFFFFF", size=10)
CAT1_FILL    = PatternFill("solid", fgColor="E2EFDA")   # green-ish: ready
CAT2_FILL    = PatternFill("solid", fgColor="FFF2CC")   # yellow: OCR pending
CAT3_FILL    = PatternFill("solid", fgColor="F2F2F2")   # grey: hold
ALT_FILL     = PatternFill("solid", fgColor="EBF3FB")

DISCLAIMER = (
    "⚠️  SRC-PENDING-HY-xxxxxx 不是正式 source_id。"
    "official_source_id 只能由水稻管理系统 / Source 登记系统审核通过后填写。"
    "rice_kb_tools 不允许生成正式 source_id。"
)

# ── Helpers ────────────────────────────────────────────────────────────────────

def _read_sheet(path: Path, sheet: str) -> tuple[list, list]:
    wb = openpyxl.load_workbook(str(path), read_only=True)
    ws = wb[sheet] if sheet in wb.sheetnames else wb.active
    headers = [c.value for c in next(ws.iter_rows(max_row=1))]
    rows = [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    wb.close()
    return headers, rows


def _str(v) -> str:
    return str(v).strip() if v is not None else ""


def _write_sheet(ws, headers, rows, row_fill=None):
    for ci, col in enumerate(headers, 1):
        cell = ws.cell(1, ci, col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True)
    for ri, row in enumerate(rows, 2):
        fill = row_fill or (ALT_FILL if ri % 2 == 0 else None)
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


# ── Classification logic ───────────────────────────────────────────────────────

# Metadata for all 7 files — derived from source_registry_candidate.xlsx
# and cross-referenced with source_review sheet.
# Sorted by registration priority (P1 rice files first).
FILE_META_ORDER = [
    "SRC-PENDING-HY-000004",  # 水稻高产创建.doc — P1 rice, 306K chars
    "SRC-PENDING-HY-000005",  # 江西早晚稻-5.pdf — P1 rice, 8K chars
    "SRC-PENDING-HY-000007",  # 淮北地区宁粳4号...doc — P1 rice, 10K chars
    "SRC-PENDING-HY-000003",  # 模式构建（苏中稻麦）.pptx — P2
    "SRC-PENDING-HY-000006",  # 沿江及江南地区模式构建.pptx — P2
    "SRC-PENDING-HY-000001",  # 2010-2011小麦高产创建...doc — P2 wheat
    "SRC-PENDING-HY-000002",  # 摘录王龙俊PPT-小麦施肥.docx — OCR needed
]


def classify_sources(src_review_rows, registry_rows, kc_rows, case_rows, cp_rows):
    from collections import Counter
    kc_by_sid   = Counter(_str(r.get("source_id")) for r in kc_rows)
    case_by_sid = Counter(_str(r.get("source_id")) for r in case_rows)
    cp_by_sid   = Counter(_str(r.get("source_id")) for r in cp_rows)

    # Build registry lookup
    reg_by_sid = {_str(r["source_id_pending"]): r for r in registry_rows}
    rev_by_sid = {_str(r["source_id"]): r for r in src_review_rows}

    cat1, cat2, cat3 = [], [], []

    for sid in FILE_META_ORDER:
        reg = reg_by_sid.get(sid, {})
        rev = rev_by_sid.get(sid, {})

        fname   = _str(reg.get("file_name", ""))
        title   = _str(reg.get("source_title", ""))
        crop    = _str(reg.get("main_crop", ""))
        region  = _str(reg.get("main_region", ""))
        year    = _str(reg.get("publish_year", ""))
        char_c  = int(reg.get("char_count", 0) or 0)
        image   = _str(reg.get("image_only_suspected", "")).lower() == "true"
        priority_num = int(reg.get("priority", 9) or 9)
        ext     = fname.rsplit(".", 1)[-1].lower() if "." in fname else "unknown"

        kc_cnt   = kc_by_sid.get(sid, 0)
        case_cnt = case_by_sid.get(sid, 0)
        cp_cnt   = cp_by_sid.get(sid, 0)
        total_candidates = kc_cnt + case_cnt + cp_cnt

        rev_priority = _str(rev.get("review_priority", ""))
        action       = _str(rev.get("recommended_action", ""))

        if image or char_c == 0:
            cat2.append({
                "source_file": fname,
                "source_id_pending": sid,
                "document_type": ext,
                "crop": crop,
                "region": region,
                "need_ocr": True,
                "暂缓原因": "image-only 文档，文本提取字符数为 0，需先完成 OCR",
                "后续动作": "完成 OCR 后重新运行 extract_high_yield_candidates.py，再提交 Source 登记",
                "related_candidate_count": total_candidates,
                "official_source_id": "",
            })
            continue

        # Files with missing publish_year but otherwise extractable
        missing_meta = _str(rev.get("missing_fields", ""))
        if missing_meta and action == "fill_missing_metadata":
            # Still register — just note the missing fields
            registration_note = f"缺少元数据字段：{missing_meta}，登记时需人工补充"
        else:
            registration_note = ""

        # Determine category
        if priority_num <= 2 or rev_priority in ("P0", "P1"):
            # Cat1: ready to register (P0 here means missing metadata, not image-only)
            cat1.append({
                "序号": len(cat1) + 1,
                "source_file": fname,
                "source_id_pending": sid,
                "source_title": title,
                "document_type": ext,
                "crop": crop,
                "region": region,
                "publish_year": year,
                "char_count": char_c,
                "priority": priority_num,
                "need_ocr": False,
                "source_register_action": "手动上传至水稻管理系统 / Source 登记系统",
                "review_status": "pending",
                "registration_note": registration_note,
                "related_candidate_count": total_candidates,
                "related_knowledge_count": kc_cnt,
                "related_case_count": case_cnt,
                "related_cultivation_param_count": cp_cnt,
                "suggested_source_system_action": "upload_and_register",
                "official_source_id": "",
            })
        else:
            # Cat3: wheat priority=3, lower urgency
            cat3.append({
                "source_file": fname,
                "source_id_pending": sid,
                "source_title": title,
                "document_type": ext,
                "crop": crop,
                "region": region,
                "publish_year": year,
                "priority": priority_num,
                "原因": "小麦资料，优先级 3，不在本轮水稻主线优先登记范围",
                "后续建议": "完成水稻主线 P1 文件登记后，再处理小麦资料",
                "related_candidate_count": total_candidates,
                "official_source_id": "",
            })

    # Re-number cat1
    for i, r in enumerate(cat1, 1):
        r["序号"] = i

    return cat1, cat2, cat3


# ── Excel writer ───────────────────────────────────────────────────────────────

def write_registration_excel(cat1, cat2, cat3, out_path: Path):
    wb = Workbook()

    # Sheet 1: ready_to_register
    ws1 = wb.active
    ws1.title = "ready_to_register"
    if cat1:
        _write_sheet(ws1, list(cat1[0].keys()), cat1, row_fill=None)
        # Color all data rows green
        for ri in range(2, len(cat1) + 2):
            for ci in range(1, len(cat1[0]) + 1):
                ws1.cell(ri, ci).fill = CAT1_FILL

    # Sheet 2: ocr_pending
    ws2 = wb.create_sheet("ocr_pending")
    if cat2:
        _write_sheet(ws2, list(cat2[0].keys()), cat2, row_fill=CAT2_FILL)

    # Sheet 3: hold_low_priority
    ws3 = wb.create_sheet("hold_low_priority")
    if cat3:
        _write_sheet(ws3, list(cat3[0].keys()), cat3, row_fill=CAT3_FILL)

    # Sheet 4: disclaimer
    ws4 = wb.create_sheet("disclaimer")
    ws4.cell(1, 1, "重要声明").fill = HEADER_FILL
    ws4.cell(1, 1).font = HEADER_FONT
    ws4.cell(2, 1, DISCLAIMER)
    ws4.cell(3, 1, "official_source_id 列必须留空，由水稻管理系统 / Source 登记系统审核通过后填写。")
    ws4.cell(4, 1, "rice_kb_tools 不允许生成正式 source_id。")
    ws4.cell(5, 1, "P1 候选记录审核通过 ≠ Source 文件审核通过。")
    ws4.cell(6, 1, "Source 文件审核通过 ≠ 候选记录 verified。")
    ws4.column_dimensions["A"].width = 100

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


# ── Markdown writer ────────────────────────────────────────────────────────────

def write_registration_md(cat1, cat2, cat3, out_path: Path):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        "# 高产创建 Source 登记包\n\n",
        f"生成时间：{now}\n\n",
        f"> {DISCLAIMER}\n\n",
        "---\n\n",
        f"## 第一类：需要手动去水稻管理系统登记的文件（{len(cat1)} 个）\n\n",
        "这些文件文本可提取，元数据基本完整（或可补充），请按序号逐一上传至 Source 登记系统。\n\n",
        "| 序号 | 文件名 | source_id_pending | 作物 | 地区 | 年份 | 关联候选数 (kc/case/cp) | 登记备注 |\n",
        "|---|---|---|---|---|---|---|---|\n",
    ]
    for r in cat1:
        note = r.get("registration_note", "") or "—"
        lines.append(
            f"| {r['序号']} | `{r['source_file']}` | `{r['source_id_pending']}` "
            f"| {r['crop']} | {r['region']} | {r['publish_year']} "
            f"| {r['related_knowledge_count']}/{r['related_case_count']}/{r['related_cultivation_param_count']} "
            f"| {note} |\n"
        )

    lines += [
        "\n**登记操作说明：**\n\n",
        "1. 打开水稻管理系统 / Source 登记系统。\n",
        "2. 按上表序号逐一上传文件。\n",
        "3. 填写 source_title、crop、region、publish_year 等元数据（缺失字段见登记备注列）。\n",
        "4. 提交审核，等待系统生成 official_source_id。\n",
        "5. 获得 official_source_id 后，填入本表 `official_source_id` 列，并更新候选表。\n",
        "6. **不要在 rice_kb_tools 中自行填写 official_source_id。**\n\n",
        "---\n\n",
        f"## 第二类：暂不登记，需 OCR 后续处理的文件（{len(cat2)} 个）\n\n",
        "| 文件名 | source_id_pending | 暂缓原因 | 后续动作 | 关联候选数 |\n",
        "|---|---|---|---|---|\n",
    ]
    for r in cat2:
        lines.append(
            f"| `{r['source_file']}` | `{r['source_id_pending']}` "
            f"| {r['暂缓原因']} | {r['后续动作']} | {r['related_candidate_count']} |\n"
        )

    lines += [
        "\n---\n\n",
        f"## 第三类：暂不优先登记的文件（{len(cat3)} 个）\n\n",
        "| 文件名 | source_id_pending | 原因 | 后续建议 | 关联候选数 |\n",
        "|---|---|---|---|---|\n",
    ]
    for r in cat3:
        lines.append(
            f"| `{r['source_file']}` | `{r['source_id_pending']}` "
            f"| {r['原因']} | {r['后续建议']} | {r['related_candidate_count']} |\n"
        )

    lines += [
        "\n---\n\n",
        "## 重要声明\n\n",
        f"- {DISCLAIMER}\n",
        "- `official_source_id` 列必须留空，由 Source 系统审核通过后填写。\n",
        "- P1 候选记录审核通过 ≠ Source 文件审核通过。\n",
        "- Source 文件审核通过 ≠ 候选记录 verified。\n",
        "- 所有候选记录保持 `can_be_used_for_prescription=false`。\n",
    ]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")


# ── JSON writer ────────────────────────────────────────────────────────────────

def write_registration_json(cat1, cat2, cat3, out_path: Path):
    import datetime
    payload = {
        "generated_at": datetime.datetime.now().isoformat(),
        "disclaimer": DISCLAIMER,
        "safety": {
            "official_source_id_generated": False,
            "database_written": False,
            "milvus_connected": False,
            "rice_agent_platform_touched": False,
        },
        "ready_to_register": cat1,
        "ocr_pending": cat2,
        "hold_low_priority": cat3,
        "summary": {
            "ready_to_register_count": len(cat1),
            "ocr_pending_count": len(cat2),
            "hold_count": len(cat3),
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                        encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Generate Source registration package")
    ap.add_argument("--review-file",
                    default="reports/high_yield_creation/review/high_yield_manual_review_tasks.xlsx")
    ap.add_argument("--registry-file",
                    default="output/candidates/high_yield_creation/source_registry_candidate.xlsx")
    ap.add_argument("--output-dir",
                    default="reports/high_yield_creation/source_registration")
    args = ap.parse_args()

    review_path   = Path(args.review_file)
    registry_path = Path(args.registry_file)
    output_dir    = Path(args.output_dir)

    for p in [review_path, registry_path]:
        if not p.exists():
            print(f"ERROR: required file not found: {p}")
            raise SystemExit(1)

    print("Reading source data...")
    _, src_review = _read_sheet(review_path, "source_review")
    _, registry   = _read_sheet(registry_path, "source_registry_candidate")
    _, kc_rows    = _read_sheet(review_path, "knowledge_review")
    _, case_rows  = _read_sheet(review_path, "case_review")
    _, cp_rows    = _read_sheet(review_path, "cultivation_param_review")

    print(f"  sources={len(src_review)}, registry={len(registry)}")
    print(f"  knowledge={len(kc_rows)}, cases={len(case_rows)}, params={len(cp_rows)}")

    cat1, cat2, cat3 = classify_sources(src_review, registry, kc_rows, case_rows, cp_rows)

    print(f"\nClassification:")
    print(f"  Category 1 (ready to register): {len(cat1)}")
    for r in cat1:
        print(f"    [{r['序号']}] {r['source_file']} | kc={r['related_knowledge_count']} case={r['related_case_count']} cp={r['related_cultivation_param_count']}")
    print(f"  Category 2 (OCR pending): {len(cat2)}")
    for r in cat2:
        print(f"    {r['source_file']}")
    print(f"  Category 3 (hold): {len(cat3)}")
    for r in cat3:
        print(f"    {r['source_file']}")

    write_registration_excel(cat1, cat2, cat3,
                             output_dir / "high_yield_source_registration_package.xlsx")
    write_registration_md(cat1, cat2, cat3,
                          output_dir / "high_yield_source_registration_package.md")
    write_registration_json(cat1, cat2, cat3,
                            output_dir / "high_yield_source_registration_package.json")

    print(f"\nOutputs written to {output_dir}")
    print("  high_yield_source_registration_package.xlsx")
    print("  high_yield_source_registration_package.md")
    print("  high_yield_source_registration_package.json")
    print("\n[DISCLAIMER] SRC-PENDING-HY-xxxxxx is not an official source_id.")


if __name__ == "__main__":
    main()
