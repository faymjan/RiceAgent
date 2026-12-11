"""
Smoke test for /api/search — five topic categories.

Usage (from rice-agent-backend/):
    python scripts/smoke_search.py [--base-url http://localhost:8000]

Requires:
- Backend running: uvicorn app.main:app --port 8000
- Milvus reachable at 127.0.0.1:19530 with rice_knowledge collection populated
"""

from __future__ import annotations

import argparse
import json
import sys

# Force UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import httpx

QUERIES = [
    {
        "label": "遗传育种",
        "query": "水稻杂交育种基因组选择分子标记辅助育种",
        "expected_topic": "专题一",
    },
    {
        "label": "分蘖期水分管理",
        "query": "水稻分蘖期如何进行水分管理？",
        "expected_topic": "专题二",
    },
    {
        "label": "稻瘟病防治",
        "query": "稻瘟病的防治措施有哪些？",
        "expected_topic": "专题三",
    },
    {
        "label": "粮食安全政策",
        "query": "国家粮食安全政策的主要内容是什么？",
        "expected_topic": "专题四",
    },
    {
        "label": "NDVI缺氮判断",
        "query": "NDVI遥感指数判断水稻氮素营养状况精准施肥",
        "expected_topic": "专题五",
    },
]


def run_smoke(base_url: str) -> bool:
    all_passed = True
    client = httpx.Client(base_url=base_url, timeout=30.0)

    # Health check first
    try:
        resp = client.get("/api/health")
        resp.raise_for_status()
        health = resp.json()
        print(f"[health] status={health['status']}  milvus={health['milvus']}\n")
    except Exception as exc:
        print(f"[health] FAILED: {exc}")
        return False

    for item in QUERIES:
        label = item["label"]
        query = item["query"]
        expected = item["expected_topic"]

        try:
            resp = client.post(
                "/api/search",
                json={"query": query, "top_k": 5},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            print(f"[{label}] REQUEST FAILED: {exc}\n")
            all_passed = False
            continue

        results = data.get("results", [])
        if not results:
            print(f"[{label}] NO RESULTS\n")
            all_passed = False
            continue

        top = results[0]
        topic_no = top.get("topic_no", "?")
        topic_name = top.get("topic_name", "?")
        score = top.get("score", 0.0)
        source_title = top.get("source_title", "?")
        content_preview = (top.get("content") or "")[:100]
        risk_tags = top.get("risk_tags", [])

        hit_ok = topic_no == expected
        status = "PASS" if hit_ok else "WARN"
        if not hit_ok:
            all_passed = False

        print(f"[{label}] {status}")
        print(f"  query       : {query}")
        print(f"  topic_no    : {topic_no}  (expected {expected})")
        print(f"  topic_name  : {topic_name}")
        print(f"  score       : {score:.4f}")
        print(f"  source_title: {source_title}")
        print(f"  content     : {content_preview}")
        print(f"  risk_tags   : {risk_tags}  (reserved)")
        print()

    return all_passed


def main():
    parser = argparse.ArgumentParser(description="Smoke test for /api/search")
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
