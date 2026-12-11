"""Satellite authority: scoped AOI and native file registration, never client paths."""

from __future__ import annotations
import hashlib, json, math, re, uuid
from datetime import date
from pathlib import Path
from fastapi import HTTPException
from sqlalchemy import select, update
from app.core.config import settings
from app.db.models import SourceAuthority, utc_now
from app.db.session import get_session_factory
from app.adapters import algorithm_client
from app.adapters.algorithm_adapters import algorithm_adapter_registry
from app.services import data_scope_service, authorization_service

from app.services.algorithm_runtime_identity_service import (
    SATELLITE_SOURCE_CHECKPOINT as SATELLITE_SOURCE_COMMIT,
)

MODES = {"satellite_auto_stac", "satellite_upload"}


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()
    ).hexdigest()


def adapter():
    return algorithm_adapter_registry.get("satellite_fertilization")


def runtime_identity():
    if not settings.algorithm_result_artifact_root:
        raise HTTPException(409, "SATELLITE_ARTIFACT_STORAGE_REQUIRED")
    result = algorithm_client.request_json("GET", adapter().base_url, "/api/version")
    raw = result.get("raw") or {}
    data = raw.get("data", raw)
    if (
        not result.get("ok")
        or data.get("source_commit") != SATELLITE_SOURCE_COMMIT
        or data.get("source_worktree_dirty") is not False
    ):
        raise HTTPException(409, "SATELLITE_RUNTIME_SOURCE_IDENTITY_REQUIRED")
    if data.get("entrypoint") != "satellite_fertilizer/web_app.py" or not re.fullmatch(
        r"[0-9a-f]{64}", str(data.get("entrypoint_sha256") or "")
    ):
        raise HTTPException(409, "SATELLITE_RUNTIME_SOURCE_IDENTITY_REQUIRED")
    return {
        "commit": data["source_commit"],
        "entrypoint_sha256": data["entrypoint_sha256"],
        "provider": "element84-earth-search",
        "contract": "satellite-formal-sync-v1",
    }


def authorize(user, scope):
    authorization_service.require_farm_management(user)
    if not scope.farm_id or not scope.season_id:
        raise HTTPException(422, "SATELLITE_FARM_SEASON_REQUIRED")
    if len(scope.fields) > 1:
        raise HTTPException(422, "SATELLITE_CONTEXT_FIELD_AT_MOST_ONE")
    field_id = scope.fields[0].field_id if scope.fields else None
    with get_session_factory()() as db:
        data_scope_service.ensure_resource_scope_for_user(
            db,
            user,
            farm_id=scope.farm_id,
            field_id=field_id,
            season_id=scope.season_id,
        )
    return {
        "farm_id": scope.farm_id,
        "season_id": scope.season_id,
        "field_id": field_id,
    }


def geometry(value):
    from shapely.geometry import shape, mapping

    if (
        not isinstance(value, dict)
        or value.get("type") not in {"Polygon", "MultiPolygon"}
        or set(value) - {"type", "coordinates"}
    ):
        raise HTTPException(422, "AOI_GEOMETRY_REQUIRED")
    try:
        text = json.dumps(value, allow_nan=False)
        if len(text) > 500000:
            raise ValueError("AOI size")
        geom = shape(value)
        if geom.is_empty or not geom.is_valid or geom.area <= 0:
            raise ValueError("invalid AOI")
        x1, y1, x2, y2 = geom.bounds
        if not (-180 <= x1 < x2 <= 180 and -90 <= y1 < y2 <= 90):
            raise ValueError("EPSG:4326 required")
        return json.loads(json.dumps(mapping(geom)))
    except (ValueError, TypeError, KeyError, IndexError):
        raise HTTPException(422, "AOI_GEOMETRY_INVALID") from None


def _asset(db, user, asset_id):
    authorization_service.require_farm_management(user)
    return data_scope_service.ensure_imagery_asset_access_for_user(db, user, asset_id)


