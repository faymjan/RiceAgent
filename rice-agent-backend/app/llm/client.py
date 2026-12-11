"""Audited client for the configured OpenAI-compatible chat API.

Provider selection remains entirely configuration-driven.  This module owns
the cross-cutting live-call controls: outbound redaction, bounded retry,
timeouts, response validation, and non-sensitive request/usage metadata.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)


_WINDOWS_ABSOLUTE_PATH = re.compile(
    r"(?i)(?<![A-Za-z0-9_])(?:[A-Z]:[\\/])[^\r\n\t\"'<>|]*"
)
_PRIVATE_RUNTIME_PATH = re.compile(
    r"(?i)(?:\.runtime[\\/]private)(?:[\\/][^\s\"']*)?"
)
_AUTHORIZATION_HEADER = re.compile(
    r"(?i)\bauthorization\s*:\s*(?:bearer|basic)\s+[^\s,;]+"
)
_DATABASE_DSN = re.compile(
    r"(?i)\b(?:postgres(?:ql)?|mysql|mariadb|redis|mongodb(?:\+srv)?|sqlite)"
    r"://[^\s\"']+"
)
_API_KEY_TOKEN = re.compile(r"(?i)\b(?:sk(?:-proj)?|api[_-]?key)[-_A-Za-z0-9]{8,}\b")
_SENSITIVE_ASSIGNMENT = re.compile(
    r"(?i)(?P<prefix>[\"']?(?:password|passwd|api[_-]?key|authorization)"
    r"[\"']?\s*[:=]\s*[\"']?)(?P<value>[^\s,;\"'}]+)"
)


@dataclass(frozen=True)
class OutboundInspection:
    messages: list[dict[str, str]]
    redaction_counts: dict[str, int]
    content_sha256: str
    content_chars: int
    sensitive_data_present_after_sanitization: bool

    def audit_snapshot(self) -> dict[str, Any]:
        return {
            "message_count": len(self.messages),
            "roles": [item["role"] for item in self.messages],
            "content_sha256": self.content_sha256,
            "content_chars": self.content_chars,
            "redaction_counts": dict(self.redaction_counts),
            "sensitive_data_present_after_sanitization": (
                self.sensitive_data_present_after_sanitization
            ),
        }


@dataclass(frozen=True)
class ChatResult:
    content: str
    tokens: int
    input_tokens: int = 0
    output_tokens: int = 0
    attempts: int = 1
    provider_latency_ms: int = 0
    response_status: int | None = 200
    request_timestamp: str = ""
    finish_reason: str | None = None
    stop_reason: str | None = None
    truncated: bool = False

    @property
    def retry_count(self) -> int:
        return max(0, self.attempts - 1)


class LLMRequestError(RuntimeError):
    """Safe provider failure metadata without prompt, header, or secret data."""

    def __init__(
        self,
        error_type: str,
        *,
        attempts: int,
        provider_latency_ms: int,
        status_code: int | None = None,
    ) -> None:
        super().__init__(f"llm_request_failed:{error_type}")
        self.error_type = error_type
        self.attempts = attempts
        self.provider_latency_ms = provider_latency_ms
        self.status_code = status_code


_audit_sink: Callable[[dict[str, Any]], None] | None = None


def set_call_audit_sink(sink: Callable[[dict[str, Any]], None] | None) -> None:
    """Install a process-local sink receiving only sanitized request metadata."""

    global _audit_sink
    _audit_sink = sink


def _apply_proxy() -> None:
    """Push proxy settings from config into os.environ if set."""

    configured = False
    for env_var, value in (
        ("HTTP_PROXY", settings.http_proxy),
        ("HTTPS_PROXY", settings.https_proxy),
        ("ALL_PROXY", settings.all_proxy),
    ):
        if value:
            configured = True
            os.environ.setdefault(env_var, value)
            os.environ.setdefault(env_var.lower(), value)
    if configured:
        required = ["localhost", "127.0.0.1", "0.0.0.0", "::1"]
        existing = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
        values = [item.strip() for item in existing.split(",") if item.strip()]
        merged = ",".join(dict.fromkeys([*values, *required]))
        os.environ["NO_PROXY"] = merged
        os.environ["no_proxy"] = merged


def _replace_pattern(
    text: str,
    pattern: re.Pattern[str],
    replacement: str | Callable[[re.Match[str]], str],
) -> tuple[str, int]:
    return pattern.subn(replacement, text)


def _configured_secrets() -> list[str]:
    values = (
        settings.openai_api_key,
        settings.algorithm_api_key,
        settings.web_search_api_key,
        settings.xunfei_api_key,
        settings.xunfei_api_secret,
    )
    return [str(value) for value in values if value and len(str(value)) >= 8]


def _sanitize_content(content: str) -> tuple[str, dict[str, int]]:
    sanitized = content
    counts: dict[str, int] = {}
    patterns: tuple[
        tuple[str, re.Pattern[str], str | Callable[[re.Match[str]], str]], ...
    ] = (
        ("authorization_header", _AUTHORIZATION_HEADER, "Authorization: [REDACTED]"),
        ("database_dsn", _DATABASE_DSN, "[REDACTED_DATABASE_DSN]"),
        ("private_runtime_path", _PRIVATE_RUNTIME_PATH, "[REDACTED_PRIVATE_PATH]"),
        ("windows_absolute_path", _WINDOWS_ABSOLUTE_PATH, "[REDACTED_LOCAL_PATH]"),
        ("api_key_token", _API_KEY_TOKEN, "[REDACTED_API_KEY]"),
        (
            "sensitive_assignment",
            _SENSITIVE_ASSIGNMENT,
            lambda match: f"{match.group('prefix')}[REDACTED]",
        ),
    )
    for name, pattern, replacement in patterns:
        sanitized, count = _replace_pattern(sanitized, pattern, replacement)
        if count:
            counts[name] = counts.get(name, 0) + count
    for secret in _configured_secrets():
        count = sanitized.count(secret)
        if count:
            sanitized = sanitized.replace(secret, "[REDACTED_CONFIGURED_SECRET]")
            counts["configured_secret"] = counts.get("configured_secret", 0) + count
    return sanitized, counts


def _contains_sensitive_data(content: str) -> bool:
    if any(secret in content for secret in _configured_secrets()):
        return True
    if any(
        pattern.search(content)
        for pattern in (
            _WINDOWS_ABSOLUTE_PATH,
            _PRIVATE_RUNTIME_PATH,
            _AUTHORIZATION_HEADER,
            _DATABASE_DSN,
            _API_KEY_TOKEN,
        )
    ):
        return True
    return any(
        "REDACTED" not in match.group("value")
        for match in _SENSITIVE_ASSIGNMENT.finditer(content)
    )


def inspect_outbound_messages(messages: list[dict]) -> OutboundInspection:
    """Return the exact sanitized messages and a safe snapshot for audit/tests."""

    sanitized_messages: list[dict[str, str]] = []
    aggregate_counts: dict[str, int] = {}
    for item in messages:
        role = str(item.get("role") or "")
        if role not in {"system", "user", "assistant"}:
            raise ValueError("unsupported_llm_message_role")
        content, counts = _sanitize_content(str(item.get("content") or ""))
        for name, count in counts.items():
            aggregate_counts[name] = aggregate_counts.get(name, 0) + count
        sanitized_messages.append({"role": role, "content": content})
    joined = "\n".join(
        f"{item['role']}:{item['content']}" for item in sanitized_messages
    )
    return OutboundInspection(
        messages=sanitized_messages,
        redaction_counts=aggregate_counts,
        content_sha256=hashlib.sha256(joined.encode("utf-8")).hexdigest(),
        content_chars=sum(len(item["content"]) for item in sanitized_messages),
        sensitive_data_present_after_sanitization=_contains_sensitive_data(joined),
    )


def _status_code(exc: BaseException) -> int | None:
    value = getattr(exc, "status_code", None)
    if isinstance(value, int):
        return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


def _classify_error(exc: BaseException) -> tuple[str, bool, int | None]:
    status = _status_code(exc)
    name = exc.__class__.__name__.lower()
    if status in {401, 403} or "authentication" in name or "permission" in name:
        return "provider_auth", False, status
    if status == 429 or "ratelimit" in name:
        return "rate_limit", True, status
    if status is not None and status >= 500:
        return "provider_5xx", True, status
    if "timeout" in name:
        return "timeout", True, status
    if "connection" in name or isinstance(exc, OSError):
        return "network_failure", True, status
    return "provider_error", False, status


def _emit_audit(snapshot: Mapping[str, Any]) -> None:
    if _audit_sink is None:
        return
    try:
        _audit_sink(dict(snapshot))
    except Exception:
        logger.warning("LLM audit sink failed", exc_info=False)


def chat(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> tuple[str, int]:
    """Send a chat completion request and return ``(content, total_tokens)``."""

    result = chat_with_metadata(
        messages,
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return result.content, result.tokens


def chat_with_metadata(
    messages: list[dict],
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> ChatResult:
    """Call the configured provider with bounded retry and safe metadata."""

    if not settings.openai_api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Configure it in .env before calling LLM."
        )

    inspection = inspect_outbound_messages(messages)
    if inspection.sensitive_data_present_after_sanitization:
        raise LLMRequestError(
            "outbound_data_policy",
            attempts=0,
            provider_latency_ms=0,
        )

    _apply_proxy()

    from openai import OpenAI

    client = OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
        timeout=settings.llm_timeout_seconds,
        max_retries=0,
    )
    used_model = model or settings.openai_model
    used_temperature = (
        temperature if temperature is not None else settings.openai_temperature
    )
    used_max_tokens = max_tokens if max_tokens is not None else settings.openai_max_tokens
    request_timestamp = datetime.now(timezone.utc).isoformat()
    request_audit = {
        "provider": settings.llm_provider,
        "model": used_model,
        "api_surface": "chat.completions",
        "request_timestamp": request_timestamp,
        "temperature": used_temperature,
        "max_output_tokens": used_max_tokens,
        "timeout_seconds": settings.llm_timeout_seconds,
        **inspection.audit_snapshot(),
    }

    logger.info(
        "LLM call: provider=%s model=%s messages=%d max_tokens=%d temperature=%.2f",
        settings.llm_provider,
        used_model,
        len(inspection.messages),
        used_max_tokens,
        used_temperature,
    )

    started = time.perf_counter()
    max_attempts = max(1, int(settings.llm_max_retries) + 1)
    for attempt in range(1, max_attempts + 1):
        try:
            response = client.chat.completions.create(
                model=used_model,
                messages=inspection.messages,
                temperature=used_temperature,
                max_tokens=used_max_tokens,
            )
            latency_ms = int((time.perf_counter() - started) * 1000)
            result = _to_chat_result(
                response,
                attempts=attempt,
                provider_latency_ms=latency_ms,
                request_timestamp=request_timestamp,
            )
            if not result.content.strip():
                if attempt < max_attempts:
                    delay = max(0.0, float(settings.llm_retry_backoff_seconds)) * (
                        2 ** (attempt - 1)
                    )
                    if delay:
                        time.sleep(delay)
                    continue
                error = LLMRequestError(
                    "empty_response",
                    attempts=attempt,
                    provider_latency_ms=latency_ms,
                    status_code=200,
                )
                _emit_audit(
                    {
                        **request_audit,
                        "attempts": attempt,
                        "retry_count": attempt - 1,
                        "response_status": 200,
                        "final_status": "failed",
                        "error_type": error.error_type,
                    }
                )
                raise error
            _emit_audit(
                {
                    **request_audit,
                    "attempts": attempt,
                    "retry_count": attempt - 1,
                    "response_status": 200,
                    "final_status": "success",
                    "error_type": None,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "total_tokens": result.tokens,
                    "provider_latency_ms": latency_ms,
                }
            )
            return result
        except LLMRequestError:
            raise
        except Exception as exc:
            error_type, retryable, status = _classify_error(exc)
            latency_ms = int((time.perf_counter() - started) * 1000)
            if retryable and attempt < max_attempts:
                delay = max(0.0, float(settings.llm_retry_backoff_seconds)) * (
                    2 ** (attempt - 1)
                )
                if delay:
                    time.sleep(delay)
                continue
            error = LLMRequestError(
                error_type,
                attempts=attempt,
                provider_latency_ms=latency_ms,
                status_code=status,
            )
            _emit_audit(
                {
                    **request_audit,
                    "attempts": attempt,
                    "retry_count": attempt - 1,
                    "response_status": status,
                    "final_status": "failed",
                    "error_type": error_type,
                    "provider_latency_ms": latency_ms,
                }
            )
            raise error from exc

    raise AssertionError("unreachable_llm_retry_state")


def _to_chat_result(
    response: object,
    *,
    attempts: int = 1,
    provider_latency_ms: int = 0,
    request_timestamp: str = "",
) -> ChatResult:
    choices = getattr(response, "choices", None) or []
    choice = choices[0] if choices else None
    message = getattr(choice, "message", None)
    content = getattr(message, "content", None) or ""
    usage = getattr(response, "usage", None)
    input_tokens = int(
        getattr(usage, "prompt_tokens", None)
        or getattr(usage, "input_tokens", 0)
        or 0
    )
    output_tokens = int(
        getattr(usage, "completion_tokens", None)
        or getattr(usage, "output_tokens", 0)
        or 0
    )
    tokens = int(getattr(usage, "total_tokens", 0) or 0)
    if not tokens:
        tokens = input_tokens + output_tokens
    finish_reason = getattr(choice, "finish_reason", None)
    stop_reason = getattr(choice, "stop_reason", None)

    raw: dict = {}
    if hasattr(response, "model_dump"):
        try:
            raw = response.model_dump()
        except Exception:
            raw = {}
    elif isinstance(response, dict):
        raw = response

    raw_finish = finish_reason or raw.get("finish_reason")
    raw_stop = stop_reason or raw.get("stop_reason")
    if not raw_finish and raw.get("choices"):
        first = raw["choices"][0]
        if isinstance(first, dict):
            raw_finish = first.get("finish_reason")
            raw_stop = raw_stop or first.get("stop_reason")

    reasons = {str(value).lower() for value in (raw_finish, raw_stop) if value}
    truncated = bool(raw.get("truncated")) or bool(
        reasons & {"length", "max_tokens", "token_limit"}
    )
    return ChatResult(
        content=content,
        tokens=tokens,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        attempts=attempts,
        provider_latency_ms=provider_latency_ms,
        response_status=200,
        request_timestamp=request_timestamp,
        finish_reason=str(raw_finish) if raw_finish is not None else None,
        stop_reason=str(raw_stop) if raw_stop is not None else None,
        truncated=truncated,
    )
