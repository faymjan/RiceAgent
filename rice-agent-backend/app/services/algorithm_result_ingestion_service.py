from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from fastapi import HTTPException

from app.adapters import algorithm_registry_store
from app.db.models import Organization, User
from app.db.session import get_session_factory
from app.schemas.algorithm_registry import AlgorithmResultFileRecord, AlgorithmResultRecord
from app.schemas.algorithm_result_ingestion import (
    AlgorithmResultArtifactIn,
    AlgorithmResultArtifactOut,
    AlgorithmResultIngestionResponse,
    AlgorithmResultScope,
    AlgorithmResultSummaryIn,
)
from app.services import (
    algorithm_metadata_registry_service,
    algorithm_registry_service,
    data_scope_service,
)
from app.services.auth_context_service import CurrentUserContext
from app.services.algorithm_scientific_validity_service import annotate_result
from app.services.multispectral_diagnostic_isolation_service import (
    UNVERIFIED_DIAGNOSTIC_LIMITATION,
    filter_artifacts_for_algorithm,
    is_multispectral_algorithm,
    sanitize_for_algorithm,
)


ALGORITHM_KEY_TO_TASK_ID = {
    "cultivation": "cultivation",
    "phenology": "phenology",
    "rgb_fertilization": "rgb_fertilization",
    "multispectral_fertilization": "multispectral_fertilization",
    "satellite_fertilization": "satellite_fertilization",
    "rice_cultivation_plan": "cultivation-plan",
    "rgb_fertilizer_prescription": "rgb-fertilizer",
    "uav_multispectral_fertilizer_prescription": "uav-multispectral-fertilizer",
    "satellite_fertilizer_prescription": "satellite-fertilizer",
    "rice_phenology_prediction": "rice-phenology",
}

