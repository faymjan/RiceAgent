from __future__ import annotations

import json
import hashlib
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.adapters.local_storage import copy_stream_with_hash, ensure_dir, move_file, safe_filename
from app.core.config import settings
from app.schemas.imagery import (
    FarmCreate,
    FarmResponse,
    FieldCreate,
    FieldResponse,
    GrowingSeasonCreate,
    GrowingSeasonResponse,
    ImageryAssetResponse,
)
from app.services.auth_context_service import CurrentUserContext


_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def _index_path() -> Path:
    return Path(settings.imagery_registry_index_path)


def _storage_root() -> Path:
    return Path(settings.imagery_storage_root)


def _empty_index() -> dict[str, dict[str, Any]]:
    return {"farms": {}, "fields": {}, "seasons": {}, "assets": {}}


def _load_index() -> dict[str, dict[str, Any]]:
    path = _index_path()
    if not path.exists():
        return _empty_index()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"imagery registry index is invalid: {exc}") from exc
    merged = _empty_index()
    for key in merged:
        if isinstance(data.get(key), dict):
            merged[key] = data[key]
    return merged


def _save_index(data: dict[str, dict[str, Any]]) -> None:
    path = _index_path()
    ensure_dir(path.parent)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _require_same_org(record: dict[str, Any], current_user: CurrentUserContext, *, resource: str) -> None:
    if record.get("org_id") != current_user.org_id:
        raise HTTPException(status_code=404, detail=f"{resource} not found")


def _ensure_registry_farm_access(
    data: dict[str, dict[str, Any]],
    farm_id: str,
    current_user: CurrentUserContext,
    db: Session,
) -> dict[str, Any]:
    from app.services import user_assignment_scope_service

    record = data["farms"].get(farm_id)
    if not isinstance(record, dict):
        raise HTTPException(status_code=404, detail=f"farm not found: {farm_id}")
    _require_same_org(record, current_user, resource="farm")
    user_assignment_scope_service.ensure_farm_assigned_for_user(current_user, farm_id, db=db)
    return record


def _ensure_registry_field_access(
    data: dict[str, dict[str, Any]],
    field_id: str,
    current_user: CurrentUserContext,
    db: Session,
) -> dict[str, Any]:
    from app.services import user_assignment_scope_service

    record = data["fields"].get(field_id)
    if not isinstance(record, dict):
        raise HTTPException(status_code=404, detail=f"field not found: {field_id}")
    _require_same_org(record, current_user, resource="field")
    farm_id = str(record.get("farm_id") or "")
    _ensure_registry_farm_access(data, farm_id, current_user, db)
    user_assignment_scope_service.ensure_field_assigned_for_user(
        current_user,
        farm_id,
        field_id,
        db=db,
    )
    return record


def _ensure_registry_season_access(
    data: dict[str, dict[str, Any]],
    season_id: str,
    current_user: CurrentUserContext,
    db: Session,
) -> dict[str, Any]:
    record = data["seasons"].get(season_id)
    if not isinstance(record, dict):
        raise HTTPException(status_code=404, detail=f"season not found: {season_id}")
    _require_same_org(record, current_user, resource="season")
    farm_id = str(record.get("farm_id") or "")
    field_id = str(record.get("field_id") or "")
    field = _ensure_registry_field_access(data, field_id, current_user, db)
    if field.get("farm_id") != farm_id:
        raise HTTPException(status_code=403, detail="season is outside requested field scope")
    _ensure_registry_farm_access(data, farm_id, current_user, db)
    return record


def create_farm(req: FarmCreate, *, current_user: CurrentUserContext) -> FarmResponse:
    with _LOCK:
        data = _load_index()
        now = _now()
        farm_id = _new_id("farm")
        record = req.model_dump()
        record.update(
            {
                "farm_id": farm_id,
                "org_id": current_user.org_id,
                "created_by": current_user.user_id,
                "created_at": now,
                "updated_at": now,
            }
        )
        data["farms"][farm_id] = record
        _save_index(data)
        return FarmResponse.model_validate(record)


def list_farms() -> list[FarmResponse]:
    data = _load_index()
    return [FarmResponse.model_validate(item) for item in data["farms"].values()]


