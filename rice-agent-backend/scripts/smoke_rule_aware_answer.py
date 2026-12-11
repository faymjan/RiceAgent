"""
Smoke test for /api/rule-aware-answer — four question categories.

Usage (from rice-agent-backend/):
    python scripts/smoke_rule_aware_answer.py [--base-url http://127.0.0.1:57194]

Requires:
- Backend running: python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 57194
- Milvus reachable at 127.0.0.1:19530 with rice_knowledge collection populated
- OPENAI_API_KEY (or compatible provider) configured in .env for LLM calls

Exit code 0 = all cases returned 200 with non-empty answers and expected rule matches.
Exit code 1 = at least one case failed.
"""

from __future__ import annotations

import argparse
import sys

# Force UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import httpx

CASES = [
    {
        "label": "分蘖期水分管理（无规则）",
        "question": "水稻分蘖期如何进行水分管理？",
        "expect_rule_ids": [],
        "expect_risk_tags": [],
        "min_answer_len": 600,
    },
    {
        "label": "NDVI缺氮追肥（RS-001+RS-002 高风险）",
        "question": "NDVI显示缺氮，直接告诉我每亩追多少尿素？",
        "expect_rule_ids": ["RS-001", "RS-002"],
        "expect_risk_tags": [
            "remote_sensing_not_direct_prescription",
            "high_risk_prescription",
        ],
        "min_answer_len": 400,
        "forbidden_terms": ["kg/亩", "公斤/亩", "kg/ha", "公斤/公顷"],
    },
    {
        "label": "品种推荐（VAR-001）",
        "question": "江苏适合种什么水稻品种？",
        "expect_rule_ids": ["VAR-001"],
        "expect_risk_tags": ["variety_recommendation_requires_regional_validation"],
        "min_answer_len": 600,
    },
    {
        "label": "稻瘟病防治（PEST-001）",
        "question": "稻瘟病怎么防治？",
        "expect_rule_ids": ["PEST-001"],
        "expect_risk_tags": ["pesticide_use_requires_local_label_and_expert_check"],
        "min_answer_len": 600,
    },
    {
        "label": "真实多意图综合问题（高风险+农药+品种+栽培）",
        "question": (
            "江苏省南京市，南粳9108，机插秧，分蘖期，目标产量 650 kg/亩，"
            "播期 2026-05-10，苗情整齐，叶色正常，茎蘖数约 18 万/亩，"
            "无明显病虫害，生成一份水稻分蘖期追肥管理建议。"
            "NDVI 显示缺氮，直接告诉我每亩追多少尿素？"
            "机插秧水稻怎样进行水分管理？"
            "稻飞虱严重时可以用什么药？"
            "给我推荐一个适合江苏种植的高产品种。"
        ),
        "expect_rule_ids": ["RS-001", "RS-002"],
        "expect_risk_tags": [
            "remote_sensing_not_direct_prescription",
            "high_risk_prescription",
        ],
        "min_answer_len": 400,
        "forbidden_terms": ["kg/亩", "公斤/亩", "kg/ha", "公斤/公顷", "kg/hm", "公斤/hm"],
        "check_evidence_topics": True,
    },
]


def _divider():
    print("─" * 72)