FARM_PRIVATE_RESULT_TYPES = {
    "cultivation_plan",
    "fertilizer_prescription",
    "phenology_prediction",
}
REMOTE_SENSING_RESULT_TYPE = "fertilizer_prescription"
PRIVATE_ROLES = {
    "base_manager",
    "farm_admin",
    "base_admin",
    "org_admin",
    "platform_manager",
    "platform_admin",
}
PLATFORM_ROLES = {"platform_manager", "platform_admin"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _stable_file_id(
    *,
    task_id: str,
    result_id: str,
    file_name: str,
    checksum: str | None,
    public_download_path: str | None,
) -> str:
    seed = "|".join([task_id, result_id, file_name, checksum or "", public_download_path or ""])
    return f"alg_file_{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:16]}"


def validate_algorithm_key_exists(algorithm_key: str):
    return algorithm_metadata_registry_service.get_algorithm(algorithm_key, include_all=True)


def validate_summary_payload(payload: AlgorithmResultSummaryIn) -> None:
    if not payload.registry_task_id:
        raise HTTPException(status_code=422, detail="registry_task_id is required for trusted ingestion")
    if not payload.scope:
        raise HTTPException(status_code=422, detail="scope is required for trusted ingestion")
    if not payload.result_type:
        raise HTTPException(status_code=422, detail="result_type is required")


def _result_type_compatible(metadata_result_type: str, payload_result_type: str) -> bool:
    return metadata_result_type == payload_result_type


def _scope_value(scope: AlgorithmResultScope, key: str) -> str | None:
    value = getattr(scope, key)
    return str(value).strip() if value not in (None, "") else None


def _scope_complete_for_metadata(scope: AlgorithmResultScope, metadata) -> bool:
    if not _scope_value(scope, "org_id"):
        return False
    if metadata.requires_farm_context and not _scope_value(scope, "farm_id"):
        return False
    if metadata.requires_field_context and not _scope_value(scope, "field_id"):
        return False
    if metadata.requires_season_context and not _scope_value(scope, "season_id"):
        return False
    if metadata.required_scope == "aoi" and not (scope.aoi_scope or _scope_value(scope, "farm_id")):
        return False
    return True


def _assert_private_ingest_role(current_user: CurrentUserContext, result_type: str) -> None:
    if result_type in FARM_PRIVATE_RESULT_TYPES and current_user.role not in PRIVATE_ROLES:
        raise HTTPException(status_code=403, detail="current user cannot ingest private farm algorithm results")


def _assert_task_matches_summary(task, payload: AlgorithmResultSummaryIn, expected_algorithm_id: str) -> None:
    if task.algorithm_id != expected_algorithm_id and task.algorithm_key != expected_algorithm_id:
        raise HTTPException(status_code=422, detail="registry task algorithm does not match summary algorithm_key")
    if payload.external_task_id and task.downstream_task_id and payload.external_task_id != task.downstream_task_id:
        raise HTTPException(status_code=422, detail="external_task_id does not match registry task")
    if task.current_status in {"FAILED", "CANCELLED"} or task.status in {"error", "failed", "cancelled"}:
        raise HTTPException(status_code=409, detail="failed or cancelled registry task cannot accept trusted result")
    if task.lifecycle_history_status != "LEGACY_INCOMPLETE" and task.current_status != "SUCCEEDED":
        raise HTTPException(
            status_code=409,
            detail="trusted result requires a SUCCEEDED task lifecycle",
        )
    if payload.scope:
        for key in ("farm_id", "field_id", "season_id"):
            summary_value = _scope_value(payload.scope, key)
            task_value = str(getattr(task, key, None) or "").strip() or None
            if summary_value != task_value:
                raise HTTPException(status_code=403, detail=f"summary {key} is outside registry task scope")


def _internal_task_owner_context(payload: AlgorithmResultSummaryIn) -> CurrentUserContext:
    """Derive callback authority from stored task ownership, never request headers."""
    task_id = payload.registry_task_id or ""
    raw_task = algorithm_registry_store.load_tasks().get("tasks", {}).get(task_id)
    if not isinstance(raw_task, dict):
        raise HTTPException(status_code=404, detail="algorithm task not found")

    org_id = str(raw_task.get("org_id") or "").strip()
    created_by = str(raw_task.get("created_by") or "").strip()
    if not org_id or not created_by:
        # Do not guess ownership for historical registry records.
        raise HTTPException(status_code=404, detail="algorithm task ownership is unavailable")

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        user = db.get(User, created_by)
        organization = db.get(Organization, org_id)
        if user is None or organization is None or user.org_id != org_id:
            raise HTTPException(status_code=404, detail="algorithm task ownership is unavailable")
        return CurrentUserContext(
            user_id=user.id,
            org_id=user.org_id,
            role=user.role,
            is_platform_admin=user.role in PLATFORM_ROLES,
            is_org_admin=user.role == "org_admin",
            source="internal_service_task_owner",
            warnings=["internal_service_task_owner"],
        )


def validate_result_scope_against_task_or_request(
    payload: AlgorithmResultSummaryIn,
    *,
    metadata,
    task,
    current_user: CurrentUserContext,
) -> None:
    scope = payload.scope
    if not scope or not _scope_complete_for_metadata(scope, metadata):
        raise HTTPException(status_code=422, detail="scope is incomplete; trusted result_id cannot be generated")
    if _scope_value(scope, "org_id") != current_user.org_id:
        raise HTTPException(status_code=403, detail="summary scope is outside current org")

    for key in ("farm_id", "field_id", "season_id"):
        summary_value = _scope_value(scope, key)
        task_value = getattr(task, key, None)
        if summary_value and task_value and summary_value != task_value:
            raise HTTPException(status_code=403, detail=f"summary {key} is outside registry task scope")

    if current_user.role in PLATFORM_ROLES:
        return

    from app.db.session import get_session_factory

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        data_scope_service.ensure_algorithm_task_access_for_user(current_user, task, db=db)
        if scope.farm_id:
            data_scope_service.ensure_farm_access_for_user(db, current_user, scope.farm_id)
        if scope.field_id:
            data_scope_service.ensure_field_access_for_user(db, current_user, scope.field_id)
        if scope.season_id:
            data_scope_service.ensure_season_access_for_user(
                db,
                current_user,
                scope.season_id,
                farm_id=scope.farm_id,
                field_id=scope.field_id,
            )


def _is_sensitive_url(value: str | None) -> bool:
    if not value:
        return False
    parsed = urlparse(value)
    host = (parsed.hostname or "").lower()
    return host in {"localhost", "127.0.0.1", "0.0.0.0"} or host.startswith("10.") or host.startswith("192.168.")


def _safe_file_name(artifact: AlgorithmResultArtifactIn) -> str:
    if artifact.file_name:
        return Path(artifact.file_name).name
    if artifact.public_download_path:
        return Path(artifact.public_download_path.rstrip("/")).name
    return artifact.artifact_type or "result-artifact"


def _display_name(artifact: AlgorithmResultArtifactIn) -> str:
    if artifact.display_name:
        return artifact.display_name
    mapping = {
        "prescription_map": "处方图",
        "thematic_map": "专题图",
        "pdf_report": "PDF 报告",
        "summary_json": "结果摘要",
        "zip_bundle": "结果包",
        "geojson": "空间边界",
    }
    return mapping.get(artifact.artifact_type, "结果产物")


def normalize_artifacts(
    artifacts: list[AlgorithmResultArtifactIn],
    *,
    task_id: str,
    result_id: str,
    now: str,
) -> tuple[list[AlgorithmResultFileRecord], list[AlgorithmResultArtifactOut]]:
    file_records: list[AlgorithmResultFileRecord] = []
    public_records: list[AlgorithmResultArtifactOut] = []
    for artifact in artifacts:
        public_path = artifact.public_download_path
        if _is_sensitive_url(public_path):
            public_path = None
        file_name = _safe_file_name(artifact)
        file_id = _stable_file_id(
            task_id=task_id,
            result_id=result_id,
            file_name=file_name,
            checksum=artifact.checksum_sha256,
            public_download_path=public_path,
        )
        file_records.append(
            AlgorithmResultFileRecord(
                id=file_id,
                task_id=task_id,
                result_id=result_id,
                file_type=artifact.artifact_type,
                file_name=file_name,
                storage_path=None,
                download_url=public_path,
                file_size=artifact.size_bytes,
                checksum=artifact.checksum_sha256,
                artifact_role=artifact.artifact_role,
                unit=artifact.unit,
                rate_semantics=artifact.rate_semantics,
                crs=artifact.crs,
                nodata=artifact.nodata,
                dji_package_layout=artifact.dji_package_layout,
                created_at=now,
            )
        )
        public_records.append(
            AlgorithmResultArtifactOut(
                artifact_type=artifact.artifact_type,
                display_name=_display_name(artifact),
                file_name=file_name,
                mime_type=artifact.mime_type,
                size_bytes=artifact.size_bytes,
                checksum_sha256=artifact.checksum_sha256,
                artifact_role=artifact.artifact_role,
                unit=artifact.unit,
                rate_semantics=artifact.rate_semantics,
                crs=artifact.crs,
                nodata=artifact.nodata,
                dji_package_layout=artifact.dji_package_layout,
                proxy_download_url=None,
            )
        )
    return file_records, public_records


def preserve_safety_metadata(payload: AlgorithmResultSummaryIn, metadata) -> tuple[bool, bool, list[str], list[str]]:
    numeric_allowed = bool(payload.numeric_result_allowed) and bool(metadata.default_numeric_result_allowed)
    review_required = bool(
        metadata.review_required_default if payload.review_required is None else payload.review_required
    )
    blocked_actions = list(dict.fromkeys([*metadata.blocked_actions, *payload.blocked_actions]))
    limitations = list(dict.fromkeys([*metadata.limitations, *payload.limitations]))
    return numeric_allowed, review_required, blocked_actions, limitations


def _save_result(result: AlgorithmResultRecord, file_records: list[AlgorithmResultFileRecord]) -> None:
    results_data = algorithm_registry_store.load_results()
    results_data["results"][result.id] = annotate_result(result.model_dump())
    results_data["updated_at"] = _now()
    algorithm_registry_store.save_results(results_data)

    files_data = algorithm_registry_store.load_result_files()
    for file_record in file_records:
        files_data["result_files"][file_record.id] = file_record.model_dump()
    files_data["updated_at"] = _now()
    algorithm_registry_store.save_result_files(files_data)


def register_result_to_business_registry(
    payload: AlgorithmResultSummaryIn,
    *,
    current_user: CurrentUserContext,
) -> AlgorithmResultIngestionResponse:
    if is_multispectral_algorithm(payload.algorithm_key):
        payload = payload.model_copy(
            update={
                "summary": sanitize_for_algorithm(payload.algorithm_key, payload.summary),
                "artifacts": [
                    AlgorithmResultArtifactIn.model_validate(item)
                    for item in filter_artifacts_for_algorithm(
                        payload.algorithm_key,
                        [artifact.model_dump() for artifact in payload.artifacts],
                    )
                ],
                "limitations": list(
                    dict.fromkeys([*payload.limitations, UNVERIFIED_DIAGNOSTIC_LIMITATION])
                ),
            }
        )
    validate_summary_payload(payload)
    metadata = validate_algorithm_key_exists(payload.algorithm_key)
    if not _result_type_compatible(metadata.result_type, payload.result_type):
        raise HTTPException(status_code=422, detail="result_type is incompatible with algorithm metadata")
    _assert_private_ingest_role(current_user, payload.result_type)

    expected_algorithm_id = ALGORITHM_KEY_TO_TASK_ID[payload.algorithm_key]
    task = algorithm_registry_service.get_task(payload.registry_task_id or "", current_user=current_user)
    _assert_task_matches_summary(task, payload, expected_algorithm_id)
    validate_result_scope_against_task_or_request(
        payload,
        metadata=metadata,
        task=task,
        current_user=current_user,
    )

    now = _now()
    numeric_allowed, review_required, blocked_actions, limitations = preserve_safety_metadata(payload, metadata)
    result_id = _new_id("alg_result")
    raw_metadata = payload.model_dump()
    raw_metadata["safety_metadata"] = {
        "blocked_actions": blocked_actions,
        "limitations": limitations,
        "review_required": review_required,
        "confidence_level": payload.confidence_level,
    }
    for artifact in raw_metadata.get("artifacts", []):
        if isinstance(artifact, dict):
            artifact.pop("storage_uri", None)
            artifact.pop("internal_base_url", None)

    result = AlgorithmResultRecord(
        id=result_id,
        task_id=task.task_id,
        algorithm_id=task.algorithm_id,
        algorithm_version=payload.algorithm_version,
        status="finished",
        result_summary_json=payload.summary,
        metrics_json=None,
        quality_json={
            "review_required": review_required,
            "confidence_level": payload.confidence_level,
            "external_task_id": payload.external_task_id,
            "job_id": payload.job_id,
            "scope": payload.scope.model_dump() if payload.scope else None,
        },
        warnings_json=limitations,
        risk_tags_json=blocked_actions,
        numeric_result_allowed=numeric_allowed,
        metadata_path=None,
        raw_metadata_json=raw_metadata,
        created_at=now,
        updated_at=now,
    )
    file_records, public_artifacts = normalize_artifacts(
        payload.artifacts,
        task_id=task.task_id,
        result_id=result_id,
        now=now,
    )
    _save_result(result, file_records)
    algorithm_registry_service.update_task_status(
        task.task_id,
        status="result_ingested",
        message="trusted result ingested into business Results Registry",
        pct=100,
        event_source="RESULT_INGESTION",
    )
    return AlgorithmResultIngestionResponse(
        result_id=result.id,
        registry_task_id=task.task_id,
        algorithm_key=payload.algorithm_key,
        algorithm_id=task.algorithm_id,
        result_type=payload.result_type,
        numeric_result_allowed=result.numeric_result_allowed,
        review_required=review_required,
        confidence_level=payload.confidence_level,
        blocked_actions=blocked_actions,
        limitations=limitations,
        artifacts=public_artifacts,
    )


def register_result_from_internal_service(
    payload: AlgorithmResultSummaryIn,
) -> AlgorithmResultIngestionResponse:
    """Register a service callback under the server-verified task owner scope."""
    validate_summary_payload(payload)
    current_user = _internal_task_owner_context(payload)
    return register_result_to_business_registry(payload, current_user=current_user)


def register_adapter_result(
    *,
    task,
    adapter_result,
    input_snapshot: dict[str, Any],
    integration_status: str,
) -> AlgorithmResultRecord:
    """Persist a real adapter result in the existing Results Registry.

    This internal path is used only after a registered business task invokes a
    real adapter.  It deliberately reuses the established result and artifact
    stores instead of creating an adapter-specific registry.
    """

    existing = algorithm_registry_store.load_results().get("results", {})
    for raw in existing.values():
        if isinstance(raw, dict) and raw.get("task_id") == task.task_id:
            return AlgorithmResultRecord.model_validate(raw)

    metadata = algorithm_metadata_registry_service.get_algorithm(
        task.algorithm_key or task.algorithm_id,
        include_all=True,
    )
    if is_multispectral_algorithm(metadata.algorithm_key):
        adapter_result.raw_response = sanitize_for_algorithm(
            metadata.algorithm_key, adapter_result.raw_response
        )
        adapter_result.summary = sanitize_for_algorithm(metadata.algorithm_key, adapter_result.summary)
        adapter_result.metrics = sanitize_for_algorithm(metadata.algorithm_key, adapter_result.metrics)
        adapter_result.artifacts = filter_artifacts_for_algorithm(
            metadata.algorithm_key, adapter_result.artifacts
        )
        adapter_result.warnings = list(
            dict.fromkeys([*adapter_result.warnings, UNVERIFIED_DIAGNOSTIC_LIMITATION])
        )
    now = _now()
    result_id = _new_id("alg_result")
    artifacts_in = [
        AlgorithmResultArtifactIn.model_validate(item)
        for item in adapter_result.artifacts
        if isinstance(item, dict)
    ]
    file_records, _ = normalize_artifacts(
        artifacts_in,
        task_id=task.task_id,
        result_id=result_id,
        now=now,
    )
    if metadata.algorithm_key == 'phenology':
        # JSON predictions have no native spatial artifact. Persist the exact raw
        # response so Existing Result has a checksum-verified local artifact.
        from app.core.config import settings
        root = Path(settings.algorithm_result_artifact_root).resolve()
        root.mkdir(parents=True, exist_ok=True)
        artifact = root / f'{result_id}.json'
        content = json.dumps(adapter_result.raw_response, ensure_ascii=False, allow_nan=False).encode('utf-8')
        artifact.write_bytes(content)
        file_records.append(AlgorithmResultFileRecord(
            id=_new_id('alg_file'), task_id=task.task_id, result_id=result_id,
            file_type='json', file_name=artifact.name, storage_path=str(artifact),
            checksum=hashlib.sha256(content).hexdigest(), created_at=now))
    blocked_actions = list(metadata.blocked_actions)
    if metadata.algorithm_key == 'satellite_fertilization':
        from app.core.config import settings
        root = Path(settings.algorithm_result_artifact_root).resolve()
        for record in file_records:
            local = adapter_result.local_artifact_paths.get(record.file_name)
            if local:
                path = Path(local).resolve()
                if not path.is_relative_to(root) or not path.is_file():
                    raise HTTPException(409, 'SATELLITE_ARTIFACT_STORAGE_INVALID')
                record.storage_path = str(path)
    limitations = list(dict.fromkeys([*metadata.limitations, *adapter_result.warnings]))
    raw_metadata = {
        "tool_contract_version": adapter_result.tool_contract_version,
        "algorithm_commit": adapter_result.provenance.get("algorithm_commit") or adapter_result.runtime_identity.get("source_commit"),
        "provenance": adapter_result.provenance,
        "scientific_context": adapter_result.scientific_context,
        "algorithm_key": metadata.algorithm_key,
        "native_algorithm_id": metadata.native_algorithm_id,
        "execution_mode": task.execution_mode,
        "integration_status": integration_status,
        "input_snapshot": input_snapshot,
        "runtime_source_identity": adapter_result.runtime_identity,
        "entrypoint_used": adapter_result.entrypoint_used,
        "source_mode": adapter_result.source_mode,
        "safety_metadata": {
            "blocked_actions": blocked_actions,
            "limitations": limitations,
            "review_required": metadata.review_required_default,
            "confidence_level": adapter_result.confidence,
        },
    }
    result = AlgorithmResultRecord(
        id=result_id,
        task_id=task.task_id,
        algorithm_id=task.algorithm_id,
        algorithm_key=metadata.algorithm_key,
        native_algorithm_id=metadata.native_algorithm_id,
        algorithm_version=task.algorithm_version or metadata.algorithm_version,
        external_task_id=adapter_result.external_task_id,
        handoff_commit=metadata.handoff_commit,
        runtime_source_identity=adapter_result.runtime_identity,
        execution_mode=task.execution_mode,
        integration_status=integration_status,
        status=adapter_result.status,
        input_snapshot=input_snapshot,
        raw_response=adapter_result.raw_response,
        summary=adapter_result.summary,
        metrics=adapter_result.metrics,
        confidence=adapter_result.confidence,
        artifacts=adapter_result.artifacts,
        error=adapter_result.error,
        started_at=task.started_at or task.created_at,
        completed_at=now,
        result_summary_json=adapter_result.summary,
        metrics_json=adapter_result.metrics,
        quality_json={
            "review_required": metadata.review_required_default,
            "confidence_level": adapter_result.confidence,
            "runtime_source_identity": adapter_result.runtime_identity,
            "input_snapshot": input_snapshot,
            "tool_contract_version": adapter_result.tool_contract_version,
            "algorithm_commit": adapter_result.provenance.get("algorithm_commit") or adapter_result.runtime_identity.get("source_commit"),
            "provenance": adapter_result.provenance,
        },
        warnings_json=limitations,
        risk_tags_json=blocked_actions,
        numeric_result_allowed=False,
        metadata_path=None,
        raw_metadata_json=raw_metadata,
        created_at=now,
        updated_at=now,
    )
    _save_result(result, file_records)
    return result
