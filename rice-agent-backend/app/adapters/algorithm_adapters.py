from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlparse

from app.adapters import algorithm_client
from app.core.config import settings
from app.services.algorithm_runtime_identity_service import (
    HANDOFF_COMMIT,
    capture_runtime_identity,
    validate_production_runtime_manifest,
)
from app.services.multispectral_diagnostic_isolation_service import (
    UNVERIFIED_DIAGNOSTIC_LIMITATION,
    sanitize_unverified_multispectral_diagnostics,
)
from app.services.fertilizer_dose_control_service import (
    DoseControlContractError,
    normalize_fertilizer_algorithm_inputs,
)


ADAPTER_VERSION = "rice-agent-five-adapters/1.2.0"

RESOURCE_FAILURE_MESSAGES = {
    "INSUFFICIENT_MEMORY_BUDGET": (
        "算法内存预算不足，任务未启动；请检查 SMART_RASTER_MEMORY_MIB 与 SMART_RASTER_BASELINE_MIB。"
    ),
    "MEMORY_BUDGET_EXCEEDED": "算法任务超过内存硬上限，已由 watchdog 安全终止。",
    "INSUFFICIENT_TEMP_STORAGE": "算法临时磁盘空间不足，任务未启动；请检查临时空间预算与保留空间。",
    "HEAVY_WORKER_UNAVAILABLE": "重型算法 worker 当前不可用；请检查隔离 worker 与队列健康状态。",
    "HEAVY_JOB_TERMINATED": "重型算法子进程异常终止或超时，任务已安全失败。",
}
RESOURCE_FAILURE_STATUS = {code: "failed" for code in RESOURCE_FAILURE_MESSAGES}

CANONICAL_ALGORITHM_KEYS = (
    "cultivation",
    "phenology",
    "rgb_fertilization",
    "multispectral_fertilization",
    "satellite_fertilization",
)

LEGACY_ALGORITHM_KEY_ALIASES = {
    "rice_cultivation_plan": "cultivation",
    "rice_phenology_prediction": "phenology",
    "rgb_fertilizer_prescription": "rgb_fertilization",
    "uav_multispectral_fertilizer_prescription": "multispectral_fertilization",
    "satellite_fertilizer_prescription": "satellite_fertilization",
    "cultivation-plan": "cultivation",
    "rice-phenology": "phenology",
    "rgb-fertilizer": "rgb_fertilization",
    "uav-multispectral-fertilizer": "multispectral_fertilization",
    "satellite-fertilizer": "satellite_fertilization",
}


def canonical_algorithm_key(value: str) -> str:
    normalized = str(value or "").strip()
    return LEGACY_ALGORITHM_KEY_ALIASES.get(normalized, normalized)


@dataclass(slots=True)
class AdapterResult:
    status: str
    raw_response: dict[str, Any] | None = None
    summary: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    confidence: Any = None
    warnings: list[str] = field(default_factory=list)
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    external_task_id: str | None = None
    error: dict[str, Any] | None = None
    runtime_identity: dict[str, Any] = field(default_factory=dict)
    entrypoint_used: str | None = None
    source_mode: str | None = None
    tool_contract_version: str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)
    scientific_context: dict[str, Any] = field(default_factory=dict)
    local_artifact_paths: dict[str, str] = field(default_factory=dict)


