"""Smoke test for farm context aware rule-aware answers.

Usage from repository root:
    python scripts/smoke_farm_context_aware_answer.py

Environment:
    RICE_AGENT_BACKEND_URL       default http://127.0.0.1:57194
    RICE_AGENT_SMOKE_ORG_ID      default org_demo
    RICE_AGENT_SMOKE_FARM_ID     default farm_73b0e1d4a0
    RICE_AGENT_SMOKE_FIELD_ID    default field_6a3b7cee4d
    RICE_AGENT_SMOKE_SEASON_ID   default season_712c3725e3

Exit code 0 = all smoke checks passed.
Exit code 1 = backend unavailable or at least one check failed.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


BASE_URL = os.getenv("RICE_AGENT_BACKEND_URL", "http://127.0.0.1:57194").rstrip("/")
ORG_ID = os.getenv("RICE_AGENT_SMOKE_ORG_ID", "org_demo")
FARM_ID = os.getenv("RICE_AGENT_SMOKE_FARM_ID", "farm_73b0e1d4a0")
FIELD_ID = os.getenv("RICE_AGENT_SMOKE_FIELD_ID", "field_6a3b7cee4d")
SEASON_ID = os.getenv("RICE_AGENT_SMOKE_SEASON_ID", "season_712c3725e3")

QUESTION = "请结合当前田块情况，说明现在能不能给出正式追肥处方？"

SENSITIVE_PATTERNS = [
    "127.0.0.1",
    "rgb.rice.vin",
    "uav.rice.vin",
    "satellite.rice.vin",
    "cultivation.rice.vin",
    "phenology.rice.vin",
]

SENSITIVE_KEYS = {
    "storage_path",
    "boundary_path",
    "raw_download_url",
    "download_url",
}

NUMERIC_PRESCRIPTION_RE = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:kg/亩|公斤/亩)|每亩\s*(?:施用|追施|使用)?\s*\d+(?:\.\d+)?)"
)


class SmokeFailure(Exception):
    """Raised when a smoke assertion fails."""


def _headers() -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "X-Org-Id": ORG_ID,
        "X-User-Id": "dev_user",
        "X-Role": "org_admin",
    }


def _request(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}{path}",
        data=body,
        headers=_headers(),
        method=method,
    )
    with urllib.request.urlopen(req, timeout=45) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw) if raw else {}


def _safe_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def _collect_sensitive_keys(data: Any, path: str = "$") -> list[str]:
    hits: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            key_path = f"{path}.{key}"
            if str(key).lower() in SENSITIVE_KEYS:
                hits.append(key_path)
            hits.extend(_collect_sensitive_keys(value, key_path))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            hits.extend(_collect_sensitive_keys(value, f"{path}[{index}]"))
    return hits


def _assert_no_sensitive_terms(label: str, data: dict[str, Any]) -> None:
    text = _safe_json(data).lower()
    term_hits = [term for term in SENSITIVE_PATTERNS if term.lower() in text]
    key_hits = _collect_sensitive_keys(data)
    _assert(
        not term_hits and not key_hits,
        f"{label} exposes forbidden terms={term_hits} keys={key_hits}",
    )


def _scope_value(data: dict[str, Any]) -> str | None:
    scope = data.get("scope")
    if isinstance(scope, dict):
        value = (
            scope.get("scope_level")
            or scope.get("scope_type")
            or scope.get("level")
            or scope.get("type")
        )
        return str(value) if value is not None else None
    value = data.get("context_scope")
    return str(value) if value is not None else None


def _can_generate_prescription(data: dict[str, Any]) -> bool | None:
    guardrails = data.get("agent_guardrails") or data.get("context_guardrails")
    if isinstance(guardrails, dict) and "can_generate_prescription" in guardrails:
        return bool(guardrails["can_generate_prescription"])
    return None


def _guardrail_value(data: dict[str, Any], key: str) -> Any:
    guardrails = data.get("agent_guardrails") or data.get("context_guardrails")
    if isinstance(guardrails, dict):
        return guardrails.get(key)
    return None


def _print_summary(label: str, data: dict[str, Any]) -> None:
    can_generate = _can_generate_prescription(data)
    numeric_allowed = _guardrail_value(data, "numeric_result_allowed")
    print(
        "[summary] "
        f"{label}: "
        f"context_pack_used={data.get('context_pack_used')!r} "
        f"context_scope={data.get('context_scope') or _scope_value(data)!r} "
        f"can_generate_prescription={can_generate!r} "
        f"numeric_result_allowed={numeric_allowed!r}"
    )


def run() -> bool:
    checks: list[tuple[str, bool, str]] = []

    def record(label: str, fn) -> None:
        try:
            fn()
        except Exception as exc:
            checks.append((label, False, str(exc)))
        else:
            checks.append((label, True, ""))

    query = urllib.parse.urlencode(
        {"farm_id": FARM_ID, "field_id": FIELD_ID, "season_id": SEASON_ID}
    )

    print(f"[config] backend={BASE_URL} org={ORG_ID}")
    print(f"[config] farm={FARM_ID} field={FIELD_ID} season={SEASON_ID}")

    try:
        general_pack = _request("GET", "/api/agent/context-pack")
        farm_pack = _request("GET", f"/api/agent/context-pack?{query}")
        general_answer = _request(
            "POST",
            "/api/rule-aware-answer",
            {"question": QUESTION, "top_k": 5, "context_mode": "general"},
        )
        farm_answer = _request(
            "POST",
            "/api/rule-aware-answer",
            {
                "question": QUESTION,
                "top_k": 5,
                "context_mode": "farm",
                "context_focus": "field",
                "farm_id": FARM_ID,
                "field_id": FIELD_ID,
                "season_id": SEASON_ID,
            },
        )
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"[FAIL] backend returned HTTP {exc.code} for smoke setup: {detail[:500]}")
        return False
    except urllib.error.URLError as exc:
        print(f"[FAIL] backend is not reachable at {BASE_URL}: {exc}")
        print("       Start the backend or set RICE_AGENT_BACKEND_URL, then rerun the smoke.")
        return False
    except Exception as exc:
        print(f"[FAIL] request failed: {exc}")
        return False

    record(
        "general context-pack stays general",
        lambda: _assert(
            _scope_value(general_pack) in {"general", None}
            and FARM_ID not in _safe_json(general_pack)
            and FIELD_ID not in _safe_json(general_pack),
            "general pack contains private farm/field scope",
        ),
    )
    record(
        "farm context-pack is scoped",
        lambda: _assert(
            FARM_ID in _safe_json(farm_pack) or FIELD_ID in _safe_json(farm_pack),
            "farm pack does not include the requested safe scope summary",
        ),
    )
    record("general answer has no sensitive terms", lambda: _assert_no_sensitive_terms("general answer", general_answer))
    record("farm pack has no sensitive terms", lambda: _assert_no_sensitive_terms("farm pack", farm_pack))
    record("farm answer has no sensitive terms", lambda: _assert_no_sensitive_terms("farm answer", farm_answer))
    record(
        "general answer does not use context pack",
        lambda: _assert(
            general_answer.get("context_pack_used") is False,
            f"expected context_pack_used=false, got {general_answer.get('context_pack_used')!r}",
        ),
    )
    record(
        "farm answer uses context pack",
        lambda: _assert(
            farm_answer.get("context_pack_used") is True,
            f"expected context_pack_used=true, got {farm_answer.get('context_pack_used')!r}",
        ),
    )
    record(
        "farm answer returns guardrail metadata",
        lambda: _assert(
            "context_guardrails" in farm_answer
            and "context_scope" in farm_answer
            and "context_unavailable_sections" in farm_answer,
            "missing context_guardrails/context_scope/context_unavailable_sections",
        ),
    )

    can_generate = _can_generate_prescription(farm_answer)
    if can_generate is None:
        can_generate = _can_generate_prescription(farm_pack)
    answer_text = str(farm_answer.get("answer", ""))
    if can_generate is False:
        record(
            "numeric prescription is blocked when guardrail forbids it",
            lambda: _assert(
                not NUMERIC_PRESCRIPTION_RE.search(answer_text),
                "answer contains a numeric prescription expression",
            ),
        )

    _print_summary("general answer", general_answer)
    _print_summary("farm context-pack", farm_pack)
    _print_summary("farm answer", farm_answer)
    print("[summary] forbidden term/key scans are included in PASS/FAIL checks")

    passed = True
    for label, ok, detail in checks:
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {label}")
        if detail:
            print(f"       {detail}")
        passed = passed and ok

    print("ALL PASSED" if passed else "SOME FAILED")
    return passed


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
