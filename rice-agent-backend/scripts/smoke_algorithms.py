"""
Smoke test for algorithms gateway endpoints.

Usage (from rice-agent-backend/):
    python scripts/smoke_algorithms.py
    python scripts/smoke_algorithms.py --base-url http://127.0.0.1:57194

Exit code 0 means the backend gateway is reachable and response contracts are
stable. Downstream algorithm services that are not running are reported as
SKIP/WARNING, not as backend failures.
"""

from __future__ import annotations

import argparse
import re
import sys
from typing import Any

import httpx


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


DEFAULT_BASE_URL = "http://127.0.0.1:57194"
FORBIDDEN_AMOUNT_PATTERN = re.compile(
    r"(kg/亩|公斤/亩|斤/亩|kg/hm²|kg/hm2)",
    re.IGNORECASE,
)


def _print_divider() -> None:
    print("-" * 78)


def _flatten_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(_flatten_text(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(_flatten_text(v) for v in value)
    return str(value)


def _has_fields(data: dict[str, Any], fields: tuple[str, ...]) -> list[str]:
    return [field for field in fields if field not in data]


def _post_json(http: httpx.Client, path: str, payload: dict[str, Any]) -> dict[str, Any]:
    resp = http.post(path, json=payload)
    resp.raise_for_status()
    return resp.json()


def _print_status(label: str, status: str, details: list[str]) -> None:
    print(f"[{label}] {status}")
    for detail in details:
        print(f"  - {detail}")


def _check_unified_fields(label: str, data: dict[str, Any]) -> list[str]:
    return _has_fields(
        data,
        (
            "algorithm",
            "version",
            "status",
            "task_id",
            "pct",
            "message",
            "download_urls",
            "warnings",
            "risk_tags",
            "blocked_actions",
            "numeric_result_allowed",
            "input_summary",
            "raw",
        ),
    )


def _downstream_status(data: dict[str, Any]) -> str | None:
    if data.get("status") != "error":
        return None
    text = _flatten_text({"message": data.get("message"), "warnings": data.get("warnings")})
    if "service unavailable" in text or "Connection refused" in text or "actively refused" in text:
        return "unavailable / skipped"
    if "HTTP 400" in text or "HTTP 422" in text:
        return "available but rejected sample payload"
    return "error"


def _check_legacy_fertilizer(http: httpx.Client) -> bool:
    payload = {
        "region": "江苏省南京市",
        "variety_name": "南粳9108",
        "growth_stage": "分蘖期",
        "ndvi_value": 0.62,
        "allow_prescriptive_amounts": False,
    }
    try:
        data = _post_json(http, "/api/algorithms/fertilizer-plan", payload)
    except Exception as exc:
        _print_status("legacy fertilizer-plan", "FAIL", [f"request failed: {exc}"])
        return False

    details = []
    missing = _check_unified_fields("legacy fertilizer-plan", data)
    if missing:
        details.append(f"missing fields: {missing}")
    if data.get("numeric_result_allowed") is not False:
        details.append("numeric_result_allowed is not false")
    if FORBIDDEN_AMOUNT_PATTERN.search(_flatten_text({"answer": data.get("answer"), "plan_summary": data.get("plan_summary")})):
        details.append("found forbidden fertilizer amount unit in user-facing fields")

    passed = not details
    if passed:
        details = ["legacy endpoint is deprecated but safe", "numeric_result_allowed=false"]
    _print_status("legacy fertilizer-plan", "PASS" if passed else "FAIL", details)
    return passed


def _check_gateway_endpoint(
    http: httpx.Client,
    label: str,
    path: str,
    payload: dict[str, Any],
    *,
    remote_sensing: bool,
) -> bool:
    try:
        data = _post_json(http, path, payload)
    except Exception as exc:
        _print_status(label, "FAIL", [f"backend gateway request failed: {exc}"])
        return False

    details: list[str] = []
    missing = _check_unified_fields(label, data)
    if missing:
        details.append(f"missing fields: {missing}")

    if remote_sensing:
        if "numeric_result_allowed" not in data:
            details.append("numeric_result_allowed missing")
        if not isinstance(data.get("risk_tags"), list) or not data.get("risk_tags"):
            details.append("risk_tags missing or empty")
        if not isinstance(data.get("warnings"), list) or not data.get("warnings"):
            details.append("warnings missing or empty")
        visible_text = _flatten_text(
            {
                "message": data.get("message"),
                "warnings": data.get("warnings"),
                "blocked_actions": data.get("blocked_actions"),
            }
        )
        if FORBIDDEN_AMOUNT_PATTERN.search(visible_text):
            details.append("found forbidden fertilizer amount unit in gateway text")

    if details:
        _print_status(label, "FAIL", details)
        return False

    downstream = _downstream_status(data)
    if downstream == "unavailable / skipped":
        _print_status(label, "SKIP", [f"downstream {label} service unavailable / skipped", "backend gateway contract is stable"])
        return True
    if downstream:
        _print_status(label, "WARNING", [f"downstream {downstream}", "backend gateway contract is stable"])
        return True

    _print_status(
        label,
        "PASS",
        [
            f"status={data.get('status')} pct={data.get('pct')} task_id={data.get('task_id')}",
            "backend gateway contract is stable",
        ],
    )
    return True


def run_smoke(base_url: str) -> bool:
    try:
        with httpx.Client(base_url=base_url, timeout=20.0) as http:
            _print_divider()
            print(f"Algorithms gateway smoke target: {base_url}")
            health = http.get("/api/health")
            health.raise_for_status()
            print("backend gateway available")
            _print_divider()

            results = [
                _check_legacy_fertilizer(http),
                _check_gateway_endpoint(
                    http,
                    "cultivation",
                    "/api/algorithms/cultivation-plan",
                    {"targetYield": 650, "plantingVariety": "南粳9108", "plantingMethod": "机插秧"},
                    remote_sensing=False,
                ),
                _check_gateway_endpoint(
                    http,
                    "rgb",
                    "/api/algorithms/rgb-fertilizer",
                    {"Ns": 100, "DAT": 30, "levels": 3},
                    remote_sensing=True,
                ),
                _check_gateway_endpoint(
                    http,
                    "uav",
                    "/api/algorithms/uav-multispectral-fertilizer",
                    {"Ns": 100, "DAT": 30, "levels": 3},
                    remote_sensing=True,
                ),
                _check_gateway_endpoint(
                    http,
                    "satellite",
                    "/api/algorithms/satellite-fertilizer",
                    {
                        "aoi_geojson": {"type": "FeatureCollection", "features": []},
                        "date_start": "2026-05-01",
                        "date_end": "2026-05-10",
                        "max_cloud_cover": 15,
                        "Ns": 100,
                        "DAT": 30,
                    },
                    remote_sensing=True,
                ),
            ]
    except httpx.RequestError:
        print(f"Backend is not available at {base_url}. Please start uvicorn first.")
        return False

    _print_divider()
    passed = all(results)
    print("ALL PASSED" if passed else "SOME FAILED")
    return passed


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke test for algorithms gateway endpoints")
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help=f"Backend base URL (default: {DEFAULT_BASE_URL})",
    )
    args = parser.parse_args()
    sys.exit(0 if run_smoke(args.base_url) else 1)


if __name__ == "__main__":
    main()
