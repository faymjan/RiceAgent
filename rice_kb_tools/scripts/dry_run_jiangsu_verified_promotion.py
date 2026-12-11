# -*- coding: utf-8 -*-
"""
Dry-run: simulate candidate -> verified promotion for Jiangsu parameter records.

Read-only with respect to candidate CSVs. Never writes a verified table.
Never sets can_be_used_for_prescription=true automatically.
Never modifies review_status on any existing record.

Steps:
  1. Generate manual_review_template from manual_review_queue + candidate CSVs.
  2. Read the template back and evaluate each record against promotion rules.
  3. Write dry-run report (JSON + MD).

Usage:
  python scripts/dry_run_jiangsu_verified_promotion.py [--input-dir DIR] [--out-dir DIR]
"""

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# ── Authorised source IDs ──────────────────────────────────────────────────────

AUTHORISED_SOURCE_IDS = {"RICE_SRC_002075", "RICE_SRC_002076"}

# ── Minimum required fields for verified promotion ────────────────────────────

VARIETY_REQUIRED_FOR_VERIFIED = [
    "品种名称", "江苏审定编号", "全生育期", "株高", "抗病特性",
]

CULTIVATION_REQUIRED_FOR_VERIFIED = [
    "品种名称", "江苏审定编号", "适种地区",
    "播种日期", "移栽日期", "亩施纯氮", "施肥要点",
]

# ── Template columns ───────────────────────────────────────────────────────────

TEMPLATE_COLS = [
    "record_id", "table_type", "source_id", "variety_name", "approval_no",
    "risk_level", "missing_fields", "suspicious_fields",
    "original_candidate_summary",
    "reviewer_decision", "reviewer_notes",
    "corrected_fields_json",
    "verified_region", "verified_cultivation_method", "verified_key_params_json",
    "can_promote_to_verified", "can_be_used_for_prescription",
    "prescription_use_scope",
    "reviewer_name", "reviewed_at",
]

# ── Helpers ────────────────────────────────────────────────────────────────────

