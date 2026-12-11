from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel


SHA256_PATTERN = r"^[0-9a-f]{64}$"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonical_json_value(value: Any) -> Any:
    """Return a JSON-compatible value with stable ordering semantics."""

    if isinstance(value, BaseModel):
        return canonical_json_value(value.model_dump(mode="json"))
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {str(key): canonical_json_value(item) for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))}
    if isinstance(value, (list, tuple)):
        return [canonical_json_value(item) for item in value]
    if isinstance(value, set):
        return sorted(canonical_json_value(item) for item in value)
    return value


def stable_sha256(value: Any) -> str:
    payload = json.dumps(
        canonical_json_value(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

