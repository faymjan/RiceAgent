# rule_check.py — 规则命中与风险边界判断命令行入口
#
# 用法：
#   .venv\Scripts\python.exe scripts\rule_check.py --query "NDVI 能不能直接判断水稻缺氮并追肥" --has-ndvi-only --show-detail
#   .venv\Scripts\python.exe scripts\rule_check.py --query "帮我生成水稻追肥方案" --region "江苏" --growth-stage "分蘖期" --show-detail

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

from src.rice_agent.rules.rules_loader import load_rules_bundle
from src.rice_agent.rules.rule_check import check_rules_bundle


def generate_report(result: dict, user_context: dict, args, output_path: Path):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = []
    lines.append("# 规则命中与风险边界判断报告")
    lines.append("")
    lines.append(f"检查时间：{now}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## 用户输入上下文")
    lines.append("")
    lines.append("| 字段 | 值 |")
    lines.append("| --- | --- |")
    for k, v in sorted(user_context.items()):
        lines.append(f"| {k} | {v} |")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 判断结果")
    lines.append("")
    lines.append(f"| 指标 | 值 |")
    lines.append(f"| --- | --- |")
    lines.append(f"| risk_level | {result['risk_level']} |")
    lines.append(f"| prescription_allowed | {result['prescription_allowed']} |")
    lines.append(f"| fallback_answer_type | {result['fallback_answer_type'] or 'N/A'} |")
    lines.append(f"| matched_rule_count | {result['summary']['matched_rule_count']} |")
    lines.append(f"| matched_boundary_count | {result['summary']['matched_boundary_count']} |")
    lines.append(f"| high_risk_count | {result['summary']['high_risk_count']} |")
    lines.append(f"| medium_risk_count | {result['summary']['medium_risk_count']} |")
    lines.append(f"| low_risk_count | {result['summary']['low_risk_count']} |")
    lines.append("")

    if result["required_missing_fields"]:
        lines.append("### 缺失必要字段")
        lines.append("")
        for f in result["required_missing_fields"]:
            lines.append(f"- {f}")
        lines.append("")

    if result["required_warnings"]:
        lines.append("### 风险提示")
        lines.append("")
        for w in result["required_warnings"]:
            lines.append(f"- {w}")
        lines.append("")

    if result["matched_rules"]:
        lines.append("---")
        lines.append("")
        lines.append("## 命中规则")
        lines.append("")
        for r in result["matched_rules"]:
            lines.append(f"### {r['rule_id']} — {r['rule_name']}")
            lines.append("")
            lines.append(f"- category: {r['category']}")
            lines.append(f"- action: {r['action']}")
            lines.append(f"- risk_level: {r['risk_level']}")
            lines.append(f"- constraint: {r['constraint']}")
            lines.append(f"- match_reasons: {r['match_reasons']}")
            lines.append("")

    if result["matched_risk_boundaries"]:
        lines.append("---")
        lines.append("")
        lines.append("## 命中风险边界")
        lines.append("")
        for b in result["matched_risk_boundaries"]:
            lines.append(f"### {b['boundary_id']} — {b['risk_type']}")
            lines.append("")
            lines.append(f"- parameter: {b['parameter']}")
            lines.append(f"- consequence: {b['consequence']}")
            lines.append(f"- mitigation: {b['mitigation']}")
            lines.append(f"- match_reasons: {b['match_reasons']}")
            lines.append("")

    if result["warnings"]:
        lines.append("---")
        lines.append("")
        lines.append("## Warnings")
        lines.append("")
        for w in result["warnings"]:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("---")
    lines.append("")
    if not result["prescription_allowed"]:
        lines.append(f"结论：不允许直接输出处方（原因: {result['fallback_answer_type']}）")
    else:
        lines.append("结论：允许输出回答（需结合证据和风险提示）")
    lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="规则命中与风险边界判断")
    parser.add_argument("--query", required=True, help="用户问题")
    parser.add_argument("--region", default="", help="地区")
    parser.add_argument("--province", default="", help="省份")
    parser.add_argument("--city", default="", help="城市")
    parser.add_argument("--variety-name", default="", help="品种名称")
    parser.add_argument("--growth-stage", default="", help="生育期")
    parser.add_argument("--cultivation-mode", default="", help="栽培模式")
    parser.add_argument("--has-soil-test", action="store_true", help="是否有土壤检测数据")
    parser.add_argument("--has-ndvi-only", action="store_true", help="是否仅有NDVI数据")
    parser.add_argument("--rule-items", default="data/mock/mock_rule_items.xlsx")
    parser.add_argument("--risk-boundaries", default="data/mock/mock_risk_boundaries.xlsx")
    parser.add_argument("--output", default="results/reports/rule_check_report_20260519.md")
    parser.add_argument("--show-detail", action="store_true", help="显示详细命中信息")
    args = parser.parse_args()

    user_context = {
        "query": args.query,
        "region": args.region,
        "province": args.province,
        "city": args.city,
        "variety_name": args.variety_name,
        "growth_stage": args.growth_stage,
        "cultivation_mode": args.cultivation_mode,
        "has_soil_test": args.has_soil_test,
        "has_ndvi_only": args.has_ndvi_only,
    }

    bundle = load_rules_bundle(args.rule_items, args.risk_boundaries)
    print(f"规则加载: rule_items={len(bundle['rule_items'])}  risk_boundaries={len(bundle['risk_boundaries'])}")

    result = check_rules_bundle(user_context, bundle)

    print(f"\n{'═'*50}")
    print(f"query: {args.query}")
    print(f"{'═'*50}")
    print(f"query_intent:                {result.get('query_intent', [])}")
    print(f"risk_level:                  {result['risk_level']}")
    print(f"precise_prescription_allowed:{result.get('precise_prescription_allowed', result['prescription_allowed'])}")
    print(f"general_guidance_allowed:    {result.get('general_guidance_allowed', True)}")
    print(f"answer_policy:               {result.get('answer_policy', 'N/A')}")
    print(f"fallback_answer_type:        {result['fallback_answer_type'] or 'N/A'}")
    print(f"matched_rules:               {result['summary']['matched_rule_count']}")
    print(f"matched_boundaries:          {result['summary']['matched_boundary_count']}")

    if result["required_missing_fields"]:
        print(f"missing_fields: {result['required_missing_fields']}")

    if result["required_warnings"]:
        print(f"\n风险提示:")
        for w in result["required_warnings"]:
            print(f"  - {w}")

    if args.show_detail:
        if result["matched_rules"]:
            print(f"\n命中规则:")
            for r in result["matched_rules"]:
                print(f"  [{r['rule_id']}] {r['rule_name']} (risk={r['risk_level']}, reasons={r['match_reasons']})")
        else:
            print(f"\n命中规则: 无")
        if result["matched_risk_boundaries"]:
            print(f"\n命中风险边界:")
            for b in result["matched_risk_boundaries"]:
                print(f"  [{b['boundary_id']}] {b['risk_type']} (reasons={b['match_reasons']})")
        else:
            print(f"\n命中风险边界: 无")

    output_path = Path(args.output)
    generate_report(result, user_context, args, output_path)
    print(f"\n报告已生成: {output_path}")


if __name__ == "__main__":
    main()
