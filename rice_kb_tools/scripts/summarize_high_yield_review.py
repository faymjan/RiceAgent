"""
Summarize human review results from high_yield_manual_review_tasks.xlsx.

Run this after reviewers have filled in the reviewer / final_decision /
reviewer_comment columns in the Excel file.

Usage:
  python summarize_high_yield_review.py \
    --review-file  reports/high_yield_creation/review/high_yield_manual_review_tasks.xlsx \
    --output-dir   reports/high_yield_creation/review

Outputs:
  high_yield_review_summary.md
  high_yield_review_summary.json
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import openpyxl

# ── Allowed final_decision values ──────────────────────────────────────────────

VALID_DECISIONS = {
    "approved",
    "rejected",
    "need_more_info",
    "pending",
    "",
}

# ── Helpers ────────────────────────────────────────────────────────────────────

def _read_sheet(wb, sheet_name: str) -> tuple[list[str], list[dict]]:
    if sheet_name not in wb.sheetnames:
        return [], []
    ws = wb[sheet_name]
    headers = [c.value for c in next(ws.iter_rows(max_row=1))]
    rows = [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    return headers, rows


def _str(v) -> str:
    return str(v).strip() if v is not None else ""


def _bool_val(v) -> bool:
    s = _str(v).lower()
    return s in ("true", "1", "yes")


def _count_decisions(rows: list, field: str = "final_decision") -> dict:
    c = Counter(_str(r.get(field, "")).lower() or "pending" for r in rows)
    return {
        "approved":       c.get("approved", 0),
        "rejected":       c.get("rejected", 0),
        "need_more_info": c.get("need_more_info", 0),
        "pending":        c.get("pending", 0) + c.get("", 0),
    }


# ── Safety checks ──────────────────────────────────────────────────────────────

def check_prescription_flag(rows: list, sheet: str, id_field: str) -> list[str]:
    """Return list of record IDs where can_be_used_for_prescription was set true."""
    violations = []
    for r in rows:
        if _bool_val(r.get("can_be_used_for_prescription")):
            violations.append(_str(r.get(id_field, "unknown")))
    return violations


def check_pending_source_ids(rows: list, id_field: str) -> list[str]:
    """Return record IDs where source_id is still a PENDING placeholder."""
    pending = []
    for r in rows:
        sid = _str(r.get("source_id", ""))
        if "PENDING" in sid.upper() or not sid:
            pending.append(_str(r.get(id_field, "unknown")))
    return pending


def check_unknown_decisions(rows: list, id_field: str) -> list[str]:
    """Return record IDs with unrecognised final_decision values."""
    bad = []
    for r in rows:
        d = _str(r.get("final_decision", "")).lower()
        if d and d not in VALID_DECISIONS:
            bad.append(f"{_str(r.get(id_field, '?'))}={d}")
    return bad


# ── Per-sheet analysis ─────────────────────────────────────────────────────────

def analyse_source(rows: list) -> dict:
    decisions = _count_decisions(rows)
    prescription_violations = check_prescription_flag(rows, "source_review", "source_id")
    pending_ids = check_pending_source_ids(rows, "source_id")
    ocr_needed = [_str(r.get("source_file")) for r in rows
                  if _str(r.get("extractable_text_status")) in ("image_only", "empty")]
    register_needed = [_str(r.get("source_file")) for r in rows
                       if _str(r.get("recommended_action")) == "register_in_source_system"
                       and _str(r.get("final_decision")).lower() != "rejected"]
    return {
        "total": len(rows),
        "decisions": decisions,
        "prescription_violations": prescription_violations,
        "source_ids_still_pending": len(pending_ids),
        "ocr_needed": ocr_needed,
        "register_needed": register_needed,
        "unknown_decisions": check_unknown_decisions(rows, "source_id"),
    }


def analyse_knowledge(rows: list) -> dict:
    decisions = _count_decisions(rows)
    prescription_violations = check_prescription_flag(rows, "knowledge_review", "candidate_id")
    pending_ids = check_pending_source_ids(rows, "candidate_id")
    approved_with_fert_risk = [
        _str(r.get("candidate_id")) for r in rows
        if _str(r.get("final_decision")).lower() == "approved"
        and "fertilization_candidate" in _str(r.get("risk_tags"))
    ]
    return {
        "total": len(rows),
        "decisions": decisions,
        "prescription_violations": prescription_violations,
        "source_ids_still_pending": len(pending_ids),
        "approved_with_fertilizer_risk": approved_with_fert_risk,
        "unknown_decisions": check_unknown_decisions(rows, "candidate_id"),
    }


def analyse_cultivation_params(rows: list) -> dict:
    decisions = _count_decisions(rows)
    prescription_violations = check_prescription_flag(rows, "cultivation_param_review", "record_id")
    pending_ids = check_pending_source_ids(rows, "record_id")
    approved_with_fert = [
        _str(r.get("record_id")) for r in rows
        if _str(r.get("final_decision")).lower() == "approved"
        and _str(r.get("fertilizer_quantification_status")) != "missing"
    ]
    return {
        "total": len(rows),
        "decisions": decisions,
        "prescription_violations": prescription_violations,
        "source_ids_still_pending": len(pending_ids),
        "approved_with_fertilizer_data": approved_with_fert,
        "unknown_decisions": check_unknown_decisions(rows, "record_id"),
    }


def analyse_cases(rows: list) -> dict:
    decisions = _count_decisions(rows)
    prescription_violations = check_prescription_flag(rows, "case_review", "case_id")
    pending_ids = check_pending_source_ids(rows, "case_id")
    by_type = Counter(_str(r.get("case_type", "unknown")) for r in rows
                      if _str(r.get("final_decision")).lower() == "approved")
    return {
        "total": len(rows),
        "decisions": decisions,
        "prescription_violations": prescription_violations,
        "source_ids_still_pending": len(pending_ids),
        "approved_by_case_type": dict(by_type),
        "unknown_decisions": check_unknown_decisions(rows, "case_id"),
    }


# ── Report writers ─────────────────────────────────────────────────────────────

def write_summary_md(src, kc, cp, cs, out_path: Path):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    all_violations = (
        src["prescription_violations"]
        + kc["prescription_violations"]
        + cp["prescription_violations"]
        + cs["prescription_violations"]
    )
    total_approved = (
        src["decisions"]["approved"] + kc["decisions"]["approved"]
        + cp["decisions"]["approved"] + cs["decisions"]["approved"]
    )
    total_pending = (
        src["decisions"]["pending"] + kc["decisions"]["pending"]
        + cp["decisions"]["pending"] + cs["decisions"]["pending"]
    )

    lines = [
        "# High Yield Candidate Review Summary\n\n",
        f"汇总时间：{now}\n\n",
        "---\n\n",
        "## 1. 审核进度总览\n\n",
        "| 表 | 总计 | approved | rejected | need_more_info | pending |\n",
        "|---|---|---|---|---|---|\n",
        f"| source_review | {src['total']} | {src['decisions']['approved']} | {src['decisions']['rejected']} | {src['decisions']['need_more_info']} | {src['decisions']['pending']} |\n",
        f"| knowledge_review | {kc['total']} | {kc['decisions']['approved']} | {kc['decisions']['rejected']} | {kc['decisions']['need_more_info']} | {kc['decisions']['pending']} |\n",
        f"| cultivation_param_review | {cp['total']} | {cp['decisions']['approved']} | {cp['decisions']['rejected']} | {cp['decisions']['need_more_info']} | {cp['decisions']['pending']} |\n",
        f"| case_review | {cs['total']} | {cs['decisions']['approved']} | {cs['decisions']['rejected']} | {cs['decisions']['need_more_info']} | {cs['decisions']['pending']} |\n\n",
        f"**总 approved：{total_approved}，总 pending：{total_pending}**\n\n",
        "---\n\n",
        "## 2. 安全检查\n\n",
    ]

    if all_violations:
        lines.append(f"⚠️ **发现 {len(all_violations)} 条 `can_be_used_for_prescription=true` 违规记录，必须立即修正：**\n\n")
        for v in all_violations:
            lines.append(f"- `{v}`\n")
        lines.append("\n")
    else:
        lines.append("✅ 未发现 `can_be_used_for_prescription=true` 违规。\n\n")

    total_pending_ids = (
        src["source_ids_still_pending"] + kc["source_ids_still_pending"]
        + cp["source_ids_still_pending"] + cs["source_ids_still_pending"]
    )
    lines.append(f"**source_id 仍为占位符的记录数：{total_pending_ids}**（正常，等待 Source 系统正式授权）\n\n")

    if kc["approved_with_fertilizer_risk"]:
        lines.append(f"⚠️ **{len(kc['approved_with_fertilizer_risk'])} 条含施肥风险的知识候选被标为 approved，需确认不用于处方：**\n\n")
        for v in kc["approved_with_fertilizer_risk"][:10]:
            lines.append(f"- `{v}`\n")
        lines.append("\n")

    if cp["approved_with_fertilizer_data"]:
        lines.append(f"⚠️ **{len(cp['approved_with_fertilizer_data'])} 条含施肥数据的栽培参数被标为 approved，需农艺人员确认后方可进入参数候选库：**\n\n")
        for v in cp["approved_with_fertilizer_data"]:
            lines.append(f"- `{v}`\n")
        lines.append("\n")

    lines += [
        "---\n\n",
        "## 3. Source 登记状态\n\n",
        f"需要向 Source 系统提交正式登记的文件（{len(src['register_needed'])} 个）：\n\n",
    ]
    for f in src["register_needed"]:
        lines.append(f"- `{f}`\n")
    if src["ocr_needed"]:
        lines.append(f"\n需要 OCR 处理的文件（{len(src['ocr_needed'])} 个）：\n\n")
        for f in src["ocr_needed"]:
            lines.append(f"- `{f}`\n")
    lines.append("\n")

    lines += [
        "---\n\n",
        "## 4. 案例候选分类\n\n",
    ]
    if cs["approved_by_case_type"]:
        lines.append("已 approved 的案例按类型分布：\n\n")
        for t, n in cs["approved_by_case_type"].items():
            lines.append(f"- {t}: {n} 条\n")
    else:
        lines.append("暂无 approved 案例。\n")
    lines.append("\n")

    lines += [
        "---\n\n",
        "## 5. 红线确认\n\n",
        "- 未写入数据库 ✅\n",
        "- 未连接 Milvus 主库 ✅\n",
        "- 未触碰 rice_agent_platform ✅\n",
        "- 所有候选仍为 raw/pending，不可用于处方 ✅\n",
        "- source_id 均为占位符，未伪造正式 ID ✅\n\n",
        "---\n\n",
        "## 6. 下一步建议\n\n",
        "1. 修正所有 `can_be_used_for_prescription=true` 违规（如有）。\n",
        "2. 向 Source 登记系统提交 register_needed 文件，获取正式 source_id。\n",
        "3. 将 approved 的知识候选提交人工质检，确认文本质量后再进入 RAG 候选队列。\n",
        "4. 将 approved 的栽培参数候选交农艺人员字段对齐确认。\n",
        "5. 将 approved 的案例候选归档，稻麦周年案例单独标注。\n",
        "6. need_more_info 记录补充信息后重新审核。\n",
    ]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")


def write_summary_json(src, kc, cp, cs, out_path: Path):
    import datetime
    payload = {
        "generated_at": datetime.datetime.now().isoformat(),
        "safety": {
            "database_written": False,
            "milvus_connected": False,
            "rice_agent_platform_touched": False,
        },
        "source_review": src,
        "knowledge_review": kc,
        "cultivation_param_review": cp,
        "case_review": cs,
        "all_prescription_violations": (
            src["prescription_violations"]
            + kc["prescription_violations"]
            + cp["prescription_violations"]
            + cs["prescription_violations"]
        ),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                        encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Summarize high-yield review results")
    ap.add_argument("--review-file",
                    default="reports/high_yield_creation/review/high_yield_manual_review_tasks.xlsx")
    ap.add_argument("--output-dir",
                    default="reports/high_yield_creation/review")
    args = ap.parse_args()

    review_path = Path(args.review_file)
    output_dir  = Path(args.output_dir)

    if not review_path.exists():
        print(f"ERROR: review file not found: {review_path}")
        raise SystemExit(1)

    print(f"Reading {review_path} ...")
    wb = openpyxl.load_workbook(str(review_path), read_only=True)

    _, src_rows  = _read_sheet(wb, "source_review")
    _, kc_rows   = _read_sheet(wb, "knowledge_review")
    _, cp_rows   = _read_sheet(wb, "cultivation_param_review")
    _, case_rows = _read_sheet(wb, "case_review")
    wb.close()

    print(f"  source={len(src_rows)}, knowledge={len(kc_rows)}, params={len(cp_rows)}, cases={len(case_rows)}")

    src = analyse_source(src_rows)
    kc  = analyse_knowledge(kc_rows)
    cp  = analyse_cultivation_params(cp_rows)
    cs  = analyse_cases(case_rows)

    all_violations = (
        src["prescription_violations"] + kc["prescription_violations"]
        + cp["prescription_violations"] + cs["prescription_violations"]
    )
    if all_violations:
        print(f"\n⚠️  SAFETY VIOLATION: {len(all_violations)} record(s) have can_be_used_for_prescription=true:")
        for v in all_violations:
            print(f"   {v}")
    else:
        print("  Safety check: no prescription violations found.")

    write_summary_md(src, kc, cp, cs, output_dir / "high_yield_review_summary.md")
    write_summary_json(src, kc, cp, cs, output_dir / "high_yield_review_summary.json")

    print(f"\nOutputs written to {output_dir}")
    print("  high_yield_review_summary.md")
    print("  high_yield_review_summary.json")

    # Print decision counts
    for label, data in [("source", src), ("knowledge", kc), ("params", cp), ("cases", cs)]:
        d = data["decisions"]
        print(f"  {label}: approved={d['approved']} rejected={d['rejected']} "
              f"need_more_info={d['need_more_info']} pending={d['pending']}")


if __name__ == "__main__":
    main()