def inspect_asset(asset):
    import rasterio
    from rasterio.warp import transform_bounds

    try:
        with Path(asset.storage_path).open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum != asset.file_hash:
            raise HTTPException(409, "ASSET_CONTENT_CHANGED")
        with rasterio.open(asset.storage_path) as image:
            if not image.crs or image.count < 3:
                raise HTTPException(409, "SATELLITE_GEOREFERENCED_BANDS_REQUIRED")
            bounds = transform_bounds(image.crs, "EPSG:4326", *image.bounds)
            return {
                "checksum": checksum,
                "band_count": image.count,
                "band_descriptions": list(image.descriptions),
                "crs": image.crs.to_string(),
                "bounds": list(bounds),
                "width": image.width,
                "height": image.height,
            }
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(409, "SATELLITE_ASSET_UNREADABLE") from None


def _binding_key(user, asset_id):
    return digest([user.org_id, "satellite_file", asset_id])


def _binding(db, user, asset_id):
    return db.scalar(
        select(SourceAuthority).where(
            SourceAuthority.active_key == _binding_key(user, asset_id)
        )
    )


def prepare_asset(asset_id, user, refresh=False):
    source = runtime_identity()
    with get_session_factory()() as db:
        asset = _asset(db, user, asset_id)
        metadata = inspect_asset(asset)
        existing = _binding(db, user, asset_id)
        if (
            not refresh
            and existing
            and existing.source_version == source["commit"]
            and existing.source_fingerprint == metadata["checksum"]
        ):
            return json.loads(existing.payload_json)
    descriptor = {
        "filename": Path(asset.storage_path).name,
        "content": Path(asset.storage_path).read_bytes(),
        "content_type": "image/tiff",
    }
    response = algorithm_client.post_multipart(
        adapter().base_url,
        "/api/upload-preview-sr",
        {"_upload_files": {"image": descriptor}},
        read_timeout_seconds=settings.satellite_algorithm_read_timeout_seconds,
    )
    raw = response.get("raw") or {}
    data = raw.get("data", raw)
    file_id = data.get("file_id")
    if not response.get("ok") or not re.fullmatch(r"[0-9a-f]{32}", str(file_id or "")):
        raise HTTPException(502, "SATELLITE_PREVIEW_REGISTRATION_FAILED")
    payload = {
        "asset_id": asset_id,
        "file_id": file_id,
        "source_commit": source["commit"],
        "asset_checksum": metadata["checksum"],
        "metadata": metadata,
        "preview_url": f"/api/agent/algorithm-tools/satellite/assets/{asset_id}/preview",
    }
    with get_session_factory()() as db:
        _asset(db, user, asset_id)
        db.execute(
            update(SourceAuthority)
            .where(SourceAuthority.active_key == _binding_key(user, asset_id))
            .values(
                active_key=None,
                invalidated_at=utc_now(),
                invalidation_reason="native registration refreshed",
                invalidated_by=user.user_id,
            )
        )
        db.add(
            SourceAuthority(
                version=uuid.uuid4().hex,
                org_id=user.org_id,
                kind="satellite_file",
                resource_id=asset_id,
                active_key=_binding_key(user, asset_id),
                source_fingerprint=metadata["checksum"],
                source_ref="native-file:" + file_id,
                source_version=source["commit"],
                payload_json=json.dumps(payload),
                confirmed_by=user.user_id,
                confirmer_role=user.role,
            )
        )
        db.commit()
    return payload


def registered_asset(asset_id, user):
    with get_session_factory()() as db:
        asset = _asset(db, user, asset_id)
        row = _binding(db, user, asset_id)
        if not row:
            raise HTTPException(409, "SATELLITE_ASSET_PREVIEW_REQUIRED")
        payload = json.loads(row.payload_json)
        if (
            row.source_version != SATELLITE_SOURCE_COMMIT
            or row.source_fingerprint != asset.file_hash
        ):
            raise HTTPException(409, "SATELLITE_ASSET_REGISTRATION_STALE")
        return asset, payload


def preview_asset(asset_id, user):
    _, payload = registered_asset(asset_id, user)
    result = algorithm_client._download_binary(
        adapter().base_url, "/api/aoi-preview", payload["file_id"]
    )
    if not result.get("ok"):
        raise HTTPException(409, "SATELLITE_NATIVE_FILE_EXPIRED_PREPARE_AGAIN")
    return result["content"]


