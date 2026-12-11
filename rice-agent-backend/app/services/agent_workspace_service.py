from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.schemas.agent_workspace import (
    AgentWorkspaceContextResponse,
    WorkspaceAsset,
    WorkspaceResult,
    WorkspaceTask,
)
from app.services import algorithm_registry_service, algorithm_results_service, imagery_service
from app.services.auth_context_service import CurrentUserContext
from app.db.models import Farm, Field, GrowingSeason
from app.schemas.imagery import FarmResponse, FieldResponse, GrowingSeasonResponse
from app.services import data_scope_service, user_assignment_scope_service


def _iso(value: object) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def _workspace_farms(current_user: CurrentUserContext, db: Session) -> list[FarmResponse]:
    farms = list(db.scalars(select(Farm).where(Farm.org_id == current_user.org_id).order_by(Farm.name)))
    return [
        FarmResponse(farm_id=farm.id, farm_name=farm.name, created_at=_iso(farm.created_at), updated_at=_iso(farm.updated_at))
        for farm in user_assignment_scope_service.filter_farms_for_user(current_user, farms, db)
    ]


def _workspace_fields(current_user: CurrentUserContext, db: Session, farm_id: str | None) -> list[FieldResponse]:
    if not farm_id:
        return []
    data_scope_service.ensure_farm_access_for_user(db, current_user, farm_id)
    fields = list(db.scalars(select(Field).where(Field.org_id == current_user.org_id, Field.farm_id == farm_id).order_by(Field.name)))
    return [
        FieldResponse(
            field_id=field.id, farm_id=field.farm_id, field_name=field.name, field_code=field.field_code,
            area_mu=field.area_mu, created_at=_iso(field.created_at), updated_at=_iso(field.updated_at),
        )
        for field in user_assignment_scope_service.filter_fields_for_user(current_user, fields, db)
    ]


def _workspace_seasons(
    current_user: CurrentUserContext, db: Session, farm_id: str | None, field_id: str | None,
) -> list[GrowingSeasonResponse]:
    if not farm_id or not field_id:
        return []
    data_scope_service.ensure_resource_scope_for_user(db, current_user, farm_id=farm_id, field_id=field_id)
    seasons = list(db.scalars(
        select(GrowingSeason)
        .where(
            GrowingSeason.org_id == current_user.org_id,
            GrowingSeason.farm_id == farm_id,
            or_(GrowingSeason.field_id == field_id, GrowingSeason.field_id.is_(None)),
        )
        .order_by(GrowingSeason.year.desc(), GrowingSeason.season_name)
    ))
    return [
        GrowingSeasonResponse(
            season_id=season.id, farm_id=season.farm_id, field_id=field_id, season_name=season.season_name,
            year=season.year, crop=season.crop, variety_name=season.variety_name,
            sowing_date=season.sowing_date.isoformat() if season.sowing_date else None,
            cultivation_method=season.cultivation_method,
            transplanting_date=season.transplanting_date.isoformat() if season.transplanting_date else None,
            created_at=_iso(season.created_at), updated_at=_iso(season.updated_at),
        )
        for season in seasons
    ]


def _asset_kind(sensor_type: str | None) -> str:
    text = str(sensor_type or "").lower()
    if "multi" in text or "m3m" in text or text == "ms":
        return "UAV Multispectral / M3M"
    if "satellite" in text or "sentinel" in text:
        return "Satellite"
    if "rgb" in text:
        return "RGB"
    return str(sensor_type or "Imagery")


def _band_mapping_status(asset: object) -> str:
    band_info = getattr(asset, "band_info", None)
    explicit = getattr(asset, "band_mapping_status", None)
    if explicit is None and isinstance(band_info, dict):
        explicit = band_info.get("band_mapping_status") or band_info.get("status")
    status = str(explicit or "").strip().upper()
    return "VERIFIED" if status.startswith("VERIFIED") else "UNRESOLVED"


