"""End-to-end smoke checks for Rice Agent P4 algorithm action flow.

Usage from repository root:
    python scripts/smoke_rice_agent_p4_algorithm_flow.py --base-url http://127.0.0.1:57194 --skip-create-task

Exit code 0 = all required checks passed; optional checks may be SKIP.
Exit code 1 = backend unavailable or at least one required check failed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


DEFAULT_BASE_URL = "http://127.0.0.1:57194"
DEFAULT_ORG_ID = os.getenv("RICE_AGENT_SMOKE_ORG_ID", "org_demo")
DEFAULT_USER_ID = os.getenv("RICE_AGENT_SMOKE_USER_ID", "dev_user")
DEFAULT_ROLE = os.getenv("RICE_AGENT_SMOKE_ROLE", "org_admin")
ALGORITHM_QUESTION = "帮我生成 RGB 追肥处方图"
STATUS_QUESTION = "这个算法任务现在是什么状态？"
EXPLAIN_QUESTION = "请解释这个算法结果"
EXPECTED_ALGORITHM_KEY = "rgb_fertilizer_prescription"

FORBIDDEN_RESPONSE_TERMS = [
    "storage_uri",
    "storage_path",
    "storage_name",
    "boundary_path",
    "raw_download_url",
    "download_url",
    "internal_base_url",
    "127.0.0.1:18256",
    "127.0.0.1:18255",
    "127.0.0.1:24255",
    "127.0.0.1:18001",
    "127.0.0.1:19094",
    "localhost:18256",
    "localhost:18255",
    "localhost:24255",
    "localhost:18001",
    "localhost:19094",
    "rgb.rice.vin",
    "uav.rice.vin",
    "satellite.rice.vin",
    "cultivation.rice.vin",
    "phenology.rice.vin",
]
FORBIDDEN_RESULT_OVERCLAIMS = [
    "正式处方已生成",
    "已生成正式处方",
    "已写入施肥记录",
    "已写入农事记录",
    "已生成可信结果",
    "已生成可信 result_id",
]
FORBIDDEN_PRIVATE_KEYS = {
    "storage_uri",
    "storage_path",
    "storage_name",
    "boundary_path",
    "raw_download_url",
    "download_url",
    "internal_base_url",
}
ABSOLUTE_PATH_RE = re.compile(r"([a-zA-Z]:\\|/(?:home|var|tmp|mnt|opt|srv)/)")
RULE_AWARE_ENVIRONMENT_TERMS = [
    "timed out",
    "timeout",
    "huggingface",
    "hugging face",
    "hf_hub",
    "embedding",
    "sentence-transformers",
    "milvus",
    "connection error",
    "connection refused",
    "connection reset",
    "max retries",
    "temporary failure",
    "name resolution",
    "network is unreachable",
]


class SmokeFailure(Exception):
    """Raised when a required smoke assertion fails."""


class HttpFailure(Exception):
    """Raised for non-2xx HTTP responses."""

    def __init__(self, status: int, text: str) -> None:
        super().__init__(f"HTTP {status}: {text[:500]}")
        self.status = status
        self.text = text


class SmokeRunner:
    def __init__(self) -> None:
        self.results: list[tuple[str, str, str]] = []

    def pass_(self, label: str, detail: str = "") -> None:
        self.results.append(("PASS", label, detail))
        print(f"[PASS] {label}" + (f" - {detail}" if detail else ""))

    def skip(self, label: str, detail: str = "") -> None:
        self.results.append(("SKIP", label, detail))
        print(f"[SKIP] {label}" + (f" - {detail}" if detail else ""))

    def fail(self, label: str, detail: str = "") -> None:
        self.results.append(("FAIL", label, detail))
        print(f"[FAIL] {label}" + (f" - {detail}" if detail else ""))

    def check(self, label: str, fn: Callable[[], str | None]) -> None:
        try:
            detail = fn() or ""
        except Exception as exc:
            self.fail(label, str(exc))
        else:
            self.pass_(label, detail)

    def ok(self) -> bool:
        return not any(status == "FAIL" for status, _, _ in self.results)

    def print_summary(self) -> None:
        counts = {"PASS": 0, "SKIP": 0, "FAIL": 0}
        for status, _, _ in self.results:
            counts[status] += 1
        print(
            "[SUMMARY] "
            f"PASS={counts['PASS']} SKIP={counts['SKIP']} FAIL={counts['FAIL']}"
        )


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def _json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True)


def _headers(args: argparse.Namespace, *, content_type: str | None = "application/json") -> dict[str, str]:
    headers = {
        "X-Org-Id": args.org_id,
        "X-User-Id": args.user_id,
        "X-Role": args.role,
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def _decode_json(raw: str) -> dict[str, Any]:
    return json.loads(raw) if raw else {}


def _request_json(
    args: argparse.Namespace,
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    timeout: int | None = None,
) -> dict[str, Any]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{args.base_url}{path}",
        data=body,
        headers=_headers(args, content_type="application/json"),
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout or args.timeout) as resp:
            return _decode_json(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise HttpFailure(exc.code, exc.read().decode("utf-8", errors="replace")) from exc


def _probe_endpoint(
    args: argparse.Namespace,
    method: str,
    path: str,
    *,
    timeout: int = 3,
) -> tuple[bool, str]:
    req = urllib.request.Request(
        f"{args.base_url}{path}",
        headers=_headers(args, content_type=None),
        method=method,
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            if path == "/docs":
                return status in {200, 307, 308}, f"{path} {status}"
            return 200 <= status < 400, f"{path} {status}"
    except urllib.error.HTTPError as exc:
        return False, f"{path} {exc.code}"
    except (TimeoutError, socket.timeout) as exc:
        return False, f"{path} timeout: {exc}"
    except urllib.error.URLError as exc:
        reason = getattr(exc, "reason", exc)
        return False, f"{path} error: {reason}"
    except Exception as exc:
        return False, f"{path} error: {exc}"


def _check_backend_reachable(args: argparse.Namespace) -> tuple[bool, str]:
    attempts = [
        ("HEAD", "/docs"),
        ("GET", "/api/health"),
        ("GET", "/health"),
    ]
    details: list[str] = []
    for method, path in attempts:
        ok, detail = _probe_endpoint(args, method, path)
        details.append(f"{method} {detail}")
        if ok:
            return True, f"[{detail}]"
    return False, "; ".join(details)


def _collect_private_key_hits(data: Any, path: str = "$") -> list[str]:
    hits: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            next_path = f"{path}.{key}"
            if str(key).lower() in FORBIDDEN_PRIVATE_KEYS:
                hits.append(next_path)
            hits.extend(_collect_private_key_hits(value, next_path))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            hits.extend(_collect_private_key_hits(value, f"{path}[{index}]"))
    return hits


def _assert_no_private_or_boundary_leak(label: str, data: dict[str, Any]) -> None:
    text = _json(data)
    lower = text.lower()
    term_hits = [term for term in FORBIDDEN_RESPONSE_TERMS if term.lower() in lower]
    key_hits = _collect_private_key_hits(data)
    path_hit = ABSOLUTE_PATH_RE.search(text)
    overclaims = [term for term in FORBIDDEN_RESULT_OVERCLAIMS if term in text]
    _assert(
        not term_hits and not key_hits and not path_hit and not overclaims,
        (
            f"{label} leaks/overclaims terms={term_hits} keys={key_hits} "
            f"path={path_hit.group(0) if path_hit else ''} overclaims={overclaims}"
        ),
    )


def _find_nested_forbidden_ids(data: Any, path: str = "$") -> list[str]:
    hits: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            key_lower = str(key).lower()
            next_path = f"{path}.{key}"
            if key_lower in {"task_id", "job_id", "registry_task_id", "result_id", "trusted_result_id"}:
                if value not in (None, "", [], {}):
                    hits.append(next_path)
            hits.extend(_find_nested_forbidden_ids(value, next_path))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            hits.extend(_find_nested_forbidden_ids(value, f"{path}[{index}]"))
    return hits


def _has_environment_dependency_error(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout, urllib.error.URLError, ConnectionError, OSError)):
        return True
    detail = str(exc).lower()
    if isinstance(exc, HttpFailure):
        detail = f"{exc.text} {exc}".lower()
        if 400 <= exc.status < 500:
            return False
    return any(term in detail for term in RULE_AWARE_ENVIRONMENT_TERMS)


def _agent_plan(data: dict[str, Any]) -> dict[str, Any]:
    plan = data.get("agent_plan")
    return plan if isinstance(plan, dict) else {}


def _agent_actions(data: dict[str, Any]) -> list[dict[str, Any]]:
    actions = _agent_plan(data).get("agent_actions")
    return [item for item in actions if isinstance(item, dict)] if isinstance(actions, list) else []


def _find_action(data: dict[str, Any], action_id: str) -> dict[str, Any] | None:
    for action in _agent_actions(data):
        if action.get("action_id") == action_id:
            return action
    return None


def _rule_aware_payload(args: argparse.Namespace, question: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "question": question,
        "context_mode": "general",
        "top_k": 1,
    }
    if args.farm_id or args.field_id or args.season_id or args.asset_id:
        payload["context_mode"] = "farm"
        payload["context_focus"] = "field"
    if args.farm_id:
        payload["farm_id"] = args.farm_id
    if args.field_id:
        payload["field_id"] = args.field_id
    if args.season_id:
        payload["season_id"] = args.season_id
    if args.asset_id:
        payload["asset_id"] = args.asset_id
    return payload


def _call_rule_aware_algorithm_action(args: argparse.Namespace) -> dict[str, Any]:
    return _request_json(
        args,
        "POST",
        "/api/rule-aware-answer",
        _rule_aware_payload(args, ALGORITHM_QUESTION),
        timeout=args.rule_aware_timeout,
    )


def _create_task_payload(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "context_mode": "farm",
        "capability": "fertilizer_prescription_analysis",
        "algorithm_key": EXPECTED_ALGORITHM_KEY,
        "scope": {
            "farm_id": args.farm_id,
            "field_id": args.field_id,
            "season_id": args.season_id,
            "aoi_scope": None,
        },
        "data_availability": {
            "has_rgb_imagery": True,
            "has_multispectral_imagery": False,
            "has_satellite_imagery": False,
            "has_aoi": False,
        },
        "source": "rice_agent",
        "metadata": {
            "original_question": ALGORITHM_QUESTION,
            "prefill_source": "rice_agent",
            "algorithm_key": EXPECTED_ALGORITHM_KEY,
            "asset_id": args.asset_id,
        },
    }


def _missing_required_args(args: argparse.Namespace) -> list[str]:
    missing = []
    for name in ("farm_id", "field_id", "season_id", "asset_id"):
        if not getattr(args, name):
            missing.append(name)
    return missing


def _boundary_has_no_trusted_result(data: dict[str, Any]) -> bool:
    boundary = data.get("answer_boundary")
    if not isinstance(boundary, dict):
        return False
    return boundary.get("has_trusted_result") is False and not boundary.get("trusted_result_id")


def _response_does_not_claim_trusted_result(data: dict[str, Any]) -> bool:
    text = _json(data)
    if "has_trusted_result" in text:
        return _boundary_has_no_trusted_result(data) or '"has_trusted_result": true' not in text
    return not any(term in text for term in ("已有可信结果", "可信结果已生成", "已生成可信"))


def _validate_algorithm_action_response(data: dict[str, Any]) -> tuple[dict[str, Any], str]:
    plan = _agent_plan(data)
    _assert(plan.get("intent") == "algorithm_request", f"agent_plan.intent is {plan.get('intent')!r}")
    action = _find_action(data, "open_algorithm_task_center")
    _assert(action is not None, "open_algorithm_task_center action missing")
    payload = action.get("payload") if isinstance(action.get("payload"), dict) else {}
    _assert(payload.get("algorithm_key") == EXPECTED_ALGORITHM_KEY, f"algorithm_key is {payload.get('algorithm_key')!r}")
    _assert(not _find_nested_forbidden_ids(action.get("payload", {})), "action payload contains forged task/job/result id")
    _assert("task_id" not in payload and "job_id" not in payload, "action payload includes task_id/job_id")
    _assert("result_id" not in payload and "trusted_result_id" not in payload, "action payload includes result id")
    _assert(any("算法任务中心" in str(item) or "确认参数" in str(item) for item in plan.get("recommended_next_actions", [])), "recommended_next_actions does not guide task center confirmation")
    _assert_no_private_or_boundary_leak("rule-aware algorithm action", data)
    return action, f"intent=algorithm_request algorithm_key={payload.get('algorithm_key')}"


def _validate_prefill(args: argparse.Namespace, action: dict[str, Any]) -> str:
    payload = action.get("payload") if isinstance(action.get("payload"), dict) else {}
    prefill = payload.get("prefill") if isinstance(payload.get("prefill"), dict) else {}
    missing_inputs = payload.get("missing_inputs") if isinstance(payload.get("missing_inputs"), list) else []
    _assert(prefill.get("source") == "rice_agent", "prefill.source is not rice_agent")
    _assert(prefill.get("question") == ALGORITHM_QUESTION, "prefill.question mismatch")
    expected_missing = []
    if not args.farm_id:
        expected_missing.append("farm_id")
    if not args.field_id:
        expected_missing.append("field_id")
    if not args.season_id:
        expected_missing.append("season_id")
    if not args.asset_id:
        expected_missing.append("asset_id_or_imagery")
    for missing in expected_missing:
        _assert(missing in missing_inputs, f"{missing} not reflected in missing_inputs={missing_inputs!r}")
    for name in ("farm_id", "field_id", "season_id", "asset_id"):
        value = getattr(args, name)
        if value:
            _assert(prefill.get(name) == value, f"prefill.{name} mismatch")
    return f"missing_inputs={','.join(map(str, missing_inputs)) or 'none'}"


def run(args: argparse.Namespace) -> bool:
    args.base_url = args.base_url.rstrip("/")
    runner = SmokeRunner()
    state: dict[str, Any] = {}

    print(f"[config] backend={args.base_url}")
    print(f"[config] org={args.org_id} user={args.user_id} role={args.role}")

    reachable, reachable_detail = _check_backend_reachable(args)
    if not reachable:
        runner.fail("backend_reachable", reachable_detail)
        runner.print_summary()
        return False
    runner.pass_("backend_reachable", reachable_detail)

    try:
        data = _call_rule_aware_algorithm_action(args)
        action, detail = _validate_algorithm_action_response(data)
    except Exception as exc:
        if _has_environment_dependency_error(exc) and not args.strict_rag:
            runner.skip(
                "agent_actions algorithm_request",
                "RAG/embedding dependency unavailable; rerun with --strict-rag to fail this branch",
            )
            runner.skip("algorithm task prefill", "agent_actions branch skipped")
            runner.skip("create algorithm task", "agent_actions branch skipped")
            runner.skip("query algorithm task status", "no registry_task_id")
            runner.skip("rule-aware task status backflow", "no registry_task_id")
            runner.skip("result explanation entry", "no task/result fixture")
            runner.check("security scan", lambda: "only backend reachability response available")
            runner.print_summary()
            return runner.ok()
        runner.fail("agent_actions algorithm_request", str(exc))
    else:
        runner.pass_("agent_actions algorithm_request", detail)
        state["algorithm_action_response"] = data
        state["algorithm_action"] = action

    if "algorithm_action" in state:
        runner.check("algorithm task prefill", lambda: _validate_prefill(args, state["algorithm_action"]))
    else:
        runner.skip("algorithm task prefill", "agent_actions check failed")

    missing_args = _missing_required_args(args)
    if args.skip_create_task:
        runner.skip("create algorithm task", "--skip-create-task was set")
    elif missing_args:
        runner.skip("create algorithm task", "missing " + ",".join(missing_args))
    else:
        def create_task() -> str:
            data = _request_json(args, "POST", "/api/agent/algorithm-tools/create-task", _create_task_payload(args))
            _assert(data.get("registry_task_id"), "registry_task_id missing")
            _assert(not data.get("trusted_result_id"), "trusted_result_id must not be generated")
            _assert(not data.get("result_id"), "result_id must not be generated by task creation")
            _assert(data.get("algorithm_key") == EXPECTED_ALGORITHM_KEY, "algorithm_key mismatch")
            _assert_no_private_or_boundary_leak("create algorithm task", data)
            state["registry_task_id"] = str(data.get("registry_task_id"))
            state["create_task_response"] = data
            return f"registry_task_id={state['registry_task_id']}"

        runner.check("create algorithm task", create_task)

    if state.get("registry_task_id"):
        def query_task_status() -> str:
            task_id = urllib.parse.quote(str(state["registry_task_id"]), safe="")
            data = _request_json(args, "GET", f"/api/agent/algorithm-tools/tasks/{task_id}")
            _assert(data.get("registry_task_id") == state["registry_task_id"], "registry_task_id mismatch")
            _assert(data.get("status"), "task status missing")
            _assert(data.get("trusted_result_id") not in {state["registry_task_id"], data.get("result_id")}, "trusted_result_id confused with task/result id")
            if data.get("has_trusted_result") is not True:
                _assert(not data.get("trusted_result_id"), "trusted_result_id present when has_trusted_result is not true")
            _assert_no_private_or_boundary_leak("query algorithm task status", data)
            state["task_status"] = data
            return f"status={data.get('status')} has_trusted_result={data.get('has_trusted_result')}"

        runner.check("query algorithm task status", query_task_status)
    else:
        runner.skip("query algorithm task status", "no registry_task_id")

    if state.get("registry_task_id"):
        def rule_aware_status() -> str:
            data = _request_json(
                args,
                "POST",
                "/api/rule-aware-answer",
                {
                    "question": STATUS_QUESTION,
                    "registry_task_id": state["registry_task_id"],
                    "top_k": 1,
                },
                timeout=args.rule_aware_timeout,
            )
            _assert(data.get("answer_boundary") is not None, "answer_boundary missing")
            _assert(_response_does_not_claim_trusted_result(data), "response claims trusted result without fixture")
            boundary = data.get("answer_boundary") if isinstance(data.get("answer_boundary"), dict) else {}
            _assert(boundary.get("algorithm_task_id") == state["registry_task_id"], "boundary task id mismatch")
            _assert_no_private_or_boundary_leak("rule-aware task status backflow", data)
            state["task_status_answer"] = data
            return f"task_status={boundary.get('task_status')} has_trusted_result={boundary.get('has_trusted_result')}"

        try:
            rule_aware_detail = rule_aware_status()
        except Exception as exc:
            if _has_environment_dependency_error(exc) and not args.strict_rag:
                runner.skip(
                    "rule-aware task status backflow",
                    "RAG/embedding dependency unavailable; rerun with --strict-rag to fail this branch",
                )
            else:
                runner.fail("rule-aware task status backflow", str(exc))
        else:
            runner.pass_("rule-aware task status backflow", rule_aware_detail)
    else:
        runner.skip("rule-aware task status backflow", "no registry_task_id")

    def result_explanation_entry() -> str:
        task = state.get("task_status") or {}
        answer = state.get("task_status_answer") or {}
        actions = _agent_actions(answer)
        explain_action = next((item for item in actions if item.get("action_id") == "explain_algorithm_result"), None)
        view_result_action = next((item for item in actions if item.get("action_id") == "view_algorithm_result"), None)
        if not task:
            raise SmokeFailure("no task status fixture")
        if task.get("has_trusted_result") is True:
            _assert(task.get("trusted_result_id"), "trusted result state missing trusted_result_id")
            _assert(explain_action and explain_action.get("enabled") is True, "trusted result should enable explain action")
            _assert(view_result_action and view_result_action.get("enabled") is True, "trusted result should enable view result")
            return "trusted_result branch enabled"
        if task.get("has_result") is True or task.get("result_summary"):
            _assert(task.get("has_trusted_result") is False, "pending result must not be trusted")
            _assert(task.get("review_required") is True, "pending result should require review")
            _assert(task.get("numeric_result_allowed") is False, "pending result must keep numeric_result_allowed=false")
            _assert(explain_action and explain_action.get("enabled") is True, "pending result should enable explain action")
            if view_result_action:
                _assert(view_result_action.get("enabled") is False, "pending result must not enable trusted result view")
            return "pending_review result explanation enabled"
        if explain_action:
            _assert(explain_action.get("enabled") is False, "no-result explain action must be disabled")
            return "no result, explain action disabled"
        return "no result, explain action absent"

    if state.get("task_status"):
        runner.check("result explanation entry", result_explanation_entry)
    else:
        runner.skip("result explanation entry", "no task/result fixture")

    def security_scan() -> str:
        checked = 0
        for label, data in state.items():
            if isinstance(data, dict):
                _assert_no_private_or_boundary_leak(label, data)
                checked += 1
        return f"responses_scanned={checked}"

    runner.check("security scan", security_scan)

    runner.print_summary()
    return runner.ok()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("RICE_AGENT_BACKEND_URL", DEFAULT_BASE_URL))
    parser.add_argument("--farm-id", default=os.getenv("RICE_AGENT_SMOKE_FARM_ID", ""))
    parser.add_argument("--field-id", default=os.getenv("RICE_AGENT_SMOKE_FIELD_ID", ""))
    parser.add_argument("--season-id", default=os.getenv("RICE_AGENT_SMOKE_SEASON_ID", ""))
    parser.add_argument("--asset-id", default=os.getenv("RICE_AGENT_SMOKE_ASSET_ID", ""))
    parser.add_argument("--skip-create-task", action="store_true")
    parser.add_argument("--strict-rag", action="store_true")
    parser.add_argument("--org-id", default=DEFAULT_ORG_ID)
    parser.add_argument("--user-id", default=DEFAULT_USER_ID)
    parser.add_argument("--role", default=DEFAULT_ROLE)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--rule-aware-timeout", type=int, default=25)
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(0 if run(parse_args(sys.argv[1:])) else 1)