def search_scenes(envelope, user):
    if (
        envelope.tool != "satellite_fertilization"
        or envelope.mode != "satellite_auto_stac"
    ):
        raise HTTPException(422, "SATELLITE_AUTO_MODE_REQUIRED")
    authorize(user, envelope.scope)
    source = runtime_identity()
    aoi = geometry(envelope.scope.geometry)
    params = envelope.parameters
    dates(params)
    cloud = params.get("max_cloud_cover", 15)
    if (
        isinstance(cloud, bool)
        or not isinstance(cloud, (int, float))
        or not 0 <= cloud <= 100
    ):
        raise HTTPException(422, "SATELLITE_CLOUD_LIMIT_INVALID")
    result = algorithm_client.request_json(
        "POST",
        adapter().base_url,
        "/api/satellite/scenes",
        {
            "aoi_geojson": aoi,
            "date_start": params["date_start"],
            "date_end": params["date_end"],
            "max_cloud_cover": cloud,
        },
        read_timeout_seconds=120,
    )
    raw = result.get("raw") or {}
    data = raw.get("data", raw)
    if not result.get("ok"):
        raise HTTPException(502, "SATELLITE_DATA_SOURCE_UNAVAILABLE")
    candidates = [
        {
            k: row.get(k)
            for k in ["id", "shoot_date", "cloud_cover", "provider", "quality_status"]
        }
        for row in data.get("candidate_scenes", [])
        if isinstance(row, dict)
    ]
    return {
        "available": bool(candidates),
        "candidate_scenes": candidates,
        "source": source,
        "code": data.get("code"),
        "raster_acquired": False,
    }


def dates(params):
    try:
        start = date.fromisoformat(params["date_start"])
        end = date.fromisoformat(params["date_end"])
        if start > end:
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise HTTPException(422, "SATELLITE_DATE_RANGE_INVALID") from None