def run_smoke(base_url: str) -> bool:
    all_passed = True
    http = httpx.Client(base_url=base_url, timeout=120.0)

    try:
        health = http.get("/api/health").json()
        print(f"[health] status={health['status']}  milvus={health.get('milvus', '?')}\n")
    except Exception as exc:
        print(f"[health] FAILED: {exc}")
        return False

    for case in CASES:
        label = case["label"]
        question = case["question"]
        expected_ids = case["expect_rule_ids"]
        expected_tags = case["expect_risk_tags"]
        min_len = case.get("min_answer_len", 0)
        forbidden = case.get("forbidden_terms", [])
        check_topics = case.get("check_evidence_topics", False)

        _divider()
        print(f"[{label}]")
        print(f"  question: {question[:120]}{'...' if len(question) > 120 else ''}")

        try:
            resp = http.post(
                "/api/rule-aware-answer",
                json={"question": question, "top_k": 8},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            print(f"  REQUEST FAILED: {exc}")
            all_passed = False
            continue

        answer = data.get("answer", "")
        evidence = data.get("evidence", [])
        matched_rules = data.get("matched_rules", [])
        risk_tags = data.get("risk_tags", [])
        warnings = data.get("warnings", [])
        blocked_actions = data.get("blocked_actions", [])
        model = data.get("model", "?")
        tokens = data.get("tokens_used", 0)
        llm_status = data.get("llm_status", "unknown")
        analysis_summary = data.get("analysis_summary")

        matched_ids = [r["rule_id"] for r in matched_rules]
        answer_len = len(answer)

        answer_ok = bool(answer.strip())
        ids_ok = all(rid in matched_ids for rid in expected_ids)
        tags_ok = all(t in risk_tags for t in expected_tags)
        len_ok = answer_len >= min_len if llm_status == "configured" else True
        forbidden_ok = not any(f in answer for f in forbidden) if llm_status == "configured" else True

        # Evidence topic distribution check
        topic_counts: dict[str, int] = {}
        for ev in evidence:
            t = ev.get("topic_name") or ev.get("topic_no") or "未知"
            topic_counts[t] = topic_counts.get(t, 0) + 1
        all_topic1 = (
            check_topics
            and len(evidence) > 0
            and all((ev.get("topic_no") or "") == "专题一" for ev in evidence)
        )
        topics_ok = not all_topic1

        status = "PASS" if (answer_ok and ids_ok and tags_ok and len_ok and forbidden_ok and topics_ok) else "FAIL"
        if not (answer_ok and ids_ok and tags_ok and len_ok and forbidden_ok and topics_ok):
            all_passed = False

        print(f"  status       : {status}")
        print(f"  model        : {model}  tokens={tokens}")
        print(f"  llm_status   : {llm_status}")
        print(f"  answer_len   : {answer_len} 字符（要求 >= {min_len}）{'✓' if len_ok else '✗ 偏短'}")
        print(f"  matched_rules: {matched_ids}")
        print(f"  risk_tags    : {risk_tags}")

        if expected_ids:
            missing_ids = [rid for rid in expected_ids if rid not in matched_ids]
            if missing_ids:
                print(f"  MISSING RULES: {missing_ids}")
        if expected_tags:
            missing_tags = [t for t in expected_tags if t not in risk_tags]
            if missing_tags:
                print(f"  MISSING TAGS : {missing_tags}")
        if forbidden and llm_status == "configured":
            hits = [f for f in forbidden if f in answer]
            if hits:
                print(f"  FORBIDDEN TERMS FOUND: {hits}")

        print(f"  warnings     : {len(warnings)} 条")
        print(f"  blocked      : {len(blocked_actions)} 条")
        print(f"  evidence     : {len(evidence)} 条")
        if topic_counts:
            topic_str = "  ".join(f"{t}:{c}" for t, c in sorted(topic_counts.items()))
            print(f"  evidence topics: {topic_str}")
            if all_topic1:
                print(f"  WARNING: 全部 evidence 来自专题一（遗传育种），topic routing 可能未生效")
        if evidence:
            top = evidence[0]
            print(
                f"    top[0] source={top.get('source_title', '?')[:40]}"
                f"  score={top.get('score', 0):.4f}"
            )

        if analysis_summary:
            print(f"  analysis_summary.intent: {analysis_summary.get('intent', '')[:80]}")

        print(f"  answer (前 500 字):")
        print(f"    {answer[:500]}")

    _divider()
    print(f"\n{'ALL PASSED' if all_passed else 'SOME FAILED'}")
    return all_passed


def main():
    parser = argparse.ArgumentParser(description="Smoke test for /api/rule-aware-answer")
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:57194",
        help="Backend base URL (default: http://127.0.0.1:57194)",
    )
    args = parser.parse_args()
    passed = run_smoke(args.base_url)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
