from __future__ import annotations

import mimetypes
from pathlib import Path
from time import perf_counter
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

from app.core.config import settings


JsonDict = dict[str, Any]


def _timeout(read_timeout_seconds: float | None = None) -> httpx.Timeout:
    read_timeout = (
        settings.algorithm_read_timeout_seconds
        if read_timeout_seconds is None
        else read_timeout_seconds
    )
    return httpx.Timeout(
        connect=max(0.1, settings.algorithm_connect_timeout_seconds),
        read=max(0.1, read_timeout),
        write=max(0.1, read_timeout),
        pool=max(0.1, settings.algorithm_connect_timeout_seconds),
    )


def _headers() -> dict[str, str]:
    if not settings.algorithm_api_key:
        return {}
    return {"X-API-Key": settings.algorithm_api_key}


def _url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def _canonical_health_base_url(base_url: str) -> str:
    """Normalize loopback health targets without consulting proxy settings."""

    value = str(base_url or "").strip()
    if not value:
        return ""
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return value.rstrip("/")
    if parsed.hostname.lower() != "localhost":
        return value.rstrip("/")
    port = f":{parsed.port}" if parsed.port is not None else ""
    return urlunsplit((parsed.scheme, f"127.0.0.1{port}", parsed.path.rstrip("/"), "", ""))


def _valid_health_payload(raw: Any) -> bool:
    """Accept explicit provider health contracts and fail closed otherwise."""

    if not isinstance(raw, dict):
        return False
    data = raw.get("data")
    if isinstance(data, dict) and data.get("ok") is True:
        return True
    if raw.get("ok") is True:
        return True
    status = str(raw.get("status") or raw.get("state") or "").strip().lower()
    return status in {"ok", "healthy", "up", "ready", "online"}


def _download_url(base_url: str, path: str, value: str) -> str:
    safe = quote(str(value).strip().lstrip("/"), safe="/")
    return _url(base_url, f"{path.rstrip('/')}/{safe}")


def _response_payload(resp: httpx.Response) -> JsonDict:
    try:
        raw: Any = resp.json()
    except ValueError:
        raw = {"text": resp.text}
    downstream_message = None
    if isinstance(raw, dict):
        for key in ("message", "msg", "detail", "error"):
            value = raw.get(key)
            if value:
                downstream_message = str(value)
                break
    return {
        "ok": 200 <= resp.status_code < 300,
        "status_code": resp.status_code,
        "raw": raw,
        "error_type": None if 200 <= resp.status_code < 300 else "http_error",
        "message": None
        if 200 <= resp.status_code < 300
        else downstream_message or f"downstream returned HTTP {resp.status_code}",
    }


def _binary_response_payload(resp: httpx.Response) -> JsonDict:
    return {
        "ok": 200 <= resp.status_code < 300,
        "status_code": resp.status_code,
        "content": resp.content if 200 <= resp.status_code < 300 else b"",
        "content_type": resp.headers.get("content-type"),
        "error_type": None if 200 <= resp.status_code < 300 else "http_error",
        "message": None if 200 <= resp.status_code < 300 else f"downstream returned HTTP {resp.status_code}",
    }


def _request(
    method: str,
    base_url: str,
    path: str,
    *,
    read_timeout_seconds: float | None = None,
    **kwargs: Any,
) -> JsonDict:
    try:
        with httpx.Client(timeout=_timeout(read_timeout_seconds), headers=_headers()) as client:
            resp = client.request(method, _url(base_url, path), **kwargs)
        return _response_payload(resp)
    except httpx.TimeoutException as exc:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "timeout",
            "message": f"downstream request timed out: {exc}",
        }
    except httpx.RequestError as exc:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "service_unavailable",
            "message": f"downstream service unavailable: {exc}",
        }


def _request_summary(data: dict[str, str], files: list[tuple[str, tuple[str, Any, str]]]) -> JsonDict:
    return {
        "field_names": {
            "data": sorted(data.keys()),
            "files": [field_name for field_name, _ in files],
        },
        "params": dict(data),
        "files": [
            {
                "field_name": field_name,
                "filename": file_tuple[0],
                "content_type": file_tuple[2],
                "size_bytes": _file_content_length(file_tuple[1]),
            }
            for field_name, file_tuple in files
        ],
    }


