# -*- coding: utf-8 -*-
"""
Validate Jiangsu candidate parameter CSVs before human review.

Read-only: never modifies source CSVs.
Outputs:
  output/jiangsu_candidate_params/validation_report_jiangsu_candidate_params.json
  output/jiangsu_candidate_params/validation_report_jiangsu_candidate_params.md
  output/jiangsu_candidate_params/manual_review_queue_jiangsu_candidate_params.csv

Usage:
  python scripts/validate_jiangsu_candidate_params.py [--input-dir DIR] [--out-dir DIR]
"""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

# ── Expected governance constants ─────────────────────────────────────────────

EXPECTED_VARIETY_SOURCE_ID     = "RICE_SRC_002075"
EXPECTED_CULTIVATION_SOURCE_ID = "RICE_SRC_002076"

GOVERNANCE_EXPECTED = {
    "review_status":               "pending",
    "need_manual_review":          "true",
    "can_be_used_for_prescription": "false",
    "data_layer":                  "candidate",
}

# ── Key fields to check for missingness ───────────────────────────────────────

VARIETY_KEY_FIELDS = [
    "品种名称", "江苏审定编号", "全生育期", "株高", "抗病特性",
    "亩有效穗数", "每穗粒数", "结实率", "千粒重",
]

CULTIVATION_KEY_FIELDS = [
    "品种名称", "江苏审定编号", "适种地区",
    "播种日期", "移栽日期", "亩施纯氮", "施肥要点",
    "基本苗数", "氮磷钾比例", "病虫草害防治要点",
]

# Fields that should parse as numeric (allow units like 天/厘米/克/%)
NUMERIC_HINT_FIELDS_VARIETY = ["全生育期", "株高", "千粒重", "结实率"]
NUMERIC_HINT_FIELDS_CULTIVATION = ["亩施纯氮", "基本苗数"]

SUSPICIOUS_SYMBOL_PATTERN = re.compile(r"[□■▲△●○◆◇★☆※→←↑↓]")
MAX_FIELD_LENGTH = 500  # characters; beyond this flag as suspiciously long

# ── Helpers ────────────────────────────────────────────────────────────────────

