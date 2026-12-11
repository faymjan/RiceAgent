from __future__ import annotations

import hashlib
import json
import mimetypes
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import HTTPException

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.schemas.algorithm_registry import (
    AlgorithmResultFileListResponse,
    AlgorithmResultFilePublicRecord,
    AlgorithmResultFileRecord,
    AlgorithmResultRecord,
    AlgorithmResultResponse,
)
from app.services.auth_context_service import CurrentUserContext
from app.services import algorithm_registry_service, data_scope_service
from app.services.algorithm_scientific_validity_service import annotate_result


REMOTE_SENSING_ALGORITHMS = {
    "rgb-fertilizer",
    "uav-multispectral-fertilizer",
    "satellite-fertilizer",
}
REMOTE_SENSING_WARNINGS = [
    "需结合田间调查复核。",
    "需结合 SPAD 或叶色卡复核。",
    "需结合土壤检测复核。",
    "需结合历史施肥记录复核。",
    "需结合当地农技规程复核。",
]
ALLOWED_REMOTE_HOSTS = {
    "cultivation.rice.vin",
    "rgb.rice.vin",
    "uav.rice.vin",
    "satellite.rice.vin",
    "phenology.rice.vin",
}


@dataclass(frozen=True)
class ResultFileDownload:
    file_record: AlgorithmResultFileRecord
    source_type: str
    path: Path | None = None
    url: str | None = None
    filename: str = "result-file"
    media_type: str = "application/octet-stream"
    content: bytes | None = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _stable_file_id(
    *,
    task_id: str,
    result_id: str,
    file_name: str,
    storage_path: str | None,
    download_url: str | None,
    checksum: str | None,
) -> str:
    seed = "|".join(
        [
            task_id,
            result_id,
            file_name,
            checksum or "",
            storage_path or "",
            download_url or "",
        ]
    )
    return f"alg_file_{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:16]}"


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    if isinstance(value, str) and value:
        return [value]
    return []


def _result_numeric_allowed(algorithm_id: str, metadata: dict[str, Any]) -> bool:
    if algorithm_id in REMOTE_SENSING_ALGORITHMS:
        return False
    return bool(metadata.get("numeric_result_allowed", True))


def _find_cached(task_id: str) -> tuple[AlgorithmResultRecord, list[AlgorithmResultFileRecord]] | None:
    results = algorithm_registry_store.load_results()["results"]
    for item in results.values():
        if isinstance(item, dict) and item.get("task_id") == task_id:
            result = AlgorithmResultRecord.model_validate(item)
            files_data = algorithm_registry_store.load_result_files()["result_files"]
            files = [
                AlgorithmResultFileRecord.model_validate(file_item)
                for file_item in files_data.values()
                if isinstance(file_item, dict) and file_item.get("result_id") == result.id
            ]
            return result, files
    return None


def _walk_dicts(value: Any):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _walk_dicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_dicts(item)


def _find_inline_metadata(*sources: Any) -> dict[str, Any] | None:
    keys = ("result_metadata_json", "result_metadata", "metadata_json")
    for source in sources:
        for item in _walk_dicts(source):
            for key in keys:
                value = item.get(key)
                if isinstance(value, dict):
                    return value
            result = item.get("result")
            if isinstance(result, dict) and _looks_like_downstream_result_metadata(result):
                return result
    return None


def _looks_like_downstream_result_metadata(value: dict[str, Any]) -> bool:
    return any(
        key in value
        for key in (
            "stats",
            "fertilizer_plan",
            "download_groups",
            "zip_urls",
            "zip_bundles",
            "download",
        )
    )


def _find_metadata_path(*sources: Any) -> str | None:
    keys = (
        "metadata_path",
        "metadata",
        "result_metadata_path",
        "result_metadata_file",
        "result_metadata_json",
        "metadata_file",
    )
    for source in sources:
        for item in _walk_dicts(source):
            for key in keys:
                value = item.get(key)
                if isinstance(value, str) and value.lower().endswith(".json"):
                    return value
    return None