def list_farms_for_user(current_user: CurrentUserContext, db: Session) -> list[FarmResponse]:
    data = _load_index()
    visible: list[FarmResponse] = []
    for farm_id in data["farms"]:
        try:
            record = _ensure_registry_farm_access(data, farm_id, current_user, db)
        except HTTPException:
            continue
        visible.append(FarmResponse.model_validate(record))
    return visible


def create_field(
    req: FieldCreate,
    *,
    current_user: CurrentUserContext,
    db: Session,
) -> FieldResponse:
    with _LOCK:
        data = _load_index()
        _ensure_registry_farm_access(data, req.farm_id, current_user, db)
        now = _now()
        field_id = _new_id("field")
        record = req.model_dump()
        record.update(
            {
                "field_id": field_id,
                "org_id": current_user.org_id,
                "created_by": current_user.user_id,
                "created_at": now,
                "updated_at": now,
            }
        )
        data["fields"][field_id] = record
        _save_index(data)
        return FieldResponse.model_validate(record)


def list_fields(farm_id: str | None = None) -> list[FieldResponse]:
    data = _load_index()
    items = data["fields"].values()
    if farm_id:
        items = [item for item in items if item.get("farm_id") == farm_id]
    return [FieldResponse.model_validate(item) for item in items]


def list_fields_for_user(
    current_user: CurrentUserContext,
    db: Session,
    *,
    farm_id: str | None = None,
) -> list[FieldResponse]:
    data = _load_index()
    if farm_id:
        _ensure_registry_farm_access(data, farm_id, current_user, db)
    visible: list[FieldResponse] = []
    for field_id, raw in data["fields"].items():
        if farm_id and raw.get("farm_id") != farm_id:
            continue
        try:
            record = _ensure_registry_field_access(data, field_id, current_user, db)
        except HTTPException:
            continue
        visible.append(FieldResponse.model_validate(record))
    return visible


def create_season(
    req: GrowingSeasonCreate,
    *,
    current_user: CurrentUserContext,
    db: Session,
) -> GrowingSeasonResponse:
    with _LOCK:
        data = _load_index()
        _ensure_registry_farm_access(data, req.farm_id, current_user, db)
        field = _ensure_registry_field_access(data, req.field_id, current_user, db)
        if field.get("farm_id") != req.farm_id:
            raise HTTPException(status_code=403, detail="field is outside requested farm scope")
        now = _now()
        season_id = _new_id("season")
        record = req.model_dump()
        if not record.get("season_name"):
            record["season_name"] = f"{req.year} {req.crop}"
        record.update(
            {
                "season_id": season_id,
                "org_id": current_user.org_id,
                "created_by": current_user.user_id,
                "created_at": now,
                "updated_at": now,
            }
        )
        data["seasons"][season_id] = record
        _save_index(data)
        return GrowingSeasonResponse.model_validate(record)


def list_seasons(farm_id: str | None = None, field_id: str | None = None) -> list[GrowingSeasonResponse]:
    data = _load_index()
    items = list(data["seasons"].values())
    if farm_id:
        items = [item for item in items if item.get("farm_id") == farm_id]
    if field_id:
        items = [item for item in items if item.get("field_id") == field_id]
    return [GrowingSeasonResponse.model_validate(item) for item in items]


def list_seasons_for_user(
    current_user: CurrentUserContext,
    db: Session,
    *,
    farm_id: str | None = None,
    field_id: str | None = None,
) -> list[GrowingSeasonResponse]:
    data = _load_index()
    if farm_id:
        _ensure_registry_farm_access(data, farm_id, current_user, db)
    if field_id:
        field = _ensure_registry_field_access(data, field_id, current_user, db)
        if farm_id and field.get("farm_id") != farm_id:
            raise HTTPException(status_code=403, detail="field is outside requested farm scope")
    visible: list[GrowingSeasonResponse] = []
    for season_id, raw in data["seasons"].items():
        if farm_id and raw.get("farm_id") != farm_id:
            continue
        if field_id and raw.get("field_id") != field_id:
            continue
        try:
            record = _ensure_registry_season_access(data, season_id, current_user, db)
        except HTTPException:
            continue
        visible.append(GrowingSeasonResponse.model_validate(record))
    return visible