def resolve(envelope, user):
    from app.services.algorithm_submission_service import (
        AuthorizedInputs,
        input_blockers,
    )
    from app.services.fertilizer_dose_control_service import (
        normalize_fertilizer_algorithm_inputs,
    )

    reasons = input_blockers(envelope)
    scope = authorize(user, envelope.scope)
    if envelope.mode not in MODES:
        raise HTTPException(409, "SATELLITE_MODE_NOT_FORMAL")
    aoi = geometry(envelope.scope.geometry)
    scope["geometry"] = aoi
    source = runtime_identity()
    params = dict(envelope.parameters)
    try:
        digest(params)
    except (ValueError, TypeError):
        raise HTTPException(422, "BUSINESS_PARAMETERS_INVALID") from None
    required = {
        "fertilizer_type",
        "nitrogen_percent",
        "DAT",
        "crop_type",
        "baseline_mode",
        "Ns",
        "dose_control_mode",
    }
    allowed = required | {
        "R_product",
        "region_code",
        "min_rate_kg_per_mu",
        "max_rate_kg_per_mu",
    }
    allowed |= (
        {
            "date_start",
            "date_end",
            "max_cloud_cover",
            "preferred_scene_id",
            "target_fertilization_date",
            "max_scene_age_days",
            "qualitative_cloud_threshold",
        }
        if envelope.mode == "satellite_auto_stac"
        else {"band_mapping"}
    )
    if params.keys() - allowed:
        reasons.append("UNSUPPORTED_BUSINESS_PARAMETER")
    reasons.extend("INPUT_MISSING:" + key for key in sorted(required - params.keys()))
    if envelope.parameter_source_ref not in (None, "explicit-user-input"):
        reasons.append("PARAMETER_SOURCE_NOT_CONNECTED")
    try:
        for key, low, high in [
            ("nitrogen_percent", 0.01, 100),
            ("DAT", 0, 365),
            ("Ns", 0, 1000),
        ]:
            value = params.get(key)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not low <= value <= high
            ):
                raise ValueError()
        if (
            params["DAT"] != int(params["DAT"])
            or params.get("crop_type") not in {"rice", "wheat"}
            or params.get("baseline_mode") not in {"nitrogen_target", "product_rate"}
            or params.get("fertilizer_type")
            not in {"urea", "custom", "compound", "ammonium_bicarbonate"}
        ):
            raise ValueError()
        if params.get("baseline_mode") == "product_rate" and (
            isinstance(params.get("R_product"), bool)
            or not isinstance(params.get("R_product"), (int, float))
            or not math.isfinite(params["R_product"])
            or params["R_product"] <= 0
        ):
            raise ValueError()
        native = normalize_fertilizer_algorithm_inputs(envelope.tool, params)
    except (ValueError, TypeError, KeyError):
        reasons.append("BUSINESS_PARAMETERS_INVALID")
        native = dict(params)
    versions = {
        "consumer_contract": "satellite-formal-sync-v1",
        "algorithm_source": source,
        "parameter_snapshot": digest(params),
    }
    assets = []
    if envelope.mode == "satellite_auto_stac":
        dates(params)
        if envelope.assets:
            reasons.append("SATELLITE_AUTO_ASSET_CONFLICT")
        cloud = params.get("max_cloud_cover")
        if (
            isinstance(cloud, bool)
            or not isinstance(cloud, (int, float))
            or not 0 <= cloud <= 100
        ):
            reasons.append("SATELLITE_CLOUD_LIMIT_INVALID")
        native["aoi_geojson"] = aoi
    else:
        if len(envelope.assets) != 1:
            reasons.append("SATELLITE_ONE_ASSET_REQUIRED")
        elif envelope.assets[0].role == "image":
            asset, binding = registered_asset(envelope.assets[0].asset_id, user)
            with get_session_factory()() as db:
                data_scope_service.ensure_imagery_asset_in_context(
                    asset,
                    farm_id=scope["farm_id"],
                    season_id=scope["season_id"],
                    field_id=scope["field_id"],
                )
            info = inspect_asset(asset)
            mapping = params.get("band_mapping")
            if (
                not isinstance(mapping, dict)
                or set(mapping) != {"red", "rededge", "nir"}
                or any(
                    isinstance(v, bool)
                    or not isinstance(v, int)
                    or not 1 <= v <= info["band_count"]
                    for v in mapping.values()
                )
                or len(set(mapping.values())) != 3
            ):
                reasons.append("SATELLITE_BAND_MAPPING_REQUIRED")
            from shapely.geometry import shape, box

            if not shape(aoi).intersects(box(*info["bounds"])):
                reasons.append("SATELLITE_AOI_NO_INTERSECTION")
            assets = [
                {
                    "asset_id": asset.asset_id,
                    "role": "image",
                    "version": asset.file_hash,
                    "source": asset.source_type or "registered-upload",
                    "native_file_id": binding["file_id"],
                }
            ]
            versions["registered_asset"] = {
                "file_id": binding["file_id"],
                "checksum": info["checksum"],
                "source_commit": binding["source_commit"],
            }
            native.pop("band_mapping", None)
            native["file_id"] = binding["file_id"]
            native["band_mapping_json"] = json.dumps(mapping)
            native["clip_aoi_geojson"] = json.dumps(aoi)
    native["push_mode"] = "local_qr"
    return AuthorizedInputs(
        org_id=user.org_id,
        user_id=user.user_id,
        tool=envelope.tool,
        mode=envelope.mode,
        algorithm_version=adapter().algorithm_version,
        assets=assets,
        scope=scope,
        parameters=params,
        source_versions=versions,
        native_inputs=native,
        blockers=list(dict.fromkeys(reasons)),
        executable=not reasons,
    )


