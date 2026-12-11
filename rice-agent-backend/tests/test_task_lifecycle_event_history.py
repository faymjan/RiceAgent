from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.main import app
from app.schemas.algorithm_registry import AlgorithmTaskLifecycleEvent
from app.schemas.algorithms import AlgorithmResponse, UnifiedAlgorithmTaskRequest
from app.services import (
    algorithm_execution_service,
    algorithm_registry_service,
    algorithm_service,
    task_lifecycle_service,
)
from app.services.auth_context_service import CurrentUserContext


client = TestClient(app)
PHENOLOGY_INPUT = {
    "weather": {"dates": ["2026-06-01"], "tmax": [30], "tmin": [20]},
    "dates": {"sowing_date": "2026-06-01"},
    "variety_params": {"params": [1.0] * 11},
}


@pytest.fixture()
def lifecycle_registry(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(tmp_path / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(tmp_path / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(tmp_path / "files.json"))
    monkeypatch.setattr(settings, "algorithm_runtime_identity_manifest_path", "")
    monkeypatch.setattr(settings, "algorithm_runtime_repository_path", "")
    return tmp_path


@pytest.fixture()
def platform_user():
    return CurrentUserContext(
        user_id="platform-test",
        org_id="org-test",
        role="platform_admin",
        is_platform_admin=True,
        source="test_default",
    )


def _manifest(*_args, **_kwargs):
    return {"ok": True, "raw": {"algorithm_id": "rice-phenology", "version": "0.1.0"}}


def _create_registered_task():
    return algorithm_registry_service.create_task(
        algorithm_id="phenology",
        algorithm_key="phenology",
        downstream_task_id=None,
        status="registered",
        pct=0,
        message="created",
        source_module="test lifecycle",
        org_id="org_demo",
        created_by="user_demo",
    )


def _advance(task_id: str, status: str, source: str = "SYSTEM", reason: str | None = None):
    return algorithm_registry_service.update_task_status(
        task_id,
        status=status,
        event_source=source,
        event_reason=reason,
    )


def _status_sequence(task) -> list[str]:
    return [event.status for event in task.lifecycle_events]


def test_creation_queue_running_success_writes_complete_monotonic_history(lifecycle_registry):
    task = _create_registered_task()
    assert _status_sequence(task) == ["CREATED"]
    task = _advance(task.task_id, "queued", "QUEUE")
    task = _advance(task.task_id, "running", "ALGORITHM_ADAPTER")
    task = _advance(task.task_id, "success", "ALGORITHM_ADAPTER")
    assert _status_sequence(task) == ["CREATED", "QUEUED", "RUNNING", "SUCCEEDED"]
    assert task.current_status == "SUCCEEDED"
    assert task.lifecycle_history_status == "COMPLETE"
    times = [datetime.fromisoformat(item.occurred_at) for item in task.lifecycle_events]
    assert all(item.tzinfo is not None and item.utcoffset() is not None for item in times)
    assert times == sorted(times)
    task_lifecycle_service.validate_task_lifecycle(
        task.lifecycle_events, task.current_status, require_terminal=True
    )


def test_failure_event_has_safe_reason_and_no_result(lifecycle_registry):
    task = _create_registered_task()
    _advance(task.task_id, "queued", "QUEUE")
    _advance(task.task_id, "running", "ALGORITHM_ADAPTER")
    task = _advance(
        task.task_id,
        "failed",
        "ALGORITHM_ADAPTER",
        "password=secret https://internal.example C:\\private\\trace.txt",
    )
    assert _status_sequence(task) == ["CREATED", "QUEUED", "RUNNING", "FAILED"]
    reason = task.lifecycle_events[-1].reason or ""
    assert "secret" not in reason
    assert "internal.example" not in reason
    assert "C:\\private" not in reason
    assert algorithm_registry_store.load_results().get("results", {}) == {}
    assert algorithm_registry_store.load_result_files().get("result_files", {}) == {}


@pytest.mark.parametrize("business_status", ["invalid_file", "invalid_geometry"])
def test_adapter_validation_failures_map_to_failed_lifecycle(
    lifecycle_registry, business_status
):
    task = _create_registered_task()
    _advance(task.task_id, "queued")
    _advance(task.task_id, "running")
    task = _advance(task.task_id, business_status, "ALGORITHM_ADAPTER", business_status)
    assert task.status == business_status
    assert task.current_status == "FAILED"
    assert _status_sequence(task) == ["CREATED", "QUEUED", "RUNNING", "FAILED"]


def test_duplicate_state_suppressed_and_concurrent_terminal_is_single(lifecycle_registry):
    task = _create_registered_task()
    _advance(task.task_id, "queued")
    _advance(task.task_id, "running")
    before = algorithm_registry_service.get_task(task.task_id, refresh=False)
    _advance(task.task_id, "running")
    after = algorithm_registry_service.get_task(task.task_id, refresh=False)
    assert len(after.lifecycle_events) == len(before.lifecycle_events)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_advance, task.task_id, "success") for _ in range(2)]
        [future.result() for future in futures]
    final = algorithm_registry_service.get_task(task.task_id, refresh=False)
    assert _status_sequence(final).count("SUCCEEDED") == 1
    assert final.current_status == "SUCCEEDED"


