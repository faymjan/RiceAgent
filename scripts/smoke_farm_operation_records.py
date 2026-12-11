"""Smoke test for farm operation records API.

Usage from repository root:
    python scripts/smoke_farm_operation_records.py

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
    "自动执行农事",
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
        "operation_type": "施肥事件引用",
        "operation_date": "2026-06-01",
        "title": f"P1-24C smoke 农事记录 {int(time.time())}",
        "description": "Smoke: 仅验证农事事件引用，不替代正式施肥记录。",
        "crop_stage": "分蘖期",
        "operation_method": "现场记录",
        "materials_used": "无正式施肥明细",
        "observed_condition": "联调 smoke 记录",
        "attachments_summary": "本脚本不上传附件",
        "source_type": "manual",
        "related_result_id": "smoke_result_reference_only",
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

    operation_id = ""
    try:
        print(f"Backend: {BASE_URL}")
        print(f"Scope: org={ORG_ID} role={ROLE} farm={FARM_ID} field={FIELD_ID} season={SEASON_ID or '-'}")

        try:
            _request("GET", "/api/farm-operations?limit=1")
        except urllib.error.URLError as exc:
            print(f"FAIL: backend is not reachable: {exc.reason}")
            return 1

        try:
            _request("GET", f"/api/farm-operations?farm_id={urllib.parse.quote(FARM_ID)}", role="user")
            raise SmokeFailure("ordinary user unexpectedly accessed farm operation records")
        except HttpFailure as exc:
            _assert(exc.status == 403, f"ordinary user expected 403, got {exc.status}")
            print("PASS ordinary user cannot list farm operation records")

        status, created, raw = _request("POST", "/api/farm-operations", _payload())
        _assert(status == 201, f"create expected 201, got {status}")
        _assert_no_forbidden("create response", raw)
        operation_id = str(created.get("operation_id") or "")
        _assert(operation_id.startswith("oprec_"), "create response missing operation_id")
        _assert(created.get("operation_type") == "施肥事件引用", "operation_type was not preserved")
        _assert(created.get("related_result_id") == "smoke_result_reference_only", "related_result_id was not preserved")
        print(f"PASS create {operation_id}")

        query = urllib.parse.urlencode({"farm_id": FARM_ID, "field_id": FIELD_ID, "limit": 50})
        _, listed, raw = _request("GET", f"/api/farm-operations?{query}")
        _assert_no_forbidden("list response", raw)
        items = listed.get("items") if isinstance(listed.get("items"), list) else []
        _assert(any(item.get("operation_id") == operation_id for item in items), "created record not found in list")
        print("PASS list contains created record")

        patch = {"title": "P1-24C smoke 农事记录已编辑", "review_status": "reviewed"}
        _, updated, raw = _request("PATCH", f"/api/farm-operations/{urllib.parse.quote(operation_id)}", patch)
        _assert_no_forbidden("patch response", raw)
        _assert(updated.get("title") == patch["title"], "patch title not updated")
        print("PASS patch updated record")

        _, detail, raw = _request("GET", f"/api/farm-operations/{urllib.parse.quote(operation_id)}")
        _assert_no_forbidden("detail response", raw)
        _assert(detail.get("operation_id") == operation_id, "detail returned unexpected record")
        _assert("自动执行" not in raw, "detail implies algorithm auto execution")
        print("PASS detail")

        status, _, _ = _request("DELETE", f"/api/farm-operations/{urllib.parse.quote(operation_id)}")
        _assert(status == 204, f"delete expected 204, got {status}")
        print("PASS delete/archive")

        _, after_delete, raw = _request("GET", f"/api/farm-operations?{query}")
        _assert_no_forbidden("list after delete response", raw)
        after_items = after_delete.get("items") if isinstance(after_delete.get("items"), list) else []
        _assert(
            not any(item.get("operation_id") == operation_id for item in after_items),
            "archived record still appears in default list",
        )
        print("PASS archived record hidden from default list")
        print("PASS farm operation records smoke")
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
