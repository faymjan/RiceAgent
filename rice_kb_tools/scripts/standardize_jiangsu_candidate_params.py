"""
Standardize Jiangsu rice variety and cultivation Excel tables into candidate parameter CSVs.

Source files (already registered in Source system):
  水稻品种特征特性表.xlsx  -> source_id = RICE_SRC_002075
  水稻栽培技术要点表.xlsx  -> source_id = RICE_SRC_002076

All output records are candidate-layer only:
  review_status = pending
  need_manual_review = true
  can_be_used_for_prescription = false

Usage:
  python standardize_jiangsu_candidate_params.py \\
    --variety-xlsx     data/raw/jiangsu_candidate_params/水稻品种特征特性表.xlsx \\
    --cultivation-xlsx data/raw/jiangsu_candidate_params/水稻栽培技术要点表.xlsx \\
    --out-dir          output/jiangsu_candidate_params/
"""

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

# ── Dataset / source constants ─────────────────────────────────────────────────

VARIETY_DATASET_ID      = "JS_RICE_VARIETY_PARAMS"
VARIETY_DATASET_NAME    = "江苏水稻品种特征候选库"
VARIETY_SOURCE_ID       = "RICE_SRC_002075"
VARIETY_SOURCE_VERSION  = "v202605"

CULTIVATION_DATASET_ID      = "JS_RICE_CULTIVATION_PARAMS"
CULTIVATION_DATASET_NAME    = "江苏水稻栽培技术要点候选库"
CULTIVATION_SOURCE_ID       = "RICE_SRC_002076"
CULTIVATION_SOURCE_VERSION  = "v202605"

GOVERNANCE_FIXED = {
    "review_status":               "pending",
    "need_manual_review":          "true",
    "can_be_used_for_prescription": "false",
    "data_layer":                  "candidate",
}

# ── Key fields for missing_fields / confidence ─────────────────────────────────

VARIETY_KEY_FIELDS = ["品种名称", "江苏审定编号", "全生育期", "株高", "抗病特性"]
CULTIVATION_KEY_FIELDS = [
    "品种名称", "江苏审定编号", "适种地区",
    "播种日期", "移栽日期", "亩施纯氮", "施肥要点",
]

# ── Output column order ────────────────────────────────────────────────────────

VARIETY_OUTPUT_COLS = [
    "record_id", "dataset_id", "dataset_name", "source_id", "source_file",
    "source_version", "source_row_index", "review_status", "need_manual_review",
    "can_be_used_for_prescription", "data_layer", "confidence", "missing_fields",
    "品种名称", "江苏审定编号", "品种特性", "全生育期", "株高", "亩有效穗数",
    "每穗粒数", "结实率", "千粒重", "抗病特性", "整精米率", "垩白粒率",
    "垩白度", "胶稠度", "直链淀粉含量", "长宽比", "notes",
]

CULTIVATION_OUTPUT_COLS = [
    "record_id", "dataset_id", "dataset_name", "source_id", "source_file",
    "source_version", "source_row_index", "review_status", "need_manual_review",
    "can_be_used_for_prescription", "data_layer", "confidence", "missing_fields",
    "品种名称", "江苏审定编号", "生产试验亩产", "适种地区", "生产试验年份",
    "播种日期", "大田用种量", "移栽日期", "移栽秧龄", "每亩穴数", "基本苗数",
    "亩施纯氮", "氮磷钾比例", "基蘖肥与穗肥比例", "搁田时期",
    "育秧要点", "移栽要点", "施肥要点", "管水要点", "病虫草害防治要点", "notes",
]

LINK_CHECK_COLS = [
    "品种名称", "江苏审定编号",
    "variety_record_id", "cultivation_record_id",
    "link_status", "note",
]

# ── Helpers ────────────────────────────────────────────────────────────────────

