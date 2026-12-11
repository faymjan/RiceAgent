from __future__ import annotations

import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.config import settings


HANDOFF_COMMIT = "65557dcaffb86ed1596af77954f4318029c200e6"
CULTIVATION_HANDOFF_COMMIT = "97f62999afd2cc119bb3f58fe873369bba560e26"
RGB_HANDOFF_COMMIT = "339a6d17d6e96674723e10c4972477d3e3b769c4"
RGB_SOURCE_CHECKPOINT = "5f027395db1c76fe0bff0834a23e1d437e3f7581"
SATELLITE_SOURCE_CHECKPOINT = "0afac406ba6a29dc916062df6a3f3af9765436c5"
RGB_RUNTIME_MANIFEST_SHA256 = "7cc9a7ca274539477002c33eb449fd5b460ef4c5ae4f06c7eaccc6039f7f7a74"
DELIVERY_MANIFEST_SHA256 = "0a276932ae487d1842d6bcd84541a341c57c9ee7cc1c37cf76e3219641f7f76f"
CANONICAL_ALGORITHM_SOURCE_COMMIT = "a77ad66c1cd6f4444b5e83a77aa73fff552a5741"
RASTER_ALGORITHM_KEYS = frozenset(
    {"rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"}
)

HANDOFF_COMMITS = {
    "cultivation": CULTIVATION_HANDOFF_COMMIT,
    "rgb_fertilization": RGB_HANDOFF_COMMIT,
}