def _asset_id(
    sensor_type: str,
    capture_date: str,
    file_hash: str,
    existing_assets: dict[str, Any],
    *,
    org_id: str,
    farm_id: str,
    field_id: str,
    season_id: str,
) -> str:
    date_part = capture_date.replace("-", "")[:8] or "unknown"
    sensor = "".join(ch if ch.isalnum() else "_" for ch in sensor_type.lower()).strip("_") or "asset"
    base = f"img_{sensor}_{date_part}_{file_hash[:8]}"
    if base not in existing_assets:
        return base
    existing = existing_assets[base]
    if (
        existing.get("file_hash") == file_hash
        and existing.get("org_id") == org_id
        and existing.get("farm_id") == farm_id
        and existing.get("field_id") == field_id
        and existing.get("season_id") == season_id
    ):
        return base
    return f"{base}_{uuid.uuid4().hex[:4]}"


def _find_duplicate(
    data: dict[str, dict[str, Any]],
    file_hash: str,
    *,
    org_id: str,
    farm_id: str,
    field_id: str,
    season_id: str,
) -> dict[str, Any] | None:
    for asset in data["assets"].values():
        if (
            asset.get("file_hash") == file_hash
            and asset.get("org_id") == org_id
            and asset.get("farm_id") == farm_id
            and asset.get("field_id") == field_id
            and asset.get("season_id") == season_id
        ):
            return asset
    return None