def _safe_str(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s.lower() == "nan" else s


def _is_empty(val) -> bool:
    return _safe_str(val) == ""


def _compute_missing_and_confidence(
    row: dict, key_fields: list[str]
) -> tuple[str, str]:
    missing = [f for f in key_fields if _is_empty(row.get(f))]
    missing_str = ";".join(missing) if missing else ""
    confidence = "low" if len(missing) >= 3 else "medium"
    return missing_str, confidence


# ── Row processors ─────────────────────────────────────────────────────────────

VARIETY_DATA_COLS = [
    "品种名称", "江苏审定编号", "品种特性", "全生育期", "株高", "亩有效穗数",
    "每穗粒数", "结实率", "千粒重", "抗病特性", "整精米率", "垩白粒率",
    "垩白度", "胶稠度", "直链淀粉含量", "长宽比",
]

CULTIVATION_DATA_COLS = [
    "品种名称", "江苏审定编号", "生产试验亩产", "适种地区", "生产试验年份",
    "播种日期", "大田用种量", "移栽日期", "移栽秧龄", "每亩穴数", "基本苗数",
    "亩施纯氮", "氮磷钾比例", "基蘖肥与穗肥比例", "搁田时期",
    "育秧要点", "移栽要点", "施肥要点", "管水要点", "病虫草害防治要点",
]


def process_variety(df: pd.DataFrame, source_file: str) -> list[dict]:
    rows = []
    for i, (_, src_row) in enumerate(df.iterrows(), 1):
        row_dict = {col: _safe_str(src_row.get(col)) for col in df.columns}
        missing_fields, confidence = _compute_missing_and_confidence(
            row_dict, VARIETY_KEY_FIELDS
        )
        out: dict = {
            "record_id":    f"VP-JS-{i:06d}",
            "dataset_id":   VARIETY_DATASET_ID,
            "dataset_name": VARIETY_DATASET_NAME,
            "source_id":    VARIETY_SOURCE_ID,
            "source_file":  source_file,
            "source_version": VARIETY_SOURCE_VERSION,
            "source_row_index": i,
            **GOVERNANCE_FIXED,
            "confidence":    confidence,
            "missing_fields": missing_fields,
        }
        for col in VARIETY_DATA_COLS:
            out[col] = row_dict.get(col, "")
        out["notes"] = ""
        rows.append(out)
    return rows


def process_cultivation(df: pd.DataFrame, source_file: str) -> list[dict]:
    rows = []
    for i, (_, src_row) in enumerate(df.iterrows(), 1):
        row_dict = {col: _safe_str(src_row.get(col)) for col in df.columns}
        missing_fields, confidence = _compute_missing_and_confidence(
            row_dict, CULTIVATION_KEY_FIELDS
        )
        out: dict = {
            "record_id":    f"CP-JS-{i:06d}",
            "dataset_id":   CULTIVATION_DATASET_ID,
            "dataset_name": CULTIVATION_DATASET_NAME,
            "source_id":    CULTIVATION_SOURCE_ID,
            "source_file":  source_file,
            "source_version": CULTIVATION_SOURCE_VERSION,
            "source_row_index": i,
            **GOVERNANCE_FIXED,
            "confidence":    confidence,
            "missing_fields": missing_fields,
        }
        for col in CULTIVATION_DATA_COLS:
            out[col] = row_dict.get(col, "")
        out["notes"] = ""
        rows.append(out)
    return rows


# ── Link check ─────────────────────────────────────────────────────────────────

def build_link_check(
    variety_rows: list[dict], cultivation_rows: list[dict]
) -> list[dict]:
    v_map: dict[tuple, list[str]] = {}
    for r in variety_rows:
        key = (r["品种名称"], r["江苏审定编号"])
        v_map.setdefault(key, []).append(r["record_id"])

    c_map: dict[tuple, list[str]] = {}
    for r in cultivation_rows:
        key = (r["品种名称"], r["江苏审定编号"])
        c_map.setdefault(key, []).append(r["record_id"])

    all_keys = sorted(set(v_map.keys()) | set(c_map.keys()))
    link_rows = []

    for key in all_keys:
        name, code = key
        v_ids = v_map.get(key, [])
        c_ids = c_map.get(key, [])

        if not name or not code:
            status = "missing_key"
            note   = "品种名称或江苏审定编号为空"
        elif len(v_ids) > 1 or len(c_ids) > 1:
            status = "duplicate_key"
            note   = f"variety: {v_ids}; cultivation: {c_ids}"
        elif v_ids and c_ids:
            status = "matched"
            note   = ""
        elif v_ids:
            status = "variety_only"
            note   = "栽培表中无对应记录"
        else:
            status = "cultivation_only"
            note   = "品种表中无对应记录"

        link_rows.append({
            "品种名称":              name,
            "江苏审定编号":          code,
            "variety_record_id":     ";".join(v_ids),
            "cultivation_record_id": ";".join(c_ids),
            "link_status":           status,
            "note":                  note,
        })

    return link_rows


# ── CSV writer ─────────────────────────────────────────────────────────────────

def write_csv(rows: list[dict], fieldnames: list[str], path: Path) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Standardize Jiangsu rice parameter Excel files into candidate CSVs."
    )
    ap.add_argument(
        "--variety-xlsx",
        default="data/raw/jiangsu_candidate_params/水稻品种特征特性表.xlsx",
        metavar="PATH",
        help="Path to variety xlsx (source_id=RICE_SRC_002075)",
    )
    ap.add_argument(
        "--cultivation-xlsx",
        default="data/raw/jiangsu_candidate_params/水稻栽培技术要点表.xlsx",
        metavar="PATH",
        help="Path to cultivation xlsx (source_id=RICE_SRC_002076)",
    )
    ap.add_argument(
        "--out-dir",
        default="output/jiangsu_candidate_params",
        metavar="DIR",
        help="Output directory (default: output/jiangsu_candidate_params/)",
    )
    args = ap.parse_args()

    v_path = Path(args.variety_xlsx)
    c_path = Path(args.cultivation_xlsx)

    if not v_path.exists():
        print(f"ERROR: variety xlsx not found: {v_path}", file=sys.stderr)
        sys.exit(1)
    if not c_path.exists():
        print(f"ERROR: cultivation xlsx not found: {c_path}", file=sys.stderr)
        sys.exit(1)

    print(f"Reading variety xlsx   : {v_path}")
    df_v = pd.read_excel(v_path, sheet_name=0, dtype=str)
    print(f"Reading cultivation xlsx: {c_path}")
    df_c = pd.read_excel(c_path, sheet_name=0, dtype=str)

    v_source_file = v_path.name
    c_source_file = c_path.name

    variety_rows     = process_variety(df_v, v_source_file)
    cultivation_rows = process_cultivation(df_c, c_source_file)
    link_rows        = build_link_check(variety_rows, cultivation_rows)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    v_out = out_dir / "variety_params_candidate_jiangsu.csv"
    c_out = out_dir / "cultivation_params_candidate_jiangsu.csv"
    l_out = out_dir / "variety_cultivation_link_check.csv"
    s_out = out_dir / "standardization_summary.json"

    write_csv(variety_rows,     VARIETY_OUTPUT_COLS,     v_out)
    write_csv(cultivation_rows, CULTIVATION_OUTPUT_COLS, c_out)
    write_csv(link_rows,        LINK_CHECK_COLS,         l_out)

    link_counts = Counter(r["link_status"] for r in link_rows)

    # Safety assertions — these must never be violated
    any_prescription_true = any(
        r.get("can_be_used_for_prescription", "").lower() in ("true", "yes", "1")
        for r in variety_rows + cultivation_rows
    )
    any_verified = any(
        r.get("review_status", "").lower() == "verified"
        for r in variety_rows + cultivation_rows
    )
    if any_prescription_true:
        print("SAFETY VIOLATION: can_be_used_for_prescription=true found — aborting", file=sys.stderr)
        sys.exit(2)
    if any_verified:
        print("SAFETY VIOLATION: review_status=verified found — aborting", file=sys.stderr)
        sys.exit(2)

    summary = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "variety_source_id":       VARIETY_SOURCE_ID,
        "variety_source_file":     v_source_file,
        "cultivation_source_id":   CULTIVATION_SOURCE_ID,
        "cultivation_source_file": c_source_file,
        "variety_candidate_count":     len(variety_rows),
        "cultivation_candidate_count": len(cultivation_rows),
        "link_check": dict(link_counts),
        "governance": {
            "review_status":               "pending",
            "need_manual_review":          True,
            "can_be_used_for_prescription": False,
            "data_layer":                  "candidate",
        },
        "safety_checks": {
            "any_can_be_used_for_prescription_true": False,
            "any_review_status_verified":            False,
            "original_excel_modified":               False,
            "milvus_imported":                       False,
        },
        "output_files": {
            "variety_csv":     str(v_out),
            "cultivation_csv": str(c_out),
            "link_check_csv":  str(l_out),
            "summary_json":    str(s_out),
        },
    }
    s_out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nvariety_params_candidate_jiangsu.csv   : {len(variety_rows)} rows -> {v_out}")
    print(f"cultivation_params_candidate_jiangsu.csv: {len(cultivation_rows)} rows -> {c_out}")
    print(f"variety_cultivation_link_check.csv      : {len(link_rows)} rows -> {l_out}")
    print(f"standardization_summary.json            : {s_out}")
    print(f"\nLink check: {dict(link_counts)}")
    print(f"\nGovernance: review_status=pending, need_manual_review=true, "
          f"can_be_used_for_prescription=false, data_layer=candidate")


if __name__ == "__main__":
    main()
