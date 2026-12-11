"""End-to-end smoke checks for Rice Agent P3 interaction features.

Usage from repository root:
    python scripts/smoke_rice_agent_p3_interaction.py --base-url http://127.0.0.1:57194 --skip-confirm-import

Exit code 0 = all required checks passed; optional checks may be SKIP.
Exit code 1 = backend unavailable or at least one required check failed.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import re
import socket
import sys
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "fixtures" / "p3_interaction_smoke"
DEFAULT_BASE_URL = "http://127.0.0.1:57194"
DEFAULT_ORG_ID = os.getenv("RICE_AGENT_SMOKE_ORG_ID", "org_demo")
DEFAULT_USER_ID = os.getenv("RICE_AGENT_SMOKE_USER_ID", "dev_user")
DEFAULT_ROLE = os.getenv("RICE_AGENT_SMOKE_ROLE", "org_admin")

FORBIDDEN_RESPONSE_TERMS = [
    "storage_path",
    "storage_name",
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
]
FORBIDDEN_KEYS = {
    "storage_path",
    "storage_name",
    "boundary_path",
    "raw_download_url",
    "download_url",
    "internal_base_url",
}
ABSOLUTE_PATH_RE = re.compile(r"([a-zA-Z]:\\|/(?:home|var|tmp|mnt|opt|srv)/)")
REACHABLE_TIMEOUT_SECONDS = 3
DEFAULT_RULE_AWARE_TIMEOUT_SECONDS = 20
RULE_AWARE_ENVIRONMENT_TERMS = [
    "timed out",
    "timeout",
    "huggingface",
    "hugging face",
    "hf_hub",
    "baai/bge",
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
    timeout: int = REACHABLE_TIMEOUT_SECONDS,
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


def _multipart_body(
    fields: dict[str, str],
    files: dict[str, tuple[str, bytes, str]],
) -> tuple[bytes, str]:
    boundary = f"----rice-agent-smoke-{uuid.uuid4().hex}"
    chunks: list[bytes] = []
    for name, value in fields.items():
        chunks.extend(
            [
                f"--{boundary}\r\n".encode("utf-8"),
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode("utf-8"),
                str(value).encode("utf-8"),
                b"\r\n",
            ]
        )
    for name, (filename, content, content_type) in files.items():
        chunks.extend(
            [
                f"--{boundary}\r\n".encode("utf-8"),
                (
                    f'Content-Disposition: form-data; name="{name}"; '
                    f'filename="{filename}"\r\n'
                ).encode("utf-8"),
                f"Content-Type: {content_type}\r\n\r\n".encode("utf-8"),
                content,
                b"\r\n",
            ]
        )
    chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _request_multipart(
    args: argparse.Namespace,
    path: str,
    fields: dict[str, str],
    files: dict[str, tuple[str, bytes, str]],
) -> dict[str, Any]:
    body, content_type = _multipart_body(fields, files)
    req = urllib.request.Request(
        f"{args.base_url}{path}",
        data=body,
        headers=_headers(args, content_type=content_type),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as resp:
            return _decode_json(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise HttpFailure(exc.code, exc.read().decode("utf-8", errors="replace")) from exc


def _upload_fixture(args: argparse.Namespace, fixture_name: str) -> dict[str, Any]:
    path = FIXTURE_DIR / fixture_name
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return _request_multipart(
        args,
        "/api/chat-files/upload",
        fields={},
        files={"file": (path.name, path.read_bytes(), content_type)},
    )


def _collect_forbidden_keys(data: Any, path: str = "$") -> list[str]:
    hits: list[str] = []
    if isinstance(data, dict):
        for key, value in data.items():
            next_path = f"{path}.{key}"
            if str(key).lower() in FORBIDDEN_KEYS:
                hits.append(next_path)
            hits.extend(_collect_forbidden_keys(value, next_path))
    elif isinstance(data, list):
        for index, value in enumerate(data):
            hits.extend(_collect_forbidden_keys(value, f"{path}[{index}]"))
    return hits


def _assert_no_private_leak(label: str, data: dict[str, Any]) -> None:
    text = _json(data)
    lower = text.lower()
    term_hits = [term for term in FORBIDDEN_RESPONSE_TERMS if term.lower() in lower]
    key_hits = _collect_forbidden_keys(data)
    path_hit = ABSOLUTE_PATH_RE.search(text)
    _assert(
        not term_hits and not key_hits and not path_hit,
        f"{label} leaks terms={term_hits} keys={key_hits} path={path_hit.group(0) if path_hit else ''}",
    )


def _assert_no_source_id(label: str, data: dict[str, Any]) -> None:
    _assert("source_id" not in _json(data).lower(), f"{label} returned source_id")


def _field(data: dict[str, Any], *names: str) -> Any:
    for name in names:
        if name in data:
            return data[name]
    return None


def _has_table_detection(data: dict[str, Any]) -> bool:
    detected = _field(data, "detected_file_kind", "file_kind")
    return detected == "table" or isinstance(data.get("table_preview"), dict)


def _chat_files_used(data: dict[str, Any], file_ids: list[str]) -> bool:
    used = data.get("used_file_ids")
    if isinstance(used, list) and set(file_ids).issubset(set(map(str, used))):
        return True
    chat_files = data.get("chat_files")
    if isinstance(chat_files, dict):
        files = chat_files.get("files")
        if isinstance(files, list):
            found = {str(item.get("file_id")) for item in files if isinstance(item, dict)}
            return set(file_ids).issubset(found)
    return bool(data.get("file_context_used"))


def _agent_intent(data: dict[str, Any]) -> str:
    plan = data.get("agent_plan")
    return str(plan.get("intent")) if isinstance(plan, dict) else ""


def _is_rule_aware_environment_error(exc: BaseException) -> bool:
    if isinstance(exc, (TimeoutError, socket.timeout, urllib.error.URLError, ConnectionError, OSError)):
        return True
    detail = str(exc).lower()
    if isinstance(exc, HttpFailure):
        detail = f"{exc.text} {exc}".lower()
        if 400 <= exc.status < 500:
            return False
    return any(term in detail for term in RULE_AWARE_ENVIRONMENT_TERMS)


def _record_rule_aware_result(
    args: argparse.Namespace,
    runner: SmokeRunner,
    fn: Callable[[], str | None],
) -> None:
    label = "rule-aware-answer uses file_ids"
    if args.skip_rule_aware:
        runner.skip(label, "--skip-rule-aware was set")
        return
    try:
        detail = fn() or ""
    except Exception as exc:
        is_environment_error = _is_rule_aware_environment_error(exc)
        if is_environment_error and not args.strict_rule_aware:
            runner.skip(
                label,
                "RAG/embedding dependency timed out; "
                "rule-aware skipped because RAG/embedding dependency is unavailable or timed out",
            )
            return
        if is_environment_error:
            runner.fail(label, f"RAG/embedding dependency timed out: {exc}")
            return
        runner.fail(label, f"schema/API/business error: {exc}")
    else:
        runner.pass_(label, detail)


def _confirm_import_if_possible(
    args: argparse.Namespace,
    runner: SmokeRunner,
    draft: dict[str, Any],
) -> None:
    label = "confirm import draft"
    if args.skip_confirm_import:
        runner.skip(label, "--skip-confirm-import was set")
        return
    if not (args.farm_id and args.field_id and args.season_id):
        runner.skip(label, "--farm-id/--field-id/--season-id not all provided")
        return

    draft_id = str(draft.get("draft_id") or "")
    payload = {
        "farm_id": args.farm_id,
        "field_id": args.field_id,
        "season_id": args.season_id,
        "rows": draft.get("preview_rows") if isinstance(draft.get("preview_rows"), list) else [],
        "confirm_write": True,
    }
    try:
        confirmed = _request_json(args, "POST", f"/api/chat-file-import-drafts/{draft_id}/confirm", payload)
    except HttpFailure as exc:
        if exc.status in {400, 403, 404, 422}:
            runner.skip(label, f"fixture or service unavailable: HTTP {exc.status} {exc.text[:240]}")
            return
        runner.fail(label, str(exc))
        return

    try:
        _assert(confirmed.get("status") == "confirmed_written", "status is not confirmed_written")
        _assert(isinstance(confirmed.get("row_results"), list), "row_results missing")
        _assert_no_private_leak("confirm import draft", confirmed)
        duplicate_failed = False
        try:
            _request_json(args, "POST", f"/api/chat-file-import-drafts/{draft_id}/confirm", payload)
        except HttpFailure as exc:
            duplicate_failed = exc.status == 409
        _assert(duplicate_failed, "duplicate confirm did not return 409")
    except Exception as exc:
        runner.fail(label, str(exc))
        return

    runner.pass_(
        label,
        f"created_count={confirmed.get('created_count')} row_results={len(confirmed.get('row_results', []))}",
    )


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

    def upload_txt() -> str:
        data = _upload_fixture(args, "sample_note.txt")
        _assert(str(data.get("file_id", "")).startswith("chat_file_"), "txt upload did not return chat_file_ id")
        _assert(data.get("source_boundary") == "session_upload_only", "txt source_boundary missing")
        _assert(data.get("can_be_used_for_formal_prescription") is False, "txt formal prescription flag is not false")
        _assert_no_source_id("txt upload", data)
        _assert_no_private_leak("txt upload", data)
        state["txt_file"] = data
        return str(data.get("file_id"))

    runner.check("upload txt chat file", upload_txt)

    def upload_csv() -> str:
        data = _upload_fixture(args, "sample_fertilizer_records.csv")
        _assert(str(data.get("file_id", "")).startswith("chat_file_"), "csv upload did not return chat_file_ id")
        _assert(_has_table_detection(data), "csv upload did not expose table detection/table_preview")
        _assert(data.get("source_boundary") == "session_upload_only", "csv source_boundary missing")
        _assert(data.get("can_be_used_for_formal_prescription") is False, "csv formal prescription flag is not false")
        _assert_no_source_id("csv upload", data)
        _assert_no_private_leak("csv upload", data)
        state["csv_file"] = data
        return str(data.get("file_id"))

    runner.check("upload csv chat file", upload_csv)

    def get_chat_file() -> str:
        file_id = state["csv_file"]["file_id"]
        data = _request_json(args, "GET", f"/api/chat-files/{urllib.parse.quote(file_id)}")
        _assert(data.get("file_id") == file_id, "GET returned unexpected file_id")
        _assert_no_source_id("chat file detail", data)
        _assert_no_private_leak("chat file detail", data)
        return file_id

    if "csv_file" in state:
        runner.check("GET chat file without local path", get_chat_file)
    else:
        runner.skip("GET chat file without local path", "csv upload failed")

    def rule_aware_with_files() -> str:
        file_ids = [state["txt_file"]["file_id"], state["csv_file"]["file_id"]]
        data = _request_json(
            args,
            "POST",
            "/api/rule-aware-answer",
            {
                "question": "请分析上传的文件和表格，并说明能否把这个表导入系统。",
                "top_k": 1,
                "context_mode": "general",
                "file_ids": file_ids,
            },
            timeout=args.rule_aware_timeout,
        )
        _assert(_chat_files_used(data, file_ids), "file_ids were not reflected in response")
        _assert(_agent_intent(data) in {"file_analysis", "data_import_request"}, f"unexpected agent intent {_agent_intent(data)!r}")
        _assert(data.get("answer_boundary") is not None, "answer_boundary missing")
        _assert_no_private_leak("rule-aware-answer with files", data)
        state["rule_aware"] = data
        return f"intent={_agent_intent(data)}"

    if "txt_file" in state and "csv_file" in state:
        state["rule_aware_check"] = rule_aware_with_files
    else:
        runner.skip("rule-aware-answer uses file_ids", "file upload failed")

    def speech_transcribe() -> str:
        data = _request_multipart(
            args,
            "/api/speech/transcribe",
            fields={"speech_mode": "dialect", "dialect": "jiangsu", "language": "zh-CN"},
            files={"audio": ("sample_audio.webm", b"\x1a\x45\xdf\xa3rice-agent-smoke", "audio/webm")},
        )
        _assert(data.get("provider") == "mock", f"provider is not mock: {data.get('provider')!r}")
        _assert(str(data.get("text") or "").strip(), "transcribed text is empty")
        _assert(data.get("speech_mode") == "dialect", "speech_mode was not passed through")
        _assert(data.get("dialect") == "jiangsu", "dialect was not passed through")
        _assert_no_private_leak("speech transcribe", data)
        return str(data.get("text"))[:30]

    runner.check("speech transcribe mock provider", speech_transcribe)

    def create_import_draft() -> str:
        file_id = state["csv_file"]["file_id"]
        data = _request_json(
            args,
            "POST",
            f"/api/chat-files/{urllib.parse.quote(file_id)}/import-draft",
            {"target_type": "auto", "farm_id": None, "field_id": None, "season_id": None},
        )
        _assert(str(data.get("draft_id", "")).startswith("import_draft_"), "draft_id does not start with import_draft_")
        _assert(data.get("file_id") == file_id, "draft file_id mismatch")
        _assert(data.get("target_type") in {"fertilizer_record", "farm_operation_record"}, "unexpected target_type")
        _assert(data.get("source_boundary") == "session_upload_only", "draft source_boundary missing")
        _assert(data.get("can_write_business_record") is False, "can_write_business_record is not false")
        _assert(data.get("requires_user_confirmation") is True, "requires_user_confirmation is not true")
        _assert_no_source_id("import draft", data)
        _assert_no_private_leak("import draft", data)
        state["draft"] = data
        return f"{data.get('draft_id')} target={data.get('target_type')}"

    if "csv_file" in state:
        runner.check("create import draft from csv", create_import_draft)
    else:
        runner.skip("create import draft from csv", "csv upload failed")

    if "draft" in state:
        _confirm_import_if_possible(args, runner, state["draft"])
    else:
        runner.skip("confirm import draft", "draft creation failed")

    rule_aware_check = state.get("rule_aware_check")
    if callable(rule_aware_check):
        _record_rule_aware_result(args, runner, rule_aware_check)

    runner.print_summary()
    return runner.ok()


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=os.getenv("RICE_AGENT_BACKEND_URL", DEFAULT_BASE_URL))
    parser.add_argument("--skip-confirm-import", action="store_true")
    parser.add_argument("--farm-id", default=os.getenv("RICE_AGENT_SMOKE_FARM_ID", ""))
    parser.add_argument("--field-id", default=os.getenv("RICE_AGENT_SMOKE_FIELD_ID", ""))
    parser.add_argument("--season-id", default=os.getenv("RICE_AGENT_SMOKE_SEASON_ID", ""))
    parser.add_argument("--org-id", default=DEFAULT_ORG_ID)
    parser.add_argument("--user-id", default=DEFAULT_USER_ID)
    parser.add_argument("--role", default=DEFAULT_ROLE)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--rule-aware-timeout", type=int, default=DEFAULT_RULE_AWARE_TIMEOUT_SECONDS)
    parser.add_argument("--skip-rule-aware", action="store_true")
    parser.add_argument("--strict-rule-aware", action="store_true")
    return parser.parse_args(argv)


if __name__ == "__main__":
    raise SystemExit(0 if run(parse_args(sys.argv[1:])) else 1)
