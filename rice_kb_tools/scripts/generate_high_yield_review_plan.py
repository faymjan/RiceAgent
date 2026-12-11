"""
Generate manual review plan for high-yield creation candidate tables.

Usage:
  python generate_high_yield_review_plan.py \
    --input-dir  output/candidates/high_yield_creation \
    --output-dir reports/high_yield_creation/review
"""

import argparse
import json
import re
from pathlib import Path

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# ── Styling ────────────────────────────────────────────────────────────────────

FILLS = {
    "header": PatternFill("solid", fgColor="1F4E79"),
    "P0":     PatternFill("solid", fgColor="FF0000"),
    "P1":     PatternFill("solid", fgColor="FFC000"),
    "P2":     PatternFill("solid", fgColor="FFFF99"),
    "P3":     PatternFill("solid", fgColor="D9D9D9"),
    "DROP":   PatternFill("solid", fgColor="808080"),
    "alt":    PatternFill("solid", fgColor="EBF3FB"),
}
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
P0_FONT = Font(bold=True, color="FFFFFF", size=10)

WHEAT_CROPS = {"小麦", "wheat"}
RICE_WHEAT_CROPS = {"稻麦"}

# ── Helpers ────────────────────────────────────────────────────────────────────

def _read_xlsx(path: Path) -> tuple[list[str], list[dict]]:
    wb = openpyxl.load_workbook(str(path), read_only=True)
    ws = wb.active
    headers = [c.value for c in next(ws.iter_rows(max_row=1))]
    rows = [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    wb.close()
    return headers, rows


def _has_tag(risk_tags: str, tag: str) -> bool:
    return tag in str(risk_tags or "")


def _is_image_only(row: dict) -> bool:
    return str(row.get("image_only_suspected", "")).lower() == "true"


def _char_count(row: dict) -> int:
    try:
        return int(row.get("char_count", 0) or 0)
    except (ValueError, TypeError):
        return 0


def _write_sheet(ws, headers: list, rows: list, priority_col: str = None):
    for ci, col in enumerate(headers, 1):
        cell = ws.cell(1, ci, col)
        cell.fill = FILLS["header"]
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True)

    for ri, row in enumerate(rows, 2):
        pri = row.get(priority_col, "") if priority_col else ""
        row_fill = FILLS.get(pri, FILLS["alt"] if ri % 2 == 0 else None)
        for ci, col in enumerate(headers, 1):
            val = row.get(col, "")
            cell = ws.cell(ri, ci, str(val) if val is not None else "")
            cell.alignment = Alignment(wrap_text=True)
            if row_fill:
                cell.fill = row_fill
            if pri == "P0" and col == priority_col:
                cell.font = P0_FONT

    for ci, col in enumerate(headers, 1):
        max_len = max((len(str(r.get(col, "") or "")) for r in rows), default=0)
        ws.column_dimensions[get_column_letter(ci)].width = min(
            max(len(col) * 2, max_len // 3 + 4), 55
        )
    ws.freeze_panes = "A2"


# ── Source review ──────────────────────────────────────────────────────────────

def build_source_review(rows: list) -> list:
    out = []
    for row in rows:
        sid = str(row.get("source_id_pending", "") or "")
        title = str(row.get("source_title", "") or "")
        fname = str(row.get("file_name", "") or "")
        crop = str(row.get("main_crop", "") or "")
        region = str(row.get("main_region", "") or "")
        year = str(row.get("publish_year", "") or "")
        char_count = _char_count(row)
        image_only = _is_image_only(row)
        risk_tags = str(row.get("risk_tags", "") or "")
        priority_val = int(row.get("priority", 9) or 9)

        missing = []
        if not title or title in ("未知", ""):
            missing.append("source_title")
        if region in ("未知", ""):
            missing.append("region")
        if crop in ("未知", ""):
            missing.append("crop")
        if year in ("未知", ""):
            missing.append("publish_year")

        if image_only:
            review_priority = "P0"
            recommended_action = "manual_ocr_required"
            extractable_status = "image_only"
        elif char_count == 0:
            review_priority = "P0"
            recommended_action = "manual_ocr_required"
            extractable_status = "empty"
        elif missing:
            review_priority = "P0"
            recommended_action = "fill_missing_metadata"
            extractable_status = "partial"
        elif priority_val == 1 and char_count > 1000:
            review_priority = "P1"
            recommended_action = "register_in_source_system"
            extractable_status = "good"
        elif priority_val == 2:
            review_priority = "P1"
            recommended_action = "register_in_source_system"
            extractable_status = "good" if char_count > 200 else "sparse"
        elif priority_val == 3:
            review_priority = "P2"
            recommended_action = "register_in_source_system"
            extractable_status = "good" if char_count > 1000 else "sparse"
        else:
            review_priority = "P3"
            recommended_action = "low_value_hold"
            extractable_status = "unknown"

        out.append({
            "source_id": sid,
            "source_title": title,
            "source_file": fname,
            "source_type": fname.rsplit(".", 1)[-1].lower() if "." in fname else "unknown",
            "crop": crop,
            "region": region,
            "publish_year": year,
            "char_count": char_count,
            "extractable_text_status": extractable_status,
            "image_only": image_only,
            "authorization_status": "pending",
            "review_priority": review_priority,
            "missing_fields": "; ".join(missing) if missing else "",
            "recommended_action": recommended_action,
            "risk_tags": risk_tags,
            "need_manual_review": True,
            "can_be_used_for_prescription": False,
            "reviewer": "",
            "final_decision": "",
            "reviewer_comment": "",
            "review_status": "pending",
        })
    return out


# ── Knowledge review ───────────────────────────────────────────────────────────

def build_knowledge_review(rows: list) -> list:
    out = []
    seen_excerpts: dict[str, str] = {}

    for row in rows:
        cid = str(row.get("candidate_id", "") or "")
        sid = str(row.get("source_id_pending", "") or "")
        fname = str(row.get("source_file", "") or "")
        title = str(row.get("source_title", "") or "")
        crop = str(row.get("main_crop", "") or "")
        region = str(row.get("main_region", "") or "")
        year = str(row.get("publish_year", "") or "")
        content_type = str(row.get("content_type", "") or "")
        excerpt = str(row.get("text_excerpt", "") or "")
        kw_hits = str(row.get("keyword_hits", "") or "")
        risk_tags = str(row.get("risk_tags", "") or "")
        chunk_idx = row.get("chunk_index", "")
        batch_id = str(row.get("batch_id", "") or "")

        is_wheat = crop in WHEAT_CROPS
        is_rice_wheat = crop in RICE_WHEAT_CROPS
        has_fert_risk = _has_tag(risk_tags, "fertilization_candidate")
        has_pest_risk = _has_tag(risk_tags, "pesticide_advice_candidate")
        excerpt_key = excerpt[:80].strip()
        is_duplicate = excerpt_key in seen_excerpts
        if not is_duplicate:
            seen_excerpts[excerpt_key] = cid

        text_len = len(excerpt)

        if text_len < 30:
            review_priority = "DROP"
            review_decision = "reject_low_value"
        elif is_duplicate:
            review_priority = "P3"
            review_decision = "reject_duplicate"
        elif has_fert_risk and has_pest_risk and not is_wheat:
            review_priority = "P1"
            review_decision = "rewrite_then_review"
        elif is_wheat:
            review_priority = "P2"
            review_decision = "approve_for_rag_candidate"
        elif is_rice_wheat:
            review_priority = "P2"
            review_decision = "approve_for_rag_candidate"
        elif region in ("未知", "") or crop in ("未知", ""):
            review_priority = "P3"
            review_decision = "needs_source_metadata"
        elif content_type == "cultivation_technique" and text_len > 80:
            review_priority = "P1"
            review_decision = "approve_for_rag_candidate"
        elif content_type in ("yield_target_params", "water_management") and text_len > 60:
            review_priority = "P1"
            review_decision = "approve_for_rag_candidate"
        elif text_len > 50:
            review_priority = "P2"
            review_decision = "approve_for_rag_candidate"
        else:
            review_priority = "P3"
            review_decision = "reject_low_value"

        risk_notes = []
        if has_fert_risk:
            risk_notes.append("含施肥量，不可直接用于处方")
        if has_pest_risk:
            risk_notes.append("含农药建议，高风险")
        if is_wheat:
            risk_notes.append("小麦资料，不可混入水稻主线")
        if is_rice_wheat:
            risk_notes.append("稻麦周年资料，需区分作物")
        if is_duplicate:
            risk_notes.append(f"疑似重复: {seen_excerpts.get(excerpt_key, '')}")

        out.append({
            "candidate_id": cid,
            "source_id": sid,
            "batch_id": batch_id,
            "chunk_index": chunk_idx,
            "source_file": fname,
            "source_title": title,
            "crop": crop,
            "region": region,
            "publish_year": year,
            "content_type": content_type,
            "text_preview": excerpt[:200],
            "keyword_hits": kw_hits,
            "risk_tags": risk_tags,
            "risk_notes": "; ".join(risk_notes),
            "need_manual_review": True,
            "can_be_used_for_prescription": False,
            "review_priority": review_priority,
            "review_decision": review_decision,
            "reviewer": "",
            "final_decision": "",
            "reviewer_comment": "",
            "review_status": "pending",
        })
    return out


# ── Cultivation param review ───────────────────────────────────────────────────

def build_cultivation_param_review(rows: list) -> list:
    out = []
    for row in rows:
        rid = str(row.get("record_id", "") or "")
        sid = str(row.get("source_id_pending", "") or "")
        fname = str(row.get("source_file", "") or "")
        title = str(row.get("source_title", "") or "")
        crop = str(row.get("main_crop", "") or "")
        region = str(row.get("main_region", "") or "")
        year = str(row.get("publish_year", "") or "")
        batch_id = str(row.get("batch_id", "") or "")
        yield_target = str(row.get("yield_target", "") or "")
        density = str(row.get("planting_density", "") or "")
        fert = str(row.get("fertilizer_note", "") or "")
        transplant = str(row.get("transplant_note", "") or "")
        water = str(row.get("water_mgmt_note", "") or "")
        pest = str(row.get("pest_mgmt_note", "") or "")
        risk_tags = str(row.get("risk_tags", "") or "")

        has_fert = bool(fert and fert not in ("None", ""))
        has_pest = bool(pest and pest not in ("None", ""))
        has_yield = bool(yield_target and yield_target not in ("None", ""))
        has_density = bool(density and density not in ("None", ""))
        has_region = region not in ("未知", "", "全国")
        has_water = bool(water and water not in ("None", ""))

        risk_notes = []
        if has_fert:
            risk_notes.append("含施肥量，不可直接用于处方")
        if has_pest:
            risk_notes.append("含农药建议，高风险，标 high_risk_pesticide_advice")
        if crop in WHEAT_CROPS:
            risk_notes.append("小麦资料，不可混入水稻参数库")

        if has_fert and re.search(r"\d+[\d.]*\s*(?:kg|公斤|千克|斤)", fert):
            fert_status = "quantified_n_schedule"
        elif has_fert:
            fert_status = "text_only"
        else:
            fert_status = "missing"

        complete_fields = sum([has_yield, has_density, has_fert, has_water, has_region])

        if complete_fields >= 4 and has_region:
            review_priority = "P1"
            review_decision = "approve_as_candidate"
        elif complete_fields >= 3:
            review_priority = "P1"
            review_decision = "needs_field_alignment_review"
        elif complete_fields >= 2:
            review_priority = "P2"
            review_decision = "needs_field_alignment_review"
        elif region in ("未知", "") or crop in ("未知", ""):
            review_priority = "P3"
            review_decision = "needs_source_metadata"
        else:
            review_priority = "P3"
            review_decision = "reject_insufficient_fields"

        if crop in WHEAT_CROPS:
            review_priority = "P2"
            review_decision = "needs_expert_review"

        parse_warning = ""
        if density and len(density) > 60:
            parse_warning = "density field may contain mixed content, verify extraction"
        if transplant and len(transplant) > 60:
            parse_warning += "; transplant field may contain mixed content"

        out.append({
            "record_id": rid,
            "source_id": sid,
            "batch_id": batch_id,
            "source_file": fname,
            "source_title": title,
            "region": region,
            "crop": crop,
            "publish_year": year,
            "yield_target": yield_target,
            "planting_density": density[:120],
            "fertilizer_note": fert[:120],
            "transplant_note": transplant[:120],
            "water_mgmt_note": water[:120],
            "pest_mgmt_note": pest[:120],
            "fertilizer_quantification_status": fert_status,
            "risk_tags": risk_tags,
            "risk_notes": "; ".join(risk_notes),
            "parse_warning": parse_warning.strip("; "),
            "need_manual_review": True,
            "can_be_used_for_prescription": False,
            "review_priority": review_priority,
            "review_decision": review_decision,
            "reviewer": "",
            "final_decision": "",
            "reviewer_comment": "",
            "review_status": "pending",
        })
    return out


# ── Case review ────────────────────────────────────────────────────────────────

def build_case_review(rows: list) -> list:
    out = []
    for row in rows:
        cid = str(row.get("case_id", "") or "")
        sid = str(row.get("source_id_pending", "") or "")
        fname = str(row.get("source_file", "") or "")
        title = str(row.get("source_title", "") or "")
        crop = str(row.get("main_crop", "") or "")
        region = str(row.get("main_region", "") or "")
        year = str(row.get("publish_year", "") or "")
        excerpt = str(row.get("case_excerpt", "") or "")
        kw_hits = str(row.get("keyword_hits", "") or "")
        risk_tags = str(row.get("risk_tags", "") or "")
        chunk_idx = row.get("chunk_index", "")
        batch_id = str(row.get("batch_id", "") or "")

        is_wheat = crop in WHEAT_CROPS
        is_rice_wheat = crop in RICE_WHEAT_CROPS
        has_fert_risk = _has_tag(risk_tags, "fertilization_candidate")
        has_pest_risk = _has_tag(risk_tags, "pesticide_advice_candidate")
        has_region = region not in ("未知", "", "全国")
        has_yield_kw = any(kw in excerpt for kw in ["亩产", "公斤", "千克", "kg", "产量"])
        text_len = len(excerpt)

        risk_notes = []
        if has_fert_risk:
            risk_notes.append("含施肥量，不可直接用于处方")
        if has_pest_risk:
            risk_notes.append("含农药建议，高风险")
        if is_wheat:
            risk_notes.append("小麦案例，不可混入水稻案例库")
        if is_rice_wheat:
            risk_notes.append("稻麦周年案例，保留为 rice_wheat_rotation 类型")
        if year in ("未知", ""):
            risk_notes.append("年份未知，需确认")
        if _has_tag(risk_tags, "historical_reference"):
            risk_notes.append("历史参考资料，不代表当前生产数据")

        if is_rice_wheat:
            case_type = "rice_wheat_rotation"
        elif is_wheat:
            case_type = "wheat_cultivation"
        elif "双季" in crop or "双季" in excerpt:
            case_type = "double_season_rice"
        else:
            case_type = "rice_cultivation"

        if text_len < 40:
            review_priority = "DROP"
            review_decision = "reject_low_value"
        elif not has_region and not has_yield_kw:
            review_priority = "P3"
            review_decision = "needs_region_confirmation"
        elif is_wheat and has_region and has_yield_kw:
            review_priority = "P2"
            review_decision = "approve_as_case_candidate"
        elif is_rice_wheat:
            review_priority = "P2"
            review_decision = "approve_as_case_candidate"
        elif has_region and has_yield_kw and text_len > 80:
            review_priority = "P1"
            review_decision = "approve_as_case_candidate"
        elif has_yield_kw:
            review_priority = "P2"
            review_decision = "needs_more_context"
        elif not has_region:
            review_priority = "P3"
            review_decision = "needs_region_confirmation"
        else:
            review_priority = "P2"
            review_decision = "needs_more_context"

        out.append({
            "case_id": cid,
            "source_id": sid,
            "batch_id": batch_id,
            "chunk_index": chunk_idx,
            "source_file": fname,
            "source_title": title,
            "case_type": case_type,
            "region": region,
            "publish_year": year,
            "crop": crop,
            "case_excerpt": excerpt[:300],
            "keyword_hits": kw_hits,
            "risk_tags": risk_tags,
            "risk_notes": "; ".join(risk_notes),
            "need_manual_review": True,
            "can_be_used_for_prescription": False,
            "review_priority": review_priority,
            "review_decision": review_decision,
            "reviewer": "",
            "final_decision": "",
            "reviewer_comment": "",
            "review_status": "pending",
        })
    return out


# ── Stats ──────────────────────────────────────────────────────────────────────

def _priority_counts(rows: list, field: str = "review_priority") -> dict:
    from collections import Counter
    c = Counter(r.get(field, "") for r in rows)
    return {k: c.get(k, 0) for k in ["P0", "P1", "P2", "P3", "DROP"]}


# ── Excel writer ───────────────────────────────────────────────────────────────

def write_review_excel(src_rows, kc_rows, cp_rows, case_rows, out_path: Path):
    wb = Workbook()

    sheets = [
        ("source_review",           src_rows,  "review_priority"),
        ("knowledge_review",        kc_rows,   "review_priority"),
        ("cultivation_param_review",cp_rows,   "review_priority"),
        ("case_review",             case_rows, "review_priority"),
    ]

    first = True
    for sheet_name, rows, pri_col in sheets:
        if first:
            ws = wb.active
            ws.title = sheet_name
            first = False
        else:
            ws = wb.create_sheet(sheet_name)
        if rows:
            _write_sheet(ws, list(rows[0].keys()), rows, pri_col)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


# ── Markdown report ────────────────────────────────────────────────────────────

def write_review_md(src_rows, kc_rows, cp_rows, case_rows, out_path: Path):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    src_pc = _priority_counts(src_rows)
    kc_pc  = _priority_counts(kc_rows)
    cp_pc  = _priority_counts(cp_rows)
    cs_pc  = _priority_counts(case_rows)

    total_p0 = sum(v for k, v in {**src_pc, **kc_pc, **cp_pc, **cs_pc}.items() if k == "P0")
    total_p1 = sum([src_pc["P1"], kc_pc["P1"], cp_pc["P1"], cs_pc["P1"]])
    total_p2 = sum([src_pc["P2"], kc_pc["P2"], cp_pc["P2"], cs_pc["P2"]])
    total_p3 = sum([src_pc["P3"], kc_pc["P3"], cp_pc["P3"], cs_pc["P3"]])
    total_drop = sum([src_pc["DROP"], kc_pc["DROP"], cp_pc["DROP"], cs_pc["DROP"]])

    ocr_needed = [r["source_file"] for r in src_rows if r.get("image_only") == True or r.get("extractable_text_status") in ("image_only", "empty")]
    register_needed = [r for r in src_rows if r.get("recommended_action") == "register_in_source_system"]
    kc_p1 = [r for r in kc_rows if r.get("review_priority") == "P1"]
    kc_risk = [r for r in kc_rows if "含施肥量" in str(r.get("risk_notes", "")) or "含农药" in str(r.get("risk_notes", ""))]
    kc_wheat = [r for r in kc_rows if r.get("crop", "") in WHEAT_CROPS]
    cp_p1 = [r for r in cp_rows if r.get("review_priority") == "P1"]
    case_p1 = [r for r in case_rows if r.get("review_priority") == "P1"]
    case_rw = [r for r in case_rows if r.get("case_type") == "rice_wheat_rotation"]
    case_wheat = [r for r in case_rows if r.get("case_type") == "wheat_cultivation"]

    lines = [
        "# High Yield Candidate Manual Review Plan\n\n",
        f"生成时间：{now}\n\n",
        "批次：BATCH-HY-2026-0001\n\n",
        "---\n\n",
        "## 1. Scope\n\n",
        "本轮只生成人工审核清单，**不入库、不接 Milvus、不导入 rice_agent_platform**。\n",
        "所有候选记录保持 `data_status=raw`、`review_status=pending`、",
        "`can_be_used_for_prescription=false`。\n\n",
        "---\n\n",
        "## 2. Input Candidate Tables\n\n",
        f"| 候选表 | 记录数 |\n|---|---|\n",
        f"| source_registry_candidate.xlsx | {len(src_rows)} |\n",
        f"| knowledge_candidates.xlsx | {len(kc_rows)} |\n",
        f"| cultivation_params_candidates.xlsx | {len(cp_rows)} |\n",
        f"| case_items_candidates.xlsx | {len(case_rows)} |\n\n",
        "---\n\n",
        "## 3. Review Priority Summary\n\n",
        "| 优先级 | 含义 | source | knowledge | cultivation_param | case | 合计 |\n",
        "|---|---|---|---|---|---|---|\n",
        f"| P0 | 必须先处理 | {src_pc['P0']} | {kc_pc['P0']} | {cp_pc['P0']} | {cs_pc['P0']} | {total_p0} |\n",
        f"| P1 | 优先审核 | {src_pc['P1']} | {kc_pc['P1']} | {cp_pc['P1']} | {cs_pc['P1']} | {total_p1} |\n",
        f"| P2 | 正常审核 | {src_pc['P2']} | {kc_pc['P2']} | {cp_pc['P2']} | {cs_pc['P2']} | {total_p2} |\n",
        f"| P3 | 低优先级 | {src_pc['P3']} | {kc_pc['P3']} | {cp_pc['P3']} | {cs_pc['P3']} | {total_p3} |\n",
        f"| DROP | 建议废弃 | {src_pc['DROP']} | {kc_pc['DROP']} | {cp_pc['DROP']} | {cs_pc['DROP']} | {total_drop} |\n\n",
        "---\n\n",
        "## 4. Source Review Findings\n\n",
    ]

    if ocr_needed:
        lines.append(f"**需要 OCR 的文件（{len(ocr_needed)} 个）：**\n\n")
        for f in ocr_needed:
            lines.append(f"- `{f}`\n")
        lines.append("\n")

    lines.append(f"**需要向 Source 登记系统提交正式登记的文件（{len(register_needed)} 个）：**\n\n")
    for r in register_needed:
        lines.append(f"- `{r['source_file']}` — {r['source_title']} ({r['crop']}, {r['region']})\n")
    lines.append("\n")
    lines.append("所有 source_id 当前均为 `SRC-PENDING-HY-*` 占位符，需向 Source 登记系统申请正式 ID。\n\n")
    lines.append("---\n\n")
    lines.append("## 5. Knowledge Candidate Review Findings\n\n")
    lines.append(f"- 总计 {len(kc_rows)} 条知识候选\n")
    lines.append(f"- P1（可优先进入 RAG 候选审核）：{kc_pc['P1']} 条\n")
    lines.append(f"- 含施肥/农药风险标记：{len(kc_risk)} 条（不可直接 approve，需 rewrite_then_review）\n")
    lines.append(f"- 小麦资料（不可混入水稻主线）：{len(kc_wheat)} 条\n")
    lines.append(f"- DROP（无实质内容）：{kc_pc['DROP']} 条\n\n")
    lines.append("---\n\n")
    lines.append("## 6. Cultivation Param Review Findings\n\n")
    lines.append(f"- 总计 {len(cp_rows)} 条栽培参数候选\n")
    lines.append(f"- P1（字段较完整，可优先审核）：{cp_pc['P1']} 条\n")
    lines.append(f"- 含施肥量字段：{sum(1 for r in cp_rows if r.get('fertilizer_quantification_status') != 'missing')} 条（均需农艺人员确认，不可直接用于处方）\n")
    lines.append(f"- 字段缺失/需补充：{cp_pc['P3']} 条\n\n")
    lines.append("---\n\n")
    lines.append("## 7. Case Candidate Review Findings\n\n")
    lines.append(f"- 总计 {len(case_rows)} 条案例候选\n")
    lines.append(f"- P1（高价值案例候选）：{cs_pc['P1']} 条\n")
    lines.append(f"- 稻麦周年案例（rice_wheat_rotation）：{len(case_rw)} 条\n")
    lines.append(f"- 小麦案例（不可混入水稻案例库）：{len(case_wheat)} 条\n")
    lines.append(f"- DROP（内容过短/无价值）：{cs_pc['DROP']} 条\n\n")
    lines.append("---\n\n")
    lines.append("## 8. Safety Rules\n\n")
    lines.append("- 所有候选仍为 `raw/pending`，**不能用于处方生成**。\n")
    lines.append("- 施肥量、农药剂量字段均标注风险，需经规则库审核流程。\n")
    lines.append("- 江西/小麦/稻麦周年内容不可套用到江苏/上海水稻主线。\n")
    lines.append("- source_id 均为占位符，正式 ID 须由 Source 登记系统授权。\n")
    lines.append("- 未写数据库，未接 Milvus，未触碰 rice_agent_platform。\n\n")
    lines.append("---\n\n")
    lines.append("## 9. Recommended Next Steps\n\n")
    lines.append("1. 完成 source_review 中 P0 文件的 OCR 或元数据补充。\n")
    lines.append("2. 向 Source 登记系统提交 P1 文件，申请正式 source_id。\n")
    lines.append("3. 人工审核 knowledge_review 中 P1 记录（优先水稻高产创建主文档）。\n")
    lines.append("4. cultivation_param_review 中 P1 记录交农艺人员确认字段对齐。\n")
    lines.append("5. case_review 中 P1 记录作为案例候选审核，稻麦周年案例单独归档。\n")
    lines.append("6. OCR image-only 文件（摘录王龙俊PPT-小麦施肥.docx）暂缓，等待人工处理。\n")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")


# ── JSON report ────────────────────────────────────────────────────────────────

def write_review_json(src_rows, kc_rows, cp_rows, case_rows, out_path: Path):
    import datetime
    src_pc = _priority_counts(src_rows)
    kc_pc  = _priority_counts(kc_rows)
    cp_pc  = _priority_counts(cp_rows)
    cs_pc  = _priority_counts(case_rows)

    payload = {
        "generated_at": datetime.datetime.now().isoformat(),
        "batch_id": "BATCH-HY-2026-0001",
        "input_counts": {
            "source_registry": len(src_rows),
            "knowledge_candidates": len(kc_rows),
            "cultivation_params": len(cp_rows),
            "case_items": len(case_rows),
        },
        "priority_summary": {
            "source_review": src_pc,
            "knowledge_review": kc_pc,
            "cultivation_param_review": cp_pc,
            "case_review": cs_pc,
        },
        "safety": {
            "database_written": False,
            "milvus_connected": False,
            "rice_agent_platform_touched": False,
            "can_be_used_for_prescription": False,
            "all_review_status": "pending",
        },
        "source_review": src_rows,
        "knowledge_review": kc_rows,
        "cultivation_param_review": cp_rows,
        "case_review": case_rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                        encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Generate high-yield manual review plan")
    ap.add_argument("--input-dir",  default="output/candidates/high_yield_creation")
    ap.add_argument("--output-dir", default="reports/high_yield_creation/review")
    args = ap.parse_args()

    input_dir  = Path(args.input_dir)
    output_dir = Path(args.output_dir)

    required = [
        "source_registry_candidate.xlsx",
        "knowledge_candidates.xlsx",
        "cultivation_params_candidates.xlsx",
        "case_items_candidates.xlsx",
    ]
    for fname in required:
        if not (input_dir / fname).exists():
            print(f"ERROR: required input file not found: {input_dir / fname}")
            raise SystemExit(1)

    print("Reading candidate tables...")
    _, src_raw  = _read_xlsx(input_dir / "source_registry_candidate.xlsx")
    _, kc_raw   = _read_xlsx(input_dir / "knowledge_candidates.xlsx")
    _, cp_raw   = _read_xlsx(input_dir / "cultivation_params_candidates.xlsx")
    _, case_raw = _read_xlsx(input_dir / "case_items_candidates.xlsx")
    print(f"  source={len(src_raw)}, knowledge={len(kc_raw)}, params={len(cp_raw)}, cases={len(case_raw)}")

    print("Building review rows...")
    src_rows  = build_source_review(src_raw)
    kc_rows   = build_knowledge_review(kc_raw)
    cp_rows   = build_cultivation_param_review(cp_raw)
    case_rows = build_case_review(case_raw)

    src_pc = _priority_counts(src_rows)
    kc_pc  = _priority_counts(kc_rows)
    cp_pc  = _priority_counts(cp_rows)
    cs_pc  = _priority_counts(case_rows)
    print(f"  source priority:  {src_pc}")
    print(f"  knowledge priority: {kc_pc}")
    print(f"  param priority:   {cp_pc}")
    print(f"  case priority:    {cs_pc}")

    print("Writing outputs...")
    write_review_excel(src_rows, kc_rows, cp_rows, case_rows,
                       output_dir / "high_yield_manual_review_tasks.xlsx")
    write_review_md(src_rows, kc_rows, cp_rows, case_rows,
                    output_dir / "high_yield_manual_review_plan.md")
    write_review_json(src_rows, kc_rows, cp_rows, case_rows,
                      output_dir / "high_yield_manual_review_plan.json")

    print(f"\nOutputs written to {output_dir}")
    print("  high_yield_manual_review_tasks.xlsx")
    print("  high_yield_manual_review_plan.md")
    print("  high_yield_manual_review_plan.json")


if __name__ == "__main__":
    main()



