from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi import HTTPException

from app.adapters import algorithm_client, algorithm_registry_store
from app.core.config import settings
from app.schemas.algorithm_registry import (
    AlgorithmServiceRecord,
    AlgorithmServicesResponse,
    AlgorithmTaskListItem,
    AlgorithmTaskListResponse,
    AlgorithmTaskRecord,
)
from app.services.auth_context_service import CurrentUserContext
from app.services import data_scope_service, task_lifecycle_service


REMOTE_SENSING_ALGORITHMS = {
    "rgb-fertilizer",
    "uav-multispectral-fertilizer",
    "satellite-fertilizer",
    "rgb_fertilization",
    "multispectral_fertilization",
    "satellite_fertilization",
}

# Algorithms whose results must never be treated as numeric prescriptions by the LLM.
# Phenology dates are predictions requiring expert review, not farming prescriptions.
NUMERIC_RESULT_BLOCKED_ALGORITHMS = REMOTE_SENSING_ALGORITHMS | {
    "rice-phenology",
    "phenology",
}

HUB_SERVICE_ID_ALIASES = {
    "cultivation": "cultivation-plan",
    "rgb": "rgb-fertilizer",
    "uav": "uav-multispectral-fertilizer",
    "satellite": "satellite-fertilizer",
    "rice-phenology": "rice-phenology",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_task_id() -> str:
    return f"alg_task_{uuid.uuid4().hex[:12]}"


def _current_org_id(org_id: str | None) -> str:
    return org_id or data_scope_service.MVP_DEFAULT_ORG_ID


def _fallback_services(now: str) -> list[dict[str, Any]]:
    return [
        {
            "algorithm_id": "cultivation-plan",
            "name": "栽培方案算法",
            "base_url": settings.cultivation_algorithm_base_url,
            "status": "degraded",
            "source": "fallback",
            "raw": None,
            "updated_at": now,
        },
        {
            "algorithm_id": "rgb-fertilizer",
            "name": "RGB 施肥算法",
            "base_url": settings.rgb_fertilizer_base_url,
            "status": "degraded",
            "source": "fallback",
            "raw": None,
            "updated_at": now,
        },
        {
            "algorithm_id": "uav-multispectral-fertilizer",
            "name": "UAV 多光谱算法",
            "base_url": settings.uav_multispectral_base_url,
            "status": "degraded",
            "source": "fallback",
            "raw": None,
            "updated_at": now,
        },
        {
            "algorithm_id": "satellite-fertilizer",
            "name": "卫星遥感算法",
            "base_url": settings.satellite_fertilizer_base_url,
            "status": "degraded",
            "source": "fallback",
            "raw": None,
            "updated_at": now,
        },
        {
            "algorithm_id": "rice-phenology",
            "name": "水稻生育期预测",
            "base_url": settings.rice_phenology_base_url,
            "status": "degraded",
            "source": "fallback",
            "raw": None,
            "updated_at": now,
        },
    ]


def _coerce_service_records(raw: Any, now: str) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        data = raw.get("data")
        if isinstance(data, dict):
            items = data.get("services", data.get("items", []))
        else:
            items = raw.get("services", data if isinstance(data, list) else raw.get("items", []))
    else:
        items = raw
    if not isinstance(items, list):
        return []

    records: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        algorithm_id = item.get("algorithm_id") or item.get("id") or item.get("key")
        if not algorithm_id:
            continue
        platform_algorithm_id = HUB_SERVICE_ID_ALIASES.get(str(algorithm_id), str(algorithm_id))
        records.append(
            {
                "algorithm_id": platform_algorithm_id,
                "name": str(item.get("name") or item.get("algorithm_name") or algorithm_id),
                "base_url": (
                    item.get("base_url")
                    or item.get("url")
                    or item.get("public_url")
                    or item.get("internal_base_url")
                ),
                "status": str(item.get("status") or "online"),
                "source": "hub",
                "raw": item,
                "updated_at": now,
            }
        )
    return records


def get_services() -> AlgorithmServicesResponse:
    now = _now()
    hub_result = algorithm_client.get_algorithm_hub_services()
    source = "hub"
    status = "ok"
    message = ""
    records = _coerce_service_records(hub_result.get("raw"), now) if hub_result.get("ok") else []

    if not records:
        source = "fallback"
        status = "degraded"
        message = hub_result.get("message") or "algorithm hub unavailable; using fallback services"
        records = _fallback_services(now)

    data = {
        "updated_at": now,
        "services": {record["algorithm_id"]: record for record in records},
    }
    algorithm_registry_store.save_services(data)
    return AlgorithmServicesResponse(
        status=status,
        source=source,
        services=[AlgorithmServiceRecord.model_validate(record) for record in records],
        updated_at=now,
        message=message,
    )


def _terminal(status: str) -> bool:
    return status in {
        "finished", "success", "result_ingested", "error", "failed", "cancelled",
        "input_incomplete", "not_applicable", "service_unavailable",
        "external_dependency_unavailable", "registered_blocked", "invalid_file",
        "invalid_geometry",
    }


def _numeric_result_allowed(algorithm_id: str, status: str) -> bool:
    if algorithm_id in NUMERIC_RESULT_BLOCKED_ALGORITHMS:
        return False
    return status in {"finished", "result_ingested"}


def _safe_status(status: Any) -> str:
    value = str(status or "").lower()
    if value in {
        "submitting", "waiting_remote", "outcome_unconfirmed",
        "registered", "waiting_for_algorithm", "result_ingested", "cancelled",
        "input_incomplete", "not_applicable", "service_unavailable",
        "external_dependency_unavailable", "registered_blocked", "invalid_file",
        "invalid_geometry",
    }:
        return value
    if value in {"success", "succeeded"}:
        return "success"
    if value in {"done", "complete", "completed", "finished"}:
        return "finished"
    if value in {"failed", "fail"}:
        return "failed"
    if value == "error":
        return "error"
    if value in {"queued", "pending"}:
        return "queued"
    if value == "running":
        return "running"
    return "queued"


def create_task(
    *,
    algorithm_id: str,
    downstream_task_id: str | None,
    status: str,
    pct: int,
    message: str,
    source_module: str,
    source_system: str = "rice-agent-backend",
    raw_request_json: dict[str, Any] | None = None,
    raw_progress_json: dict[str, Any] | None = None,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    parent_task_id: str | None = None,
    batch_id: str | None = None,
    sampling_point_id: str | None = None,
    asset_id: str | None = None,
    created_by: str | None = None,
    org_id: str | None = None,
    error_message: str | None = None,
    algorithm_key: str | None = None,
    native_algorithm_id: str | None = None,
    algorithm_version: str | None = None,
    execution_mode: str = "real",
    integration_status: str | None = None,
    blocker_code: str | None = None,
    input_snapshot: dict[str, Any] | None = None,
    raw_response: dict[str, Any] | None = None,
    runtime_source_identity: dict[str, Any] | None = None,
) -> AlgorithmTaskRecord:
    now = _now()
    normalized_status = _safe_status(status)
    task_id = _new_task_id()
    lifecycle_events = []
    current_status = None
    lifecycle_history_status = "LEGACY_INCOMPLETE"
    if normalized_status in {"registered", "queued", "submitting"}:
        created_event = task_lifecycle_service.new_event(
            task_id=task_id,
            status="SUBMITTING" if normalized_status == "submitting" else "CREATED",
            source="TASK_SERVICE",
            actor_type="SYSTEM",
            occurred_at=now,
        )
        lifecycle_events = [created_event]
        current_status = created_event.status
        lifecycle_history_status = "IN_PROGRESS"
        if normalized_status == "queued":
            lifecycle_record = {
                "task_id": task_id,
                "current_status": current_status,
                "lifecycle_events": [created_event.model_dump()],
                "lifecycle_history_status": lifecycle_history_status,
            }
            task_lifecycle_service.append_transition(
                lifecycle_record,
                target_status="QUEUED",
                source="QUEUE",
                actor_type="SYSTEM",
                reason=message,
            )
            lifecycle_events = lifecycle_record["lifecycle_events"]
            current_status = lifecycle_record["current_status"]
            lifecycle_history_status = lifecycle_record["lifecycle_history_status"]
    task = AlgorithmTaskRecord(
        task_id=task_id,
        algorithm_id=algorithm_id,
        algorithm_key=algorithm_key,
        native_algorithm_id=native_algorithm_id,
        algorithm_version=algorithm_version,
        downstream_task_id=downstream_task_id,
        external_task_id=downstream_task_id,
        status=normalized_status,
        pct=max(0, min(100, int(pct or 0))),
        message=message or "",
        source_system=source_system,
        source_module=source_module,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        parent_task_id=parent_task_id,
        batch_id=batch_id,
        sampling_point_id=sampling_point_id,
        asset_id=asset_id,
        created_by=created_by,
        org_id=_current_org_id(org_id),
        raw_request_json=raw_request_json,
        raw_progress_json=raw_progress_json,
        created_at=now,
        started_at=None,
        finished_at=None,
        error_message=error_message,
        numeric_result_allowed=_numeric_result_allowed(algorithm_id, normalized_status),
        execution_mode=execution_mode,
        integration_status=integration_status,
        blocker_code=blocker_code,
        input_snapshot=input_snapshot,
        raw_response=raw_response,
        runtime_source_identity=runtime_source_identity,
        current_status=current_status,
        lifecycle_history_status=lifecycle_history_status,
        lifecycle_events=lifecycle_events,
    )
    def persist(data: dict[str, Any]) -> None:
        data["tasks"][task.task_id] = task.model_dump()
        data["updated_at"] = now

    algorithm_registry_store.mutate_tasks(persist)
    return task


def _has_result(task_id: str) -> bool:
    data = algorithm_registry_store.load_results()
    for result in data.get("results", {}).values():
        if isinstance(result, dict) and result.get("task_id") == task_id:
            return True
    return False


def list_tasks(
    *,
    org_id: str | None = None,
    current_user: CurrentUserContext | None = None,
    status: str | None = None,
    algorithm_id: str | None = None,
    source_system: str | None = None,
    source_module: str | None = None,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    asset_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> AlgorithmTaskListResponse:
    current_org_id = current_user.org_id if current_user else _current_org_id(org_id)
    if farm_id or field_id or season_id:
        from app.db.session import get_session_factory

        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            if current_user:
                data_scope_service.ensure_algorithm_task_filter_scope_for_user(
                    db,
                    current_user,
                    farm_id=farm_id,
                    field_id=field_id,
                    season_id=season_id,
                )
            else:
                data_scope_service.ensure_algorithm_task_filter_scope(
                    db,
                    org_id=current_org_id,
                    farm_id=farm_id,
                    field_id=field_id,
                    season_id=season_id,
                )

    data = algorithm_registry_store.load_tasks()
    raw_tasks = [
        item
        for item in data.get("tasks", {}).values()
        if isinstance(item, dict)
    ]
    if current_user:
        from app.db.session import get_session_factory

        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            scoped_tasks = data_scope_service.apply_algorithm_task_scope_for_user(
                raw_tasks,
                current_user,
                db=db,
            )
    else:
        scoped_tasks = data_scope_service.apply_algorithm_task_scope(raw_tasks, current_org_id)

    filters = {
        "status": str(status).lower() if status else None,
        "algorithm_id": algorithm_id,
        "source_system": source_system,
        "source_module": source_module,
        "farm_id": farm_id,
        "field_id": field_id,
        "season_id": season_id,
        "asset_id": asset_id,
    }

    def matches(task: dict[str, Any]) -> bool:
        for key, value in filters.items():
            if value is not None and str(task.get(key) or "") != str(value):
                return False
        return True

    filtered = [task for task in scoped_tasks if matches(task)]
    filtered.sort(key=lambda task: str(task.get("created_at") or ""), reverse=True)

    safe_limit = max(1, min(200, int(limit or 50)))
    safe_offset = max(0, int(offset or 0))
    page = filtered[safe_offset:safe_offset + safe_limit]
    items = [
        AlgorithmTaskListItem.model_validate(
            {**task, "has_result": _has_result(str(task.get("task_id")))}
        )
        for task in page
    ]
    return AlgorithmTaskListResponse(
        items=items,
        total=len(filtered),
        limit=safe_limit,
        offset=safe_offset,
    )


def _save_task(record: dict[str, Any]) -> AlgorithmTaskRecord:
    now = _now()
    record["numeric_result_allowed"] = _numeric_result_allowed(
        str(record.get("algorithm_id") or ""),
        str(record.get("status") or ""),
    )
    def persist(data: dict[str, Any]) -> None:
        data["tasks"][record["task_id"]] = record
        data["updated_at"] = now

    algorithm_registry_store.mutate_tasks(persist)
    return AlgorithmTaskRecord.model_validate(record)


def update_task_status(
    task_id: str,
    *,
    status: str,
    message: str | None = None,
    pct: int | None = None,
    error_message: str | None = None,
    downstream_task_id: str | None = None,
    raw_response: dict[str, Any] | None = None,
    runtime_source_identity: dict[str, Any] | None = None,
    blocker_code: str | None = None,
    event_source: str = "SYSTEM",
    event_actor_type: str = "SYSTEM",
    event_reason: str | None = None,
    record_lifecycle: bool = True,
) -> AlgorithmTaskRecord:
    normalized_status = _safe_status(status)
    lifecycle_target = task_lifecycle_service.lifecycle_status_for_business_status(normalized_status)

    def mutate(data: dict[str, Any]) -> dict[str, Any]:
        raw_task = data["tasks"].get(task_id)
        if not raw_task:
            raise HTTPException(status_code=404, detail=f"algorithm task not found: {task_id}")
        record = task_lifecycle_service.legacy_compatibility(dict(raw_task))
        if (
            record_lifecycle
            and record["lifecycle_history_status"] != "LEGACY_INCOMPLETE"
            and lifecycle_target
        ):
            task_lifecycle_service.append_transition(
                record,
                target_status=lifecycle_target,
                source=event_source,
                actor_type=event_actor_type,
                reason=event_reason if event_reason is not None else error_message,
            )
        record["status"] = normalized_status
        if message is not None:
            record["message"] = message
        if pct is not None:
            record["pct"] = max(0, min(100, int(pct or 0)))
        if error_message is not None:
            record["error_message"] = task_lifecycle_service.safe_event_reason(error_message)
        if downstream_task_id is not None:
            record["downstream_task_id"] = downstream_task_id
            record["external_task_id"] = downstream_task_id
        if raw_response is not None:
            record["raw_response"] = raw_response
            record["raw_progress_json"] = raw_response
        if runtime_source_identity is not None:
            record["runtime_source_identity"] = runtime_source_identity
        if blocker_code is not None:
            record["blocker_code"] = blocker_code
        event_time = (
            record["lifecycle_events"][-1]["occurred_at"]
            if record.get("lifecycle_events")
            else _now()
        )
        if lifecycle_target == "RUNNING" and not record.get("started_at"):
            record["started_at"] = event_time
        if lifecycle_target in task_lifecycle_service.TERMINAL_STATUSES and not record.get("finished_at"):
            record["finished_at"] = event_time
        record["numeric_result_allowed"] = _numeric_result_allowed(
            str(record.get("algorithm_id") or ""), normalized_status
        )
        data["tasks"][task_id] = record
        data["updated_at"] = _now()
        return record

    record = algorithm_registry_store.mutate_tasks(mutate)
    return AlgorithmTaskRecord.model_validate(record)


def _progress_client(algorithm_id: str) -> Callable[[str], dict[str, Any]] | None:
    if algorithm_id in {"cultivation", "cultivation-plan"}:
        return algorithm_client.get_cultivation_progress
    if algorithm_id == "rgb-fertilizer":
        return algorithm_client.get_rgb_progress
    if algorithm_id == "uav-multispectral-fertilizer":
        return algorithm_client.get_uav_progress
    if algorithm_id == "satellite-fertilizer":
        return algorithm_client.get_satellite_progress
    return None


def _unwrap(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    nested = raw.get("data")
    return nested if isinstance(nested, dict) else raw


def _extract_pct(raw: Any, default: int) -> int:
    data = _unwrap(raw)
    value = data.get("pct", data.get("progress", default))
    try:
        return max(0, min(100, int(float(value))))
    except (TypeError, ValueError):
        return default


def _extract_message(raw: Any, default: str) -> str:
    data = _unwrap(raw)
    for key in ("message", "msg", "status"):
        value = data.get(key)
        if value:
            return str(value)
    return default


def get_task(
    task_id: str,
    *,
    refresh: bool = True,
    org_id: str | None = None,
    current_user: CurrentUserContext | None = None,
) -> AlgorithmTaskRecord:
    data = algorithm_registry_store.load_tasks()
    raw_task = data["tasks"].get(task_id)
    if not raw_task:
        raise HTTPException(status_code=404, detail=f"algorithm task not found: {task_id}")
    record = task_lifecycle_service.legacy_compatibility(dict(raw_task))
    if current_user:
        from app.db.session import get_session_factory

        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            data_scope_service.ensure_algorithm_task_access_for_user(current_user, record, db=db)
    else:
        data_scope_service.ensure_algorithm_task_access(record, _current_org_id(org_id))

    if not refresh or not record.get("downstream_task_id") or _terminal(str(record.get("status") or "")):
        return AlgorithmTaskRecord.model_validate(record)

    client = _progress_client(str(record.get("algorithm_id") or ""))
    if not client:
        return AlgorithmTaskRecord.model_validate(record)

    progress = client(str(record["downstream_task_id"]))
    if not progress.get("ok"):
        record["raw_progress_json"] = {
            "ok": False,
            "error_type": progress.get("error_type"),
            "message": progress.get("message"),
            "raw": progress.get("raw"),
        }
        record["error_message"] = progress.get("message") or "downstream progress unavailable"
        return _save_task(record)

    raw = progress.get("raw")
    data_payload = _unwrap(raw)
    status = _safe_status(data_payload.get("status"))
    if record.get("current_status") == "QUEUED":
        record = update_task_status(
            task_id,
            status="running",
            message="downstream task state observed",
            event_source="POLLING",
        ).model_dump()
    persisted_status = "running" if status == "queued" else status
    return update_task_status(
        task_id,
        status=persisted_status,
        pct=_extract_pct(raw, 100 if status == "finished" else int(record.get("pct") or 0)),
        message=_extract_message(raw, status),
        raw_response=raw if isinstance(raw, dict) else {"raw": raw},
        error_message=_extract_message(raw, status) if status == "error" else None,
        event_source="POLLING",
    )


def get_task_by_downstream_id(
    downstream_task_id: str,
    *,
    current_user: CurrentUserContext,
    allowed_algorithm_ids: set[str] | None = None,
) -> AlgorithmTaskRecord:
    """Resolve a legacy downstream id through an authorized business task.

    Downstream ids are not bearer credentials.  Ambiguous or unlinked legacy
    references fail closed instead of guessing an owner.
    """

    allowed = {value.strip().lower() for value in (allowed_algorithm_ids or set()) if value}
    raw_tasks = algorithm_registry_store.load_tasks().get("tasks", {}).values()
    matching: list[dict[str, Any]] = []
    for item in raw_tasks:
        if not isinstance(item, dict):
            continue
        references = {
            str(item.get("downstream_task_id") or ""),
            str(item.get("external_task_id") or ""),
        }
        if downstream_task_id not in references:
            continue
        if allowed:
            task_algorithm_ids = {
                str(item.get("algorithm_id") or "").lower(),
                str(item.get("algorithm_key") or "").lower(),
                str(item.get("native_algorithm_id") or "").lower(),
            }
            if not task_algorithm_ids.intersection(allowed):
                continue
        matching.append(dict(item))

    from app.db.session import get_session_factory

    authorized: list[dict[str, Any]] = []
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        for record in matching:
            try:
                data_scope_service.ensure_algorithm_task_access_for_user(
                    current_user,
                    record,
                    db=db,
                )
            except HTTPException:
                continue
            authorized.append(record)

    if not authorized:
        raise HTTPException(status_code=404, detail="algorithm task not found")
    if len(authorized) != 1:
        raise HTTPException(status_code=409, detail="algorithm task reference is ambiguous")
    return AlgorithmTaskRecord.model_validate(authorized[0])


def _legacy_result_references(record: dict[str, Any]) -> set[str]:
    """Extract only whitelisted downstream artifact references from a task."""

    from urllib.parse import unquote, urlparse

    references = {
        str(record.get("downstream_task_id") or "").strip().lstrip("/"),
        str(record.get("external_task_id") or "").strip().lstrip("/"),
    }

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for raw_key, nested in value.items():
                key = str(raw_key).lower()
                if key in {"task_path", "task_basename"} and isinstance(nested, str):
                    references.add(unquote(nested).strip().lstrip("/"))
                elif key == "download_url" and isinstance(nested, str):
                    path = unquote(urlparse(nested).path).rstrip("/")
                    if path:
                        references.add(path.rsplit("/", 1)[-1])
                visit(nested)
        elif isinstance(value, list):
            for nested in value:
                visit(nested)

    visit(record.get("raw_response"))
    visit(record.get("raw_progress_json"))
    references.discard("")
    return references


def get_task_by_legacy_result_reference(
    reference: str,
    *,
    current_user: CurrentUserContext,
    allowed_algorithm_ids: set[str] | None = None,
) -> AlgorithmTaskRecord:
    """Authorize an RGB legacy download path through a linked task record."""

    normalized_reference = reference.strip().lstrip("/")
    allowed = {value.strip().lower() for value in (allowed_algorithm_ids or set()) if value}
    matching: list[dict[str, Any]] = []
    for item in algorithm_registry_store.load_tasks().get("tasks", {}).values():
        if not isinstance(item, dict) or normalized_reference not in _legacy_result_references(item):
            continue
        if allowed:
            task_algorithm_ids = {
                str(item.get("algorithm_id") or "").lower(),
                str(item.get("algorithm_key") or "").lower(),
                str(item.get("native_algorithm_id") or "").lower(),
            }
            if not task_algorithm_ids.intersection(allowed):
                continue
        matching.append(dict(item))

    from app.db.session import get_session_factory

    authorized: list[dict[str, Any]] = []
    with get_session_factory()() as db:
        for record in matching:
            try:
                data_scope_service.ensure_algorithm_task_access_for_user(
                    current_user,
                    record,
                    db=db,
                )
            except HTTPException:
                continue
            authorized.append(record)
    if not authorized:
        raise HTTPException(status_code=404, detail="algorithm task not found")
    if len(authorized) != 1:
        raise HTTPException(status_code=409, detail="algorithm task reference is ambiguous")
    return AlgorithmTaskRecord.model_validate(authorized[0])
