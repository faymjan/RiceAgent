from __future__ import annotations

from copy import deepcopy
from typing import Any


MULTISPECTRAL_ALGORITHM_KEYS = frozenset(
    {
        "multispectral_fertilization",
        "uav_multispectral_fertilizer",
        "uav_multispectral_fertilizer_prescription",
        "uav-multispectral-fertilizer",
    }
)

UNVERIFIED_DIAGNOSTIC_LIMITATION = (
    "PNC/Nc/NNI provenance and units are unverified; values, artifacts, evidence, "
    "conflict inputs, and scientific explanations are excluded."
)

_VALUE_KEYS = frozenset(
    {
        "pnc",
        "nc",
        "nni",
        "agb",
        "pnc_tif_url",
        "nni_tif_url",
        "agb_tif_url",
        "cluster_labels_tif_url",
        "pnc_png_rel",
        "nni_png_rel",
        "agb_png_rel",
        "cluster_png_rel",
        "percent_nni_less_1",
        "percent_nni_equal_1",
        "percent_nni_more_1",
        "cluster_count",
    }
)
_ARTIFACT_TOKENS = (
    "pnc_",
    "_pnc",
    "nni_",
    "_nni",
    "agb_",
    "_agb",
    "cluster_labels",
    "cluster_visualization",
    "cluster_thematic",
)
_ARTIFACT_FIELDS = (
    "name",
    "artifact_type",
    "artifact_role",
    "display_name",
    "file_name",
    "path",
    "rel_path",
    "public_download_path",
    "source_reference",
    "storage_uri",
)


def is_multispectral_algorithm(algorithm_key: object) -> bool:
    return str(algorithm_key or "").strip().lower() in MULTISPECTRAL_ALGORITHM_KEYS


def _is_unverified_value_key(key: object) -> bool:
    normalized = str(key or "").strip().lower()
    return (
        normalized in _VALUE_KEYS
        or normalized.startswith(("pnc_", "nni_", "nc_", "agb_"))
        or normalized.endswith(("_pnc", "_nni", "_nc", "_agb"))
    )


def _is_unverified_artifact(value: dict[str, Any]) -> bool:
    context = "|".join(str(value.get(field) or "").lower() for field in _ARTIFACT_FIELDS)
    return any(token in context for token in _ARTIFACT_TOKENS)


def sanitize_unverified_multispectral_diagnostics(value: Any) -> Any:
    """Return a copy with unverified PNC/Nc/NNI values and artifacts removed.

    The value-free ``unverified_diagnostics`` status object is intentionally
    retained so downstream systems can state the limitation without promoting
    a diagnostic number or scientific claim.
    """

    if isinstance(value, dict):
        if _is_unverified_artifact(value):
            return None
        sanitized: dict[str, Any] = {}
        for key, child in value.items():
            if key != "unverified_diagnostics" and _is_unverified_value_key(key):
                continue
            safe_child = sanitize_unverified_multispectral_diagnostics(child)
            if safe_child is not None:
                sanitized[key] = safe_child
        return sanitized
    if isinstance(value, list):
        items = [sanitize_unverified_multispectral_diagnostics(item) for item in value]
        return [item for item in items if item is not None]
    if isinstance(value, tuple):
        items = [sanitize_unverified_multispectral_diagnostics(item) for item in value]
        return tuple(item for item in items if item is not None)
    return deepcopy(value)


def sanitize_for_algorithm(algorithm_key: object, value: Any) -> Any:
    if not is_multispectral_algorithm(algorithm_key):
        return deepcopy(value)
    return sanitize_unverified_multispectral_diagnostics(value)


def filter_artifacts_for_algorithm(algorithm_key: object, artifacts: list[Any]) -> list[Any]:
    sanitized = sanitize_for_algorithm(algorithm_key, artifacts)
    return sanitized if isinstance(sanitized, list) else []
