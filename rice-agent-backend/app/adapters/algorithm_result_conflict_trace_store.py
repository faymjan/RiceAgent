from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.adapters.local_storage import ensure_dir
from app.core.config import settings


_LOCK = threading.Lock()


def _path() -> Path:
    return Path(settings.algorithm_result_conflict_traces_path)


def load_traces() -> dict[str, Any]:
    with _LOCK:
        path = _path()
        if not path.exists():
            return {"traces": {}, "updated_at": None}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=500, detail="algorithm result conflict trace store is invalid") from exc
        if not isinstance(data, dict) or not isinstance(data.get("traces"), dict):
            return {"traces": {}, "updated_at": None}
        return data


def save_trace(trace: dict[str, Any]) -> None:
    with _LOCK:
        path = _path()
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=500, detail="algorithm result conflict trace store is invalid") from exc
        else:
            data = {"traces": {}, "updated_at": None}
        if not isinstance(data.get("traces"), dict):
            data["traces"] = {}
        data["traces"][str(trace["trace_id"])] = trace
        data["updated_at"] = trace.get("created_at")
        ensure_dir(path.parent)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