@pytest.mark.parametrize(
    ("initial", "illegal"),
    [("running", "queued"), ("success", "running"), ("failed", "running")],
)
def test_illegal_backward_and_terminal_transitions_rejected(
    lifecycle_registry, initial, illegal
):
    task = _create_registered_task()
    _advance(task.task_id, "queued")
    _advance(task.task_id, "running")
    if initial != "running":
        _advance(task.task_id, initial)
    with pytest.raises(HTTPException) as exc:
        _advance(task.task_id, illegal)
    assert exc.value.status_code == 409


def test_cancel_transition_model_and_terminal_immutable(lifecycle_registry):
    task = _create_registered_task()
    _advance(task.task_id, "queued", "QUEUE")
    task = _advance(task.task_id, "cancelled", "USER_CANCEL", "user requested cancellation")
    assert _status_sequence(task) == ["CREATED", "QUEUED", "CANCELLED"]
    with pytest.raises(HTTPException):
        _advance(task.task_id, "running")


def test_legacy_task_is_exposed_incomplete_without_fabricated_events(lifecycle_registry):
    task_id = "alg_task_legacy"
    algorithm_registry_store.save_tasks(
        {
            "updated_at": "2026-08-13T00:03:00+00:00",
            "tasks": {
                task_id: {
                    "task_id": task_id,
                    "algorithm_id": "phenology",
                    "status": "success",
                    "pct": 100,
                    "message": "legacy success",
                    "source_module": "legacy",
                    "org_id": "org_demo",
                    "created_by": "user_demo",
                    "created_at": "2026-08-13T00:00:00+00:00",
                    "started_at": "2026-08-13T00:01:00+00:00",
                    "finished_at": "2026-08-13T00:02:00+00:00",
                }
            },
        }
    )
    response = client.get(f"/api/algorithms/tasks/{task_id}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["lifecycle_history_status"] == "LEGACY_INCOMPLETE"
    assert payload["current_status"] is None
    assert payload["lifecycle_events"] == []


def test_validator_rejects_non_monotonic_and_current_status_mismatch():
    events = [
        AlgorithmTaskLifecycleEvent(
            event_id="e1", task_id="t1", status="CREATED",
            occurred_at="2026-08-13T00:01:00+00:00", source="TASK_SERVICE"
        ),
        AlgorithmTaskLifecycleEvent(
            event_id="e2", task_id="t1", status="QUEUED",
            occurred_at="2026-08-13T00:00:00+00:00", source="QUEUE"
        ),
    ]
    with pytest.raises(ValueError, match="monotonic"):
        task_lifecycle_service.validate_task_lifecycle(events, "QUEUED")
    with pytest.raises(ValueError, match="match the last"):
        task_lifecycle_service.validate_task_lifecycle(events[:1], "QUEUED")


def test_api_returns_safe_lifecycle_fields(lifecycle_registry):
    task = _create_registered_task()
    _advance(task.task_id, "queued", "QUEUE")
    response = client.get(f"/api/algorithms/tasks/{task.task_id}")
    assert response.status_code == 200
    payload = response.json()
    assert payload["current_status"] == "QUEUED"
    assert [item["status"] for item in payload["lifecycle_events"]] == ["CREATED", "QUEUED"]
    assert set(payload["lifecycle_events"][0]) == {
        "event_id", "task_id", "status", "occurred_at", "source", "actor_type", "reason", "metadata"
    }


def test_gateway_attachment_running_status_appends_running_event(lifecycle_registry):
    response = AlgorithmResponse(
        request_id="request-running",
        algorithm="cultivation-plan",
        status="running",
        task_id="cult-running",
        pct=10,
        message="running",
        real_algorithm_connected=True,
        summary="running",
    )
    algorithm_service._attach_registry_task(
        response,
        algorithm_id="cultivation",
        source_module="test gateway attachment",
        inputs={"org_id": "org_demo", "created_by": "user_demo"},
    )
    task_id = response.registry_task_id
    assert task_id
    task = algorithm_registry_service.get_task(task_id, refresh=False)
    assert task.status == "running"
    assert task.current_status == "RUNNING"
    assert _status_sequence(task) == ["CREATED", "QUEUED", "RUNNING"]


def test_lightweight_success_path_has_result_and_complete_history(
    lifecycle_registry, platform_user, monkeypatch
):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": True,
            "raw": {"code": 200, "data": {"phenology_dates": {"maturity": "2026-09-20"}}},
        },
    )
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest
    )
    # This is a lifecycle unit test. Native authority is independently covered
    # by the governed Phenology suite; use its explicit sync dispatch context.
    from app.adapters.algorithm_adapters import PhenologyAdapter
    from app.services.submission_identity import submission_identity
    monkeypatch.setattr(PhenologyAdapter, 'runtime_preflight', lambda self: ({}, None))
    token = submission_identity.set({'mode': 'phenology_sync', 'request_id': 'unit-lifecycle'})
    try:
        envelope = algorithm_execution_service.create_and_dispatch_task(
            UnifiedAlgorithmTaskRequest(algorithm_key="phenology", inputs=PHENOLOGY_INPUT),
            current_user=platform_user, required_execution_type='synchronous',
        )
    finally:
        submission_identity.reset(token)
    task = algorithm_registry_service.get_task(envelope.task_id, refresh=False, current_user=platform_user)
    assert _status_sequence(task) == ["CREATED", "QUEUED", "SUCCEEDED"]
    assert envelope.result_id
    stored_result = algorithm_registry_store.load_results()["results"][envelope.result_id]
    assert stored_result["task_id"] == task.task_id
    assert stored_result["status"] == "success"