def cache_result_artifacts(result):
    """Copy only declared artifacts from the configured native origin.

    Local paths remain server-only. A partial download cannot authorize reuse.
    """
    from urllib.parse import urlsplit, unquote
    from app.adapters.algorithm_adapters import _unwrap

    data = _unwrap(result.raw_response)
    declarations = data.get("download_assets") or {}
    qualitative = data.get("mode") == "qualitative"
    root = Path(settings.algorithm_result_artifact_root).resolve()
    target = root / "satellite" / uuid.uuid4().hex
    target.mkdir(parents=True, exist_ok=False)
    artifacts = []
    seen = set()
    for key in (
        "render",
        "preview",
        "execution",
        "package",
        "source_imagery",
        "analysis_cloud_masked",
    ):
        if qualitative and key in {"execution", "package"}:
            continue
        item = declarations.get(key)
        if not isinstance(item, dict) or not item.get("url"):
            continue
        parsed = urlsplit(item["url"])
        base = urlsplit(adapter().base_url)
        if (
            parsed.query
            or parsed.fragment
            or (
                parsed.netloc
                and (parsed.scheme, parsed.netloc) != (base.scheme, base.netloc)
            )
        ):
            raise HTTPException(502, "SATELLITE_ARTIFACT_REFERENCE_UNSAFE")
        path = unquote(parsed.path)
        if (
            not path.startswith(("/download/", "/api/rx-download/", "/_out/"))
            or ".." in path.split("/")
            or "\\" in path
        ):
            raise HTTPException(502, "SATELLITE_ARTIFACT_REFERENCE_UNSAFE")
        name = Path(path).name
        if name in seen:
            continue
        seen.add(name)
        downloaded = algorithm_client._download_binary(adapter().base_url, "", path)
        if not downloaded.get("ok") or not downloaded.get("content"):
            raise HTTPException(502, "SATELLITE_ARTIFACT_DOWNLOAD_FAILED")
        content = downloaded["content"]
        local = target / name
        local.write_bytes(content)
        role = (
            "qualitative_zones" if qualitative else str(item.get("role") or "evidence")
        )
        artifacts.append(
            {
                "artifact_type": (
                    "zip_bundle" if name.lower().endswith(".zip") else "thematic_map"
                ),
                "artifact_role": role,
                "file_name": name,
                "mime_type": downloaded.get("content_type"),
                "size_bytes": len(content),
                "checksum_sha256": hashlib.sha256(content).hexdigest(),
            }
        )
        result.local_artifact_paths[name] = str(local)
    if not artifacts:
        raise HTTPException(502, "SATELLITE_ACTUAL_ARTIFACT_REQUIRED")
    result.artifacts = artifacts


def result_map(task_id, user, *, image=False):
    """Read an authorized result; render a display-only PNG from its real raster."""
    import io
    import numpy as np
    import rasterio
    from rasterio.warp import transform_bounds
    from PIL import Image
    from app.services import algorithm_registry_service, algorithm_results_service

    task = algorithm_registry_service.get_task(
        task_id, refresh=False, current_user=user
    )
    if (task.algorithm_key or task.algorithm_id) != "satellite_fertilization":
        raise HTTPException(404, "SATELLITE_RESULT_REQUIRED")
    cached = algorithm_results_service._find_cached(task_id)
    if not cached:
        raise HTTPException(404, "RESULT_NOT_READY")
    result, files = cached
    data_scope_service.ensure_algorithm_result_access_for_user(user, result, task)
    file = next(
        (f for f in files if f.file_name.lower().endswith((".tif", ".tiff"))), None
    )
    if not file:
        raise HTTPException(404, "RESULT_RASTER_UNAVAILABLE")
    path, status = algorithm_results_service._local_file_status(file)
    if status != "available" or not path:
        raise HTTPException(409, "RESULT_RASTER_UNAVAILABLE")
    with rasterio.open(path) as src:
        bounds = list(transform_bounds(src.crs, "EPSG:4326", *src.bounds))
        qualitative = result.summary.get("qualitative_degradation") is True
        if not image:
            return {
                "bounds": bounds,
                "mode": "qualitative" if qualitative else "quantitative",
                "image_url": f"/api/agent/algorithm-tools/satellite/results/{task_id}/map.png",
                "display_only": True,
            }
        scale = min(1, 1024 / max(src.width, src.height))
        values = src.read(
            1,
            out_shape=(max(1, int(src.height * scale)), max(1, int(src.width * scale))),
            masked=True,
        )
        values = values.astype(float)
        valid = ~np.ma.getmaskarray(values) & np.isfinite(values.filled(np.nan))
        array = values.filled(0).astype(float)
        rgba = np.zeros((*array.shape, 4), dtype=np.uint8)
        if valid.any():
            low = float(array[valid].min())
            high = float(array[valid].max())
            norm = (array - low) / max(high - low, 1e-9)
            palette = np.array(
                [
                    [32, 92, 67],
                    [91, 155, 83],
                    [171, 199, 108],
                    [238, 196, 102],
                    [203, 120, 63],
                ],
                dtype=np.uint8,
            )
            index = np.clip(np.floor(norm * 4), 0, 4).astype(int)
            rgba[:, :, :3] = palette[index]
            rgba[:, :, 3] = valid.astype(np.uint8) * 220
        buf = io.BytesIO()
        Image.fromarray(rgba).save(buf, format="PNG")
        return buf.getvalue()
