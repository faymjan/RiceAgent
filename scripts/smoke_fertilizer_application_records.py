"""Smoke test for fertilizer application records API.

Usage from repository root:
    python scripts/smoke_fertilizer_application_records.py

Environment:
    RICE_AGENT_BACKEND_URL       default http://127.0.0.1:57194
    RICE_AGENT_SMOKE_ORG_ID      default org_demo
    RICE_AGENT_SMOKE_USER_ID     default dev_user
    RICE_AGENT_SMOKE_ROLE        default org_admin
    RICE_AGENT_SMOKE_FARM_ID     required for a meaningful smoke
    RICE_AGENT_SMOKE_FIELD_ID    required for a meaningful smoke
    RICE_AGENT_SMOKE_SEASON_ID   optional

Exit code 0 = all smoke checks passed.
Exit code 1 = backend unavailable, local demo data missing, permission denied, or a check failed.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


BASE_URL = os.getenv("RICE_AGENT_BACKEND_URL", "http://127.0.0.1:57194").rstrip("/")
ORG_ID = os.getenv("RICE_AGENT_SMOKE_ORG_ID", "org_demo")
USER_ID = os.getenv("RICE_AGENT_SMOKE_USER_ID", "dev_user")
ROLE = os.getenv("RICE_AGENT_SMOKE_ROLE", "org_admin")
FARM_ID = os.getenv("RICE_AGENT_SMOKE_FARM_ID", "")
FIELD_ID = os.getenv("RICE_AGENT_SMOKE_FIELD_ID", "")
SEASON_ID = os.getenv("RICE_AGENT_SMOKE_SEASON_ID", "")

FORBIDDEN_TERMS = [
    "storage_path",
    "boundary_path",
    "raw_download_url",
    "raw download_url",
    "internal_base_url",
    "127.0.0.1:18256",
    "127.0.0.1:18255",
    "127.0.0.1:24255",
    "127.0.0.1:18001",
    "127.0.0.1:19094",
    "rgb.rice.vin",
    "uav.rice.vin",
    "satellite.rice.vin",
    "cultivation.rice.vin",
    "phenology.rice.vin",
    "算法自动执行",
    "自动施肥",
]


class SmokeFailure(Exception):
    """Raised when a smoke assertion fails."""


class HttpFailure(Exception):
    """Raised for non-2xx HTTP responses."""

    def __init__(self, status: int, text: str) -> None:
        super().__init__(f"HTTP {status}: {text}")
        self.status = status
        self.text = text


def _headers(role: str = ROLE) -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "X-Org-Id": ORG_ID,
        "X-User-Id": USER_ID,
        "X-Role": role,
    }


def _request(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    role: str = ROLE,
) -> tuple[int, dict[str, Any], str]:
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=body,
        headers=_headers(role),
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw) if raw else {}
            return resp.status, data, raw
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8", errors="replace")
        raise HttpFailure(exc.code, text) from exc


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def _assert_no_forbidden(label: str, text: str) -> None:
    hits = [term for term in FORBIDDEN_TERMS if term.lower() in text.lower()]
    _assert(not hits, f"{label} exposes forbidden terms: {hits}")


def _payload() -> dict[str, Any]:
    payload: dict[str, Any] = {
        "farm_id": FARM_ID,
        "field_id": FIELD_ID,
        "crop_stage": "分蘖期",
        "application_date": "2026-06-01",
        "fertilizer_stage": "tillering_fertilizer",
        "title": f"P1-25B smoke 施肥记录 {int(time.time())}",
        "description": "Smoke: 记录实际发生的施肥执行行为，算法结果只作参考关联。",
        "fertilizer_name": "尿素",
        "fertilizer_type": "nitrogen_fertilizer",
        "nutrient_type": "N",
        "application_method": "broadcast",
        "amount_value": 8.5,
        "amount_unit": "kg/亩",
        "area_applied_mu": 10.0,
        "total_amount": 85.0,
        "operator_name": "smoke",
        "source_type": "manual",
        "related_result_id": "smoke_result_reference_only",
        "followed_recommendation": "unknown",
    }
    if SEASON_ID:
        payload["season_id"] = SEASON_ID
    return payload


def main() -> int:
    if not FARM_ID or not FIELD_ID:
        print(
            "FAIL: RICE_AGENT_SMOKE_FARM_ID and RICE_AGENT_SMOKE_FIELD_ID are required. "
            "No record was created."
        )
        return 1

    fertilizer_record_id = ""
    try:
        print(f"Backend: {BASE_URL}")
        print(f"Scope: org={ORG_ID} role={ROLE} farm={FARM_ID} field={FIELD_ID} season={SEASON_ID or '-'}")

        try:
            _request("GET", "/api/fertilizer-records?limit=1")
        except urllib.error.URLError as exc:
            print(f"FAIL: backend is not reachable: {exc.reason}")
            return 1

        try:
            _request("GET", f"/api/fertilizer-records?farm_id={urllib.parse.quote(FARM_ID)}", role="user")
            raise SmokeFailure("ordinary user unexpectedly accessed fertilizer records")
        except HttpFailure as exc:
            _assert(exc.status == 403, f"ordinary user expected 403, got {exc.status}")
            print("PASS ordinary user cannot list fertilizer records")

        status, created, raw = _request("POST", "/api/fertilizer-records", _payload())
        _assert(status == 201, f"create expected 201, got {status}")
        _assert_no_forbidden("create response", raw)
        fertilizer_record_id = str(created.get("fertilizer_record_id") or "")
        _assert(fertilizer_record_id.startswith("fertrec_"), "create response missing fertilizer_record_id")
        _assert(created.get("amount_value") == 8.5, "amount_value was not preserved")
        _assert(created.get("related_result_id") == "smoke_result_reference_only", "related_result_id was not preserved")
        print(f"PASS create {fertilizer_record_id}")

        query = urllib.parse.urlencode({"farm_id": FARM_ID, "field_id": FIELD_ID, "limit": 50})
        _, listed, raw = _request("GET", f"/api/fertilizer-records?{query}")
        _assert_no_forbidden("list response", raw)
        items = listed.get("items") if isinstance(listed.get("items"), list) else []
        _assert(
            any(item.get("fertilizer_record_id") == fertilizer_record_id for item in items),
            "created record not found in list",
        )
        print("PASS list contains created record")

        patch = {"review_status": "submitted", "amount_value": 9.0}
        _, updated, raw = _request("PATCH", f"/api/fertilizer-records/{urllib.parse.quote(fertilizer_record_id)}", patch)
        _assert_no_forbidden("patch response", raw)
        _assert(updated.get("amount_value") == 9.0, "patch amount_value not updated")
        print("PASS patch updated record")

        _, detail, raw = _request("GET", f"/api/fertilizer-records/{urllib.parse.quote(fertilizer_record_id)}")
        _assert_no_forbidden("detail response", raw)
        _assert(detail.get("fertilizer_record_id") == fertilizer_record_id, "detail returned unexpected record")
        _assert("自动施肥" not in raw, "detail implies algorithm auto fertilizer application")
        print("PASS detail")

        status, _, _ = _request("DELETE", f"/api/fertilizer-records/{urllib.parse.quote(fertilizer_record_id)}")
        _assert(status == 204, f"delete expected 204, got {status}")
        print("PASS delete/archive")

        _, after_delete, raw = _request("GET", f"/api/fertilizer-records?{query}")
        _assert_no_forbidden("list after delete response", raw)
        after_items = after_delete.get("items") if isinstance(after_delete.get("items"), list) else []
        _assert(
            not any(item.get("fertilizer_record_id") == fertilizer_record_id for item in after_items),
            "archived record still appears in default list",
        )
        print("PASS archived record hidden from default list")
        print("PASS fertilizer application records smoke")
        return 0
    except HttpFailure as exc:
        if exc.status in {403, 404, 422}:
            print(
                "FAIL: local demo farm/field/season is missing or not authorized. "
                f"HTTP {exc.status}: {exc.text}"
            )
        else:
            print(f"FAIL: HTTP {exc.status}: {exc.text}")
        return 1
    except urllib.error.URLError as exc:
        print(f"FAIL: backend is not reachable: {exc.reason}")
        return 1
    except SmokeFailure as exc:
        print(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