def test_lightweight_failure_path_has_no_success_result_or_artifact(
    lifecycle_registry, platform_user, monkeypatch
):
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.request_json",
        lambda *_args, **_kwargs: {
            "ok": False, "error_type": "service_unavailable", "message": "provider unavailable"
        },
    )
    monkeypatch.setattr(
        "app.adapters.algorithm_adapters.algorithm_client.get_runtime_manifest", _manifest
    )
    # This is a lifecycle unit test. Native authority is independently covered
    # by the governed Phenology suite; use its explicit sync dispatch context.
    from app.adapters.algorithm_adapters import PhenologyAdapter
    from app.services.submission_identity import submission_identity
    monkeypatch.setattr(PhenologyAdapter, 'runtime_preflight', lambda self: ({}, None))
    token = submission_identity.set({'mode': 'phenology_sync', 'request_id': 'unit-lifecycle'})
    try:
        envelope = algorithm_execution_service.create_and_dispatch_task(
            UnifiedAlgorithmTaskRequest(algorithm_key="phenology", inputs=PHENOLOGY_INPUT),
            current_user=platform_user, required_execution_type='synchronous',
        )
    finally:
        submission_identity.reset(token)
    task = algorithm_registry_service.get_task(envelope.task_id, refresh=False, current_user=platform_user)
    assert _status_sequence(task) == ["CREATED", "QUEUED", "FAILED"]
    assert task.lifecycle_events[-1].reason == "provider unavailable"
    assert envelope.result_id is None
    assert algorithm_registry_store.load_results().get("results", {}) == {}
    assert algorithm_registry_store.load_result_files().get("result_files", {}) == {}


def test_result_ingestion_does_not_add_duplicate_succeeded_event(lifecycle_registry):
    task = _create_registered_task()
    _advance(task.task_id, "queued")
    _advance(task.task_id, "running")
    succeeded = _advance(task.task_id, "success")
    ingested = algorithm_registry_service.update_task_status(
        task.task_id, status="result_ingested", event_source="RESULT_INGESTION"
    )
    assert len(ingested.lifecycle_events) == len(succeeded.lifecycle_events)
    assert _status_sequence(ingested).count("SUCCEEDED") == 1
