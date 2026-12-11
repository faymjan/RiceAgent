# validate_data_sources.py — 验证 data_sources_v1.xlsx 格式合规性
#
# 用法：
#   .venv\Scripts\python.exe scripts\validate_data_sources.py

import os
import re
import sys
from datetime import datetime
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_PROJECT_ROOT))
os.chdir(_PROJECT_ROOT)

if sys.stdout.encoding and sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    sys.stdout.reconfigure(errors="replace")

import pandas as pd

# ── Config ────────────────────────────────────────────────────────────────────

DATA_SOURCES_FILE = "data/curated/data_sources_v1.xlsx"
REPORT_PATH = "results/reports/data_sources_validation_report_20260521.md"

SOURCE_ID_PATTERN = re.compile(r"^SRC-\d{4}-\d{4}$")

REQUIRED_FIELDS = [
    "source_id", "source_title", "source_type", "source_org",
    "publish_year", "topic_no", "data_target_table", "collector",
    "collection_date", "review_status", "duplicate_check_status",
    "extraction_status", "source_reliability_level",
]

ALLOWED_VALUES = {
    "source_type": {
        "paper", "standard", "technical_guideline", "government_notice",
        "extension_document", "expert_review", "field_record",
        "product_label", "webpage", "other",
    },
    "data_target_table": {
        "rule_items", "risk_boundaries", "variety_params", "cultivation_params",
        "soil_thresholds", "fertilizer_params", "case_items",
        "remote_sensing_params", "weather_risk_thresholds",
        "knowledge_items", "multiple",
    },
    "review_status": {"pending", "approved", "revise", "rejected"},
    "duplicate_check_status": {"unchecked", "unique", "duplicate", "possible_duplicate"},
    "extraction_status": {
        "not_started", "assigned", "extracting", "extracted", "reviewed", "imported",
    },
    "source_reliability_level": {"high", "medium", "low"},
    "topic_no": {"专题一", "专题二", "专题三", "专题四", "专题五", "专题六", "multiple"},
}


# ── Check functions ───────────────────────────────────────────────────────────

class CheckResult:
    def __init__(self, name: str):
        self.name = name
        self.passed = True
        self.issues: list[str] = []

    def fail(self, msg: str):
        self.passed = False
        self.issues.append(msg)

    def warn(self, msg: str):
        self.issues.append(f"[WARNING] {msg}")


def check_file_exists(path: str) -> CheckResult:
    r = CheckResult("文件存在性检查")
    if not Path(path).exists():
        r.fail(f"文件不存在：{path}")
    return r


def check_sheets(path: str) -> tuple[CheckResult, pd.DataFrame | None, pd.DataFrame | None]:
    r = CheckResult("Sheet 完整性检查")
    df_data, df_dict = None, None
    try:
        xl = pd.ExcelFile(path)
        sheets = xl.sheet_names
        if "data" not in sheets:
            r.fail("缺少 sheet: data")
        else:
            df_data = pd.read_excel(path, sheet_name="data")
        if "dictionary" not in sheets:
            r.fail("缺少 sheet: dictionary")
        else:
            df_dict = pd.read_excel(path, sheet_name="dictionary")
    except Exception as e:
        r.fail(f"读取文件失败：{e}")
    return r, df_data, df_dict


def check_required_columns(df: pd.DataFrame) -> CheckResult:
    r = CheckResult("必填字段存在性检查")
    missing = [f for f in REQUIRED_FIELDS if f not in df.columns]
    for f in missing:
        r.fail(f"缺少必填字段列：{f}")
    return r


def check_data_rows(df: pd.DataFrame) -> list[CheckResult]:
    results = []

    # ── source_id 非空 ────────────────────────────────────────────────────────
    r_empty = CheckResult("source_id 非空检查")
    if "source_id" in df.columns:
        empty_idx = df.index[df["source_id"].isna() | (df["source_id"].astype(str).str.strip() == "")].tolist()
        for i in empty_idx:
            r_empty.fail(f"第 {i+2} 行 source_id 为空")
    results.append(r_empty)

    # ── source_id 格式 ────────────────────────────────────────────────────────
    r_fmt = CheckResult("source_id 格式检查（SRC-YYYY-####）")
    if "source_id" in df.columns:
        for i, val in df["source_id"].items():
            if pd.isna(val) or str(val).strip() == "":
                continue
            if not SOURCE_ID_PATTERN.match(str(val).strip()):
                r_fmt.fail(f"第 {i+2} 行 source_id 格式不符：{val}")
    results.append(r_fmt)

    # ── source_id 唯一性 ──────────────────────────────────────────────────────
    r_dup = CheckResult("source_id 唯一性检查")
    if "source_id" in df.columns:
        valid = df["source_id"].dropna().astype(str).str.strip()
        valid = valid[valid != ""]
        dupes = valid[valid.duplicated(keep=False)]
        if not dupes.empty:
            for val in dupes.unique():
                rows = (df["source_id"].astype(str).str.strip() == val)
                row_nums = [str(i+2) for i in df.index[rows].tolist()]
                r_dup.fail(f"source_id 重复：{val}（行 {', '.join(row_nums)}）")
    results.append(r_dup)

    # ── source_title 非空 ─────────────────────────────────────────────────────
    r_title = CheckResult("source_title 非空检查")
    if "source_title" in df.columns:
        empty_idx = df.index[df["source_title"].isna() | (df["source_title"].astype(str).str.strip() == "")].tolist()
        for i in empty_idx:
            r_title.fail(f"第 {i+2} 行 source_title 为空")
    results.append(r_title)

    # ── data_target_table 非空 ────────────────────────────────────────────────
    r_target = CheckResult("data_target_table 非空检查")
    if "data_target_table" in df.columns:
        empty_idx = df.index[df["data_target_table"].isna() | (df["data_target_table"].astype(str).str.strip() == "")].tolist()
        for i in empty_idx:
            r_target.fail(f"第 {i+2} 行 data_target_table 为空")
    results.append(r_target)

    # ── allowed_values 检查 ───────────────────────────────────────────────────
    for field, allowed in ALLOWED_VALUES.items():
        r_av = CheckResult(f"{field} 枚举值检查")
        if field in df.columns:
            for i, val in df[field].items():
                if pd.isna(val) or str(val).strip() == "":
                    continue
                if str(val).strip() not in allowed:
                    r_av.fail(f"第 {i+2} 行 {field} 值越界：'{val}'（允许：{sorted(allowed)}）")
        results.append(r_av)

    return results