def _load_metadata(path_value: str | None, *sources: Any) -> tuple[dict[str, Any] | None, str | None]:
    inline = _find_inline_metadata(*sources)
    if inline:
        return inline, None
    if not path_value:
        return None, None

    path, local_status = _resolve_local_result_path(path_value)
    if not path or local_status != "available":
        return None, None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, str(path)
    return data if isinstance(data, dict) else None, str(path)


def _checksum(path: Path) -> tuple[int | None, str | None]:
    if not path.exists() or not path.is_file():
        return None, None
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _file_name(item: dict[str, Any]) -> str:
    for key in ("file_name", "filename", "name"):
        value = item.get(key)
        if value:
            return Path(str(value)).name
    for key in ("storage_path", "download_url"):
        value = item.get(key)
        if value:
            return Path(str(value).rstrip("/")).name
    return "result-file"


def _coerce_files(metadata: dict[str, Any], task_id: str, result_id: str, now: str) -> list[AlgorithmResultFileRecord]:
    raw_files = metadata.get("result_files", metadata.get("files", []))
    if not raw_files:
        raw_files = _derived_result_files(metadata)
    if isinstance(raw_files, dict):
        raw_files = [raw_files]
    if not isinstance(raw_files, list):
        raw_files = []

    records: list[AlgorithmResultFileRecord] = []
    for item in raw_files:
        if not isinstance(item, dict):
            continue
        storage_path = item.get("storage_path") or item.get("path")
        download_url = item.get("download_url") or item.get("url")
        file_size = item.get("file_size")
        checksum = item.get("checksum")
        if storage_path and (file_size is None or checksum is None):
            local_path, local_status = _resolve_local_result_path(str(storage_path))
            if local_path and local_status == "available":
                computed_size, computed_checksum = _checksum(local_path)
                file_size = file_size if file_size is not None else computed_size
                checksum = checksum if checksum is not None else computed_checksum
        file_name = _file_name(item)
        storage_path_value = str(storage_path) if storage_path else None
        download_url_value = str(download_url) if download_url else None
        records.append(
            AlgorithmResultFileRecord(
                id=_stable_file_id(
                    task_id=task_id,
                    result_id=result_id,
                    file_name=file_name,
                    storage_path=storage_path_value,
                    download_url=download_url_value,
                    checksum=str(checksum) if checksum else None,
                ),
                task_id=task_id,
                result_id=result_id,
                file_type=str(item.get("file_type") or item.get("type") or "unknown"),
                file_name=file_name,
                storage_path=storage_path_value,
                download_url=download_url_value,
                file_size=int(file_size) if isinstance(file_size, int) else None,
                checksum=str(checksum) if checksum else None,
                created_at=now,
            )
        )
    return records


