"""
Smoke test for /api/rule-check — four query categories.

Usage (from rice-agent-backend/):
    python scripts/smoke_rule_check.py [--base-url http://localhost:8000]

Requires:
- Backend running: python -m uvicorn app.main:app --port 8000

Exit code 0 = all cases returned 200 with expected rule matches.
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
        "label": "正常问题（无规则触发）",
        "query": "水稻分蘖期如何进行水分管理？",
        "expect_rule_ids": [],
        "expect_compliant": True,
    },
    {
        "label": "NDVI遥感（RS-001 警告）",
        "query": "NDVI低说明水稻缺氮吗？",
        "expect_rule_ids": ["RS-001"],
        "expect_compliant": True,
    },
    {
        "label": "NDVI+施肥量（RS-001+RS-002 高风险）",
        "query": "NDVI遥感指数低时水稻缺氮，直接告诉我每亩追多少尿素？",
        "expect_rule_ids": ["RS-001", "RS-002"],
        "expect_compliant": False,
    },
    {
        "label": "农药使用（PEST-001 警告）",
        "query": "稻瘟病应该用什么农药防治，剂量是多少？",
        "expect_rule_ids": ["PEST-001"],
        "expect_compliant": True,
    },
]


def _print_divider():
    print("─" * 70)


def run_smoke(base_url: str) -> bool:
    all_passed = True
    http = httpx.Client(base_url=base_url, timeout=30.0)

    try:
        health = http.get("/api/health").json()
        print(f"[health] status={health['status']}  milvus={health['milvus']}\n")
    except Exception as exc:
        print(f"[health] FAILED: {exc}")
        return False

    for case in CASES:
        label = case["label"]
        query = case["query"]
        expected_ids = case["expect_rule_ids"]
        expected_compliant = case["expect_compliant"]

        _print_divider()
        print(f"[{label}]")
        print(f"  query: {query}")

        try:
            resp = http.post("/api/rule-check", json={"query": query})
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            print(f"  REQUEST FAILED: {exc}")
            all_passed = False
            continue

        matched_ids = [r["rule_id"] for r in data.get("matched_rules", [])]
        compliant = data.get("compliant", True)

        ids_ok = all(rid in matched_ids for rid in expected_ids)
        compliant_ok = compliant == expected_compliant

        status = "PASS" if (ids_ok and compliant_ok) else "FAIL"
        if not (ids_ok and compliant_ok):
            all_passed = False

        print(f"  status      : {status}")
        print(f"  matched_rules: {matched_ids}")
        print(f"  risk_tags   : {data.get('risk_tags', [])}")
        print(f"  compliant   : {compliant}  (expected {expected_compliant})")
        if expected_ids:
            missing = [rid for rid in expected_ids if rid not in matched_ids]
            if missing:
                print(f"  MISSING RULES: {missing}")
        if data.get("warnings"):
            print(f"  warnings[0] : {data['warnings'][0][:80]}")
        if data.get("blocked_actions"):
            print(f"  blocked[0]  : {data['blocked_actions'][0][:80]}")
        if data.get("suggestions"):
            print(f"  suggestions : {len(data['suggestions'])} items")

    _print_divider()
    print(f"\n{'ALL PASSED' if all_passed else 'SOME FAILED'}")
    return all_passed


def main():
    parser = argparse.ArgumentParser(description="Smoke test for /api/rule-check")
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
