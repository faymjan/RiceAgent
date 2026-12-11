from __future__ import annotations

import json
import threading
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, TypeVar

from fastapi import HTTPException

from app.adapters.local_storage import ensure_dir
from app.core.config import settings


_LOCK = threading.Lock()
_T = TypeVar("_T")


@contextmanager
def _store_lock():
    """Serialize the shared registry across worker processes as well as threads."""
    with _LOCK:
        lock_path = tasks_path().with_suffix('.lock')
        ensure_dir(lock_path.parent)
        with lock_path.open('a+b') as stream:
            stream.seek(0, 2)
            if stream.tell() == 0:
                stream.write(b'0'); stream.flush()
            stream.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(stream, fcntl.LOCK_EX)
            try:
                yield
            finally:
                stream.seek(0)
                if os.name == 'nt': msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else: fcntl.flock(stream, fcntl.LOCK_UN)


def _read_json(path: Path, empty: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return empty
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"algorithm registry store is invalid: {exc}") from exc
    return data if isinstance(data, dict) else empty


def _write_json(path: Path, data: dict[str, Any]) -> None:
    ensure_dir(path.parent)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as stream:
        temp_path = Path(stream.name)
        stream.write(json.dumps(data, ensure_ascii=False, indent=2))
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def services_path() -> Path:
    return Path(settings.algorithm_registry_services_path)


def tasks_path() -> Path:
    return Path(settings.algorithm_registry_tasks_path)


def results_path() -> Path:
    return Path(settings.algorithm_registry_results_path)


def result_files_path() -> Path:
    return Path(settings.algorithm_registry_result_files_path)


def load_services() -> dict[str, Any]:
    with _store_lock():
        data = _read_json(services_path(), {"services": {}, "updated_at": None})
        if not isinstance(data.get("services"), dict):
            data["services"] = {}
        return data


def save_services(data: dict[str, Any]) -> None:
    with _store_lock():
        _write_json(services_path(), data)


def load_tasks() -> dict[str, Any]:
    with _store_lock():
        data = _read_json(tasks_path(), {"tasks": {}, "updated_at": None})
        if not isinstance(data.get("tasks"), dict):
            data["tasks"] = {}
        return data


def save_tasks(data: dict[str, Any]) -> None:
    with _store_lock():
        _write_json(tasks_path(), data)


def mutate_tasks(mutator: Callable[[dict[str, Any]], _T]) -> _T:
    """Apply one task-registry mutation under the store lock.

    Lifecycle transition validation and event append must observe the same
    record version that is written.  The former load/save pair could lose an
    event when polling and result ingestion updated a task concurrently.
    """

    with _store_lock():
        data = _read_json(tasks_path(), {"tasks": {}, "updated_at": None})
        if not isinstance(data.get("tasks"), dict):
            data["tasks"] = {}
        result = mutator(data)
        _write_json(tasks_path(), data)
        return result


def load_results() -> dict[str, Any]:
    with _store_lock():
        data = _read_json(results_path(), {"results": {}, "updated_at": None})
        if not isinstance(data.get("results"), dict):
            data["results"] = {}
        return data


def save_results(data: dict[str, Any]) -> None:
    with _store_lock():
        _write_json(results_path(), data)


def load_result_files() -> dict[str, Any]:
    with _store_lock():
        data = _read_json(result_files_path(), {"result_files": {}, "updated_at": None})
        if not isinstance(data.get("result_files"), dict):
            data["result_files"] = {}
        return data


def save_result_files(data: dict[str, Any]) -> None:
    with _store_lock():
        _write_json(result_files_path(), data)