def _unwrap(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    nested = raw.get("data")
    value = nested if isinstance(nested, dict) else raw
    if value.get("tool_contract_version") == "1" and isinstance(value.get("domain_result"), dict):
        return value["domain_result"]
    return value


def _v1_envelope(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    value = raw.get("data") if isinstance(raw.get("data"), dict) else raw
    return value if value.get("tool_contract_version") == "1" else None


def _v1_warnings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [
        str(item.get("message") or item.get("warning_code") or "warning") if isinstance(item, dict) else str(item)
        for item in value
    ]


def _v1_artifacts(raw: Any) -> list[dict[str, Any]] | None:
    envelope = _v1_envelope(raw)
    if envelope is None or not isinstance(envelope.get("artifacts"), list):
        return None
    artifacts: list[dict[str, Any]] = []
    for item in envelope["artifacts"]:
        if not isinstance(item, dict) or str(item.get("validity") or "VALID").upper() != "VALID":
            continue
        reference = item.get("reference") or item.get("uri")
        if isinstance(reference, str) and (
            re.match(r"^[A-Za-z]:[\\/]", reference) or reference.startswith(("/data/", "\\\\"))
        ):
            reference = None
        artifacts.append({
            "artifact_type": str(item.get("artifact_type") or "TRACE"),
            "artifact_role": str(item.get("role") or "EVIDENCE"),
            "display_name": item.get("name"),
            "file_name": item.get("name"),
            "mime_type": item.get("mime_type"),
            "public_download_path": reference,
            "source_reference": reference,
            "size_bytes": item.get("size_bytes"),
            "checksum_sha256": item.get("checksum"),
            "unit": item.get("unit"),
            "crs": item.get("crs"),
        })
    return artifacts


def _v1_error(raw: Any) -> dict[str, Any] | None:
    envelope = _v1_envelope(raw)
    error = envelope.get("error") if isinstance(envelope, dict) else None
    if not isinstance(error, dict):
        return None
    return {
        "code": str(error.get("category") or "INTERNAL_ERROR").lower(),
        "native_code": error.get("code") or error.get("category"),
        "category": error.get("category"),
        "message": str(error.get("message") or "algorithm request failed")[:1000],
        "retryable": bool(error.get("retryable")),
        "retry_after_resource_change": bool(error.get("retry_after_resource_change")),
        "detail": error.get("detail") if isinstance(error.get("detail"), dict) else {},
    }


def _first(raw: Any, keys: tuple[str, ...]) -> Any:
    if isinstance(raw, dict):
        for key in keys:
            if raw.get(key) not in (None, ""):
                return raw[key]
        for value in raw.values():
            found = _first(value, keys)
            if found not in (None, ""):
                return found
    elif isinstance(raw, list):
        for value in raw:
            found = _first(value, keys)
            if found not in (None, ""):
                return found
    return None


def _resource_failure_code(raw: Any) -> str | None:
    values: list[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, nested in value.items():
                values.append(str(key))
                visit(nested)
        elif isinstance(value, (list, tuple)):
            for nested in value:
                visit(nested)
        elif isinstance(value, (str, int, float)):
            values.append(str(value))

    visit(raw)
    combined = " ".join(values).upper()
    for code in RESOURCE_FAILURE_MESSAGES:
        if code in combined:
            return code
    if "REDIS_REQUIRED" in combined:
        return "HEAVY_WORKER_UNAVAILABLE"
    return None


def _native_code(raw: Any) -> str | None:
    resource_code = _resource_failure_code(raw)
    if resource_code:
        return resource_code
    value = _first(raw, ("error_code", "native_code", "code"))
    if value is None:
        return None
    return str(value)


def _safe_message(raw: Any, default: str) -> str:
    value = _first(raw, ("message", "msg", "detail", "error"))
    if isinstance(value, (str, int, float)):
        return str(value)[:1000]
    return default


def _resource_failure_message(raw: Any, code: str | None) -> str:
    """Keep the public lifecycle stable while giving an actionable safe reason."""

    default = RESOURCE_FAILURE_MESSAGES.get(str(code), _safe_message(raw, "algorithm request failed"))
    if code != "INSUFFICIENT_TEMP_STORAGE":
        return default
    values: list[str] = []

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            for nested in value.values():
                collect(nested)
        elif isinstance(value, (list, tuple)):
            for nested in value:
                collect(nested)
        elif isinstance(value, (str, int, float)):
            values.append(str(value))

    collect(raw)
    combined = " ".join(values)
    required = re.search(r"required=(\d+)", combined)
    budget = re.search(r"budget=(\d+)", combined)
    required_gib = (int(required.group(1)) / 1024**3) if required else None
    budget_gib = (int(budget.group(1)) / 1024**3) if budget else None
    if "TEMP_TASK_BUDGET_TOO_LOW" in combined.upper() and required_gib is not None and budget_gib is not None:
        return (
            f"任务预计需要约 {required_gib:.2f} GiB 临时工作空间，当前任务上限为 "
            f"{budget_gib:.2f} GiB；任务尚未开始计算，数据未损坏。"
        )
    if "HOST_TEMP_STORAGE_INSUFFICIENT" in combined.upper():
        return "临时磁盘可用空间不足，任务尚未开始计算，数据未损坏；请检查主机临时盘保留空间。"
    return default


def _external_task_id(raw: Any) -> str | None:
    value = _first(raw, ("task_id", "taskId"))
    return str(value) if value not in (None, "") else None


def _status(raw: Any) -> str:
    envelope = _v1_envelope(raw)
    if envelope is not None:
        value = str(envelope.get("status") or "").upper()
        return {
            "PENDING": "queued", "QUEUED": "queued", "RUNNING": "running",
            "SUCCEEDED": "success", "FAILED": "failed", "CANCELLED": "cancelled",
        }.get(value, "queued")
    value = str(_first(raw, ("normalized_status", "status", "state")) or "").lower()
    if value in {"success", "succeeded", "done", "finished", "complete", "completed"}:
        return "success"
    if value in {"failed", "fail", "error"}:
        return "failed"
    if value in {"running", "processing", "started"}:
        return "running"
    if value in {"cancelled", "canceled"}:
        return "cancelled"
    return "queued"


def _artifact_type(name: str, context: str = "") -> tuple[str, str, str]:
    lower = name.lower()
    context_lower = context.lower()
    suffix = Path(lower.split("?", 1)[0]).suffix
    machine = any(token in context_lower for token in ("dji", "machine", "execution")) or any(
        token in lower for token in ("_dji.", "_dji_", "prescription_machine", "dji_prescription")
    )
    if machine and any(token in lower for token in ("download-pack", "prescription_machine", "dji_prescription")):
        return "dji_prescription_package", "application/zip", "machine_delivery_bundle"
    if "download-zip" in lower or "download_zip" in lower:
        return "result_zip", "application/zip", "result_bundle"
    if suffix in {".tif", ".tiff"}:
        if machine:
            return "machine_prescription_geotiff", "image/tiff", "machine_execution"
        if any(token in lower for token in ("n_req", "nitrogen", "requirement")):
            return "nitrogen_requirement_geotiff", "image/tiff", "analysis_nitrogen_requirement"
        if any(token in context_lower for token in ("preview", "render")):
            return "preview_geotiff", "image/tiff", "visual_preview"
        return "prescription_geotiff", "image/tiff", "analysis_prescription"
    if suffix == ".tfw":
        return "machine_world_file", "text/plain", "machine_georeference"
    if suffix == ".prj":
        return "machine_projection_file", "text/plain", "machine_georeference"
    if suffix == ".png":
        return "preview_png", "image/png", "visual_preview"
    if suffix == ".pdf":
        return "report_pdf", "application/pdf", "human_readable_report"
    if suffix == ".zip":
        if machine or any(token in context_lower for token in ("package", "delivery_bundle")):
            return "dji_prescription_package", "application/zip", "machine_delivery_bundle"
        return "result_zip", "application/zip", "result_bundle"
    if suffix in {".json", ".geojson"}:
        return "metadata", "application/geo+json" if suffix == ".geojson" else "application/json", "metadata"
    return "artifact", "application/octet-stream", "unspecified"


def _collect_artifacts(raw: Any, *, artifact_base_path: str | None = None) -> list[dict[str, Any]]:
    canonical = _v1_artifacts(raw)
    if canonical is not None:
        return canonical
    values: list[tuple[str, str]] = []

    def visit(value: Any, key: str = "", inherited_role: str = "") -> None:
        if isinstance(value, dict):
            role = str(value.get("role") or inherited_role or "")
            for child_key, child in value.items():
                visit(child, child_key, role)
        elif isinstance(value, list):
            for child in value:
                visit(child, key, inherited_role)
        elif isinstance(value, str):
            path_like = any(value.lower().split("?", 1)[0].endswith(ext) for ext in (
                ".tif", ".tiff", ".tfw", ".prj", ".png", ".pdf", ".zip", ".json", ".geojson"
            ))
            if path_like or "download" in key.lower():
                candidate = (value, "|".join(item for item in (key, inherited_role) if item))
                if candidate not in values:
                    values.append(candidate)

    visit(raw)
    for value, context in list(values):
        is_local_machine_tif = (
            len(value) >= 3
            and value[1] == ":"
            and value[2] in {"\\", "/"}
            and value.lower().endswith((".tif", ".tiff"))
            and any(token in f"{value}|{context}".lower() for token in ("dji", "machine", "execution"))
        )
        if is_local_machine_tif:
            for suffix in (".tfw", ".prj"):
                sidecar = str(Path(value).with_suffix(suffix))
                if Path(sidecar).is_file() and (sidecar, "machine_sidecar") not in values:
                    values.append((sidecar, "machine_sidecar"))
    stats = _first(raw, ("stats", "statistics"))
    stats = stats if isinstance(stats, dict) else {}
    semantics = _first(raw, ("prescription_semantics",))
    semantics = semantics if isinstance(semantics, dict) else {}
    machine_contract = _first(raw, ("dji_machine_tiff", "final_machine_tiff"))
    machine_contract = machine_contract if isinstance(machine_contract, dict) else {}
    machine_unit = machine_contract.get("unit") or stats.get("prescription_unit") or semantics.get("prescription_unit")
    machine_rate_semantics = (
        machine_contract.get("rate_semantics") or stats.get("rate_semantics") or semantics.get("rate_semantics")
    )
    machine_crs = machine_contract.get("crs")
    machine_nodata = machine_contract.get("nodata", stats.get("machine_tiff_nodata"))
    dji_layout = stats.get("dji_package_layout") or semantics.get("dji_package_layout")
    artifacts: list[dict[str, Any]] = []
    artifact_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for value, context in values:
        if artifact_base_path and (value.startswith('artifact:') or re.fullmatch(r'[\w.-]+\.(?:tif|tiff|tfw|prj|png|pdf|zip|json|geojson)', value, re.IGNORECASE)):
            # Native RGB public responses expose opaque artifact names plus a
            # promoted storage id. Translate only explicit safe basenames through
            # the provider's existing relative download route, never local paths.
            name = value.removeprefix('artifact:')
            if re.fullmatch(r'[\w.-]+', name) and name not in {'.', '..'}:
                value = artifact_base_path + name
        # Service-local filesystem paths are useful only inside the provider.
        # They may supply a checksum, but are never exposed as a reference.
        local_path = (len(value) >= 3 and value[1] == ":" and value[2] in {"\\", "/"}) or value.startswith("\\\\")
        reference = None if local_path else value
        parsed = urlparse(value)
        if not local_path and parsed.scheme in {"http", "https"} and (
            (parsed.hostname or "").lower() in {"localhost", "127.0.0.1", "0.0.0.0"}
            or (parsed.hostname or "").startswith("10.")
            or (parsed.hostname or "").startswith("192.168.")
        ):
            reference = parsed.path or None
            if reference and parsed.query:
                reference = f"{reference}?{parsed.query}"
        kind, media_type, artifact_role = _artifact_type(value, context)
        file_name = Path(value.split("?", 1)[0].rstrip("/")).name or kind
        dedupe_key = (kind, file_name)
        checksum = None
        size_bytes = None
        if local_path and artifact_role.startswith("machine"):
            try:
                source_path = Path(value)
                if source_path.is_file():
                    size_bytes = source_path.stat().st_size
                    digest = hashlib.sha256()
                    with source_path.open("rb") as stream:
                        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                            digest.update(chunk)
                    checksum = digest.hexdigest()
            except OSError:
                pass
        artifact = {
            "artifact_type": kind,
            "artifact_role": artifact_role,
            "file_name": file_name,
            "mime_type": media_type,
            "public_download_path": (
                reference
                if isinstance(reference, str)
                and reference.startswith(("/", "api/", "http://", "https://"))
                else None
            ),
            "source_reference": reference,
            "size_bytes": size_bytes,
            "checksum_sha256": checksum,
            "unit": machine_unit if artifact_role.startswith("machine") else None,
            "rate_semantics": machine_rate_semantics if artifact_role.startswith("machine") else None,
            "crs": machine_crs if artifact_role.startswith("machine") else None,
            "nodata": machine_nodata if artifact_role == "machine_execution" else None,
            "dji_package_layout": dji_layout if artifact_role.startswith("machine") else None,
        }
        existing = artifact_by_key.get(dedupe_key)
        if existing is None:
            artifact_by_key[dedupe_key] = artifact
            artifacts.append(artifact)
        else:
            for key, item in artifact.items():
                if existing.get(key) in (None, "") and item not in (None, ""):
                    existing[key] = item
    return artifacts


class BaseAlgorithmAdapter:
    algorithm_key: ClassVar[str]
    native_algorithm_id: ClassVar[str]
    algorithm_version: ClassVar[str] = "0.1.0"
    integration_status: ClassVar[str]
    execution_type: ClassVar[str]
    primary_entrypoint: ClassVar[str]
    secondary_entrypoint: ClassVar[str | None] = None
    enabled_for_real_tasks: ClassVar[bool]
    blocker_code: ClassVar[str | None] = None
    error_map: ClassVar[dict[str, str]] = {}

    @property
    def base_url(self) -> str:
        raise NotImplementedError

    @property
    def configured_enabled(self) -> bool:
        return True

    def validate_request(self, request: dict[str, Any]) -> list[str]:
        return []

    def map_request(self, request: dict[str, Any]) -> dict[str, Any]:
        return normalize_fertilizer_algorithm_inputs(self.algorithm_key, request)

    def dose_control_errors(self, request: dict[str, Any]) -> list[str]:
        try:
            normalize_fertilizer_algorithm_inputs(self.algorithm_key, request)
        except DoseControlContractError as exc:
            return [str(exc)]
        return []

    def _manifest(self) -> dict[str, Any]:
        result = algorithm_client.get_runtime_manifest(self.base_url)
        raw = result.get("raw")
        return _unwrap(raw) if result.get("ok") and isinstance(raw, dict) else {}

    def capture_identity(
        self,
        runtime_manifest: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return capture_runtime_identity(
            algorithm_key=self.algorithm_key,
            native_algorithm_id=self.native_algorithm_id,
            algorithm_version=self.algorithm_version,
            adapter_version=ADAPTER_VERSION,
            runtime_manifest=self._manifest() if runtime_manifest is None else runtime_manifest,
        )

    def runtime_preflight(self) -> tuple[dict[str, Any], AdapterResult | None]:
        manifest = self._manifest()
        if settings.rice_agent_environment != "production":
            return manifest, None
        issue = validate_production_runtime_manifest(
            algorithm_key=self.algorithm_key,
            runtime_manifest=manifest,
            required_source_commit=settings.algorithm_repository_head,
        )
        if issue is None:
            return manifest, None
        return manifest, AdapterResult(
            status="service_unavailable",
            error={
                "code": "service_unavailable",
                "native_code": "ALGORITHM_RUNTIME_IDENTITY_MISMATCH",
                "message": issue,
            },
            runtime_identity=self.capture_identity(manifest),
            entrypoint_used=self.primary_entrypoint,
        )

    def blocked_result(self) -> AdapterResult:
        return AdapterResult(
            status="registered_blocked",
            summary={"blocker_code": self.blocker_code},
            error={
                "code": "registered_blocked",
                "blocker_code": self.blocker_code,
                "message": "algorithm is registered but is not enabled for real tasks",
            },
            runtime_identity=capture_runtime_identity(
                algorithm_key=self.algorithm_key,
                native_algorithm_id=self.native_algorithm_id,
                algorithm_version=self.algorithm_version,
                adapter_version=ADAPTER_VERSION,
            ),
            entrypoint_used=self.primary_entrypoint,
        )

    def validation_result(self, errors: list[str]) -> AdapterResult:
        return AdapterResult(
            status="input_incomplete",
            error={"code": "input_incomplete", "message": "; ".join(errors)},
            entrypoint_used=self.primary_entrypoint,
        )

    def map_client_error(self, client_result: dict[str, Any]) -> AdapterResult:
        raw = client_result.get("raw")
        canonical_error = _v1_error(raw)
        if canonical_error is not None:
            category = str(canonical_error.get("category") or "INTERNAL_ERROR")
            status = {
                "INVALID_INPUT": "input_incomplete",
                "MISSING_REQUIRED_PARAMETER": "input_incomplete",
                "UNSUPPORTED_INPUT": "input_incomplete",
                "CANCELLED": "cancelled",
                "WORKER_UNAVAILABLE": "service_unavailable",
            }.get(category, "failed")
            canonical_error["code"] = status
            return AdapterResult(
                status=status,
                raw_response=raw if isinstance(raw, dict) else None,
                error=canonical_error,
                entrypoint_used=self.primary_entrypoint,
                tool_contract_version="1",
            )
        code = _native_code(raw if raw is not None else client_result.get("message"))
        if code in RESOURCE_FAILURE_MESSAGES:
            status = "failed"
        elif (
            client_result.get("error_type") in {"timeout", "service_unavailable", "not_configured"}
            or client_result.get("status_code") in {502, 503, 504}
        ):
            status = "service_unavailable"
        elif client_result.get("status_code") == 422:
            status = "input_incomplete"
        else:
            status = self.error_map.get(str(code), "failed")
        return AdapterResult(
            status=status,
            raw_response=raw if isinstance(raw, dict) else None,
            error={
                "code": status,
                "native_code": code,
                "message": (
                    _resource_failure_message(raw, code)
                    if code in RESOURCE_FAILURE_MESSAGES
                    else _safe_message(raw, client_result.get("message") or "algorithm request failed")
                ),
                "technical_error": client_result.get("error_type"),
            },
            entrypoint_used=self.primary_entrypoint,
        )

    def map_success(self, raw: dict[str, Any], *, external_task_id: str | None = None) -> AdapterResult:
        envelope = _v1_envelope(raw)
        data = _unwrap(raw)
        summary = (
            envelope.get("summary") if isinstance(envelope, dict) and isinstance(envelope.get("summary"), dict)
            else data.get("summary") if isinstance(data.get("summary"), dict) else {}
        )
        warnings = envelope.get("warnings") if isinstance(envelope, dict) else _first(raw, ("warnings", "quality_warnings"))
        return AdapterResult(
            status="success",
            raw_response=raw,
            summary=summary,
            metrics=(envelope.get("metrics") if isinstance(envelope, dict) and isinstance(envelope.get("metrics"), dict) else data.get("statistics") if isinstance(data.get("statistics"), dict) else {}),
            confidence=_first(raw, ("confidence", "confidence_level")),
            warnings=_v1_warnings(warnings),
            artifacts=_collect_artifacts(raw),
            external_task_id=external_task_id,
            entrypoint_used=self.primary_entrypoint,
            tool_contract_version="1" if envelope is not None else None,
            provenance=dict(envelope.get("provenance") or {}) if isinstance(envelope, dict) else {},
            scientific_context=dict(envelope.get("scientific_context") or {}) if isinstance(envelope, dict) else {},
        )

    def cancel(self, external_task_id: str) -> AdapterResult:
        manifest = self._manifest()
        execution = manifest.get("execution") if isinstance(manifest.get("execution"), dict) else {}
        routes = execution.get("canonical_routes") if isinstance(execution.get("canonical_routes"), dict) else {}
        route = routes.get("cancel") or execution.get("legacy_routes", {}).get("cancel")
        if not route:
            return AdapterResult(
                status="failed",
                external_task_id=external_task_id,
                error={"code": "unsupported_input", "category": "UNSUPPORTED_INPUT", "message": "algorithm does not declare cancel support", "retryable": False},
            )
        method, path = str(route).split(" ", 1)
        response = algorithm_client.request_json(method, self.base_url, path.format(task_id=external_task_id))
        if not response.get("ok"):
            mapped = self.map_client_error(response)
        else:
            raw = response.get("raw") if isinstance(response.get("raw"), dict) else {}
            data = _unwrap(raw)
            terminal_cancel = bool(data.get("cancelled")) or _status(raw) == "cancelled"
            mapped = AdapterResult(
                status="cancelled" if terminal_cancel else "running",
                raw_response=raw,
                external_task_id=external_task_id,
                summary={"cancel_requested": bool(data.get("cancel_requested", True))},
                tool_contract_version=str(manifest.get("tool_contract_version") or "") or None,
            )
        mapped.entrypoint_used = str(route)
        return mapped

    def execute(self, request: dict[str, Any], *, execution_mode: str = "real") -> AdapterResult:
        if execution_mode != "real":
            raise ValueError("formal adapter execution requires execution_mode=real")
        if not self.enabled_for_real_tasks or not self.configured_enabled:
            return self.blocked_result() if self.blocker_code else AdapterResult(
                status="service_unavailable",
                error={"code": "service_unavailable", "message": "algorithm service is disabled"},
            )
        errors = self.validate_request(request)
        if errors:
            return self.validation_result(errors)
        runtime_manifest, preflight_error = self.runtime_preflight()
        if preflight_error is not None:
            return preflight_error
        result = self._execute(self.map_request(request))
        if not result.get("ok"):
            mapped = self.map_client_error(result)
        else:
            raw = result.get("raw")
            raw_dict = raw if isinstance(raw, dict) else {"raw": raw}
            native_code = _native_code(raw_dict)
            if native_code in self.error_map and native_code not in {"200", "0"}:
                mapped = self.map_client_error({**result, "ok": False})
            else:
                mapped = self.map_success(raw_dict)
        mapped.runtime_identity = self.capture_identity(runtime_manifest)
        return mapped

    def submit(self, request: dict[str, Any], *, execution_mode: str = "real") -> AdapterResult:
        return self.execute(request, execution_mode=execution_mode)

    def poll(self, external_task_id: str) -> AdapterResult:
        raise NotImplementedError

    def _execute(self, request: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class CultivationAdapter(BaseAlgorithmAdapter):
    def _request(self, *args, **kwargs):
        from app.services.weather_credentials import redact
        return redact(algorithm_client.request_json(*args, **kwargs))

    algorithm_key = "cultivation"
    native_algorithm_id = "cultivation_algorithm"
    integration_status = "ACTIVE"
    execution_type = "asynchronous"
    primary_entrypoint = "POST /api/full-plan/pdf/save"
    secondary_entrypoint = "GET /api/progress/{task_id}"
    enabled_for_real_tasks = True
    blocker_code = None
    error_map = {
        "PARAM_INVALID": "input_incomplete",
        "missing_required_fields": "input_incomplete",
        "WEATHER_ERROR": "external_dependency_unavailable",
        "FAILED": "failed",
    }

    @property
    def base_url(self) -> str:
        return settings.cultivation_algorithm_base_url

    @property
    def configured_enabled(self) -> bool:
        return settings.cultivation_algorithm_enabled

    def validate_request(self, request: dict[str, Any]) -> list[str]:
        required = ("location", "plantingVariety", "targetYield", "actualSowingDate", "varietyParams")
        errors = [f"missing {name}" for name in required if request.get(name) in (None, "", {})]
        variety = request.get("varietyParams")
        from app.services.rice_variety_service import structured_variety_parameters_are_approved

        if not structured_variety_parameters_are_approved(request):
            errors.append("unapproved structured variety parameters cannot enter cultivation algorithm")
        if isinstance(variety, dict):
            for key in ("SP", "GR", "ER", "GW"):
                if variety.get(key) in (None, ""):
                    errors.append(f"missing varietyParams.{key}")
        return errors

    def _execute(self, request: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", self.base_url, "/api/full-plan/pdf/save", request)

    def submit(self, request: dict[str, Any], *, execution_mode: str = "real") -> AdapterResult:
        if execution_mode != "real":
            raise ValueError("formal adapter execution requires execution_mode=real")
        if not self.configured_enabled:
            return AdapterResult(
                status="service_unavailable",
                error={"code": "service_unavailable", "message": "cultivation algorithm service is disabled"},
                entrypoint_used=self.primary_entrypoint,
            )
        errors = self.validate_request(request)
        if errors:
            return self.validation_result(errors)
        runtime_manifest, preflight_error = self.runtime_preflight()
        if preflight_error is not None:
            return preflight_error
        result = self._execute(self.map_request(request))
        if not result.get("ok"):
            mapped = self.map_client_error(result)
        else:
            raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
            task_id = _external_task_id(raw)
            if not task_id:
                mapped = AdapterResult(
                    status="failed",
                    raw_response=raw,
                    error={"code": "failed", "message": "cultivation service did not return task_id"},
                    entrypoint_used=self.primary_entrypoint,
                )
            else:
                mapped = AdapterResult(
                    status="queued",
                    raw_response=raw,
                    external_task_id=task_id,
                    entrypoint_used=self.primary_entrypoint,
                )
        mapped.runtime_identity = self.capture_identity(runtime_manifest)
        return mapped

    def poll(self, external_task_id: str) -> AdapterResult:
        result = self._request("GET", self.base_url, f"/api/progress/{external_task_id}")
        return self._map_poll(result, external_task_id)

    def _map_poll(self, result: dict[str, Any], external_task_id: str) -> AdapterResult:
        if not result.get("ok"):
            return self.map_client_error(result)
        raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
        status = _status(raw)
        if status == "success":
            data = _unwrap(raw)
            report_id = data.get("report_id")
            if not report_id:
                return AdapterResult(
                    status="failed",
                    raw_response=raw,
                    external_task_id=external_task_id,
                    error={"code": "failed", "message": "successful cultivation task omitted report_id"},
                )
            downloaded = self._request(
                "GET", self.base_url, f"/api/download/json/{report_id}"
            )
            if not downloaded.get("ok"):
                mapped = self.map_client_error(downloaded)
                mapped.external_task_id = external_task_id
                return mapped
            result_raw = downloaded.get("raw") if isinstance(downloaded.get("raw"), dict) else {}
            plan = result_raw.get("plan") if isinstance(result_raw.get("plan"), dict) else result_raw
            summary = plan.get("summary") if isinstance(plan.get("summary"), dict) else {}
            warnings = plan.get("warnings") if isinstance(plan.get("warnings"), list) else []
            artifacts = [
                {
                    "artifact_type": "result_json",
                    "file_name": "result.json",
                    "mime_type": "application/json",
                    "public_download_path": f"/api/download/json/{report_id}",
                    "source_reference": f"/api/download/json/{report_id}",
                    "size_bytes": None,
                    "checksum_sha256": None,
                },
                {
                    "artifact_type": "report_pdf",
                    "file_name": "result_plan.pdf",
                    "mime_type": "application/pdf",
                    "public_download_path": f"/api/download/pdf/{report_id}",
                    "source_reference": f"/api/download/pdf/{report_id}",
                    "size_bytes": None,
                    "checksum_sha256": None,
                },
            ]
            return AdapterResult(
                status="success",
                raw_response={"progress": raw, "result": result_raw},
                summary=summary,
                metrics={
                    "environment": plan.get("environment_metrics") or {},
                    "diagnostics": plan.get("diagnostics") or {},
                },
                warnings=[str(item) for item in warnings],
                artifacts=artifacts,
                external_task_id=external_task_id,
                entrypoint_used=self.primary_entrypoint,
            )
        if status == "failed":
            data = _unwrap(raw)
            native_code = str(data.get("error_code") or "FAILED")
            mapped_status = self.error_map.get(native_code, "failed")
            return AdapterResult(
                status=mapped_status,
                raw_response=raw,
                external_task_id=external_task_id,
                error={
                    "code": mapped_status,
                    "native_code": native_code,
                    "message": str(data.get("error") or data.get("message") or "cultivation task failed")[:1000],
                },
            )
        return AdapterResult(status=status, raw_response=raw, external_task_id=external_task_id)


class PhenologyAdapter(BaseAlgorithmAdapter):
    algorithm_key = "phenology"
    native_algorithm_id = "rice-phenology"
    integration_status = "ACTIVE"
    execution_type = "asynchronous"
    primary_entrypoint = "POST /api/predict"
    enabled_for_real_tasks = True

    def runtime_preflight(self):
        from app.services import phenology_parameter_authority_service as authority
        manifest = self._manifest()
        try:
            repository = Path(settings.algorithm_runtime_repository_path).resolve()
            expected = authority.recover(repository)['authority']
            entrypoint = repository / 'rice_phenology_algorithm/main.py'
            if (manifest.get('source_commit') != expected['source_version']
                    or manifest.get('source_worktree_dirty') is not False
                    or manifest.get('entrypoint_sha256') != hashlib.sha256(entrypoint.read_bytes()).hexdigest()
                    or Path(manifest.get('process_cwd') or '').resolve() != entrypoint.parent):
                raise ValueError('PHENOLOGY_RUNTIME_SOURCE_IDENTITY_MISMATCH')
        except (ValueError, OSError) as exc:
            return manifest, AdapterResult(status='service_unavailable', error={
                'code': 'PHENOLOGY_RUNTIME_SOURCE_IDENTITY_MISMATCH', 'message': str(exc)},
                runtime_identity=self.capture_identity(manifest))
        return manifest, None

    @property
    def base_url(self) -> str:
        return settings.phenology_algorithm_base_url or settings.rice_phenology_base_url

    @property
    def configured_enabled(self) -> bool:
        return settings.phenology_algorithm_enabled

    def validate_request(self, request: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        weather = request.get("weather")
        dates = request.get("dates")
        params = request.get("variety_params")
        if not isinstance(weather, dict):
            errors.append("missing weather")
        if not isinstance(dates, dict) or not dates.get("sowing_date"):
            errors.append("missing dates.sowing_date")
        values = params.get("params") if isinstance(params, dict) else None
        if not isinstance(values, list) or len(values) != 11:
            errors.append("variety_params.params must contain 11 values")
        if isinstance(weather, dict):
            lengths = [len(weather.get(key, [])) for key in ("dates", "tmax", "tmin")]
            if not lengths[0] or len(set(lengths)) != 1:
                errors.append("weather dates/tmax/tmin arrays must be non-empty and equal length")
        return errors

    def _execute(self, request: dict[str, Any]) -> dict[str, Any]:
        return algorithm_client.request_json("POST", self.base_url, "/api/predict", request)

    def submit(self, request: dict[str, Any], *, execution_mode: str = "real") -> AdapterResult:
        if execution_mode != "real":
            raise ValueError("formal adapter execution requires execution_mode=real")
        if not self.configured_enabled:
            return AdapterResult(status="service_unavailable", error={"code": "service_unavailable", "message": "phenology algorithm service is disabled"})
        errors = self.validate_request(request)
        if errors:
            return self.validation_result(errors)
        runtime_manifest, preflight_error = self.runtime_preflight()
        if preflight_error is not None:
            return preflight_error
        execution = runtime_manifest.get("execution") if isinstance(runtime_manifest.get("execution"), dict) else {}
        routes = execution.get("canonical_routes") if isinstance(execution.get("canonical_routes"), dict) else {}
        submit_route = routes.get("submit")
        if not submit_route:
            return AdapterResult(status='service_unavailable', error={
                'code':'PHENOLOGY_ASYNC_ROUTE_REQUIRED',
                'message':'native async task route is required by the professional workflow'},
                runtime_identity=self.capture_identity(runtime_manifest))
        method, path = str(submit_route).split(" ", 1)
        result = algorithm_client.request_json(method, self.base_url, path, self.map_request(request))
        if not result.get("ok"):
            mapped = self.map_client_error(result)
        else:
            raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
            task_id = _external_task_id(raw)
            mapped = (
                AdapterResult(status="queued", raw_response=raw, external_task_id=task_id)
                if task_id else AdapterResult(status="failed", raw_response=raw, error={"code": "failed", "message": "phenology V1 service omitted task_id"})
            )
        mapped.runtime_identity = self.capture_identity(runtime_manifest)
        mapped.entrypoint_used = str(submit_route)
        mapped.tool_contract_version = str(runtime_manifest.get("tool_contract_version") or "") or None
        return mapped

    def poll(self, external_task_id: str) -> AdapterResult:
        result = algorithm_client.request_json("GET", self.base_url, f"/api/tasks/{external_task_id}")
        if not result.get("ok"):
            mapped = self.map_client_error(result)
            mapped.external_task_id = external_task_id
            return mapped
        raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
        status = _status(raw)
        if status == "success":
            result_response = algorithm_client.request_json("GET", self.base_url, f"/api/tasks/{external_task_id}/result")
            if not result_response.get("ok"):
                mapped = self.map_client_error(result_response)
            else:
                mapped = self.map_success(result_response.get("raw") or {}, external_task_id=external_task_id)
        elif status == "failed":
            mapped = self.map_client_error({**result, "ok": False})
        else:
            mapped = AdapterResult(status=status, raw_response=raw, external_task_id=external_task_id)
        mapped.entrypoint_used = "GET /api/tasks/{task_id}"
        return mapped

    def map_success(self, raw: dict[str, Any], *, external_task_id: str | None = None) -> AdapterResult:
        envelope = _v1_envelope(raw)
        data = _unwrap(raw)
        warnings = (
            envelope.get("warnings")
            if isinstance(envelope, dict) and isinstance(envelope.get("warnings"), list)
            else data.get("warnings") if isinstance(data.get("warnings"), list) else []
        )
        return AdapterResult(
            status="success",
            external_task_id=external_task_id,
            raw_response=raw,
            summary={"phenology_dates": data.get("phenology_dates", {}), "semantic_type": "prediction"},
            metrics={"elapsed_ms": data.get("elapsed_ms")},
            confidence=None,
            warnings=_v1_warnings(warnings),
            artifacts=_collect_artifacts(raw),
            entrypoint_used=self.primary_entrypoint,
            tool_contract_version="1" if envelope is not None else None,
            provenance=dict(envelope.get("provenance") or {}) if isinstance(envelope, dict) else {},
            scientific_context=dict(envelope.get("scientific_context") or {}) if isinstance(envelope, dict) else {},
        )


class _AsyncPrescriptionAdapter(BaseAlgorithmAdapter):
    secondary_entrypoint = "GET /api/progress/{task_id}"

    def _execute(self, request: dict[str, Any]) -> dict[str, Any]:
        return algorithm_client.post_multipart(self.base_url, "/api/start-prescription", request)

    def submit(self, request: dict[str, Any], *, execution_mode: str = "real") -> AdapterResult:
        if execution_mode != "real":
            raise ValueError("formal adapter execution requires execution_mode=real")
        if not self.enabled_for_real_tasks or not self.configured_enabled:
            return self.blocked_result() if self.blocker_code else AdapterResult(
                status="service_unavailable",
                error={"code": "service_unavailable", "message": "algorithm service is disabled"},
            )
        errors = self.validate_request(request)
        if errors:
            return self.validation_result(errors)
        runtime_manifest, preflight_error = self.runtime_preflight()
        if preflight_error is not None:
            return preflight_error
        result = self._execute(self.map_request(request))
        if not result.get("ok"):
            mapped = self.map_client_error(result)
        else:
            raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
            native_code = _native_code(raw)
            external_task_id = _external_task_id(raw)
            if native_code in self.error_map and native_code not in {"200", "0"}:
                mapped = self.map_client_error({**result, "ok": False})
            elif not external_task_id:
                mapped = AdapterResult(
                    status="failed",
                    raw_response=raw,
                    error={"code": "failed", "message": "algorithm did not return a task_id"},
                )
            else:
                mapped = AdapterResult(
                    status="queued",
                    raw_response=raw,
                    external_task_id=external_task_id,
                    entrypoint_used=self.primary_entrypoint,
                )
        mapped.runtime_identity = self.capture_identity(runtime_manifest)
        return mapped

    def poll(self, external_task_id: str) -> AdapterResult:
        result = algorithm_client.request_json("GET", self.base_url, f"/api/progress/{external_task_id}")
        if not result.get("ok"):
            mapped = self.map_client_error(result)
            mapped.external_task_id = external_task_id
            return mapped
        raw = result.get("raw") if isinstance(result.get("raw"), dict) else {}
        status = _status(raw)
        if status == "success":
            mapped = self.map_success(raw, external_task_id=external_task_id)
        elif status == "failed":
            data = _unwrap(raw)
            native_message = str(data.get("error") or data.get("message") or "")
            corrupt_raster = "not recognized as a supported file format" in native_message.lower()
            code = "IMAGE_DATA_INVALID" if corrupt_raster else _native_code(raw)
            mapped_status = self.error_map.get(str(code), "failed")
            public_message = (
                "uploaded image is corrupt or not a supported raster file"
                if corrupt_raster
                else RESOURCE_FAILURE_MESSAGES.get(
                    str(code),
                    _safe_message(data, "algorithm task failed"),
                )
            )
            mapped = AdapterResult(
                status=mapped_status,
                raw_response=raw,
                external_task_id=external_task_id,
                error={"code": mapped_status, "native_code": code, "message": public_message},
            )
        else:
            mapped = AdapterResult(status=status, raw_response=raw, external_task_id=external_task_id)
        mapped.entrypoint_used = self.primary_entrypoint
        return mapped


class RgbFertilizationAdapter(_AsyncPrescriptionAdapter):
    algorithm_key = "rgb_fertilization"
    native_algorithm_id = "rgb_fertilizer"
    integration_status = "ACTIVE"
    execution_type = "asynchronous"
    primary_entrypoint = "POST /api/start-prescription"
    enabled_for_real_tasks = True
    blocker_code = None
    error_map = {
        **RESOURCE_FAILURE_STATUS,
        "PARAM_INVALID": "input_incomplete",
        "IMAGE_DATA_INVALID": "invalid_file",
        "INVALID_GEOMETRY": "invalid_geometry",
        "AOI_OUTSIDE_RASTER": "invalid_geometry",
        "INTERNAL_ERROR": "failed",
    }

    @property
    def base_url(self) -> str:
        return settings.rgb_algorithm_base_url or settings.rgb_fertilizer_base_url

    @property
    def configured_enabled(self) -> bool:
        return settings.rgb_algorithm_enabled

    def validate_request(self, request: dict[str, Any]) -> list[str]:
        files = request.get("_upload_files")
        errors = self.dose_control_errors(request)
        if not (isinstance(files, dict) and files.get("image")):
            errors.append("input asset image is required")
        metadata = request.get("_asset_metadata")
        if not isinstance(metadata, dict):
            errors.append("traceable RGB asset metadata is required")
            return errors
        if metadata.get("asset_type") != "UAV_RGB_ORTHOMOSAIC":
            errors.append("asset_type must be UAV_RGB_ORTHOMOSAIC")
        provenance_status = str(metadata.get("provenance_status") or "UNRESOLVED").upper()
        modality_confirmed = metadata.get("modality_confirmed") is True
        if provenance_status == "PARTIALLY_CONFIRMED" and not modality_confirmed:
            errors.append("partially confirmed RGB provenance requires modality_confirmed=true")
        elif provenance_status not in {"CONFIRMED", "PARTIALLY_CONFIRMED"}:
            errors.append("RGB asset modality provenance must be CONFIRMED or PARTIALLY_CONFIRMED")
        if metadata.get("modality_confirmed") is False:
            errors.append("RGB modality is not confirmed")
        if metadata.get("multispectral_composite") is not False:
            errors.append("multispectral composites are not eligible for RGB")
        return errors

    def map_success(self, raw: dict[str, Any], *, external_task_id: str | None = None) -> AdapterResult:
        result = super().map_success(raw, external_task_id=external_task_id)
        canonical = _v1_envelope(raw) is not None
        canonical_warnings = list(result.warnings)
        data = _unwrap(raw)
        final = data.get("result") if isinstance(data.get("result"), dict) else data
        stats = final.get("stats") if isinstance(final.get("stats"), dict) else {}
        algorithm_reported_area = stats.get("algorithm_reported_area_ha")
        if algorithm_reported_area is None:
            algorithm_reported_area = stats.get("total_area_ha")
        if algorithm_reported_area is None:
            algorithm_reported_area = stats.get("field_total_area_ha")
        average_rate_kg_per_mu = stats.get("average_rate_kg_per_mu")
        average_rate_kg_per_ha = stats.get("prescription_mean")
        if average_rate_kg_per_ha is None:
            average_rate_kg_per_ha = stats.get("mean_f")
        result.summary = {
            "prescription_summary": final.get("prescription_summary") or stats.get("prescription_summary"),
            "fertilization_levels": stats.get("level_rates") or final.get("levels"),
            "average_rate": average_rate_kg_per_mu,
            "average_rate_kg_per_mu": average_rate_kg_per_mu,
            "average_rate_kg_per_ha": average_rate_kg_per_ha,
            "rate_basis": stats.get("rate_basis") or "UNKNOWN",
            "nutrient_or_product": stats.get("nutrient_or_product") or "UNKNOWN",
            "unit": "kg/mu" if average_rate_kg_per_mu is not None else "UNKNOWN",
            "conversion_source": stats.get("conversion_source") or "UNKNOWN",
            "area": algorithm_reported_area,
            "raster_footprint_area_ha": stats.get("raster_footprint_area_ha"),
            "valid_pixel_area_ha": stats.get("valid_pixel_area_ha") or stats.get("raster_valid_pixel_area_ha"),
            "requested_aoi_area_ha": stats.get("requested_aoi_area_ha"),
            "processed_area_ha": stats.get("processed_area_ha") or stats.get("processed_valid_area_ha"),
            "prescription_area_ha": stats.get("prescription_area_ha") or stats.get("prescription_output_area_ha"),
            "algorithm_reported_area_ha": algorithm_reported_area,
            "area_definition": stats.get("area_definition") or "UNRESOLVED",
            "area_consistency_status": stats.get("area_consistency_status") or "REVIEW_REQUIRED",
            "dose_control_mode": stats.get("dose_control_mode") or "AUTO",
            "requested_min_rate_kg_per_mu": stats.get("requested_min_rate_kg_per_mu"),
            "requested_max_rate_kg_per_mu": stats.get("requested_max_rate_kg_per_mu"),
            "actual_min_rate_kg_per_mu": _first(stats, ("actual_min_rate_kg_per_mu", "min_rate_kg_per_mu")),
            "actual_mean_rate_kg_per_mu": _first(stats, ("actual_mean_rate_kg_per_mu", "average_rate_kg_per_mu")),
            "actual_max_rate_kg_per_mu": _first(stats, ("actual_max_rate_kg_per_mu", "max_rate_kg_per_mu")),
            "zone_map_preserved": stats.get("zone_map_preserved"),
            "spatial_order_preserved": stats.get("spatial_order_preserved"),
        }
        result.metrics = stats
        result.confidence = stats.get("scientific_validation_status") or "LIMITED"
        warnings = []
        if result.summary["area_consistency_status"] in {"REVIEW_REQUIRED", "CALCULATION_ERROR"}:
            warnings.append(f"area_consistency_status:{result.summary['area_consistency_status']}")
        if result.confidence == "LIMITED":
            warnings.append("scientific_validation_status:LIMITED")
        result.warnings = list(dict.fromkeys([*canonical_warnings, *warnings]))
        if not canonical:
            download = final.get('download') if isinstance(final.get('download'), dict) else {}
            storage_id = download.get('task_basename')
            artifact_base = None
            if download.get('download_ready') is True and isinstance(storage_id, str) and re.fullmatch(r'[\w.-]+', storage_id) and storage_id not in {'.', '..'}:
                artifact_base = f'/download/resources/output/{storage_id}/'
            result.artifacts = _collect_artifacts(final, artifact_base_path=artifact_base)
        return result


class MultispectralFertilizationAdapter(_AsyncPrescriptionAdapter):
    algorithm_key = "multispectral_fertilization"
    native_algorithm_id = "uav_multispectral_fertilizer"
    integration_status = "ACTIVE"
    execution_type = "asynchronous"
    primary_entrypoint = "POST /api/start-prescription"
    enabled_for_real_tasks = True
    error_map = {
        **RESOURCE_FAILURE_STATUS,
        "PARAM_INVALID": "input_incomplete",
        "FORBIDDEN": "invalid_file",
        "NOT_FOUND": "invalid_file",
        "INVALID_GEOMETRY": "invalid_geometry",
        "AOI_OUTSIDE_RASTER": "invalid_geometry",
        "missing_band": "missing_band",
        "poor_image_quality": "poor_image_quality",
    }

    @property
    def base_url(self) -> str:
        return settings.multispectral_algorithm_base_url or settings.uav_multispectral_base_url

    @property
    def configured_enabled(self) -> bool:
        return settings.multispectral_algorithm_enabled

    def validate_request(self, request: dict[str, Any]) -> list[str]:
        files = request.get("_upload_files")
        errors = self.dose_control_errors(request)
        if not (isinstance(files, dict) and files.get("image")):
            errors.append("input multispectral asset is required")
        metadata = request.get("_asset_metadata")
        if not isinstance(metadata, dict):
            errors.append("traceable multispectral asset metadata is required")
            return errors
        status = str(metadata.get("band_mapping_status") or "").strip().upper()
        if status == "UNRESOLVED":
            errors.append("multispectral band mapping is unresolved")
            return errors
        band_info = metadata.get("band_info")
        values: list[str] = []
        if isinstance(band_info, dict):
            values = [str(item).strip().lower() for item in [*band_info.keys(), *band_info.values()]]
        elif isinstance(band_info, (list, tuple)):
            values = [str(item).strip().lower() for item in band_info]
        bands = set(values)
        required = (
            bands & {"red", "r", "b4"},
            bands & {"green", "g", "b3"},
            bands & {"nir", "b8", "b8a", "near_infrared"},
            bands & {"rededge", "red_edge", "re", "b5", "b6", "b7"},
        )
        if not all(required):
            errors.append("verified Red/Green/NIR/Rededge band mapping is required")
        return errors

    def map_success(self, raw: dict[str, Any], *, external_task_id: str | None = None) -> AdapterResult:
        safe_raw = sanitize_unverified_multispectral_diagnostics(raw)
        result = super().map_success(safe_raw, external_task_id=external_task_id)
        canonical = _v1_envelope(safe_raw) is not None
        data = _unwrap(safe_raw)
        final = data.get("result") if isinstance(data.get("result"), dict) else data
        stats = final.get("stats") if isinstance(final.get("stats"), dict) else {}
        dose_control = stats.get("dose_control") if isinstance(stats.get("dose_control"), dict) else {}
        requested_range = (
            dose_control.get("requested")
            if isinstance(dose_control.get("requested"), dict)
            else {}
        )
        actual_execution = (
            dose_control.get("actual_execution")
            if isinstance(dose_control.get("actual_execution"), dict)
            else {}
        )
        machine_execution = (
            dose_control.get("machine_execution")
            if isinstance(dose_control.get("machine_execution"), dict)
            else {}
        )
        dji_export = (
            stats.get("dji_machine_export")
            if isinstance(stats.get("dji_machine_export"), dict)
            else {}
        )
        execution_units = (
            stats.get("execution_units") if isinstance(stats.get("execution_units"), dict) else {}
        )
        average_rate = stats.get("mean_rate_kg_per_mu")
        if average_rate is None:
            average_rate = stats.get("prescription_mean")
        if average_rate is None:
            average_rate = actual_execution.get("mean_kg_per_mu")
        if average_rate is None:
            average_rate = machine_execution.get("mean_kg_mu")
        levels = (
            stats.get("level_rates_kg_per_mu")
            or actual_execution.get("level_rates_kg_per_mu")
            or dji_export.get("level_rates")
            or stats.get("level_rates")
            or final.get("levels")
        )
        unit = stats.get("prescription_unit") or stats.get("unit") or dji_export.get("display_unit")
        if unit is None and execution_units.get("ui") == "kg_product_per_mu":
            unit = "kg/mu"
        result.summary = {
            "prescription_summary": final.get("prescription_summary") or stats.get("prescription_summary"),
            "fertilization_levels": levels,
            "fertilization_levels_kg_per_mu": levels,
            "average_rate": average_rate,
            "average_rate_kg_per_mu": average_rate,
            "rate_basis": stats.get("rate_basis") or "fertilizer_product_mass_per_area",
            "nutrient_or_product": stats.get("nutrient_or_product") or "PRODUCT",
            "rate_semantics": stats.get("rate_semantics") or dji_export.get("rate_semantics") or "fertilizer_product",
            "unit": unit or "UNKNOWN",
            "area": stats.get("total_area_ha") or stats.get("field_total_area_ha"),
            "valid_area_ha": stats.get("effective_crop_area_ha") or stats.get("total_area_ha"),
            "valid_area_mu": stats.get("valid_area_mu"),
            "dji_machine_tiff": stats.get("dji_machine_tiff") or stats.get("final_machine_tiff"),
            "dji_import_mode": stats.get("dji_import_mode") or dji_export.get("dji_import_mode"),
            "dose_control_mode": stats.get("dose_control_mode") or dose_control.get("mode") or "AUTO",
            "requested_min_rate_kg_per_mu": stats.get("requested_min_rate_kg_per_mu")
            if stats.get("requested_min_rate_kg_per_mu") is not None
            else _first(requested_range, ("min_rate_kg_per_mu", "min_kg_mu")),
            "requested_max_rate_kg_per_mu": stats.get("requested_max_rate_kg_per_mu")
            if stats.get("requested_max_rate_kg_per_mu") is not None
            else _first(requested_range, ("max_rate_kg_per_mu", "max_kg_mu")),
            "actual_min_rate_kg_per_mu": _first({"stats": stats, "execution": actual_execution}, ("actual_min_rate_kg_per_mu", "min_kg_per_mu")),
            "actual_mean_rate_kg_per_mu": _first({"stats": stats}, ("actual_mean_rate_kg_per_mu",)) if stats.get("actual_mean_rate_kg_per_mu") is not None else average_rate,
            "actual_max_rate_kg_per_mu": _first({"stats": stats, "execution": actual_execution}, ("actual_max_rate_kg_per_mu", "max_kg_per_mu")),
            "zone_map_preserved": stats.get("zone_map_preserved", dose_control.get("zone_map_preserved")),
            "spatial_order_preserved": stats.get("spatial_order_preserved", dose_control.get("spatial_order_preserved")),
        }
        result.metrics = stats
        result.confidence = stats.get("confidence") or stats.get("scientific_validation_status")
        if not canonical:
            result.artifacts = _collect_artifacts(final)
        result.warnings = list(dict.fromkeys([*result.warnings, UNVERIFIED_DIAGNOSTIC_LIMITATION]))
        return result


class SatelliteFertilizationAdapter(BaseAlgorithmAdapter):
    algorithm_key = "satellite_fertilization"
    native_algorithm_id = "satellite_fertilizer"
    integration_status = "ACTIVE_LOCAL_UPLOAD"
    execution_type = "synchronous"
    primary_entrypoint = "POST /api/gen-rx-from-upload"
    secondary_entrypoint = "POST /api/gen-rx-from-auto"
    enabled_for_real_tasks = True
    error_map = {
        **RESOURCE_FAILURE_STATUS,
        "PARAM_INVALID": "input_incomplete",
        "AOI_GEOJSON_INVALID": "invalid_geometry",
        "STAC_SCENE_NOT_FOUND": "not_applicable",
        "STAC_TIMEOUT": "external_dependency_unavailable",
        "STAC_AUTH_FAILED": "external_dependency_unavailable",
        "STAC_UPSTREAM_FAILED": "external_dependency_unavailable",
        "STAC_UPSTREAM_ERROR": "external_dependency_unavailable",
        "STAC_NETWORK_ERROR": "external_dependency_unavailable",
        "SATELLITE_DATA_SOURCE_UNAVAILABLE": "external_dependency_unavailable",
        "SATELLITE_ASSET_UNAVAILABLE": "external_dependency_unavailable",
        "SATELLITE_DOWNLOAD_FAILED": "external_dependency_unavailable",
        "SATELLITE_CACHE_INVALID": "external_dependency_unavailable",
        "SATELLITE_INPUT_INVALID": "input_incomplete",
        "SATELLITE_ALGORITHM_FAILED": "failed",
    }

    @property
    def base_url(self) -> str:
        return settings.satellite_algorithm_base_url or settings.satellite_fertilizer_base_url

    @property
    def configured_enabled(self) -> bool:
        return settings.satellite_algorithm_enabled

    def validate_request(self, request: dict[str, Any]) -> list[str]:
        errors = self.dose_control_errors(request)
        source_mode = request.get("source_mode", "uploaded_asset")
        if source_mode == "auto_stac":
            required = ("aoi_geojson", "date_start", "date_end")
            errors.extend(f"missing {key}" for key in required if request.get(key) in (None, "", {}))
            return errors
        files = request.get("_upload_files")
        if not request.get('file_id') and not (isinstance(files, dict) and files.get("file")):
            errors.append("input satellite asset is required")
        return errors

    def _execute(self, request: dict[str, Any]) -> dict[str, Any]:
        if request.get("source_mode", "uploaded_asset") == "auto_stac":
            payload = {
                key: value
                for key, value in request.items()
                if key not in {"_upload_files", "_asset_metadata", "source_mode"}
            }
            return algorithm_client.request_json(
                "POST",
                self.base_url,
                "/api/gen-rx-from-auto",
                payload,
                read_timeout_seconds=settings.satellite_algorithm_read_timeout_seconds,
            )
        payload = dict(request)
        payload.pop("source_mode", None)
        payload.pop("_asset_metadata", None)
        return algorithm_client.post_multipart(
            self.base_url,
            "/api/gen-rx-from-upload",
            payload,
            read_timeout_seconds=settings.satellite_algorithm_read_timeout_seconds,
        )

    def execute(self, request: dict[str, Any], *, execution_mode: str = "real") -> AdapterResult:
        result = super().execute(request, execution_mode=execution_mode)
        source_mode = request.get("source_mode", "uploaded_asset")
        result.source_mode = source_mode
        result.entrypoint_used = self.secondary_entrypoint if source_mode == "auto_stac" else self.primary_entrypoint
        if result.status == "success":
            result.summary["source_mode"] = source_mode
            result.summary["entrypoint_used"] = result.entrypoint_used
        return result

    def map_client_error(self, client_result: dict[str, Any]) -> AdapterResult:
        from app.services.task_lifecycle_service import safe_event_reason
        result = super().map_client_error(client_result)
        # Keep only actionable diagnostics; transport request objects and URLs
        # never enter the task store. A received HTTP failure is definitive.
        result.error = {k: safe_event_reason(v) for k, v in (result.error or {}).items() if k in {'code','native_code','category','message','technical_error'}}
        result.raw_response = {'synchronous_response_confirmed': client_result.get('status_code') is not None,
            'status_code': client_result.get('status_code'), 'error': result.error}
        return result

    def map_success(self, raw: dict[str, Any], *, external_task_id: str | None = None) -> AdapterResult:
        common = super().map_success(raw, external_task_id=external_task_id)
        canonical = _v1_envelope(raw) is not None
        data = _unwrap(raw)
        decision = data.get("mode_decision") if isinstance(data.get("mode_decision"), dict) else {}
        quality = data.get("quality_trace") if isinstance(data.get("quality_trace"), dict) else {}
        stats = data.get("statistics") if isinstance(data.get("statistics"), dict) else {}
        recommendation = data.get("recommendation_summary") if isinstance(data.get("recommendation_summary"), dict) else {}
        semantics = data.get("prescription_semantics") if isinstance(data.get("prescription_semantics"), dict) else {}
        average_rate = recommendation.get("recommended_product_kg_mu")
        if average_rate is None:
            average_rate = _first(stats, ("mean_rate_kg_per_mu", "avg_fertilizer_per_mu"))
        level_rates = [
            item.get("mean_rate_kg_mu")
            for item in (stats.get("zone_stats") or {}).values()
            if isinstance(item, dict) and item.get("mean_rate_kg_mu") is not None
        ] if isinstance(stats.get("zone_stats"), dict) else []
        result = AdapterResult(
            status="success",
            external_task_id=external_task_id,
            raw_response=raw,
            summary={
                "entrypoint_used": self.primary_entrypoint,
                "source_mode": "uploaded_asset",
                "scene_id": data.get("selected_scene_id") or data.get("scene_id") or "UNKNOWN",
                "mode": data.get('mode'),
                "quality_trace": quality,
                "source_provenance": data.get('source_provenance', {}),
                "cloud_quality": quality.get("cloud_quality") or data.get("cloud_quality") or "UNKNOWN",
                "valid_pixel_ratio": quality.get("valid_pixel_ratio") or data.get("valid_pixel_ratio"),
                "qualitative_degradation": data.get("mode") == "qualitative",
                "recommendation_summary": recommendation,
                "average_rate": average_rate,
                "average_rate_kg_per_mu": average_rate,
                "fertilization_levels": level_rates,
                "fertilization_levels_kg_per_mu": level_rates,
                "rate_basis": "fertilizer_product_mass_per_area",
                "nutrient_or_product": "PRODUCT",
                "rate_semantics": semantics.get("rate_semantics") or "fertilizer_product",
                "unit": semantics.get("prescription_unit") or "kg/mu",
                "valid_area_mu": stats.get("valid_area_mu") or stats.get("total_area_mu"),
                "dji_import_mode": semantics.get("dji_import_mode"),
                "dji_package_layout": semantics.get("dji_package_layout"),
                "dose_control_mode": data.get("dose_control_mode") or stats.get("dose_control_mode") or "AUTO",
                "requested_min_rate_kg_per_mu": stats.get("requested_min_rate_kg_per_mu"),
                "requested_max_rate_kg_per_mu": stats.get("requested_max_rate_kg_per_mu"),
                "actual_min_rate_kg_per_mu": _first(stats, ("actual_min_rate_kg_per_mu", "min_rate_kg_per_mu")),
                "actual_mean_rate_kg_per_mu": _first(stats, ("actual_mean_rate_kg_per_mu", "mean_rate_kg_per_mu", "avg_fertilizer_per_mu")),
                "actual_max_rate_kg_per_mu": _first(stats, ("actual_max_rate_kg_per_mu", "max_rate_kg_per_mu")),
                "zone_map_preserved": stats.get("zone_map_preserved"),
                "spatial_order_preserved": stats.get("spatial_order_preserved"),
            },
            metrics=stats,
            confidence=decision.get("confidence") or data.get("confidence"),
            warnings=[str(item) for item in data.get("warnings", [])] if isinstance(data.get("warnings"), list) else [],
            artifacts=_collect_artifacts(data),
            entrypoint_used=self.primary_entrypoint,
            source_mode="uploaded_asset",
        )
        if canonical:
            result.tool_contract_version = common.tool_contract_version
            result.provenance = common.provenance
            result.scientific_context = common.scientific_context
            result.artifacts = common.artifacts
            result.warnings = list(dict.fromkeys([*common.warnings, *result.warnings]))
        if data.get('mode') == 'qualitative':
            # Zone identifiers cannot confer numerical or machine rights. The
            # public raw response must obey the same contract as the summary.
            for key in list(result.summary):
                if 'rate' in key or key.startswith('fertilization_levels') or key.startswith('dji_') or key in {'nutrient_or_product', 'dose_control_mode'}:
                    result.summary.pop(key)
            result.summary.update(semantic_type='qualitative_zones', unit='zone_id',
                numeric_dose_available=False, machine_prescription_available=False)
            result.summary['recommendation_summary'] = {}
            result.metrics = {k: v for k, v in stats.items() if k in {'valid_area_mu','total_area_mu','valid_pixel_count','zone_counts'}}
            result.raw_response = {
                'mode':'qualitative', 'quality_trace':quality, 'mode_decision':decision,
                'source_provenance':data.get('source_provenance', {}),
                'selected_scene_id':data.get('selected_scene_id'), 'statistics':result.metrics,
                'download_assets':{k:v for k,v in (data.get('download_assets') or {}).items()
                    if k in {'render','preview','source_imagery','analysis_cloud_masked'}},
            }
            result.artifacts = [item for item in result.artifacts if item.get('artifact_role') not in {'machine_execution', 'machine_delivery_bundle'}]
        return result


class AlgorithmAdapterRegistry:
    def __init__(self, adapters: list[BaseAlgorithmAdapter] | None = None) -> None:
        instances = adapters or [
            CultivationAdapter(),
            PhenologyAdapter(),
            RgbFertilizationAdapter(),
            MultispectralFertilizationAdapter(),
            SatelliteFertilizationAdapter(),
        ]
        self._adapters = {adapter.algorithm_key: adapter for adapter in instances}

    def get(self, algorithm_key: str) -> BaseAlgorithmAdapter:
        canonical = canonical_algorithm_key(algorithm_key)
        try:
            return self._adapters[canonical]
        except KeyError as exc:
            raise KeyError(f"unknown algorithm_key: {algorithm_key}") from exc

    def all(self) -> list[BaseAlgorithmAdapter]:
        return [self._adapters[key] for key in CANONICAL_ALGORITHM_KEYS]


algorithm_adapter_registry = AlgorithmAdapterRegistry()