def _derived_result_files(metadata: dict[str, Any]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    path_fields = {
        "fertilizer_n_tif": "nitrogen_requirement_raster",
        "fertilizer_f_tif": "fertilizer_prescription_raster",
        "shapefile": "shapefile",
        "colored_tif": "colored_raster",
        "metadata": "metadata",
        "level_raster_uint8": "level_raster",
    }
    for key, file_type in path_fields.items():
        value = metadata.get(key)
        if isinstance(value, str) and value:
            records.append(
                {
                    "file_type": file_type,
                    "file_name": Path(value).name,
                    "storage_path": value,
                }
            )

    stats = _as_dict(metadata.get("stats"))
    for key, value in stats.items():
        if key.endswith("_rel") and isinstance(value, str) and value:
            records.append(
                {
                    "file_type": key.removesuffix("_rel"),
                    "file_name": Path(value).name,
                    "download_url": f"/{value.lstrip('/')}",
                }
            )

    for group_name in ("zip_urls", "zip_bundles"):
        group = _as_dict(metadata.get(group_name))
        for key, value in group.items():
            if isinstance(value, str) and value:
                records.append(
                    {
                        "file_type": key,
                        "file_name": Path(value.rstrip("/")).name,
                        "download_url": f"/{value.lstrip('/')}",
                    }
                )

    download = _as_dict(metadata.get("download"))
    download_url = download.get("download_url")
    if isinstance(download_url, str) and download_url:
        records.append(
            {
                "file_type": "task_zip",
                "file_name": Path(download_url.rstrip("/")).name,
                "download_url": download_url,
            }
        )
    return records


def _metadata_summary(metadata: dict[str, Any]) -> dict[str, Any] | None:
    value = metadata.get("result_summary_json", metadata.get("result_summary", metadata.get("summary")))
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value:
        return {"text": value}
    if _looks_like_downstream_result_metadata(metadata):
        stats = _as_dict(metadata.get("stats"))
        return {
            "task_dir": metadata.get("task_dir"),
            "fertilizer_type": stats.get("fertilizer_type"),
            "levels": stats.get("levels"),
            "area": stats.get("algorithm_reported_area_ha", stats.get("total_area_ha")),
            "total_area_ha": stats.get("total_area_ha"),
            "raster_footprint_area_ha": stats.get("raster_footprint_area_ha"),
            "valid_pixel_area_ha": stats.get("valid_pixel_area_ha", stats.get("raster_valid_pixel_area_ha")),
            "requested_aoi_area_ha": stats.get("requested_aoi_area_ha"),
            "processed_area_ha": stats.get("processed_area_ha", stats.get("processed_valid_area_ha")),
            "prescription_area_ha": stats.get("prescription_area_ha", stats.get("prescription_output_area_ha")),
            "algorithm_reported_area_ha": stats.get("algorithm_reported_area_ha", stats.get("total_area_ha")),
            "area_definition": stats.get("area_definition", "UNRESOLVED"),
            "area_consistency_status": stats.get("area_consistency_status", "REVIEW_REQUIRED"),
            "average_rate": stats.get("average_rate_kg_per_mu"),
            "average_rate_kg_per_mu": stats.get("average_rate_kg_per_mu"),
            "average_rate_kg_per_ha": stats.get("prescription_mean", stats.get("mean_f")),
            "rate_basis": stats.get("rate_basis", "UNKNOWN"),
            "nutrient_or_product": stats.get("nutrient_or_product", "UNKNOWN"),
            "unit": "kg/mu" if stats.get("average_rate_kg_per_mu") is not None else stats.get("unit", "UNKNOWN"),
            "conversion_source": stats.get("conversion_source", "UNKNOWN"),
            "prescription_min": stats.get("prescription_min"),
            "prescription_max": stats.get("prescription_max"),
            "metadata": metadata.get("metadata"),
        }
    return None


def _metadata_metrics(metadata: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(metadata.get("stats"), dict):
        return metadata["stats"]
    return _as_dict(metadata.get("metrics_json", metadata.get("metrics"))) or None


def _metadata_quality(metadata: dict[str, Any]) -> dict[str, Any] | None:
    if isinstance(metadata.get("download_readiness"), dict):
        return {"download_readiness": metadata["download_readiness"]}
    return _as_dict(metadata.get("quality_json", metadata.get("quality"))) or None


def _metadata_warnings(algorithm_id: str, metadata: dict[str, Any]) -> list[str]:
    warnings = _as_string_list(metadata.get("warnings_json", metadata.get("warnings")))
    if algorithm_id in REMOTE_SENSING_ALGORITHMS:
        for warning in REMOTE_SENSING_WARNINGS:
            if warning not in warnings:
                warnings.append(warning)
    return warnings


def _metadata_risk_tags(algorithm_id: str, metadata: dict[str, Any]) -> list[str]:
    tags = _as_string_list(metadata.get("risk_tags_json", metadata.get("risk_tags")))
    if algorithm_id in REMOTE_SENSING_ALGORITHMS:
        for tag in (
            "remote_sensing_not_direct_prescription",
            "fertilizer_recommendation_requires_local_validation",
        ):
            if tag not in tags:
                tags.append(tag)
    return tags


def _save_result(
    result: AlgorithmResultRecord,
    files: list[AlgorithmResultFileRecord],
) -> None:
    results_data = algorithm_registry_store.load_results()
    results_data["results"][result.id] = annotate_result(result.model_dump())
    results_data["updated_at"] = _now()
    algorithm_registry_store.save_results(results_data)

    files_data = algorithm_registry_store.load_result_files()
    for file_record in files:
        files_data["result_files"][file_record.id] = file_record.model_dump()
    files_data["updated_at"] = _now()
    algorithm_registry_store.save_result_files(files_data)


def _algorithm_base_url(algorithm_id: str | None) -> str | None:
    rgb = settings.rgb_algorithm_base_url or settings.rgb_fertilizer_base_url
    m3m = settings.multispectral_algorithm_base_url or settings.uav_multispectral_base_url
    satellite = settings.satellite_algorithm_base_url or settings.satellite_fertilizer_base_url
    phenology = settings.phenology_algorithm_base_url or settings.rice_phenology_base_url
    mapping = {
        "cultivation": settings.cultivation_algorithm_base_url,
        "rgb_fertilization": rgb,
        "multispectral_fertilization": m3m,
        "satellite_fertilization": satellite,
        "phenology": phenology,
        "cultivation-plan": settings.cultivation_algorithm_base_url,
        "rgb-fertilizer": rgb,
        "uav-multispectral-fertilizer": m3m,
        "satellite-fertilizer": satellite,
        "rice-phenology": phenology,
    }
    return mapping.get(algorithm_id or "")


def _allowed_remote_netlocs() -> set[str]:
    allowed = set(ALLOWED_REMOTE_HOSTS)
    for value in (
        settings.rgb_algorithm_base_url,
        settings.multispectral_algorithm_base_url,
        settings.satellite_algorithm_base_url,
        settings.phenology_algorithm_base_url,
        settings.cultivation_algorithm_base_url,
        settings.rgb_fertilizer_base_url,
        settings.uav_multispectral_base_url,
        settings.satellite_fertilizer_base_url,
        settings.rice_phenology_base_url,
        settings.algorithm_hub_base_url,
    ):
        parsed = urlparse(value or "")
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            allowed.add(parsed.netloc.lower())
    return allowed


def _resolve_remote_url(file_record: AlgorithmResultFileRecord, task: AlgorithmTaskRecordLike) -> str | None:
    if not file_record.download_url:
        return None
    raw_url = file_record.download_url.strip()
    if not raw_url:
        return None
    parsed = urlparse(raw_url)
    if not parsed.scheme and raw_url.startswith("/"):
        base_url = _algorithm_base_url(getattr(task, "algorithm_id", None))
        if not base_url:
            return None
        raw_url = urljoin(base_url.rstrip("/") + "/", raw_url.lstrip("/"))
        parsed = urlparse(raw_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.netloc.lower() not in _allowed_remote_netlocs():
        return None
    return raw_url


def _resolve_local_result_path(path_value: str | None) -> tuple[Path | None, str]:
    if not path_value:
        return None, "missing"
    configured_root = settings.algorithm_result_artifact_root.strip()
    if not configured_root:
        return None, "blocked"
    raw_path = Path(path_value)
    if ".." in raw_path.parts:
        return None, "blocked"
    try:
        root = Path(configured_root).resolve(strict=False)
        path = raw_path.resolve(strict=False)
        path.relative_to(root)
    except OSError:
        return None, "blocked"
    except ValueError:
        return None, "blocked"
    if not path.exists() or not path.is_file():
        return None, "missing"
    return path, "available"


def _local_file_status(file_record: AlgorithmResultFileRecord) -> tuple[Path | None, str]:
    return _resolve_local_result_path(file_record.storage_path)


def _file_availability(file_record: AlgorithmResultFileRecord, task: AlgorithmTaskRecordLike) -> tuple[str, str]:
    local_path, local_status = _local_file_status(file_record)
    if local_path:
        return "local", "available"
    if local_status == "blocked":
        return "local", "blocked"
    if file_record.download_url:
        if _resolve_remote_url(file_record, task):
            return "remote_proxy", "available"
        return "remote_proxy", "blocked"
    return "none", "missing"


def _proxy_url(task_id: str, file_id: str) -> str:
    return f"/api/algorithms/tasks/{task_id}/result/files/{file_id}/download"


def _public_file_record(
    file_record: AlgorithmResultFileRecord,
    task: AlgorithmTaskRecordLike,
) -> AlgorithmResultFilePublicRecord:
    availability, status = _file_availability(file_record, task)
    proxy_download_url = _proxy_url(file_record.task_id, file_record.id) if status == "available" else None
    return AlgorithmResultFilePublicRecord(
        id=file_record.id,
        file_id=file_record.id,
        file_type=file_record.file_type,
        file_name=Path(file_record.file_name).name,
        size_bytes=file_record.file_size,
        file_size=file_record.file_size,
        checksum=file_record.checksum,
        artifact_role=file_record.artifact_role,
        unit=file_record.unit,
        rate_semantics=file_record.rate_semantics,
        crs=file_record.crs,
        nodata=file_record.nodata,
        dji_package_layout=file_record.dji_package_layout,
        created_at=file_record.created_at,
        proxy_download_url=proxy_download_url,
        availability=availability,
        status=status,
    )


def _public_file_records(
    files: list[AlgorithmResultFileRecord],
    task: AlgorithmTaskRecordLike,
) -> list[AlgorithmResultFilePublicRecord]:
    return [_public_file_record(file_record, task) for file_record in files]


class AlgorithmTaskRecordLike:
    task_id: str
    algorithm_id: str | None
    status: str


def get_task_result(
    task_id: str,
    *,
    org_id: str | None = None,
    current_user: CurrentUserContext | None = None,
) -> AlgorithmResultResponse:
    current_org_id = current_user.org_id if current_user else (org_id or data_scope_service.MVP_DEFAULT_ORG_ID)
    task = algorithm_registry_service.get_task(
        task_id,
        org_id=current_org_id,
        current_user=current_user,
    )
    if task.status not in {"finished", "success", "result_ingested"}:
        if task.status in {"error", "failed"}:
            return AlgorithmResultResponse(
                task_id=task.task_id,
                algorithm_id=task.algorithm_id,
                status="error",
                message=task.error_message or task.message or "task error",
                numeric_result_allowed=False,
            )
        return AlgorithmResultResponse(
            task_id=task.task_id,
            algorithm_id=task.algorithm_id,
            status=task.status,
            message="task not finished",
            numeric_result_allowed=False,
        )

    cached = _find_cached(task.task_id)
    if cached:
        result, files = cached
        if current_user:
            data_scope_service.ensure_algorithm_result_access_for_user(current_user, result, task)
        else:
            data_scope_service.ensure_algorithm_result_access(result, task, current_org_id)
        return AlgorithmResultResponse(
            task_id=task.task_id,
            algorithm_id=task.algorithm_id,
            status=result.status,
            message="cached result",
            numeric_result_allowed=result.numeric_result_allowed,
            result=result,
            result_files=_public_file_records(files, task),
            cached=True,
        )

    metadata_path = _find_metadata_path(task.raw_progress_json, task.raw_request_json)
    metadata, resolved_path = _load_metadata(
        metadata_path,
        task.raw_progress_json,
        task.raw_request_json,
    )
    if not metadata:
        return AlgorithmResultResponse(
            task_id=task.task_id,
            algorithm_id=task.algorithm_id,
            status="metadata_missing",
            message="result metadata not found",
            numeric_result_allowed=False,
        )

    now = _now()
    result = AlgorithmResultRecord(
        id=_new_id("alg_result"),
        task_id=task.task_id,
        algorithm_id=task.algorithm_id,
        algorithm_version=metadata.get("algorithm_version") or metadata.get("version"),
        status=str(metadata.get("status") or "finished"),
        result_summary_json=_metadata_summary(metadata),
        metrics_json=_metadata_metrics(metadata),
        quality_json=_metadata_quality(metadata),
        warnings_json=_metadata_warnings(task.algorithm_id, metadata),
        risk_tags_json=_metadata_risk_tags(task.algorithm_id, metadata),
        numeric_result_allowed=_result_numeric_allowed(task.algorithm_id, metadata),
        metadata_path=resolved_path or metadata_path,
        raw_metadata_json=metadata,
        created_at=now,
        updated_at=now,
    )
    files = _coerce_files(metadata, task.task_id, result.id, now)
    if current_user:
        data_scope_service.ensure_algorithm_result_access_for_user(current_user, result, task)
    else:
        data_scope_service.ensure_algorithm_result_access(result, task, current_org_id)
    _save_result(result, files)
    return AlgorithmResultResponse(
        task_id=task.task_id,
        algorithm_id=task.algorithm_id,
        status=result.status,
        message="result metadata loaded",
        numeric_result_allowed=result.numeric_result_allowed,
        result=result,
        result_files=_public_file_records(files, task),
        cached=False,
    )


def _authorized_finished_result(
    task_id: str,
    *,
    current_user: CurrentUserContext,
) -> tuple[AlgorithmTaskRecordLike, AlgorithmResultRecord, list[AlgorithmResultFileRecord]]:
    task = algorithm_registry_service.get_task(task_id, current_user=current_user)
    if task.status in {"error", "failed"}:
        raise HTTPException(status_code=409, detail="task error; result file is not downloadable")
    if task.status not in {"finished", "success", "result_ingested"}:
        raise HTTPException(status_code=409, detail="task not finished; result file is not downloadable")

    cached = _find_cached(task.task_id)
    if not cached:
        response = get_task_result(task.task_id, current_user=current_user)
        if not response.result:
            raise HTTPException(status_code=404, detail=response.message or "result metadata not found")
        cached = _find_cached(task.task_id)
    if not cached:
        raise HTTPException(status_code=404, detail="result metadata not found")

    result, files = cached
    if result.status not in {"finished", "success"}:
        raise HTTPException(status_code=409, detail="result is not finished; file is not downloadable")
    data_scope_service.ensure_algorithm_result_access_for_user(current_user, result, task)
    return task, result, files


def list_task_result_files(
    task_id: str,
    *,
    current_user: CurrentUserContext,
) -> AlgorithmResultFileListResponse:
    task, result, files = _authorized_finished_result(task_id, current_user=current_user)
    return AlgorithmResultFileListResponse(
        task_id=task.task_id,
        result_id=result.id,
        status=result.status,
        files=_public_file_records(files, task),
    )


def _find_file_for_result(
    files: list[AlgorithmResultFileRecord],
    *,
    task_id: str,
    result_id: str,
    file_id: str,
) -> AlgorithmResultFileRecord:
    for file_record in files:
        if (
            file_record.id == file_id
            and file_record.task_id == task_id
            and file_record.result_id == result_id
        ):
            return file_record
    raise HTTPException(status_code=404, detail="result file not found for task")


def prepare_task_result_file_download(
    task_id: str,
    file_id: str,
    *,
    current_user: CurrentUserContext,
) -> ResultFileDownload:
    task, result, files = _authorized_finished_result(task_id, current_user=current_user)
    file_record = _find_file_for_result(
        files,
        task_id=task.task_id,
        result_id=result.id,
        file_id=file_id,
    )

    filename = Path(file_record.file_name).name or "result-file"
    media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    local_path, local_status = _local_file_status(file_record)
    if local_path:
        return ResultFileDownload(
            file_record=file_record,
            source_type="local",
            path=local_path,
            filename=filename,
            media_type=media_type,
        )
    if local_status == "blocked":
        raise HTTPException(status_code=403, detail="local result file path is not allowed")

    remote_url = _resolve_remote_url(file_record, task)
    if remote_url:
        try:
            with httpx.Client(timeout=settings.algorithm_timeout_seconds, follow_redirects=False) as client:
                response = client.get(remote_url)
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="failed to proxy remote result file") from exc
        if response.status_code >= 400:
            raise HTTPException(status_code=502, detail="remote result file is unavailable")
        content_type = response.headers.get("content-type") or media_type
        return ResultFileDownload(
            file_record=file_record,
            source_type="remote_proxy",
            url=remote_url,
            filename=filename,
            media_type=content_type,
            content=response.content,
        )

    if file_record.download_url:
        raise HTTPException(status_code=403, detail="remote result file URL is not allowlisted")
    raise HTTPException(status_code=404, detail="result file content not found")