def _file_content_length(value: Any) -> int | None:
    if isinstance(value, (bytes, bytearray)):
        return len(value)
    name = getattr(value, "name", None)
    if not name:
        return None
    try:
        path = Path(str(name))
        if path.exists() and path.is_file():
            return path.stat().st_size
    except OSError:
        return None
    return None


def _guess_content_type(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".tif", ".tiff"}:
        return "image/tiff"
    if suffix == ".zip":
        return "application/zip"
    guessed, _ = mimetypes.guess_type(path.name)
    return guessed or "application/octet-stream"


def _request_with_summary(method: str, base_url: str, path: str, summary: JsonDict, **kwargs: Any) -> JsonDict:
    result = _request(method, base_url, path, **kwargs)
    result["request_summary"] = summary
    return result


def _download_binary(base_url: str, path: str, value: str) -> JsonDict:
    try:
        with httpx.Client(timeout=_timeout(), headers=_headers()) as client:
            resp = client.get(_download_url(base_url, path, value))
        return _binary_response_payload(resp)
    except httpx.TimeoutException as exc:
        return {
            "ok": False,
            "status_code": None,
            "content": b"",
            "content_type": None,
            "error_type": "timeout",
            "message": f"downstream download timed out: {exc}",
        }
    except httpx.RequestError as exc:
        return {
            "ok": False,
            "status_code": None,
            "content": b"",
            "content_type": None,
            "error_type": "service_unavailable",
            "message": f"downstream service unavailable: {exc}",
        }


def check_algorithm_health(service_key: str, base_url: str) -> JsonDict:
    start = perf_counter()
    canonical_base_url = _canonical_health_base_url(base_url)
    if not canonical_base_url:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "not_configured",
            "message": "downstream health base URL is not configured",
            "service_key": service_key,
            "base_url": canonical_base_url,
            "latency_ms": None,
        }
    try:
        # Provider URLs are explicit deployment configuration.  Do not let the
        # process-wide LLM proxy environment reroute service-to-service health
        # probes; unavailable providers still fail closed below.
        with httpx.Client(timeout=_timeout(), headers=_headers(), trust_env=False) as client:
            resp = client.get(_url(canonical_base_url, "/api/health"))
        payload = _response_payload(resp)
        if payload.get("ok") and not _valid_health_payload(payload.get("raw")):
            payload.update(
                {
                    "ok": False,
                    "error_type": "malformed_payload",
                    "message": "downstream health payload is malformed",
                }
            )
        payload.update(
            {
                "service_key": service_key,
                "base_url": canonical_base_url,
                "latency_ms": int((perf_counter() - start) * 1000),
            }
        )
        return payload
    except httpx.TimeoutException as exc:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "timeout",
            "message": f"downstream health check timed out: {exc}",
            "service_key": service_key,
            "base_url": canonical_base_url,
            "latency_ms": None,
        }
    except httpx.RequestError as exc:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "service_unavailable",
            "message": f"downstream service unavailable: {exc}",
            "service_key": service_key,
            "base_url": canonical_base_url,
            "latency_ms": None,
        }


def get_algorithm_hub_services() -> JsonDict:
    if not settings.algorithm_hub_base_url:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "not_configured",
            "message": "ALGORITHM_HUB_BASE_URL is not configured",
        }
    return _request("GET", settings.algorithm_hub_base_url, "/api/services")


def _scalar_form_value(value: Any, field_name: str | None = None) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if field_name in {"Ns", "DAT", "levels"} and isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _coerce_upload_file(value: Any, fallback_content_type: str = "application/octet-stream") -> tuple[str, bytes, str] | None:
    if not isinstance(value, dict):
        return None
    filename = Path(str(value.get("filename") or "upload.bin")).name
    content = value.get("content")
    if isinstance(content, bytearray):
        content = bytes(content)
    if not isinstance(content, bytes):
        return None
    content_type = str(value.get("content_type") or fallback_content_type)
    return filename, content, content_type


