# rule_aware_rag.py — Rule-aware RAG 命令行入口
#
# 用法（dry-run，不调用 LLM）：
#   .venv\Scripts\python.exe scripts\rule_aware_rag.py --query "NDVI 能不能直接判断水稻缺氮并追肥" --has-ndvi-only --show-evidence
#   .venv\Scripts\python.exe scripts\rule_aware_rag.py --query "水稻晒田有什么作用" --region "江苏" --growth-stage "分蘖期"
#
# 用法（调用 LLM）：
#   .venv\Scripts\python.exe scripts\rule_aware_rag.py --query "NDVI 能不能直接判断水稻缺氮并追肥" --has-ndvi-only --llm --show-evidence
#   .venv\Scripts\python.exe scripts\rule_aware_rag.py --query "水稻晒田有什么作用" --region "江苏" --growth-stage "分蘖期" --llm

import os
from pathlib import Path as _Path
import sys as _sys

_PROJECT_ROOT = _Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(_PROJECT_ROOT))
_sys.path.insert(0, str(_PROJECT_ROOT / "scripts"))
os.chdir(_PROJECT_ROOT)

if _sys.stdout.encoding and _sys.stdout.encoding.lower() in ("gbk", "cp936", "gb2312"):
    _sys.stdout.reconfigure(errors="replace")

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

import argparse
from datetime import datetime
from pathlib import Path

from src.rice_agent.rag.rule_aware_answerer import run_rule_aware_dry_run


