# rules_loader.py — 规则数据加载命令行入口
#
# 用法：
#   .venv\Scripts\python.exe scripts\rules_loader.py --show-samples
#   .venv\Scripts\python.exe scripts\rules_loader.py --rule-items data/curated/rule_items.xlsx

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

import argparse
import json
from datetime import datetime
from pathlib import Path

from src.rice_agent.rules.rules_loader import load_rules_bundle


def format_sample(record: dict, max_fields: int = 8) -> str:
    lines = []
    for i, (k, v) in enumerate(record.items()):
        if i >= max_fields:
            lines.append(f"  ... ({len(record) - max_fields} more fields)")
            break
        lines.append(f"  {k}: {v}")
    return "\n".join(lines)


def generate_report(bundle: dict, args, output_path: Path):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    summary = bundle["summary"]
    warnings = bundle["warnings"]

    lines = []
    lines.append("# 规则数据加载报告")
    lines.append("")
    lines.append(f"加载时间：{now}")
    lines.append(f"rule_items 文件：{args.rule_items}")
    lines.append(f"risk_boundaries 文件：{args.risk_boundaries}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 加载统计")
    lines.append("")
    lines.append(f"| 指标 | 数值 |")
    lines.append(f"| --- | --- |")
    lines.append(f"| rule_items 数量 | {summary['rule_items_count']} |")
    lines.append(f"| risk_boundaries 数量 | {summary['risk_boundaries_count']} |")
    lines.append(f"| disabled 记录数 | {summary['disabled_count']} |")
    lines.append(f"| warning 数量 | {len(warnings)} |")
    lines.append("")

    lines.append("### 按规则类别统计")
    lines.append("")
    lines.append("| category | count |")
    lines.append("| --- | --- |")
    for k, v in sorted(summary["by_rule_type"].items()):
        lines.append(f"| {k} | {v} |")
    lines.append("")

    lines.append("### 按风险等级统计")
    lines.append("")
    lines.append("| risk_level | count |")
    lines.append("| --- | --- |")
    for k, v in sorted(summary["by_risk_level"].items()):
        lines.append(f"| {k} | {v} |")
    lines.append("")

    lines.append("### 按数据状态统计")
    lines.append("")
    lines.append("| data_status | count |")
    lines.append("| --- | --- |")
    for k, v in sorted(summary["by_data_status"].items()):
        lines.append(f"| {k} | {v} |")
    lines.append("")

    if warnings:
        lines.append("---")
        lines.append("")
        lines.append("## Warnings")
        lines.append("")
        for w in warnings:
            lines.append(f"- {w}")
        lines.append("")

    if args.show_samples:
        lines.append("---")
        lines.append("")
        lines.append("## 样例数据")
        lines.append("")
        lines.append("### rule_items 前 3 条")
        lines.append("")
        for i, item in enumerate(bundle["rule_items"][:3]):
            lines.append(f"**[{i+1}] {item.get('rule_id', '?')} — {item.get('rule_name', '?')}**")
            lines.append("")
            lines.append("```")
            for k, v in item.items():
                lines.append(f"  {k}: {v}")
            lines.append("```")
            lines.append("")

        lines.append("### risk_boundaries 前 3 条")
        lines.append("")
        for i, item in enumerate(bundle["risk_boundaries"][:3]):
            lines.append(f"**[{i+1}] {item.get('boundary_id', '?')} — {item.get('risk_type', '?')}**")
            lines.append("")
            lines.append("```")
            for k, v in item.items():
                lines.append(f"  {k}: {v}")
            lines.append("```")
            lines.append("")

    lines.append("---")
    lines.append("")
    if not warnings:
        lines.append("规则数据加载正常，可以进入 rule_check.py 开发阶段。")
    else:
        lines.append(f"加载完成，存在 {len(warnings)} 条 warning，请检查后决定是否继续。")
    lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="规则数据加载")
    parser.add_argument("--rule-items",
                        default="data/mock/mock_rule_items.xlsx",
                        help="rule_items Excel 路径")
    parser.add_argument("--risk-boundaries",
                        default="data/mock/mock_risk_boundaries.xlsx",
                        help="risk_boundaries Excel 路径")
    parser.add_argument("--output",
                        default="results/reports/rules_loader_report_20260519.md",
                        help="输出报告路径")
    parser.add_argument("--show-samples", action="store_true",
                        help="在报告中显示前 3 条样例")
    args = parser.parse_args()

    print(f"加载 rule_items: {args.rule_items}")
    print(f"加载 risk_boundaries: {args.risk_boundaries}")

    bundle = load_rules_bundle(args.rule_items, args.risk_boundaries)
    summary = bundle["summary"]
    warnings = bundle["warnings"]

    print(f"\nrule_items: {summary['rule_items_count']} 条")
    print(f"risk_boundaries: {summary['risk_boundaries_count']} 条")
    print(f"disabled: {summary['disabled_count']} 条")

    if warnings:
        print(f"\nWarnings ({len(warnings)}):")
        for w in warnings:
            print(f"  - {w}")

    if args.show_samples:
        print("\n--- rule_items 样例 ---")
        for item in bundle["rule_items"][:3]:
            print(f"  [{item.get('rule_id')}] {item.get('rule_name')}")
        print("\n--- risk_boundaries 样例 ---")
        for item in bundle["risk_boundaries"][:3]:
            print(f"  [{item.get('boundary_id')}] {item.get('risk_type')}")

    output_path = Path(args.output)
    generate_report(bundle, args, output_path)
    print(f"\n报告已生成: {output_path}")

    if not warnings:
        print("\n规则数据加载正常，可以进入 rule_check.py 开发阶段。")


if __name__ == "__main__":
    main()