def _multipart_post(
    base_url: str,
    path: str,
    payload: JsonDict,
    file_aliases: dict[str, str],
    *,
    read_timeout_seconds: float | None = None,
) -> JsonDict:
    data: dict[str, str] = {}
    file_paths: dict[str, str] = {}
    files: list[tuple[str, tuple[str, Any, str]]] = []
    file_handles: list[Any] = []

    upload_files = payload.get("_upload_files")
    if isinstance(upload_files, dict):
        for field_name, descriptor in upload_files.items():
            if isinstance(descriptor, dict) and descriptor.get("path"):
                file_paths[field_name] = str(descriptor["path"])
                continue
            upload_file = _coerce_upload_file(descriptor)
            if upload_file:
                files.append((field_name, upload_file))

    for key, value in payload.items():
        if key == "_upload_files":
            continue
        if value in (None, [], {}) or (value == "" and key != "level_ranges"):
            continue
        if key in file_aliases:
            file_paths[file_aliases[key]] = str(value)
            continue
        if isinstance(value, (str, int, float, bool)):
            data[key] = _scalar_form_value(value, key)

    try:
        for field_name, raw_path in file_paths.items():
            path_obj = Path(raw_path)
            if not path_obj.exists() or not path_obj.is_file():
                return {
                    "ok": False,
                    "status_code": None,
                    "raw": None,
                    "error_type": "file_not_found",
                    "message": f"upload file not found: {raw_path}",
                    "request_summary": _request_summary(data, files),
                }
            handle = path_obj.open("rb")
            file_handles.append(handle)
            files.append((field_name, (path_obj.name, handle, _guess_content_type(path_obj))))
        try:
            return _request_with_summary(
                "POST",
                base_url,
                path,
                _request_summary(data, files),
                read_timeout_seconds=read_timeout_seconds,
                data=data,
                files=files,
            )
        finally:
            for handle in file_handles:
                handle.close()
    except OSError as exc:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "file_error",
            "message": f"failed to read upload file: {exc}",
            "request_summary": _request_summary(data, files),
        }


def start_cultivation_plan(payload: JsonDict) -> JsonDict:
    return _request(
        "POST",
        settings.cultivation_algorithm_base_url,
        "/api/full-plan/pdf/save",
        json=payload,
    )


def get_cultivation_progress(task_id: str) -> JsonDict:
    return _request("GET", settings.cultivation_algorithm_base_url, f"/api/progress/{task_id}")


def get_cultivation_pdf_download_url(report_id: str) -> str:
    return _download_url(settings.cultivation_algorithm_base_url, "/api/download/pdf", report_id)


def get_cultivation_json_download_url(report_id: str) -> str:
    return _download_url(settings.cultivation_algorithm_base_url, "/api/download/json", report_id)


def start_rgb_fertilizer(payload: JsonDict) -> JsonDict:
    allowed_fields = {
        "image_path",
        "image_file_path",
        "input_file_path",
        "boundary_file_path",
        "fertilizer_type",
        "nitrogen_percent",
        "Ns",
        "DAT",
        "levels",
        "level_rates",
        "level_ranges",
        "classification_mode",
        "actual_area_mu",
        "global_min",
        "global_max",
        "generate_level_raster",
        "skip_classification",
        "x_mode",
        "xMode",
        "pnc_scale",
        "pncScale",
        "veg_index_mode",
        "vegIndexMode",
        "crop_variety",
        "_upload_files",
    }
    downstream_payload = {key: value for key, value in payload.items() if key in allowed_fields}
    downstream_payload.setdefault("levels", 3)
    downstream_payload.setdefault("x_mode", "r-b")
    downstream_payload.setdefault("pnc_scale", 10.0)
    downstream_payload.setdefault("veg_index_mode", "exg")
    downstream_payload.setdefault("crop_variety", "general")
    downstream_payload.setdefault("level_ranges", "")
    if downstream_payload.get("fertilizer_type") != "custom":
        downstream_payload.pop("nitrogen_percent", None)
    if isinstance(downstream_payload.get("_upload_files"), dict):
        downstream_payload["_upload_files"] = {
            "boundary_file" if key in {"boundary", "boundary_file"} else key: value
            for key, value in downstream_payload["_upload_files"].items()
            if key in ("image", "boundary", "boundary_file")
        }
    return _multipart_post(
        settings.rgb_fertilizer_base_url,
        "/api/start-prescription",
        downstream_payload,
        {
            "image_path": "image",
            "image_file_path": "image",
            "input_file_path": "image",
            "boundary_file_path": "boundary_file",
        },
    )