KEY_SOURCE_FILES: dict[str, tuple[str, ...]] = {
    "cultivation": (
        "cultivation_algorithm/main.py",
        "cultivation_algorithm/generate_full_plan.py",
        "cultivation_algorithm/plan_normalization.py",
        "cultivation_algorithm/report_pdf.py",
    ),
    "phenology": (
        "rice_phenology_algorithm/main.py",
        "rice_phenology_algorithm/java_core/RiceDeve.java",
    ),
    "rgb_fertilization": (
        "rgb_fertilizer/web_app.py",
        "rgb_fertilizer/prescription_service.py",
        "rgb_fertilizer/processing.py",
    ),
    "multispectral_fertilization": (
        "uav_multispectral_fertilizer/web_app.py",
        "uav_multispectral_fertilizer/prescription_service.py",
    ),
    "satellite_fertilization": (
        "satellite_fertilizer/web_app.py",
        "satellite_fertilizer/api_rx.py",
        "satellite_fertilizer/rx_service.py",
        "satellite_fertilizer/processing.py",
        "satellite_fertilizer/prescription_service.py",
    ),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _stable_json_sha256(value: Any) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _sha256_bytes(encoded)


def _safe_git(repo: Path, *args: str) -> str | None:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout.strip()


def _configured_snapshot() -> dict[str, Any]:
    path_value = settings.algorithm_runtime_identity_manifest_path.strip()
    if not path_value:
        return {}
    path = Path(path_value)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def unwrap_runtime_manifest(runtime_manifest: dict[str, Any] | None) -> dict[str, Any]:
    manifest = runtime_manifest if isinstance(runtime_manifest, dict) else {}
    nested = manifest.get("data")
    return nested if isinstance(nested, dict) else manifest


def validate_production_runtime_manifest(
    *,
    algorithm_key: str,
    runtime_manifest: dict[str, Any] | None,
    required_source_commit: str,
) -> str | None:
    """Return a safe blocking reason when a production raster runtime drifts.

    Development remains inspectable without a configured service.  Production
    raster dispatch is fail-closed: the independent service must expose a clean
    runtime manifest at the deployment-pinned commit.
    """

    if algorithm_key not in RASTER_ALGORITHM_KEYS:
        return None
    expected = str(required_source_commit or "").strip()
    if not expected:
        return "production raster runtime commit is not pinned"
    manifest = unwrap_runtime_manifest(runtime_manifest)
    actual = str(manifest.get("source_commit") or "").strip()
    if not actual:
        return "production raster runtime manifest did not identify source_commit"
    if actual != expected:
        return f"production raster runtime commit mismatch: expected={expected} actual={actual}"
    if manifest.get("source_worktree_dirty") is not False:
        return "production raster runtime manifest is dirty or unverifiable"
    return None


def _local_repository_snapshot(algorithm_key: str) -> dict[str, Any]:
    repo_value = settings.algorithm_runtime_repository_path.strip()
    if not repo_value:
        return {}
    repo = Path(repo_value).resolve()
    if not repo.is_dir():
        return {}

    head = _safe_git(repo, "rev-parse", "HEAD")
    porcelain = _safe_git(repo, "status", "--porcelain")
    hashes: dict[str, str] = {}
    for relative in KEY_SOURCE_FILES.get(algorithm_key, ()):
        source = (repo / relative).resolve()
        try:
            source.relative_to(repo)
            hashes[relative] = _sha256_bytes(source.read_bytes())
        except (OSError, ValueError):
            hashes[relative] = "UNRESOLVED"
    return {
        "algorithm_repository_head": head or "UNRESOLVED",
        "algorithm_worktree_dirty": bool(porcelain) if porcelain is not None else "UNKNOWN",
        "key_source_file_sha256": hashes or "UNRESOLVED",
    }

def capture_runtime_identity(
    *,
    algorithm_key: str,
    native_algorithm_id: str,
    algorithm_version: str,
    adapter_version: str,
    runtime_manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture traceable runtime identity without persisting diffs or secrets.

    Deployed services may provide a file-backed snapshot.  Local integration
    smoke can additionally opt into a repository path.  There is deliberately
    no workstation-specific default path.
    """

    configured = _configured_snapshot()
    local = _local_repository_snapshot(algorithm_key)
    per_algorithm = configured.get("algorithms", {}).get(algorithm_key, {})
    if not isinstance(per_algorithm, dict):
        per_algorithm = {}
    manifest = unwrap_runtime_manifest(runtime_manifest)

    head = (
        manifest.get("source_commit")
        or local.get("algorithm_repository_head")
        or per_algorithm.get("algorithm_repository_head")
        or configured.get("algorithm_repository_head")
        or settings.algorithm_repository_head.strip()
        or "UNRESOLVED"
    )
    dirty: Any = manifest.get("source_worktree_dirty")
    if dirty is None:
        dirty = local.get("algorithm_worktree_dirty")
    if dirty is None:
        dirty = per_algorithm.get("algorithm_worktree_dirty", configured.get("algorithm_worktree_dirty"))
    if dirty is None:
        configured_dirty = settings.algorithm_worktree_dirty.strip().upper()
        dirty = configured_dirty == "TRUE" if configured_dirty in {"TRUE", "FALSE"} else "UNKNOWN"

    source_hashes = (
        local.get("key_source_file_sha256")
        or per_algorithm.get("key_source_file_sha256")
        or "UNRESOLVED"
    )
    resolved_version = str(
        manifest.get("version")
        or manifest.get("algorithm_version")
        or per_algorithm.get("algorithm_version")
        or algorithm_version
    )
    resolved_native_id = str(
        manifest.get("algorithm_id")
        or manifest.get("native_algorithm_id")
        or per_algorithm.get("native_algorithm_id")
        or native_algorithm_id
    )
    identity = {
        "handoff_commit": HANDOFF_COMMITS.get(algorithm_key, HANDOFF_COMMIT),
        "delivery_manifest_sha256": DELIVERY_MANIFEST_SHA256,
        "algorithm_repository_head": head,
        "algorithm_worktree_dirty": dirty,
        "algorithm_version": resolved_version,
        "native_algorithm_id": resolved_native_id,
        "key_source_file_sha256": source_hashes,
        "runtime_manifest_sha256": (
            _stable_json_sha256(manifest)
            if manifest
            else RGB_RUNTIME_MANIFEST_SHA256 if algorithm_key == "rgb_fertilization" else "UNRESOLVED"
        ),
        "adapter_version": adapter_version,
        "captured_at": _now(),
    }
    runtime_source_fields = {
        "runtime_source_repo": manifest.get("source_repo"),
        "runtime_source_branch": manifest.get("source_branch"),
        "runtime_entrypoint": manifest.get("entrypoint"),
        "runtime_entrypoint_sha256": manifest.get("entrypoint_sha256"),
        "runtime_contract_version": manifest.get("contract_version"),
        "runtime_manifest_contract_sha256": manifest.get("manifest_contract_sha256"),
        "runtime_machine_rate_unit": manifest.get("machine_rate_unit"),
        "runtime_rate_semantics": manifest.get("rate_semantics"),
        "runtime_dose_control_modes": manifest.get("dose_control_modes"),
        "runtime_process_cwd": manifest.get("process_cwd"),
        "runtime_process_id": manifest.get("process_id"),
    }
    identity.update({key: value for key, value in runtime_source_fields.items() if value is not None})
    if algorithm_key == "cultivation":
        identity.update(
            {
                "cultivation_checkpoint": CULTIVATION_HANDOFF_COMMIT,
                "cultivation_source_checkpoint": "a2027d62a994bab5c5199102cf3508ced6ba38ca",
                "cultivation_relevant_files_frozen": True,
            }
        )
    if algorithm_key == "rgb_fertilization":
        identity.update(
            {
                "rgb_source_checkpoint": RGB_SOURCE_CHECKPOINT,
                "rgb_relevant_files_frozen": True,
            }
        )
    return identity