def generate_report(result: dict, output_path: Path):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    rr = result["rule_check"]
    route = result["topic_route"]

    lines = []
    lines.append("# Rule-Aware RAG 报告")
    lines.append("")
    lines.append(f"生成时间：{now}")
    lines.append(f"query：{result['query']}")
    lines.append(f"llm_called：{result['llm_called']}")
    lines.append("")
    lines.append("---")
    lines.append("")

    lines.append("## 规则判断结果")
    lines.append("")
    lines.append("| 字段 | 值 |")
    lines.append("| --- | --- |")
    lines.append(f"| query_intent | {rr.get('query_intent', [])} |")
    lines.append(f"| risk_level | {rr['risk_level']} |")
    lines.append(f"| precise_prescription_allowed | {rr['precise_prescription_allowed']} |")
    lines.append(f"| general_guidance_allowed | {rr['general_guidance_allowed']} |")
    lines.append(f"| answer_policy | {rr['answer_policy']} |")
    lines.append(f"| prescription_allowed | {rr['prescription_allowed']} |")
    lines.append(f"| fallback_answer_type | {rr.get('fallback_answer_type') or 'N/A'} |")
    lines.append(f"| matched_rules | {rr['summary']['matched_rule_count']} |")
    lines.append(f"| matched_boundaries | {rr['summary']['matched_boundary_count']} |")
    lines.append("")

    if rr["required_missing_fields"]:
        lines.append(f"**缺失字段：** {rr['required_missing_fields']}")
        lines.append("")
    if rr["required_warnings"]:
        lines.append("**风险提示：**")
        for w in rr["required_warnings"]:
            lines.append(f"- {w}")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 路由结果")
    lines.append("")
    if route.get("error"):
        lines.append(f"路由错误：{route['error']}")
    else:
        lines.append(f"- 推荐专题：{route.get('recommended_topic_no', 'N/A')}")
        lines.append(f"- 置信度：{route.get('confidence', 'N/A')}")
        risk_tags = route.get("risk_tags", [])
        if risk_tags:
            lines.append(f"- 风险标签：{risk_tags}")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"## 检索证据摘要（共 {result['evidence_count']} 条）")
    lines.append("")
    if result["retrieval_error"]:
        lines.append(f"检索错误：{result['retrieval_error']}")
    elif result["evidence"]:
        for i, ev in enumerate(result["evidence"][:5], 1):
            source = ev.get("source_file", ev.get("source", ""))
            section = ev.get("section", "")
            score = ev.get("rerank_score", "")
            content = str(ev.get("content", ev.get("text", "")))
            src_label = f"{source} / {section}" if section else source
            lines.append(f"**[{i}]** 来源：{src_label}  相关度：{score}")
            lines.append(f"> {content[:200]}{'...' if len(content) > 200 else ''}")
            lines.append("")
    else:
        lines.append("（未检索到证据）")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 构建的 Prompt")
    lines.append("")
    lines.append("```")
    lines.append(result["prompt"])
    lines.append("```")
    lines.append("")

    if result["llm_called"]:
        lines.append("---")
        lines.append("")
        lines.append("## LLM 回答")
        lines.append("")
        lines.append(result["answer"])
        lines.append("")
    elif result["llm_error"]:
        lines.append("---")
        lines.append("")
        lines.append("## LLM 错误")
        lines.append("")
        lines.append(f"```\n{result['llm_error']}\n```")
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Rule-Aware RAG")
    parser.add_argument("--query", required=True)
    parser.add_argument("--region", default="")
    parser.add_argument("--province", default="")
    parser.add_argument("--city", default="")
    parser.add_argument("--variety-name", default="")
    parser.add_argument("--growth-stage", default="")
    parser.add_argument("--cultivation-mode", default="")
    parser.add_argument("--has-soil-test", action="store_true")
    parser.add_argument("--has-ndvi-only", action="store_true")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--recall-k", type=int, default=50)
    parser.add_argument("--keyword-recall", action="store_true", default=True)
    parser.add_argument("--dry-run", action="store_true", default=True,
                        help="Dry-run mode (default). Use --llm to enable LLM call.")
    parser.add_argument("--llm", action="store_true", default=False,
                        help="Call LLM to generate answer (requires API key in .env)")
    parser.add_argument("--model", default="",
                        help="LLM model name (default: OPENAI_MODEL env or gpt-4.1-mini)")
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--max-tokens", type=int, default=800)
    parser.add_argument("--llm-timeout", type=int, default=120)
    parser.add_argument("--show-evidence", action="store_true")
    parser.add_argument("--rule-items", default="data/mock/mock_rule_items.xlsx")
    parser.add_argument("--risk-boundaries", default="data/mock/mock_risk_boundaries.xlsx")
    parser.add_argument("--output",
                        default="results/reports/rule_aware_rag_dry_run_report_20260519.md")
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

    call_llm = args.llm
    print(f"query: {args.query}")
    print(f"llm: {'是' if call_llm else '否（dry-run）'}")

    result = run_rule_aware_dry_run(
        query=args.query,
        user_context=user_context,
        rule_items_path=args.rule_items,
        risk_boundaries_path=args.risk_boundaries,
        top_k=args.top_k,
        recall_k=args.recall_k,
        keyword_recall=args.keyword_recall,
        call_llm=call_llm,
        model=args.model,
        temperature=args.temperature,
        llm_timeout=args.llm_timeout,
        max_tokens=args.max_tokens,
    )

    rr = result["rule_check"]
    print(f"\n{'─'*50}")
    print(f"query_intent:                {rr.get('query_intent', [])}")
    print(f"risk_level:                  {rr['risk_level']}")
    print(f"precise_prescription_allowed:{rr['precise_prescription_allowed']}")
    print(f"general_guidance_allowed:    {rr['general_guidance_allowed']}")
    print(f"answer_policy:               {rr['answer_policy']}")
    print(f"matched_rules:               {rr['summary']['matched_rule_count']}")
    print(f"matched_boundaries:          {rr['summary']['matched_boundary_count']}")
    print(f"evidence_count:              {result['evidence_count']}")

    route = result["topic_route"]
    if not route.get("error"):
        print(f"route:                       {route.get('recommended_topic_no')} ({route.get('confidence')})")

    if rr["required_warnings"]:
        print(f"\n风险提示:")
        for w in rr["required_warnings"]:
            print(f"  - {w}")

    if args.show_evidence and result["evidence"]:
        print(f"\n证据摘要 (top {min(3, len(result['evidence']))}):")
        for ev in result["evidence"][:3]:
            src = ev.get("source_file", ev.get("source", ""))
            score = ev.get("rerank_score", "")
            content = str(ev.get("content", ev.get("text", "")))
            print(f"  [{score}] {src}: {content[:80]}...")

    if result["llm_called"]:
        print(f"\n{'─'*50}")
        print("LLM 回答：")
        print(result["answer"])
    elif result["llm_error"]:
        print(f"\nLLM 错误: {result['llm_error']}")

    output_path = Path(args.output)
    generate_report(result, output_path)
    print(f"\n报告已生成: {output_path}")


if __name__ == "__main__":
    main()
