from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.db.session import get_db

from app.schemas.imagery import (
    FarmCreate,
    FarmResponse,
    FieldCreate,
    FieldResponse,
    GrowingSeasonCreate,
    GrowingSeasonResponse,
    ImageryAssetListResponse,
    ImageryAssetPublicResponse,
    ImageryAssetResponse,
    ImageryRegistryScopeBindingRequest,
    ImageryRegistryScopeBindingResponse,
)
from app.services import auth_context_service, authorization_service, imagery_service


router = APIRouter()


@router.post("/imagery/farms", response_model=FarmResponse)
def create_farm(
    req: FarmCreate,
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FarmResponse:
    authorization_service.require_platform_admin(current_user)
    return imagery_service.create_farm(req, current_user=current_user)


@router.get("/imagery/farms", response_model=list[FarmResponse])
def list_farms(
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> list[FarmResponse]:
    return imagery_service.list_farms_for_user(current_user, db)


@router.post("/imagery/fields", response_model=FieldResponse)
def create_field(
    req: FieldCreate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> FieldResponse:
    authorization_service.require_farm_management(current_user)
    return imagery_service.create_field(req, current_user=current_user, db=db)


@router.get("/imagery/fields", response_model=list[FieldResponse])
def list_fields(
    farm_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> list[FieldResponse]:
    return imagery_service.list_fields_for_user(current_user, db, farm_id=farm_id)


@router.post("/imagery/seasons", response_model=GrowingSeasonResponse)
def create_season(
    req: GrowingSeasonCreate,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> GrowingSeasonResponse:
    authorization_service.require_farm_management(current_user)
    return imagery_service.create_season(req, current_user=current_user, db=db)


@router.get("/imagery/seasons", response_model=list[GrowingSeasonResponse])
def list_seasons(
    farm_id: Optional[str] = None,
    field_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> list[GrowingSeasonResponse]:
    return imagery_service.list_seasons_for_user(
        current_user,
        db,
        farm_id=farm_id,
        field_id=field_id,
    )


@router.post("/imagery/registry-scope-bindings", response_model=ImageryRegistryScopeBindingResponse)
def bind_existing_registry_scope(
    req: ImageryRegistryScopeBindingRequest,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ImageryRegistryScopeBindingResponse:
    authorization_service.require_farm_management(current_user)
    return ImageryRegistryScopeBindingResponse.model_validate(
        imagery_service.bind_existing_scope_to_registry(
            current_user=current_user,
            db=db,
            farm_id=req.farm_id,
            field_id=req.field_id,
            season_id=req.season_id,
        )
    )


@router.post("/imagery/assets/upload", response_model=ImageryAssetPublicResponse)
async def upload_asset(
    image: UploadFile = File(...),
    farm_id: str = Form(...),
    field_id: str = Form(...),
    season_id: str = Form(...),
    asset_name: str = Form(...),
    crop: str = Form("rice"),
    variety_name: Optional[str] = Form(None),
    growth_stage: Optional[str] = Form(None),
    capture_date: str = Form(...),
    sensor_type: str = Form("rgb_uav"),
    asset_type: str = Form("UNKNOWN"),
    source_type: str = Form("UNKNOWN"),
    sensor_model: str = Form("UNKNOWN"),
    processing_level: str = Form("UNKNOWN"),
    provenance_status: str = Form("UNRESOLVED"),
    source_origin_status: str = Form("UNRESOLVED"),
    modality_confirmed: Optional[bool] = Form(None),
    scientific_validation_status: str = Form("LIMITED"),
    multispectral_composite: Optional[bool] = Form(None),
    usage_rights: str = Form("UNKNOWN"),
    file_type: str = Form("geotiff"),
    boundary: UploadFile | None = File(None),
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ImageryAssetPublicResponse:
    authorization_service.require_farm_management(current_user)
    asset = await imagery_service.upload_asset(
        image=image,
        current_user=current_user,
        db=db,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        asset_name=asset_name,
        crop=crop,
        variety_name=variety_name,
        growth_stage=growth_stage,
        capture_date=capture_date,
        sensor_type=sensor_type,
        asset_type=asset_type,
        source_type=source_type,
        sensor_model=sensor_model,
        processing_level=processing_level,
        provenance_status=provenance_status,
        source_origin_status=source_origin_status,
        modality_confirmed=modality_confirmed,
        scientific_validation_status=scientific_validation_status,
        multispectral_composite=multispectral_composite,
        usage_rights=usage_rights,
        file_type=file_type,
        boundary=boundary,
    )
    return ImageryAssetPublicResponse.model_validate(asset.model_dump())


@router.get("/imagery/assets", response_model=ImageryAssetListResponse)
def list_assets(
    farm_id: Optional[str] = None,
    field_id: Optional[str] = None,
    season_id: Optional[str] = None,
    sensor_type: Optional[str] = None,
    sort: Literal["capture_date_desc", "capture_date_asc"] | None = None,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ImageryAssetListResponse:
    assets = imagery_service.list_assets_for_user(
        current_user,
        db,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        sensor_type=sensor_type,
        sort=sort,
    )
    public_assets = [
        ImageryAssetPublicResponse.model_validate(asset.model_dump())
        for asset in assets
    ]
    return ImageryAssetListResponse(assets=public_assets, total=len(public_assets))


@router.get("/imagery/assets/{asset_id}", response_model=ImageryAssetPublicResponse)
def get_asset(
    asset_id: str,
    db: Session = Depends(get_db),
    current_user: auth_context_service.CurrentUserContext = Depends(
        auth_context_service.get_current_user_context
    ),
) -> ImageryAssetPublicResponse:
    asset = imagery_service.get_asset_for_user(
        asset_id,
        current_user=current_user,
        db=db,
    )
    return ImageryAssetPublicResponse.model_validate(asset.model_dump())
