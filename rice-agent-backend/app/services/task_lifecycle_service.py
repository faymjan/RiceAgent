from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Iterable

from fastapi import HTTPException

from app.schemas.algorithm_registry import AlgorithmTaskLifecycleEvent


LIFECYCLE_STATUSES = {"CREATED", "QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED", "SUBMITTING", "WAITING_REMOTE", "OUTCOME_UNCONFIRMED"}
TERMINAL_STATUSES = {"SUCCEEDED", "FAILED", "CANCELLED"}
LEGAL_TRANSITIONS = {
    "SUBMITTING": {"WAITING_REMOTE", "FAILED"},
    "WAITING_REMOTE": {"SUCCEEDED", "FAILED", "OUTCOME_UNCONFIRMED"},
    "OUTCOME_UNCONFIRMED": {"SUCCEEDED", "FAILED"},
    "CREATED": {"QUEUED", "CANCELLED"},
    # Admission can fail before computation, or a fast native job can finish
    # before the first poll. Preserve that outcome without inventing RUNNING.
    "QUEUED": {"RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"},
    "RUNNING": {"SUCCEEDED", "FAILED", "CANCELLED"},
    "SUCCEEDED": set(),
    "FAILED": set(),
    "CANCELLED": set(),
}

_BUSINESS_TO_LIFECYCLE = {
    "submitting": "SUBMITTING",
    "waiting_remote": "WAITING_REMOTE",
    "outcome_unconfirmed": "OUTCOME_UNCONFIRMED",
    "registered": "CREATED",
    "queued": "QUEUED",
    "pending": "QUEUED",
    "waiting_for_algorithm": "QUEUED",
    "running": "RUNNING",
    "success": "SUCCEEDED",
    "succeeded": "SUCCEEDED",
    "finished": "SUCCEEDED",
    "result_ingested": "SUCCEEDED",
    "error": "FAILED",
    "failed": "FAILED",
    "input_incomplete": "FAILED",
    "not_applicable": "FAILED",
    "service_unavailable": "FAILED",
    "external_dependency_unavailable": "FAILED",
    "registered_blocked": "FAILED",
    "invalid_file": "FAILED",
    "invalid_geometry": "FAILED",
    "cancelled": "CANCELLED",
}

_WINDOWS_PATH = re.compile(r"(?i)(?:[a-z]:\\|\\\\)[^\r\n\t]+")
_URL = re.compile(r"(?i)\b(?:https?|postgres(?:ql)?|mysql|redis)://\S+")
_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(api[_-]?key|password|passwd|secret|credential|token|dsn)\s*[:=]\s*\S+"
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def lifecycle_status_for_business_status(status: Any) -> str | None:
    return _BUSINESS_TO_LIFECYCLE.get(str(status or "").strip().lower())


def safe_event_reason(reason: Any) -> str | None:
    if reason in (None, ""):
        return None
    value = str(reason).splitlines()[0].strip()
    value = _SECRET_ASSIGNMENT.sub(r"\1=[REDACTED]", value)
    value = _URL.sub("[REDACTED_URL]", value)
    value = _WINDOWS_PATH.sub("[REDACTED_PATH]", value)
    return value[:500] or None


