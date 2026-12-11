from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from app.services import algorithm_execution_service, algorithm_registry_service, task_lifecycle_service
from app.services.auth_context_service import CurrentUserContext


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _task(task_id: str, user: CurrentUserContext) -> dict[str, Any]:
    task = algorithm_registry_service.get_task(task_id, refresh=False, current_user=user)
    task_lifecycle_service.validate_task_lifecycle(
        task.lifecycle_events,
        task.current_status,
        require_terminal=True,
    )
    return {
        "task_id": task.task_id,
        "business_status": task.status,
        "current_status": task.current_status,
        "lifecycle_history_status": task.lifecycle_history_status,
        "event_ids": [event.event_id for event in task.lifecycle_events],
        "statuses": [event.status for event in task.lifecycle_events],
        "timestamps": [event.occurred_at for event in task.lifecycle_events],
        "events": [event.model_dump(mode="json") for event in task.lifecycle_events],
        "error_message": task.error_message,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixture", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)

    settings.algorithm_registry_services_path = str(output / "services.json")
    settings.algorithm_registry_tasks_path = str(output / "tasks.json")
    settings.algorithm_registry_results_path = str(output / "results.json")
    settings.algorithm_registry_result_files_path = str(output / "result_files.json")
    settings.phenology_algorithm_enabled = True

    user = CurrentUserContext(
        user_id="lifecycle-e2e",
        org_id="lifecycle-e2e",
        role="platform_admin",
        is_platform_admin=True,
        source="targeted_live_e2e",
    )

    success = algorithm_execution_service.create_and_dispatch_task(
        UnifiedAlgorithmTaskRequest(algorithm_key="phenology", inputs=_load(args.fixture)),
        current_user=user,
    )
    failed = algorithm_execution_service.create_and_dispatch_task(
        UnifiedAlgorithmTaskRequest(
            algorithm_key="phenology",
            inputs={"dates": {"sowing_date": "2026-06-01"}},
        ),
        current_user=user,
    )

    success_task = _task(success.task_id, user)
    failed_task = _task(failed.task_id, user)
    results = algorithm_registry_store.load_results().get("results", {})
    files = algorithm_registry_store.load_result_files().get("result_files", {})
    success_results = [item for item in results.values() if item.get("task_id") == success.task_id]
    failed_results = [item for item in results.values() if item.get("task_id") == failed.task_id]
    success_files = [item for item in files.values() if item.get("task_id") == success.task_id]
    failed_files = [item for item in files.values() if item.get("task_id") == failed.task_id]
    success_task.update(
        {
            "result_id": success.result_id,
            "result_count": len(success_results),
            "artifact_ids": [str(item.get("id")) for item in success_files],
        }
    )
    failed_task.update(
        {
            "result_id": failed.result_id,
            "result_count": len(failed_results),
            "artifact_ids": [str(item.get("id")) for item in failed_files],
        }
    )
    report = {
        "classification": "ENGINEERING_TASK_TRACEABILITY_CLOSURE",
        "provider_url": settings.phenology_algorithm_base_url or settings.rice_phenology_base_url,
        "success": success_task,
        "failed": failed_task,
        "SUCCESS_LIFECYCLE_E2E": (
            "PASS"
            if success_task["statuses"] == ["CREATED", "QUEUED", "RUNNING", "SUCCEEDED"]
            and success_task["current_status"] == "SUCCEEDED"
            and success_task["result_count"] == 1
            else "FAIL"
        ),
        "FAILED_LIFECYCLE_E2E": (
            "PASS"
            if failed_task["statuses"] == ["CREATED", "QUEUED", "RUNNING", "FAILED"]
            and failed_task["current_status"] == "FAILED"
            and failed_task["result_count"] == 0
            and not failed_task["artifact_ids"]
            else "FAIL"
        ),
    }
    report["LIVE_TASK_LIFECYCLE_TARGETED_E2E"] = (
        "PASS"
        if report["SUCCESS_LIFECYCLE_E2E"] == report["FAILED_LIFECYCLE_E2E"] == "PASS"
        else "FAIL"
    )
    (output / "live_targeted_raw.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["LIVE_TASK_LIFECYCLE_TARGETED_E2E"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