def _safe_str(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s.lower() == "nan" else s


def _is_empty(val) -> bool:
    return _safe_str(val) == ""


def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _check_governance(rows: list[dict], source_id: str, table_label: str) -> dict:
    violations = []
    for field, expected in GOVERNANCE_EXPECTED.items():
        bad = [r["record_id"] for r in rows if r.get(field, "").strip().lower() != expected]
        if bad:
            violations.append({"field": field, "expected": expected, "bad_record_ids": bad})
    bad_src = [r["record_id"] for r in rows if r.get("source_id", "").strip() != source_id]
    if bad_src:
        violations.append({"field": "source_id", "expected": source_id, "bad_record_ids": bad_src})
    return {"table": table_label, "total": len(rows), "violations": violations, "passed": len(violations) == 0}


def _check_record_ids(rows: list[dict], prefix: str, table_label: str) -> dict:
    ids = [r.get("record_id", "").strip() for r in rows]
    duplicates = [id_ for id_, cnt in Counter(ids).items() if cnt > 1]
    expected = [f"{prefix}{i:06d}" for i in range(1, len(rows) + 1)]
    missing = [e for e in expected if e not in ids]
    unexpected = [id_ for id_ in ids if id_ not in expected]
    return {
        "table": table_label,
        "count": len(ids),
        "duplicates": duplicates,
        "missing_expected": missing,
        "unexpected_ids": unexpected,
        "passed": not duplicates and not missing and not unexpected,
    }


def _check_missing_fields(rows: list[dict], key_fields: list[str], table_label: str) -> dict:
    field_missing_counts: dict[str, int] = {}
    record_missing: list[dict] = []
    for r in rows:
        missing = [f for f in key_fields if _is_empty(r.get(f))]
        for f in missing:
            field_missing_counts[f] = field_missing_counts.get(f, 0) + 1
        if missing:
            record_missing.append({"record_id": r["record_id"], "missing": missing})
    return {
        "table": table_label,
        "key_fields_checked": key_fields,
        "field_missing_counts": field_missing_counts,
        "records_with_missing": len(record_missing),
        "record_detail": record_missing,
    }


def _check_suspicious(rows: list[dict], numeric_hint_fields: list[str], table_label: str) -> dict:
    issues: list[dict] = []
    unspecified_counts: dict[str, int] = {}

    for r in rows:
        rid = r.get("record_id", "")
        for field, val in r.items():
            if field in ("record_id", "dataset_id", "dataset_name", "source_id",
                         "source_file", "source_version", "source_row_index",
                         "review_status", "need_manual_review", "can_be_used_for_prescription",
                         "data_layer", "confidence", "missing_fields", "notes"):
                continue
            s = _safe_str(val)
            if not s:
                continue
            # "未说明" / "未提供" / "—" / "-" as placeholder
            if s in ("未说明", "未提供", "—", "-", "N/A", "n/a"):
                unspecified_counts[field] = unspecified_counts.get(field, 0) + 1
            # suspicious symbols
            if SUSPICIOUS_SYMBOL_PATTERN.search(s):
                issues.append({"record_id": rid, "field": field, "issue": "suspicious_symbol", "value_excerpt": s[:80]})
            # over-long text
            if len(s) > MAX_FIELD_LENGTH:
                issues.append({"record_id": rid, "field": field, "issue": "overlong_text", "length": len(s)})
            # numeric hint fields: flag if no digit found at all
            if field in numeric_hint_fields and not re.search(r"\d", s):
                issues.append({"record_id": rid, "field": field, "issue": "no_digit_in_numeric_field", "value_excerpt": s[:80]})

    return {
        "table": table_label,
        "unspecified_placeholder_counts": unspecified_counts,
        "suspicious_issues": issues,
        "suspicious_issue_count": len(issues),
    }


def _build_review_queue(
    variety_rows: list[dict],
    cultivation_rows: list[dict],
    v_missing: dict,
    c_missing: dict,
    v_suspicious: dict,
    c_suspicious: dict,
) -> list[dict]:
    # Index suspicious issues by record_id
    susp_index: dict[str, list[str]] = {}
    for item in v_suspicious["suspicious_issues"] + c_suspicious["suspicious_issues"]:
        susp_index.setdefault(item["record_id"], []).append(f"{item['field']}:{item['issue']}")

    # Index missing fields by record_id
    miss_index: dict[str, list[str]] = {}
    for item in v_missing["record_detail"] + c_missing["record_detail"]:
        miss_index[item["record_id"]] = item["missing"]

    queue = []

    def _risk(missing_count: int, susp_count: int) -> str:
        if missing_count >= 3 or susp_count >= 2:
            return "high"
        if missing_count >= 1 or susp_count >= 1:
            return "medium"
        return "low"

    def _suggestion(missing: list[str], susp: list[str]) -> str:
        parts = []
        if missing:
            parts.append(f"补充缺失字段: {'; '.join(missing)}")
        if susp:
            parts.append(f"核查异常字段: {'; '.join(susp)}")
        return " | ".join(parts) if parts else "常规审核"

    for r in variety_rows:
        rid = r["record_id"]
        missing = miss_index.get(rid, [])
        susp = susp_index.get(rid, [])
        queue.append({
            "record_id":                rid,
            "table_type":               "variety",
            "source_id":                r.get("source_id", ""),
            "variety_name":             r.get("品种名称", ""),
            "approval_no":              r.get("江苏审定编号", ""),
            "missing_fields":           ";".join(missing),
            "suspicious_fields":        ";".join(susp),
            "risk_level":               _risk(len(missing), len(susp)),
            "review_suggestion":        _suggestion(missing, susp),
            "can_be_promoted_to_verified": "false",
            "reviewer_decision":        "",
            "reviewer_notes":           "",
        })

    for r in cultivation_rows:
        rid = r["record_id"]
        missing = miss_index.get(rid, [])
        susp = susp_index.get(rid, [])
        queue.append({
            "record_id":                rid,
            "table_type":               "cultivation",
            "source_id":                r.get("source_id", ""),
            "variety_name":             r.get("品种名称", ""),
            "approval_no":              r.get("江苏审定编号", ""),
            "missing_fields":           ";".join(missing),
            "suspicious_fields":        ";".join(susp),
            "risk_level":               _risk(len(missing), len(susp)),
            "review_suggestion":        _suggestion(missing, susp),
            "can_be_promoted_to_verified": "false",
            "reviewer_decision":        "",
            "reviewer_notes":           "",
        })

    # Sort: high first, then medium, then low
    order = {"high": 0, "medium": 1, "low": 2}
    queue.sort(key=lambda x: order[x["risk_level"]])
    return queue


REVIEW_QUEUE_COLS = [
    "record_id", "table_type", "source_id", "variety_name", "approval_no",
    "missing_fields", "suspicious_fields", "risk_level", "review_suggestion",
    "can_be_promoted_to_verified", "reviewer_decision", "reviewer_notes",
]


def _write_csv(rows: list[dict], fieldnames: list[str], path: Path) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_md_report(report: dict, path: Path) -> None:
    r = report
    gov_v = r["governance_variety"]
    gov_c = r["governance_cultivation"]
    rid_v = r["record_id_variety"]
    rid_c = r["record_id_cultivation"]
    lnk   = r["link_check"]
    mf_v  = r["missing_fields_variety"]
    mf_c  = r["missing_fields_cultivation"]
    sp_v  = r["suspicious_variety"]
    sp_c  = r["suspicious_cultivation"]
    queue = r["review_queue_summary"]

    lines = [
        "# 江苏候选参数表审核前质量报告",
        "",
        f"> 生成时间：{r['generated_at']}\\",
        f"> 输入目录：{r['input_dir']}",
        "",
        "---",
        "",
        "## 1. 总记录数",
        "",
        f"| 表 | 记录数 |",
        f"|---|---|",
        f"| 品种表 (variety) | {r['variety_count']} |",
        f"| 栽培表 (cultivation) | {r['cultivation_count']} |",
        "",
        "---",
        "",
        "## 2. Governance 字段检查",
        "",
    ]

    for gov, label in [(gov_v, "品种表"), (gov_c, "栽培表")]:
        status = "PASS" if gov["passed"] else "FAIL"
        lines.append(f"### {label} — {status}")
        if gov["passed"]:
            lines.append("所有 governance 字段符合预期（pending / true / false / candidate）。")
        else:
            for v in gov["violations"]:
                lines.append(f"- `{v['field']}` 期望 `{v['expected']}`，违规记录：{v['bad_record_ids']}")
        lines.append("")

    lines += [
        "---",
        "",
        "## 3. record_id 检查",
        "",
    ]
    for rid, label, prefix in [(rid_v, "品种表", "VP-JS-"), (rid_c, "栽培表", "CP-JS-")]:
        status = "PASS" if rid["passed"] else "FAIL"
        lines.append(f"### {label} — {status}")
        lines.append(f"- 记录数：{rid['count']}")
        lines.append(f"- 重复 ID：{rid['duplicates'] or '无'}")
        lines.append(f"- 缺失预期 ID：{rid['missing_expected'] or '无'}")
        lines.append(f"- 意外 ID：{rid['unexpected_ids'] or '无'}")
        lines.append("")

    lines += [
        "---",
        "",
        "## 4. source_id 检查",
        "",
        f"| 表 | 期望 source_id | 结果 |",
        f"|---|---|---|",
        f"| 品种表 | {EXPECTED_VARIETY_SOURCE_ID} | {'PASS' if gov_v['passed'] else 'FAIL（见上）'} |",
        f"| 栽培表 | {EXPECTED_CULTIVATION_SOURCE_ID} | {'PASS' if gov_c['passed'] else 'FAIL（见上）'} |",
        "",
        "---",
        "",
        "## 5. 两表关联检查",
        "",
        f"| link_status | 数量 |",
        f"|---|---|",
    ]
    for k, v in lnk["status_counts"].items():
        lines.append(f"| {k} | {v} |")
    lines += [
        "",
        f"关联检查：{'PASS — 全部 matched' if lnk['passed'] else 'FAIL — 存在非 matched 记录'}",
        "",
        "---",
        "",
        "## 6. 关键字段缺失情况",
        "",
        "### 品种表",
        "",
    ]
    if mf_v["field_missing_counts"]:
        lines.append("| 字段 | 缺失记录数 |")
        lines.append("|---|---|")
        for f, cnt in sorted(mf_v["field_missing_counts"].items(), key=lambda x: -x[1]):
            lines.append(f"| {f} | {cnt} |")
    else:
        lines.append("无关键字段缺失。")
    lines += ["", "### 栽培表", ""]
    if mf_c["field_missing_counts"]:
        lines.append("| 字段 | 缺失记录数 |")
        lines.append("|---|---|")
        for f, cnt in sorted(mf_c["field_missing_counts"].items(), key=lambda x: -x[1]):
            lines.append(f"| {f} | {cnt} |")
    else:
        lines.append("无关键字段缺失。")

    lines += [
        "",
        "---",
        "",
        "## 7. 疑似异常字段",
        "",
        "### 品种表",
        "",
        f"疑似异常问题数：{sp_v['suspicious_issue_count']}",
    ]
    if sp_v["unspecified_placeholder_counts"]:
        lines.append("")
        lines.append('**占位符统计（“未说明”等）：**')
        for f, cnt in sorted(sp_v["unspecified_placeholder_counts"].items(), key=lambda x: -x[1]):
            lines.append(f"- {f}：{cnt} 条")
    lines += ["", "### 栽培表", "", f"疑似异常问题数：{sp_c['suspicious_issue_count']}"]
    if sp_c["unspecified_placeholder_counts"]:
        lines.append("")
        lines.append('**占位符统计（“未说明”等）：**')
        for f, cnt in sorted(sp_c["unspecified_placeholder_counts"].items(), key=lambda x: -x[1]):
            lines.append(f"- {f}：{cnt} 条")

    lines += [
        "",
        "---",
        "",
        "## 8. 人工审核优先级队列摘要",
        "",
        f"| 风险等级 | 记录数 |",
        f"|---|---|",
        f"| high | {queue['high']} |",
        f"| medium | {queue['medium']} |",
        f"| low | {queue['low']} |",
        f"| 合计 | {queue['total']} |",
        "",
        "---",
        "",
        "## 9. 结论",
        "",
        "| 项目 | 结论 |",
        "|---|---|",
        f"| 是否允许进入人工审核队列 | {'**可以**' if r['conclusion']['can_enter_review_queue'] else '**不可以**'} |",
        "| 是否允许进入正式处方库 | **不可以** — 所有记录仍为 candidate，未经人工 verified |",
        "| 是否允许导入 Milvus 正式库 | **不可以** — 须完成 verified 流程后另行决定 |",
        "",
    ]

    path.write_text("\n".join(lines), encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Validate Jiangsu candidate parameter CSVs before human review."
    )
    ap.add_argument(
        "--input-dir",
        default="output/jiangsu_candidate_params",
        metavar="DIR",
    )
    ap.add_argument(
        "--out-dir",
        default="output/jiangsu_candidate_params",
        metavar="DIR",
    )
    args = ap.parse_args()

    in_dir  = Path(args.input_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    v_path = in_dir / "variety_params_candidate_jiangsu.csv"
    c_path = in_dir / "cultivation_params_candidate_jiangsu.csv"
    l_path = in_dir / "variety_cultivation_link_check.csv"

    for p in (v_path, c_path, l_path):
        if not p.exists():
            print(f"ERROR: file not found: {p}", file=sys.stderr)
            sys.exit(1)

    print(f"Reading {v_path}")
    variety_rows     = _read_csv(v_path)
    print(f"Reading {c_path}")
    cultivation_rows = _read_csv(c_path)
    print(f"Reading {l_path}")
    link_rows        = _read_csv(l_path)

    # Governance
    gov_v = _check_governance(variety_rows,     EXPECTED_VARIETY_SOURCE_ID,     "variety")
    gov_c = _check_governance(cultivation_rows, EXPECTED_CULTIVATION_SOURCE_ID, "cultivation")

    # record_id
    rid_v = _check_record_ids(variety_rows,     "VP-JS-", "variety")
    rid_c = _check_record_ids(cultivation_rows, "CP-JS-", "cultivation")

    # link check
    link_counts = Counter(r["link_status"] for r in link_rows)
    link_passed = (
        link_counts.get("matched", 0) == len(variety_rows)
        and link_counts.get("variety_only", 0) == 0
        and link_counts.get("cultivation_only", 0) == 0
        and link_counts.get("duplicate_key", 0) == 0
        and link_counts.get("missing_key", 0) == 0
    )
    link_result = {"status_counts": dict(link_counts), "passed": link_passed}

    # Missing fields
    mf_v = _check_missing_fields(variety_rows,     VARIETY_KEY_FIELDS,     "variety")
    mf_c = _check_missing_fields(cultivation_rows, CULTIVATION_KEY_FIELDS, "cultivation")

    # Suspicious
    sp_v = _check_suspicious(variety_rows,     NUMERIC_HINT_FIELDS_VARIETY,     "variety")
    sp_c = _check_suspicious(cultivation_rows, NUMERIC_HINT_FIELDS_CULTIVATION, "cultivation")

    # Safety assertion — must never be violated
    any_prescription_true = any(
        r.get("can_be_used_for_prescription", "").strip().lower() in ("true", "yes", "1")
        for r in variety_rows + cultivation_rows
    )
    any_verified = any(
        r.get("review_status", "").strip().lower() == "verified"
        for r in variety_rows + cultivation_rows
    )
    if any_prescription_true:
        print("SAFETY VIOLATION: can_be_used_for_prescription=true found", file=sys.stderr)
        sys.exit(2)
    if any_verified:
        print("SAFETY VIOLATION: review_status=verified found", file=sys.stderr)
        sys.exit(2)

    # Review queue
    queue_rows = _build_review_queue(
        variety_rows, cultivation_rows, mf_v, mf_c, sp_v, sp_c
    )
    risk_counts = Counter(r["risk_level"] for r in queue_rows)

    # Safety: ensure no queue row has can_be_promoted_to_verified != false
    bad_promo = [r["record_id"] for r in queue_rows if r["can_be_promoted_to_verified"] != "false"]
    if bad_promo:
        print(f"SAFETY VIOLATION: can_be_promoted_to_verified != false in queue: {bad_promo}", file=sys.stderr)
        sys.exit(2)

    can_enter_review = (
        gov_v["passed"] and gov_c["passed"]
        and rid_v["passed"] and rid_c["passed"]
    )

    report = {
        "generated_at":       datetime.now(tz=timezone.utc).isoformat(),
        "input_dir":          str(in_dir),
        "variety_count":      len(variety_rows),
        "cultivation_count":  len(cultivation_rows),
        "governance_variety":     gov_v,
        "governance_cultivation": gov_c,
        "record_id_variety":      rid_v,
        "record_id_cultivation":  rid_c,
        "link_check":             link_result,
        "missing_fields_variety":     mf_v,
        "missing_fields_cultivation": mf_c,
        "suspicious_variety":     sp_v,
        "suspicious_cultivation": sp_c,
        "review_queue_summary": {
            "total":  len(queue_rows),
            "high":   risk_counts.get("high", 0),
            "medium": risk_counts.get("medium", 0),
            "low":    risk_counts.get("low", 0),
        },
        "conclusion": {
            "can_enter_review_queue":          can_enter_review,
            "can_enter_prescription_db":       False,
            "can_import_to_milvus_production": False,
        },
        "safety_checks": {
            "any_can_be_used_for_prescription_true": False,
            "any_review_status_verified":            False,
            "any_can_be_promoted_to_verified_true":  False,
        },
    }

    json_out = out_dir / "validation_report_jiangsu_candidate_params.json"
    md_out   = out_dir / "validation_report_jiangsu_candidate_params.md"
    q_out    = out_dir / "manual_review_queue_jiangsu_candidate_params.csv"

    json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_md_report(report, md_out)
    _write_csv(queue_rows, REVIEW_QUEUE_COLS, q_out)

    print(f"\nvalidation_report_jiangsu_candidate_params.json : {json_out}")
    print(f"validation_report_jiangsu_candidate_params.md   : {md_out}")
    print(f"manual_review_queue_jiangsu_candidate_params.csv: {q_out}")
    print(f"\nGovernance variety  : {'PASS' if gov_v['passed'] else 'FAIL'}")
    print(f"Governance cultiv.  : {'PASS' if gov_c['passed'] else 'FAIL'}")
    print(f"record_id variety   : {'PASS' if rid_v['passed'] else 'FAIL'}")
    print(f"record_id cultiv.   : {'PASS' if rid_c['passed'] else 'FAIL'}")
    print(f"Link check          : {'PASS' if link_passed else 'FAIL'} {dict(link_counts)}")
    print(f"Missing fields (V)  : {len(mf_v['record_detail'])} records affected")
    print(f"Missing fields (C)  : {len(mf_c['record_detail'])} records affected")
    print(f"Suspicious issues   : variety={sp_v['suspicious_issue_count']} cultivation={sp_c['suspicious_issue_count']}")
    print(f"Review queue        : total={len(queue_rows)} high={risk_counts.get('high',0)} medium={risk_counts.get('medium',0)} low={risk_counts.get('low',0)}")
    print(f"Can enter review    : {can_enter_review}")
    print(f"Can enter prescr.   : False (always)")
    print(f"Can import Milvus   : False (always)")


if __name__ == "__main__":
    main()
