from __future__ import annotations

import math
import re
from typing import Any


FERTILIZER_ALGORITHM_KEYS = frozenset(
    {"rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"}
)
DOSE_CONTROL_AUTO = "AUTO"
DOSE_CONTROL_USER_RANGE = "USER_RANGE"

_RANGE_PATTERN = re.compile(
    r"(?P<minimum>\d+(?:\.\d+)?)\s*(?:到|至|[-~～–—])\s*"
    r"(?P<maximum>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>kg|公斤|斤)\s*(?:/|每)?\s*(?:亩|mu)",
    re.IGNORECASE,
)
_INCOMPLETE_RANGE_INTENT = re.compile(r"少施一点|少施些|自定义(?:最终)?施肥量范围|控制在", re.IGNORECASE)


class DoseControlContractError(ValueError):
    pass


def _number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise DoseControlContractError(f"{name} must be a finite number")
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise DoseControlContractError(f"{name} must be a finite number") from exc
    if not math.isfinite(parsed):
        raise DoseControlContractError(f"{name} must be a finite number")
    return parsed


def extract_explicit_user_range(text: str | None) -> dict[str, Any] | None:
    match = _RANGE_PATTERN.search(str(text or ""))
    if not match:
        return None
    minimum = _number(match.group("minimum"), "minimum")
    maximum = _number(match.group("maximum"), "maximum")
    unit = match.group("unit").lower()
    if unit == "斤":
        minimum *= 0.5
        maximum *= 0.5
    return {
        "dose_control_mode": DOSE_CONTROL_USER_RANGE,
        "min_rate_kg_per_mu": minimum,
        "max_rate_kg_per_mu": maximum,
        "source_unit": "jin/mu" if unit == "斤" else "kg/mu",
    }


def normalize_dose_control(
    payload: dict[str, Any] | None,
    *,
    user_text: str | None = None,
    require_complete: bool = True,
) -> dict[str, Any]:
    source = dict(payload or {})
    explicit = extract_explicit_user_range(user_text)
    has_any_explicit_value = any(
        source.get(key) is not None
        for key in (
            "dose_control_mode", "min_rate_kg_per_mu", "max_rate_kg_per_mu",
            "min_rate_jin_per_mu", "max_rate_jin_per_mu",
        )
    )
    if explicit and not has_any_explicit_value:
        source.update(explicit)

    canonical_present = source.get("min_rate_kg_per_mu") is not None or source.get("max_rate_kg_per_mu") is not None
    legacy_present = source.get("min_rate_jin_per_mu") is not None or source.get("max_rate_jin_per_mu") is not None
    raw_mode = source.get("dose_control_mode")
    inferred_mode = DOSE_CONTROL_USER_RANGE if raw_mode is None and (canonical_present or legacy_present) else DOSE_CONTROL_AUTO
    mode = str(raw_mode or inferred_mode).strip().upper()
    if mode == "AUTO_STAGE":
        mode = DOSE_CONTROL_AUTO
    if (
        not explicit
        and not has_any_explicit_value
        and _INCOMPLETE_RANGE_INTENT.search(str(user_text or ""))
    ):
        mode = DOSE_CONTROL_USER_RANGE
    if mode not in {DOSE_CONTROL_AUTO, DOSE_CONTROL_USER_RANGE}:
        raise DoseControlContractError("dose_control_mode must be AUTO or USER_RANGE")

    if mode == DOSE_CONTROL_AUTO:
        if canonical_present or legacy_present:
            raise DoseControlContractError("AUTO requires null min/max dose range")
        return {
            "dose_control_mode": DOSE_CONTROL_AUTO,
            "min_rate_kg_per_mu": None,
            "max_rate_kg_per_mu": None,
        }

    missing: list[str] = []
    if not canonical_present and not legacy_present:
        missing = ["min_rate_kg_per_mu", "max_rate_kg_per_mu"]
    elif canonical_present and (
        source.get("min_rate_kg_per_mu") is None or source.get("max_rate_kg_per_mu") is None
    ):
        missing = [
            name for name in ("min_rate_kg_per_mu", "max_rate_kg_per_mu")
            if source.get(name) is None
        ]
    elif legacy_present and (
        source.get("min_rate_jin_per_mu") is None or source.get("max_rate_jin_per_mu") is None
    ):
        missing = [
            name for name in ("min_rate_jin_per_mu", "max_rate_jin_per_mu")
            if source.get(name) is None
        ]
    if missing:
        if require_complete:
            raise DoseControlContractError("USER_RANGE missing " + ", ".join(missing))
        return {
            "dose_control_mode": DOSE_CONTROL_USER_RANGE,
            "min_rate_kg_per_mu": None,
            "max_rate_kg_per_mu": None,
            "missing_fields": missing,
        }

    if canonical_present:
        minimum = _number(source.get("min_rate_kg_per_mu"), "min_rate_kg_per_mu")
        maximum = _number(source.get("max_rate_kg_per_mu"), "max_rate_kg_per_mu")
    else:
        minimum = _number(source.get("min_rate_jin_per_mu"), "min_rate_jin_per_mu") * 0.5
        maximum = _number(source.get("max_rate_jin_per_mu"), "max_rate_jin_per_mu") * 0.5

    if canonical_present and legacy_present:
        legacy_minimum = _number(source.get("min_rate_jin_per_mu"), "min_rate_jin_per_mu") * 0.5
        legacy_maximum = _number(source.get("max_rate_jin_per_mu"), "max_rate_jin_per_mu") * 0.5
        if not (
            math.isclose(minimum, legacy_minimum, rel_tol=0.0, abs_tol=1e-6)
            and math.isclose(maximum, legacy_maximum, rel_tol=0.0, abs_tol=1e-6)
        ):
            raise DoseControlContractError("kg/mu and legacy jin/mu dose ranges conflict")
    if minimum < 0 or maximum < 0:
        raise DoseControlContractError("USER_RANGE dose rates cannot be negative")
    if minimum > maximum:
        raise DoseControlContractError("min_rate_kg_per_mu cannot exceed max_rate_kg_per_mu")
    return {
        "dose_control_mode": DOSE_CONTROL_USER_RANGE,
        "min_rate_kg_per_mu": minimum,
        "max_rate_kg_per_mu": maximum,
    }


def normalize_fertilizer_algorithm_inputs(
    algorithm_key: str,
    payload: dict[str, Any],
    *,
    user_text: str | None = None,
    require_complete: bool = True,
) -> dict[str, Any]:
    normalized = dict(payload)
    if algorithm_key not in FERTILIZER_ALGORITHM_KEYS:
        return normalized
    dose = normalize_dose_control(normalized, user_text=user_text, require_complete=require_complete)
    for key in ("min_rate_jin_per_mu", "max_rate_jin_per_mu"):
        normalized.pop(key, None)
    normalized.update({key: value for key, value in dose.items() if key != "missing_fields"})
    return normalized