# ── Report generation ─────────────────────────────────────────────────────────

def generate_report(
    all_results: list[CheckResult],
    df_data: pd.DataFrame | None,
    report_path: str,
    source_file: str,
):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    n_total = len(all_results)
    n_pass = sum(1 for r in all_results if r.passed)
    n_fail = n_total - n_pass

    lines = [
        "# data_sources_v1.xlsx 验证报告",
        "",
        f"生成时间：{now}",
        f"输入文件：{source_file}",
        f"数据行数：{len(df_data) if df_data is not None else 'N/A'}",
        "",
        "---",
        "",
        f"## 总览",
        "",
        f"| 检查项 | 通过 | 失败 |",
        f"| --- | --- | --- |",
        f"| 合计 | {n_pass} | {n_fail} |",
        "",
    ]

    if n_fail == 0:
        lines += [
            "**所有检查项通过。**",
            "",
        ]
    else:
        lines += [
            f"**{n_fail} 项检查未通过，详见下方。**",
            "",
        ]

    lines += ["---", "", "## 检查详情", ""]

    for r in all_results:
        status = "PASS" if r.passed else "FAIL"
        lines.append(f"### [{status}] {r.name}")
        lines.append("")
        if not r.issues:
            lines.append("无问题。")
        else:
            for issue in r.issues:
                lines.append(f"- {issue}")
        lines.append("")

    # Summary for empty table
    if df_data is not None and len(df_data) == 0:
        lines += [
            "---",
            "",
            "## 说明",
            "",
            "当前 data 表为空（0 行），尚未登记任何资料。",
            "格式检查通过，可以开始登记真实资料。",
            "",
            "下一步：",
            "1. 参考 `docs/data_source_collection_workflow_20260521.md` 了解登记流程",
            "2. 在 `data/curated/data_sources_v1.xlsx` 的 data sheet 中新增资料行",
            "3. 申请 source_id（从 SRC-2026-0001 开始）",
            "4. 重新运行本脚本验证格式",
            "",
        ]

    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    Path(report_path).write_text("\n".join(lines), encoding="utf-8")
    return n_pass, n_fail


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print(f"验证 {DATA_SOURCES_FILE}")
    print("─" * 60)

    all_results: list[CheckResult] = []

    # 1. 文件存在
    r_exists = check_file_exists(DATA_SOURCES_FILE)
    all_results.append(r_exists)
    if not r_exists.passed:
        print("  FAIL 文件不存在，终止检查")
        generate_report(all_results, None, REPORT_PATH, DATA_SOURCES_FILE)
        return

    # 2. Sheet 完整性
    r_sheets, df_data, df_dict = check_sheets(DATA_SOURCES_FILE)
    all_results.append(r_sheets)
    if df_data is None:
        print("  FAIL 无法读取 data sheet，终止检查")
        generate_report(all_results, None, REPORT_PATH, DATA_SOURCES_FILE)
        return

    # 3. 必填字段列存在
    r_cols = check_required_columns(df_data)
    all_results.append(r_cols)

    # 4. 数据行检查（仅当有数据时）
    if len(df_data) > 0:
        row_results = check_data_rows(df_data)
        all_results.extend(row_results)
    else:
        print("  data 表为空（0 行），跳过数据行检查")

    # Print summary
    for r in all_results:
        status = "PASS" if r.passed else "FAIL"
        print(f"  [{status}] {r.name}")
        for issue in r.issues:
            print(f"         {issue}")

    n_pass, n_fail = generate_report(all_results, df_data, REPORT_PATH, DATA_SOURCES_FILE)

    print()
    print("═" * 60)
    print(f"检查项：{len(all_results)}  通过：{n_pass}  失败：{n_fail}")
    print(f"报告：{REPORT_PATH}")


if __name__ == "__main__":
    main()
