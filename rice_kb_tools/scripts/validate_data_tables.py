# validate_data_tables.py — 专题六数据表结构校验
#
# 用法：
#   .venv\Scripts\python.exe scripts\validate_data_tables.py --target all
#   .venv\Scripts\python.exe scripts\validate_data_tables.py --target templates
#   .venv\Scripts\python.exe scripts\validate_data_tables.py --target mock

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
from datetime import datetime
from pathlib import Path

from src.rice_agent.data_tables.validate_data_tables import (
    CheckResult,
    validate_directory,
)


def generate_report(results: list[CheckResult], target: str, output_path: Path):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    files_seen = set()
    pass_count = 0
    warn_count = 0
    error_count = 0
    for r in results:
        files_seen.add(r.file_path)
        if r.level == "PASS":
            pass_count += 1
        elif r.level == "WARNING":
            warn_count += 1
        elif r.level == "ERROR":
            error_count += 1

    lines = []
    lines.append("# 专题六数据表结构校验报告")
    lines.append("")
    lines.append(f"校验时间：{now}")
    lines.append(f"校验目标：{target}")
    lines.append(f"总文件数：{len(files_seen)}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 汇总")
    lines.append("")
    lines.append(f"| 级别 | 数量 |")
    lines.append(f"| --- | --- |")
    lines.append(f"| PASS | {pass_count} |")
    lines.append(f"| WARNING | {warn_count} |")
    lines.append(f"| ERROR | {error_count} |")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 详细结果")
    lines.append("")

    # Group by file
    from collections import defaultdict
    by_file = defaultdict(list)
    for r in results:
        by_file[r.file_path].append(r)

    for fpath, checks in by_file.items():
        fname = Path(fpath).name
        table = checks[0].table_name if checks else ""
        file_errors = sum(1 for c in checks if c.level == "ERROR")
        file_warns = sum(1 for c in checks if c.level == "WARNING")
        status = "ERROR" if file_errors > 0 else ("WARNING" if file_warns > 0 else "PASS")
        lines.append(f"### {fname} ({table}) — {status}")
        lines.append("")
        lines.append("| check_type | level | message |")
        lines.append("| --- | --- | --- |")
        for c in checks:
            if c.level == "PASS" and not c.message:
                msg = "OK"
            else:
                msg = c.message or "OK"
            lines.append(f"| {c.check_type} | {c.level} | {msg} |")
        lines.append("")

    lines.append("---")
    lines.append("")
    if error_count == 0:
        lines.append("专题六数据表结构校验通过，可以进入 rules_loader.py 开发阶段。")
    else:
        lines.append(f"存在 {error_count} 个 ERROR，请修复后重新校验。")
    lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="专题六数据表结构校验")
    parser.add_argument("--target", choices=["templates", "mock", "all"],
                        default="all", help="校验目标（默认 all）")
    parser.add_argument("--output",
                        default="results/reports/data_table_validation_report_20260519.md",
                        help="输出报告路径")
    args = parser.parse_args()

    results: list[CheckResult] = []

    templates_dir = Path("data/templates")
    mock_dir = Path("data/mock")

    if args.target in ("templates", "all"):
        print(f"校验 templates: {templates_dir}")
        results.extend(validate_directory(templates_dir, is_mock=False))

    if args.target in ("mock", "all"):
        print(f"校验 mock: {mock_dir}")
        results.extend(validate_directory(mock_dir, is_mock=True))

    pass_count = sum(1 for r in results if r.level == "PASS")
    warn_count = sum(1 for r in results if r.level == "WARNING")
    error_count = sum(1 for r in results if r.level == "ERROR")

    print(f"\n结果: PASS={pass_count}  WARNING={warn_count}  ERROR={error_count}")

    output_path = Path(args.output)
    generate_report(results, args.target, output_path)
    print(f"报告已生成: {output_path}")

    if error_count == 0:
        print("\n专题六数据表结构校验通过，可以进入 rules_loader.py 开发阶段。")
    else:
        print(f"\n存在 {error_count} 个 ERROR，请修复后重新校验。")


if __name__ == "__main__":
    main()