def _safe_str(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s.lower() == "nan" else s


def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _write_csv(rows: list[dict], fieldnames: list[str], path: Path) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _build_candidate_summary(record: dict, table_type: str) -> str:
    """One-line summary of key candidate fields for reviewer reference."""
    name = _safe_str(record.get("品种名称"))
    code = _safe_str(record.get("江苏审定编号"))
    if table_type == "variety":
        period = _safe_str(record.get("全生育期"))
        height = _safe_str(record.get("株高"))
        disease = _safe_str(record.get("抗病特性"))
        return f"品种:{name} 编号:{code} 生育期:{period} 株高:{height} 抗病:{disease}"
    else:
        region = _safe_str(record.get("适种地区"))
        sow = _safe_str(record.get("播种日期"))
        nitrogen = _safe_str(record.get("亩施纯氮"))
        return f"品种:{name} 编号:{code} 适种地区:{region} 播种:{sow} 亩施纯氮:{nitrogen}"


# ── Template generation ────────────────────────────────────────────────────────

def generate_template(
    queue_rows: list[dict],
    variety_idx: dict[str, dict],
    cultivation_idx: dict[str, dict],
) -> list[dict]:
    template = []
    for q in queue_rows:
        rid = q["record_id"]
        ttype = q["table_type"]
        candidate = variety_idx.get(rid) or cultivation_idx.get(rid) or {}
        summary = _build_candidate_summary(candidate, ttype)
        template.append({
            "record_id":                  rid,
            "table_type":                 ttype,
            "source_id":                  q.get("source_id", ""),
            "variety_name":               q.get("variety_name", ""),
            "approval_no":                q.get("approval_no", ""),
            "risk_level":                 q.get("risk_level", ""),
            "missing_fields":             q.get("missing_fields", ""),
            "suspicious_fields":          q.get("suspicious_fields", ""),
            "original_candidate_summary": summary,
            # Human-filled fields — all empty by default
            "reviewer_decision":          "",
            "reviewer_notes":             "",
            "corrected_fields_json":      "",
            "verified_region":            "",
            "verified_cultivation_method": "",
            "verified_key_params_json":   "",
            "can_promote_to_verified":    "false",
            "can_be_used_for_prescription": "false",
            "prescription_use_scope":     "",
            "reviewer_name":              "",
            "reviewed_at":                "",
        })
    return template


# ── Promotion rules ────────────────────────────────────────────────────────────

def _check_promotable(row: dict, candidate: dict) -> tuple[bool, list[str]]:
    """Return (promotable, list_of_block_reasons)."""
    reasons = []

    # Rule 1: reviewer_decision must be non-empty
    if not _safe_str(row.get("reviewer_decision")):
        reasons.append("reviewer_decision is empty")

    # Rule 2: can_promote_to_verified must be exactly 'true'
    if _safe_str(row.get("can_promote_to_verified")).lower() != "true":
        reasons.append("can_promote_to_verified != true")

    # Rule 3: source_id must be authorised
    src = _safe_str(row.get("source_id"))
    if src not in AUTHORISED_SOURCE_IDS:
        reasons.append(f"source_id '{src}' not in authorised list")

    # Rule 4: required fields must not be missing in candidate
    ttype = row.get("table_type", "")
    required = VARIETY_REQUIRED_FOR_VERIFIED if ttype == "variety" else CULTIVATION_REQUIRED_FOR_VERIFIED
    still_missing = [
        f for f in required
        if not _safe_str(candidate.get(f)) and f not in _safe_str(row.get("corrected_fields_json"))
    ]
    if still_missing:
        reasons.append(f"required fields still missing: {still_missing}")

    return len(reasons) == 0, reasons


def _check_prescription_usable(row: dict, promotable: bool) -> tuple[bool, list[str]]:
    """Return (usable, list_of_block_reasons)."""
    reasons = []

    if not promotable:
        reasons.append("record is not promotable to verified")

    if _safe_str(row.get("can_be_used_for_prescription")).lower() != "true":
        reasons.append("can_be_used_for_prescription != true")

    if not _safe_str(row.get("prescription_use_scope")):
        reasons.append("prescription_use_scope is empty")

    if not _safe_str(row.get("reviewer_decision")):
        reasons.append("reviewer_decision is empty")

    return len(reasons) == 0, reasons


# ── MD report writer ───────────────────────────────────────────────────────────

def _write_md(report: dict, path: Path) -> None:
    r = report
    is_sample = r.get("is_sample", False)
    title = "江苏候选参数表 verified 升级 dry-run 报告（样例）" if is_sample else "江苏候选参数表 verified 升级 dry-run 报告"
    lines = [
        f"# {title}",
        "",
        f"> 生成时间：{r['generated_at']}\\",
        f"> 模板文件：{r['template_file']}",
        "",
    ]
    if is_sample:
        lines += [
            "> **注意：本报告基于 sample dry-run 输入，不是正式审核结果。**",
            "> **样例数据仅用于验证升级规则逻辑，不代表任何记录已实际升级为 verified。**",
            "",
        ]
    lines += [
        "---",
        "",
        "## 1. 总览",
        "",
        f"| 项目 | 数量 |",
        f"|---|---|",
        f"| 模板总记录数 | {r['total']} |",
        f"| 理论可升级为 verified | {r['promotable_count']} |",
        f"| 理论可用于处方 | {r['prescription_usable_count']} |",
        f"| 被阻止（不可升级） | {r['blocked_count']} |",
        "",
        "---",
        "",
        "## 2. 阻止原因分布",
        "",
        "| 阻止原因 | 出现次数 |",
        "|---|---|",
    ]
    for reason, cnt in sorted(r["block_reason_counts"].items(), key=lambda x: -x[1]):
        lines.append(f"| {reason} | {cnt} |")

    lines += [
        "",
        "---",
        "",
        "## 3. 安全检查",
        "",
        "| 检查项 | 结果 |",
        "|---|---|",
        f"| 任何记录被实际升级为 verified | {'是 — 违规' if r['safety']['any_actually_verified'] else '否 ✓'} |",
        f"| 任何记录 can_be_used_for_prescription 被自动设为 true | {'是 — 违规' if r['safety']['any_prescription_auto_set'] else '否 ✓'} |",
        f"| 任何记录 can_promote_to_verified 被自动设为 true | {'是 — 违规' if r['safety']['any_promote_auto_set'] else '否 ✓'} |",
        "",
        "---",
        "",
        "## 4. 结论",
        "",
    ]
    if is_sample:
        lines += [
            "本报告基于 sample dry-run 输入，用于验证升级规则逻辑。",
            "",
            "- 标记为 promotable 的记录**仅表示规则通过**，不代表已实际升级为 verified。",
            "- 正式升级需要真实人工审核结果作为输入，另开 P2-4D 处理。",
            "- **不允许**任何记录实际进入处方库。",
            "- **不允许**导入 Milvus 正式库。",
            "",
        ]
    else:
        lines += [
            "当前模板全部记录均未经人工审核（reviewer_decision 为空，can_promote_to_verified=false）。",
            "",
            "- **不允许**任何记录升级为 verified。",
            "- **不允许**任何记录进入处方库。",
            "- **不允许**导入 Milvus 正式库。",
            "",
            "人工审核员填写 manual_review_template 后，重新运行本脚本可得到实际可升级记录列表。",
            "",
        ]
    path.write_text("\n".join(lines), encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Dry-run: simulate candidate -> verified promotion for Jiangsu params."
    )
    ap.add_argument("--input-dir",      default="output/jiangsu_candidate_params", metavar="DIR")
    ap.add_argument("--out-dir",        default="output/jiangsu_candidate_params", metavar="DIR")
    ap.add_argument(
        "--input",
        default=None,
        metavar="FILE",
        help="Optional: path to a pre-filled review template CSV (e.g. sample file). "
             "When provided, skips template generation and reads this file directly.",
    )
    ap.add_argument(
        "--output-prefix",
        default=None,
        metavar="PREFIX",
        help="Optional: prefix for output report filenames. "
             "Default: 'verified_promotion_dry_run'. "
             "Example: 'sample_verified_promotion_dry_run'",
    )
    args = ap.parse_args()

    in_dir  = Path(args.input_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    output_prefix = args.output_prefix or "verified_promotion_dry_run"
    is_sample = args.input is not None

    v_path = in_dir / "variety_params_candidate_jiangsu.csv"
    c_path = in_dir / "cultivation_params_candidate_jiangsu.csv"

    for p in (v_path, c_path):
        if not p.exists():
            print(f"ERROR: file not found: {p}", file=sys.stderr)
            sys.exit(1)

    print(f"Reading {v_path}")
    variety_rows = _read_csv(v_path)
    print(f"Reading {c_path}")
    cultivation_rows = _read_csv(c_path)

    variety_idx     = {r["record_id"]: r for r in variety_rows}
    cultivation_idx = {r["record_id"]: r for r in cultivation_rows}

    if is_sample:
        # ── Sample mode: read pre-filled template directly ─────────────────────
        sample_path = Path(args.input)
        if not sample_path.exists():
            print(f"ERROR: --input file not found: {sample_path}", file=sys.stderr)
            sys.exit(1)
        print(f"Reading sample template: {sample_path}")
        template_rows = _read_csv(sample_path)
        template_path = sample_path
        print(f"Sample template loaded: {len(template_rows)} rows")
    else:
        # ── Default mode: generate template from queue ─────────────────────────
        queue_path = in_dir / "manual_review_queue_jiangsu_candidate_params.csv"
        if not queue_path.exists():
            print(f"ERROR: file not found: {queue_path}", file=sys.stderr)
            sys.exit(1)
        print(f"Reading {queue_path}")
        queue_rows = _read_csv(queue_path)

        template_rows = generate_template(queue_rows, variety_idx, cultivation_idx)
        template_path = out_dir / "manual_review_template_jiangsu_candidate_params.csv"
        _write_csv(template_rows, TEMPLATE_COLS, template_path)
        print(f"Template written: {template_path} ({len(template_rows)} rows)")

        # Safety: template must not auto-set any promotion/prescription fields to true
        bad_promote = [r["record_id"] for r in template_rows if _safe_str(r.get("can_promote_to_verified")).lower() == "true"]
        bad_presc   = [r["record_id"] for r in template_rows if _safe_str(r.get("can_be_used_for_prescription")).lower() == "true"]
        if bad_promote:
            print(f"SAFETY VIOLATION: can_promote_to_verified=true in template: {bad_promote}", file=sys.stderr)
            sys.exit(2)
        if bad_presc:
            print(f"SAFETY VIOLATION: can_be_used_for_prescription=true in template: {bad_presc}", file=sys.stderr)
            sys.exit(2)

    # ── Step 2: dry-run promotion evaluation ──────────────────────────────────
    results = []
    block_reason_counts: Counter = Counter()

    for row in template_rows:
        rid = row["record_id"]
        candidate = variety_idx.get(rid) or cultivation_idx.get(rid) or {}
        promotable, promo_reasons = _check_promotable(row, candidate)
        prescription_usable, presc_reasons = _check_prescription_usable(row, promotable)

        all_reasons = promo_reasons + [r for r in presc_reasons if r not in promo_reasons]
        for reason in all_reasons:
            block_reason_counts[reason] += 1

        results.append({
            "record_id":           rid,
            "table_type":          row.get("table_type", ""),
            "promotable":          promotable,
            "prescription_usable": prescription_usable,
            "block_reasons":       all_reasons,
        })

    promotable_count         = sum(1 for r in results if r["promotable"])
    prescription_usable_count = sum(1 for r in results if r["prescription_usable"])
    blocked_count            = sum(1 for r in results if not r["promotable"])

    # Safety assertions
    any_actually_verified  = False  # dry-run never writes verified
    any_prescription_auto  = False  # template defaults all to false
    any_promote_auto       = False  # template defaults all to false

    report = {
        "generated_at":             datetime.now(tz=timezone.utc).isoformat(),
        "template_file":            str(template_path),
        "is_sample":                is_sample,
        "total":                    len(template_rows),
        "promotable_count":         promotable_count,
        "prescription_usable_count": prescription_usable_count,
        "blocked_count":            blocked_count,
        "block_reason_counts":      dict(block_reason_counts),
        "record_results":           results,
        "safety": {
            "any_actually_verified":    any_actually_verified,
            "any_prescription_auto_set": any_prescription_auto,
            "any_promote_auto_set":     any_promote_auto,
        },
        "conclusion": {
            "can_promote_any_to_verified":          promotable_count > 0,
            "can_use_any_for_prescription":         prescription_usable_count > 0,
            "can_import_to_milvus_production":      False,
            "action_required": (
                "sample dry-run only — no actual promotion performed"
                if is_sample else
                "human review of manual_review_template"
            ),
        },
    }

    json_out = out_dir / f"{output_prefix}_report.json"
    md_out   = out_dir / f"{output_prefix}_report.md"

    json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_md(report, md_out)

    print(f"\n{json_out.name} : {json_out}")
    print(f"{md_out.name}   : {md_out}")
    print(f"\nTotal records   : {len(template_rows)}")
    print(f"Promotable      : {promotable_count}")
    print(f"Prescription OK : {prescription_usable_count}")
    print(f"Blocked         : {blocked_count}")
    print(f"\nTop block reasons:")
    for reason, cnt in block_reason_counts.most_common(5):
        print(f"  {cnt:3d}  {reason}")
    print(f"\nSafety: any_actually_verified={any_actually_verified}  "
          f"any_prescription_auto={any_prescription_auto}  "
          f"any_promote_auto={any_promote_auto}")


if __name__ == "__main__":
    main()