def _asset_workspace_summary(asset: object) -> WorkspaceAsset:
    kind = _asset_kind(getattr(asset, "sensor_type", None))
    quality = str(getattr(asset, "quality_status", None) or "registered")
    if kind == "UAV Multispectral / M3M" and _band_mapping_status(asset) != "VERIFIED":
        return WorkspaceAsset(
            asset_id=str(getattr(asset, "asset_id")),
            asset_name=str(getattr(asset, "asset_name", "未命名资产")),
            asset_kind=kind,
            capture_date=getattr(asset, "capture_date", None),
            sensor_type=getattr(asset, "sensor_type", None),
            status=quality,
            eligibility="NOT_ELIGIBLE",
            eligibility_reason="波段映射待确认 · 暂不可执行多光谱变量施肥",
            has_result=bool(getattr(asset, "has_result", False)),
        )
    purpose = {
        "RGB": "可由正式 Agent 进行 RGB 工具资格校验",
        "UAV Multispectral / M3M": "波段映射已确认 · 可由正式 Agent 进行多光谱工具资格校验",
        "Satellite": "可由正式 Agent 进行卫星工具资格校验",
    }.get(kind, "已登记资产 · 由正式 Agent 在任务时校验资格")
    return WorkspaceAsset(
        asset_id=str(getattr(asset, "asset_id")),
        asset_name=str(getattr(asset, "asset_name", "未命名资产")),
        asset_kind=kind,
        capture_date=getattr(asset, "capture_date", None),
        sensor_type=getattr(asset, "sensor_type", None),
        status=quality,
        eligibility="CANDIDATE",
        eligibility_reason=purpose,
        has_result=bool(getattr(asset, "has_result", False)),
    )


def build_workspace_context(
    *, current_user: CurrentUserContext, db: Session, farm_id: str | None, field_id: str | None, season_id: str | None
) -> AgentWorkspaceContextResponse:
    farms = _workspace_farms(current_user, db)
    if farm_id and not any(item.farm_id == farm_id for item in farms):
        raise HTTPException(status_code=403, detail="farm is outside authorized workspace scope")
    fields = _workspace_fields(current_user, db, farm_id)
    if field_id and not any(item.field_id == field_id for item in fields):
        raise HTTPException(status_code=403, detail="field is outside requested farm scope")
    resolved_farm_id = farm_id or (next((item.farm_id for item in fields if item.field_id == field_id), None))
    seasons = _workspace_seasons(current_user, db, resolved_farm_id, field_id)
    if season_id and not any(item.season_id == season_id for item in seasons):
        raise HTTPException(status_code=403, detail="season is outside requested field scope")

    selected_farm = next((item for item in farms if item.farm_id == resolved_farm_id), None)
    selected_field = next((item for item in fields if item.field_id == field_id), None)
    selected_season = next((item for item in seasons if item.season_id == season_id), None)
    if not (selected_field and selected_season):
        return AgentWorkspaceContextResponse(
            farms=farms, fields=fields, seasons=seasons,
            current_farm=selected_farm, current_field=selected_field, current_season=selected_season,
        )

    assets = imagery_service.list_assets_for_user(
        current_user, db, farm_id=selected_field.farm_id, field_id=selected_field.field_id,
        season_id=selected_season.season_id, sort="capture_date_desc",
    )
    task_response = algorithm_registry_service.list_tasks(
        current_user=current_user, farm_id=selected_field.farm_id, field_id=selected_field.field_id,
        season_id=selected_season.season_id, limit=20,
    )
    results: list[WorkspaceResult] = []
    for task in task_response.items:
        if not task.has_result:
            continue
        try:
            registered = algorithm_results_service.get_task_result(task.task_id, current_user=current_user)
        except HTTPException:
            continue
        if not registered.result:
            continue
        result = registered.result
        results.append(WorkspaceResult(
            result_id=result.id, task_id=task.task_id, algorithm_id=result.algorithm_id,
            algorithm_key=result.algorithm_key, status=result.status, created_at=result.created_at,
            summary=result.result_summary_json or result.summary, warnings=result.warnings_json,
            files=registered.result_files,
        ))
    return AgentWorkspaceContextResponse(
        farms=farms, fields=fields, seasons=seasons,
        current_farm=selected_farm, current_field=selected_field, current_season=selected_season,
        assets=[_asset_workspace_summary(asset) for asset in assets],
        recent_results=results,
        recent_tasks=[WorkspaceTask(
            task_id=task.task_id, algorithm_id=task.algorithm_id, algorithm_key=task.algorithm_key,
            status=task.status, message=task.message, created_at=task.created_at,
            lifecycle_history_status=task.lifecycle_history_status, lifecycle_events=task.lifecycle_events,
        ) for task in task_response.items],
    )