def _file_sha256(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def bind_existing_scope_to_registry(
    *,
    current_user: CurrentUserContext,
    db: Session,
    farm_id: str,
    field_id: str,
    season_id: str,
) -> dict[str, object]:
    """Mirror one authorized database scope into the existing JSON registry.

    Asset records are stored in the JSON registry while the Workspace scope is
    authoritative in PostgreSQL.  This deliberately does not create a Farm,
    Field, or Season in PostgreSQL: it only makes the already-existing,
    authorized tuple available to the registry using the same stable IDs.
    """

    from app.services import data_scope_service

    farm, field, season = data_scope_service.ensure_resource_scope_for_user(
        db,
        current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
    )
    if not farm or not field or not season:
        raise HTTPException(status_code=400, detail="farm_id, field_id, and season_id are required")

    now = _now()
    with _LOCK:
        data = _load_index()

        def _assert_existing(
            record: dict[str, Any] | None,
            *,
            resource: str,
            expected_org_id: str,
            expected_farm_id: str | None = None,
            expected_field_id: str | None = None,
        ) -> bool:
            if record is None:
                return False
            if record.get("org_id") != expected_org_id:
                raise HTTPException(status_code=409, detail=f"registry {resource} conflicts with authorized organization")
            if expected_farm_id is not None and record.get("farm_id") != expected_farm_id:
                raise HTTPException(status_code=409, detail=f"registry {resource} conflicts with authorized farm scope")
            if expected_field_id is not None and record.get("field_id") != expected_field_id:
                raise HTTPException(status_code=409, detail=f"registry {resource} conflicts with authorized field scope")
            return True

        has_farm = _assert_existing(data["farms"].get(farm.id), resource="farm", expected_org_id=current_user.org_id)
        has_field = _assert_existing(
            data["fields"].get(field.id),
            resource="field",
            expected_org_id=current_user.org_id,
            expected_farm_id=farm.id,
        )
        has_season = _assert_existing(
            data["seasons"].get(season.id),
            resource="season",
            expected_org_id=current_user.org_id,
            expected_farm_id=farm.id,
            expected_field_id=field.id,
        )

        if not has_farm:
            data["farms"][farm.id] = {
                "farm_id": farm.id,
                "org_id": current_user.org_id,
                "farm_name": farm.name,
                "region_code": None,
                "region_name": farm.city or farm.province or farm.district,
                "owner_user_id": current_user.user_id,
                "bbox": None,
                "crs": None,
                "created_at": now,
                "updated_at": now,
            }
        if not has_field:
            data["fields"][field.id] = {
                "field_id": field.id,
                "org_id": current_user.org_id,
                "farm_id": farm.id,
                "field_name": field.name,
                "field_code": field.field_code,
                "area_mu": field.area_mu,
                "boundary_path": None,
                "bbox": None,
                "crs": None,
                "soil_type": None,
                "irrigation_type": None,
                "created_at": now,
                "updated_at": now,
            }
        if not has_season:
            # A farm-wide PostgreSQL season is valid for this selected field.
            # The registry requires a concrete field association for assets,
            # so persist the authorized requested field without changing DB.
            data["seasons"][season.id] = {
                "season_id": season.id,
                "org_id": current_user.org_id,
                "farm_id": farm.id,
                "field_id": field.id,
                "season_name": season.season_name,
                "year": season.year,
                "crop": season.crop,
                "variety_name": season.variety_name,
                "sowing_date": season.sowing_date.isoformat() if season.sowing_date else None,
                "transplanting_date": season.transplanting_date.isoformat() if season.transplanting_date else None,
                "harvest_date": None,
                "target_yield_kg_per_mu": None,
                "created_at": now,
                "updated_at": now,
            }
        if not (has_farm and has_field and has_season):
            _save_index(data)

    return {
        "farm_id": farm.id,
        "field_id": field.id,
        "season_id": season.id,
        "created_farm": not has_farm,
        "created_field": not has_field,
        "created_season": not has_season,
    }


def register_external_asset(
    *,
    source_path: str,
    expected_sha256: str,
    org_id: str,
    farm_id: str,
    field_id: str,
    season_id: str,
    asset_name: str,
    crop: str = "rice",
    capture_date: str = "UNKNOWN",
    sensor_type: str = "RGB_CAMERA",
    file_type: str = "geotiff",
    asset_type: str = "UAV_RGB_ORTHOMOSAIC",
    source_type: str = "UAV",
    sensor_model: str = "UNKNOWN",
    processing_level: str = "ORTHOMOSAIC",
    provenance_status: str = "PARTIALLY_CONFIRMED",
    source_origin_status: str = "UNRESOLVED",
    modality_confirmed: bool | None = None,
    scientific_validation_status: str = "LIMITED",
    multispectral_composite: bool = False,
    usage_rights: str = "USER_PROVIDED_FOR_RESEARCH",
    crs: str | None = None,
    bbox: dict[str, Any] | None = None,
    resolution: dict[str, Any] | None = None,
    band_info: dict[str, Any] | None = None,
    created_by: str | None = None,
) -> ImageryAssetResponse:
    """Register a trusted, read-only external raster without copying it.

    This is intentionally an internal service function, not a public arbitrary-
    path upload API.  The supplied checksum is mandatory and verified by
    streaming the source file before the registry is changed.
    """
    path = Path(source_path).resolve()
    if not path.exists() or not path.is_file():
        raise HTTPException(status_code=404, detail="external imagery asset is unavailable")
    actual_sha256, file_size = _file_sha256(path)
    if actual_sha256.lower() != expected_sha256.strip().lower():
        raise HTTPException(status_code=422, detail="external imagery checksum mismatch")

    with _LOCK:
        data = _load_index()
        if farm_id not in data["farms"]:
            raise HTTPException(status_code=404, detail=f"farm not found: {farm_id}")
        if field_id not in data["fields"]:
            raise HTTPException(status_code=404, detail=f"field not found: {field_id}")
        if season_id not in data["seasons"]:
            raise HTTPException(status_code=404, detail=f"season not found: {season_id}")
        farm = data["farms"][farm_id]
        field = data["fields"][field_id]
        season = data["seasons"][season_id]
        if any(item.get("org_id") != org_id for item in (farm, field, season)):
            raise HTTPException(status_code=403, detail="imagery scope is outside trusted organization")
        if field.get("farm_id") != farm_id:
            raise HTTPException(status_code=403, detail="field is outside requested farm scope")
        if season.get("farm_id") != farm_id or season.get("field_id") != field_id:
            raise HTTPException(status_code=403, detail="season is outside requested field scope")
        for existing in data["assets"].values():
            if (
                existing.get("file_hash") == actual_sha256
                and existing.get("org_id") == org_id
                and existing.get("farm_id") == farm_id
                and existing.get("field_id") == field_id
                and existing.get("season_id") == season_id
            ):
                response = dict(existing)
                response["is_duplicate"] = True
                response["duplicate_of_asset_id"] = existing["asset_id"]
                return ImageryAssetResponse.model_validate(response)

        asset_id = _asset_id(
            sensor_type,
            capture_date,
            actual_sha256,
            data["assets"],
            org_id=org_id,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
        )
        if asset_id in data["assets"]:
            asset_id = f"{asset_id}_{uuid.uuid4().hex[:4]}"
        now = _now()
        record = {
            "asset_id": asset_id,
            "org_id": org_id,
            "farm_id": farm_id,
            "field_id": field_id,
            "season_id": season_id,
            "asset_name": asset_name,
            "crop": crop,
            "variety_name": None,
            "growth_stage": None,
            "capture_date": capture_date,
            "sensor_type": sensor_type,
            "asset_type": asset_type,
            "source_type": source_type,
            "sensor_model": sensor_model,
            "processing_level": processing_level,
            "provenance_status": provenance_status,
            "source_origin_status": source_origin_status,
            "modality_confirmed": modality_confirmed,
            "scientific_validation_status": scientific_validation_status,
            "multispectral_composite": multispectral_composite,
            "usage_rights": usage_rights,
            "file_type": file_type,
            "file_size": file_size,
            "file_hash": actual_sha256,
            "storage_backend": "external_local_readonly",
            "storage_path": str(path),
            "boundary_path": None,
            "bbox": bbox,
            "crs": crs,
            "resolution": resolution,
            "band_info": band_info,
            "quality_status": "verified",
            "quality_notes": "checksum_verified_external_readonly_asset",
            "analysis_status": "not_analyzed",
            "duplicate_of_asset_id": None,
            "is_duplicate": False,
            "created_by": created_by,
            "created_at": now,
            "updated_at": now,
        }
        data["assets"][asset_id] = record
        _save_index(data)
        return ImageryAssetResponse.model_validate(record)


def _asset_dirs(farm_id: str, field_id: str, season_id: str, asset_id: str) -> dict[str, Path]:
    base = _storage_root() / farm_id / field_id / season_id / asset_id
    return {
        "base": base,
        "raw": base / "raw",
        "boundary": base / "boundary",
        "derived": base / "derived",
    }


async def upload_asset(
    *,
    image: UploadFile,
    current_user: CurrentUserContext,
    db: Session,
    farm_id: str,
    field_id: str,
    season_id: str,
    asset_name: str,
    crop: str,
    variety_name: str | None,
    growth_stage: str | None,
    capture_date: str,
    sensor_type: str,
    asset_type: str = "UNKNOWN",
    source_type: str = "UNKNOWN",
    sensor_model: str = "UNKNOWN",
    processing_level: str = "UNKNOWN",
    provenance_status: str = "UNRESOLVED",
    source_origin_status: str = "UNRESOLVED",
    modality_confirmed: bool | None = None,
    scientific_validation_status: str = "LIMITED",
    multispectral_composite: bool | None = None,
    usage_rights: str = "UNKNOWN",
    file_type: str,
    boundary: UploadFile | None = None,
) -> ImageryAssetResponse:
    with _LOCK:
        data = _load_index()
        _ensure_registry_farm_access(data, farm_id, current_user, db)
        field = _ensure_registry_field_access(data, field_id, current_user, db)
        season = _ensure_registry_season_access(data, season_id, current_user, db)
        if field.get("farm_id") != farm_id:
            raise HTTPException(status_code=403, detail="field is outside requested farm scope")
        if season.get("farm_id") != farm_id or season.get("field_id") != field_id:
            raise HTTPException(status_code=403, detail="season is outside requested field scope")

    tmp_dir = ensure_dir(_storage_root() / "_tmp")
    tmp_name = f"{uuid.uuid4().hex}_{safe_filename(image.filename or '', 'upload.tif')}"
    tmp_path = tmp_dir / tmp_name
    await image.seek(0)
    file_hash, file_size = copy_stream_with_hash(image.file, tmp_path)
    await image.seek(0)

    with _LOCK:
        data = _load_index()
        duplicate = _find_duplicate(
            data,
            file_hash,
            org_id=current_user.org_id,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
        )
        if duplicate:
            tmp_path.unlink(missing_ok=True)
            response = dict(duplicate)
            response["is_duplicate"] = True
            response["duplicate_of_asset_id"] = duplicate["asset_id"]
            return ImageryAssetResponse.model_validate(response)

        asset_id = _asset_id(
            sensor_type,
            capture_date,
            file_hash,
            data["assets"],
            org_id=current_user.org_id,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
        )
        dirs = _asset_dirs(farm_id, field_id, season_id, asset_id)
        for path in dirs.values():
            ensure_dir(path)

        image_name = safe_filename(image.filename or "", "original.tif")
        storage_path = dirs["raw"] / image_name
        move_file(tmp_path, storage_path)

        boundary_path: str | None = None
        if boundary and boundary.filename:
            boundary_name = safe_filename(boundary.filename, "boundary.zip")
            boundary_path_obj = dirs["boundary"] / boundary_name
            await boundary.seek(0)
            with boundary_path_obj.open("wb") as out:
                while True:
                    chunk = await boundary.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            await boundary.seek(0)
            boundary_path = str(boundary_path_obj)

        now = _now()
        record = {
            "asset_id": asset_id,
            "org_id": current_user.org_id,
            "farm_id": farm_id,
            "field_id": field_id,
            "season_id": season_id,
            "asset_name": asset_name,
            "crop": crop or "rice",
            "variety_name": variety_name,
            "growth_stage": growth_stage,
            "capture_date": capture_date,
            "sensor_type": sensor_type or "rgb_uav",
            "asset_type": asset_type,
            "source_type": source_type,
            "sensor_model": sensor_model,
            "processing_level": processing_level,
            "provenance_status": provenance_status,
            "source_origin_status": source_origin_status,
            "modality_confirmed": modality_confirmed,
            "scientific_validation_status": scientific_validation_status,
            "multispectral_composite": multispectral_composite,
            "usage_rights": usage_rights,
            "file_type": file_type or "geotiff",
            "file_size": file_size,
            "file_hash": file_hash,
            "storage_backend": "local",
            "storage_path": str(storage_path),
            "boundary_path": boundary_path,
            "bbox": None,
            "crs": None,
            "resolution": None,
            "band_info": None,
            "quality_status": "pending",
            "quality_notes": None,
            "analysis_status": "not_analyzed",
            "duplicate_of_asset_id": None,
            "is_duplicate": False,
            "created_by": current_user.user_id,
            "created_at": now,
            "updated_at": now,
        }
        data["assets"][asset_id] = record
        _save_index(data)
        return ImageryAssetResponse.model_validate(record)


def list_assets(
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    sensor_type: str | None = None,
    sort: str | None = None,
) -> list[ImageryAssetResponse]:
    data = _load_index()
    items = list(data["assets"].values())
    if farm_id:
        items = [item for item in items if item.get("farm_id") == farm_id]
    if field_id:
        items = [item for item in items if item.get("field_id") == field_id]
    if season_id:
        items = [item for item in items if item.get("season_id") == season_id]
    if sensor_type:
        items = [item for item in items if item.get("sensor_type") == sensor_type]
    if sort == "capture_date_desc":
        items = sorted(items, key=lambda item: str(item.get("capture_date") or ""), reverse=True)
    elif sort == "capture_date_asc":
        items = sorted(items, key=lambda item: str(item.get("capture_date") or ""))
    return [ImageryAssetResponse.model_validate(item) for item in items]


def list_assets_for_user(
    current_user: CurrentUserContext,
    db: Session,
    *,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    sensor_type: str | None = None,
    sort: str | None = None,
) -> list[ImageryAssetResponse]:
    from app.services import data_scope_service

    visible: list[ImageryAssetResponse] = []
    for asset in list_assets(
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        sensor_type=sensor_type,
        sort=sort,
    ):
        try:
            data_scope_service.ensure_imagery_asset_access_for_user(
                db,
                current_user,
                asset.asset_id,
            )
        except HTTPException:
            continue
        visible.append(asset)
    return visible


def get_asset(asset_id: str) -> ImageryAssetResponse:
    data = _load_index()
    asset = data["assets"].get(asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail=f"asset not found: {asset_id}")
    return ImageryAssetResponse.model_validate(asset)


def get_asset_for_user(
    asset_id: str,
    *,
    current_user: CurrentUserContext,
    db: Session,
) -> ImageryAssetResponse:
    from app.services import data_scope_service

    return data_scope_service.ensure_imagery_asset_access_for_user(
        db,
        current_user,
        asset_id,
    )