def _parse_aware(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("lifecycle event timestamp must be timezone-aware")
    return parsed


def validate_task_lifecycle(
    events: Iterable[AlgorithmTaskLifecycleEvent | dict[str, Any]],
    current_status: str | None,
    *,
    require_terminal: bool = False,
) -> None:
    normalized = [
        item if isinstance(item, AlgorithmTaskLifecycleEvent) else AlgorithmTaskLifecycleEvent.model_validate(item)
        for item in events
    ]
    if not normalized:
        raise ValueError("lifecycle event history is empty")
    if normalized[0].status not in {"CREATED", "SUBMITTING"}:
        raise ValueError("first lifecycle event must be CREATED or SUBMITTING")
    event_ids: set[str] = set()
    terminal_count = 0
    previous_time: datetime | None = None
    previous_status: str | None = None
    task_id = normalized[0].task_id
    for event in normalized:
        if event.event_id in event_ids:
            raise ValueError("lifecycle event_id must be unique")
        event_ids.add(event.event_id)
        if event.task_id != task_id:
            raise ValueError("all lifecycle events must belong to one task")
        occurred_at = _parse_aware(event.occurred_at)
        if previous_time is not None and occurred_at < previous_time:
            raise ValueError("lifecycle event timestamps must be monotonic")
        if previous_status is not None and event.status not in LEGAL_TRANSITIONS[previous_status]:
            raise ValueError(f"illegal lifecycle transition: {previous_status} -> {event.status}")
        if event.status in TERMINAL_STATUSES:
            terminal_count += 1
        previous_time = occurred_at
        previous_status = event.status
    if terminal_count > 1:
        raise ValueError("lifecycle must contain at most one terminal event")
    if current_status != normalized[-1].status:
        raise ValueError("current lifecycle status must match the last event")
    if require_terminal and current_status not in TERMINAL_STATUSES:
        raise ValueError("complete lifecycle requires a terminal event")


def new_event(
    *,
    task_id: str,
    status: str,
    source: str,
    actor_type: str = "SYSTEM",
    reason: Any = None,
    metadata: dict[str, Any] | None = None,
    occurred_at: str | None = None,
) -> AlgorithmTaskLifecycleEvent:
    if status not in LIFECYCLE_STATUSES:
        raise ValueError(f"unsupported lifecycle status: {status}")
    return AlgorithmTaskLifecycleEvent(
        event_id=f"alg_event_{uuid.uuid4().hex[:16]}",
        task_id=task_id,
        status=status,
        occurred_at=occurred_at or now_utc(),
        source=str(source or "SYSTEM")[:80],
        actor_type=str(actor_type or "SYSTEM")[:40],
        reason=safe_event_reason(reason),
        metadata=metadata or {},
    )


def append_transition(
    record: dict[str, Any],
    *,
    target_status: str,
    source: str,
    actor_type: str = "SYSTEM",
    reason: Any = None,
    metadata: dict[str, Any] | None = None,
) -> bool:
    raw_events = record.get("lifecycle_events")
    if not isinstance(raw_events, list) or not raw_events:
        raise HTTPException(status_code=409, detail="LEGACY_TASK_LIFECYCLE_INCOMPLETE")
    events = [AlgorithmTaskLifecycleEvent.model_validate(item) for item in raw_events]
    current = str(record.get("current_status") or events[-1].status)
    if target_status == current:
        return False
    if current in TERMINAL_STATUSES:
        raise HTTPException(status_code=409, detail=f"terminal task lifecycle is immutable: {current}")
    if target_status not in LEGAL_TRANSITIONS.get(current, set()):
        raise HTTPException(status_code=409, detail=f"illegal task lifecycle transition: {current} -> {target_status}")
    occurred_at = now_utc()
    last_time = _parse_aware(events[-1].occurred_at)
    candidate_time = _parse_aware(occurred_at)
    if candidate_time < last_time:
        occurred_at = events[-1].occurred_at
    event = new_event(
        task_id=str(record["task_id"]),
        status=target_status,
        source=source,
        actor_type=actor_type,
        reason=reason,
        metadata=metadata,
        occurred_at=occurred_at,
    )
    events.append(event)
    record["lifecycle_events"] = [item.model_dump() for item in events]
    record["current_status"] = target_status
    record["lifecycle_history_status"] = (
        "COMPLETE" if target_status in TERMINAL_STATUSES else "IN_PROGRESS"
    )
    validate_task_lifecycle(events, target_status)
    return True


def legacy_compatibility(record: dict[str, Any]) -> dict[str, Any]:
    """Expose old records without manufacturing lifecycle events."""

    compatible = dict(record)
    events = compatible.get("lifecycle_events")
    if not isinstance(events, list) or not events:
        compatible["lifecycle_events"] = []
        compatible["current_status"] = None
        compatible["lifecycle_history_status"] = "LEGACY_INCOMPLETE"
    return compatible
