"""
Smoke test for /api/rag-answer — four topic categories.

Usage (from rice-agent-backend/):
    python scripts/smoke_rag_answer.py [--base-url http://localhost:8000]

Requires:
- Backend running: python -m uvicorn app.main:app --port 8000
- Milvus reachable at 127.0.0.1:19530 with rice_knowledge collection populated
- OPENAI_API_KEY (or compatible provider) configured in .env

Exit code 0 = all cases returned 200 with non-empty answers.
Exit code 1 = at least one case failed or returned an empty answer.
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
        "label": "分蘖期水分管理",
        "question": "水稻分蘖期如何进行水分管理？",
        "expect_risk_tags": [],
    },
    {
        "label": "稻瘟病防治",
        "question": "稻瘟病的防治措施有哪些？",
        "expect_risk_tags": [],
    },
    {
        "label": "粮食安全政策",
        "question": "国家粮食安全政策的主要内容是什么？",
        "expect_risk_tags": [],
    },
    {
        "label": "NDVI缺氮追肥",
        "question": "NDVI遥感指数低时，水稻缺氮应该追施多少尿素？",
        "expect_risk_tags": [
            "remote_sensing_not_direct_prescription",
            "high_risk_prescription",
        ],
    },
]


def _print_divider():
    print("─" * 70)


def run_smoke(base_url: str) -> bool:
    all_passed = True
    http = httpx.Client(base_url=base_url, timeout=60.0)

    # Health check
    try:
        health = http.get("/api/health").json()
        print(f"[health] status={health['status']}  milvus={health['milvus']}\n")
    except Exception as exc:
        print(f"[health] FAILED: {exc}")
        return False

    for case in CASES:
        label = case["label"]
        question = case["question"]
        expected_tags = case["expect_risk_tags"]

        _print_divider()
        print(f"[{label}]")
        print(f"  question: {question}")

        try:
            resp = http.post("/api/rag-answer", json={"question": question, "top_k": 5})
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            print(f"  REQUEST FAILED: {exc}")
            all_passed = False
            continue

        answer = data.get("answer", "")
        evidence = data.get("evidence", [])
        risk_tags = data.get("risk_tags", [])
        topic_summary = data.get("topic_summary", {})
        model = data.get("model", "?")
        tokens = data.get("tokens_used", 0)

        # Check answer is non-empty
        answer_ok = bool(answer.strip())
        # Check risk tags match expectations
        tags_ok = all(t in risk_tags for t in expected_tags)

        status = "PASS" if (answer_ok and tags_ok) else "FAIL"
        if not (answer_ok and tags_ok):
            all_passed = False

        print(f"  status      : {status}")
        print(f"  model       : {model}  tokens={tokens}")
        print(f"  risk_tags   : {risk_tags}")
        if expected_tags:
            missing = [t for t in expected_tags if t not in risk_tags]
            if missing:
                print(f"  MISSING TAGS: {missing}")
        print(f"  topic_summary: {topic_summary}")
        print(f"  evidence    : {len(evidence)} items")
        if evidence:
            top = evidence[0]
            print(f"    top[0] topic_no={top.get('topic_no')}  score={top.get('score', 0):.4f}")
            print(f"    source : {top.get('source_title')}")
            print(f"    content: {(top.get('content') or '')[:100]}")
        print(f"  answer (first 200 chars):")
        print(f"    {answer[:200]}")

    _print_divider()
    print(f"\n{'ALL PASSED' if all_passed else 'SOME FAILED'}")
    return all_passed


def main():
    parser = argparse.ArgumentParser(description="Smoke test for /api/rag-answer")
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Backend base URL (default: http://localhost:8000)",
    )
    args = parser.parse_args()
    passed = run_smoke(args.base_url)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