def get_rgb_progress(task_id: str) -> JsonDict:
    return _request("GET", settings.rgb_fertilizer_base_url, f"/api/progress/{task_id}")


def get_rgb_download_url(task_path: str) -> str:
    return _download_url(settings.rgb_fertilizer_base_url, "/api/download-zip", task_path)


def download_rgb_zip(task_path: str) -> JsonDict:
    return _download_binary(settings.rgb_fertilizer_base_url, "/api/download-zip", task_path)


def start_uav_multispectral_fertilizer(payload: JsonDict) -> JsonDict:
    return _multipart_post(
        settings.uav_multispectral_base_url,
        "/api/start-prescription",
        payload,
        {
            "image_path": "image",
            "image_file_path": "image",
            "input_file_path": "image",
            "image_r_path": "image_r",
            "image_g_path": "image_g",
            "image_b_path": "image_b",
            "image_re_path": "image_re",
            "image_nir_path": "image_nir",
        },
    )


def get_uav_progress(task_id: str) -> JsonDict:
    return _request("GET", settings.uav_multispectral_base_url, f"/api/progress/{task_id}")


def get_uav_download_url(rel_path: str) -> str:
    if str(rel_path).startswith("api/download-zip/") or str(rel_path).startswith("/api/download-zip/"):
        clean = str(rel_path).lstrip("/").removeprefix("api/download-zip/")
        return _download_url(settings.uav_multispectral_base_url, "/api/download-zip", clean)
    return _download_url(settings.uav_multispectral_base_url, "/download", rel_path)


def get_uav_zip_download_url(task_path: str) -> str:
    return _download_url(settings.uav_multispectral_base_url, "/api/download-zip", task_path)


def start_satellite_fertilizer(payload: JsonDict) -> JsonDict:
    return _request(
        "POST",
        settings.satellite_fertilizer_base_url,
        "/api/gen-rx-from-auto",
        json=payload,
    )


def get_satellite_progress(task_id: str) -> JsonDict:
    return _request("GET", settings.satellite_fertilizer_base_url, f"/api/progress/{task_id}")


def get_satellite_report(task_id: str) -> JsonDict:
    return _request("GET", settings.satellite_fertilizer_base_url, f"/api/report/{task_id}")


def get_satellite_download_url(rel_path: str) -> str:
    return _download_url(settings.satellite_fertilizer_base_url, "/download", rel_path)


def predict_rice_phenology(payload: JsonDict) -> JsonDict:
    return _request(
        "POST",
        settings.rice_phenology_base_url,
        "/api/predict",
        json=payload,
    )


def request_json(
    method: str,
    base_url: str,
    path: str,
    payload: JsonDict | None = None,
    *,
    read_timeout_seconds: float | None = None,
) -> JsonDict:
    kwargs: dict[str, Any] = {}
    if payload is not None:
        kwargs["json"] = payload
    return _request(
        method,
        base_url,
        path,
        read_timeout_seconds=read_timeout_seconds,
        **kwargs,
    )


def post_multipart(
    base_url: str,
    path: str,
    payload: JsonDict,
    file_aliases: dict[str, str] | None = None,
    *,
    read_timeout_seconds: float | None = None,
) -> JsonDict:
    return _multipart_post(
        base_url,
        path,
        payload,
        file_aliases or {},
        read_timeout_seconds=read_timeout_seconds,
    )


def get_runtime_manifest(base_url: str) -> JsonDict:
    if not base_url:
        return {
            "ok": False,
            "status_code": None,
            "raw": None,
            "error_type": "not_configured",
            "message": "algorithm base URL is not configured",
        }
    return _request("GET", base_url, "/api/manifest")
