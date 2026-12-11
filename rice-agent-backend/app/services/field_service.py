from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Field
from app.schemas.fields import FieldDetailResponse, FieldListItem, FieldListResponse
from app.schemas.soil import SoilSummaryResponse
from app.services import data_scope_service


def _round(value: float | None, digits: int = 6) -> float | None:
    return None if value is None else round(float(value), digits)


def field_to_list_item(field: Field) -> FieldListItem:
    return FieldListItem(
        id=field.id,
        farm_id=field.farm_id,
        field_code=field.field_code,
        name=field.name,
        area_mu=_round(field.area_mu, 2),
        centroid_lon=_round(field.centroid_lon),
        centroid_lat=_round(field.centroid_lat),
        has_boundary=bool(field.boundary_geojson or field.geom),
        need_manual_review=field.need_manual_review,
    )


def field_to_detail(field: Field, soil_summary: SoilSummaryResponse) -> FieldDetailResponse:
    base = field_to_list_item(field).model_dump()
    return FieldDetailResponse(
        **base,
        org_id=field.org_id,
        boundary_geojson=field.boundary_geojson,
        source_file=field.source_file,
        source_layer=field.source_layer,
        soil_summary=soil_summary,
        created_at=field.created_at.isoformat(),
        updated_at=field.updated_at.isoformat(),
    )


def list_fields(
    db: Session,
    *,
    farm_id: str,
    org_id: str,
    limit: int = 100,
    offset: int = 0,
) -> FieldListResponse:
    query = data_scope_service.apply_field_scope(select(Field), org_id).where(Field.farm_id == farm_id)
    count_query = data_scope_service.apply_field_scope(select(func.count()).select_from(Field), org_id).where(
        Field.farm_id == farm_id
    )
    total = int(db.scalar(count_query) or 0)
    fields = list(db.scalars(query.order_by(Field.name).offset(offset).limit(limit)))
    return FieldListResponse(items=[field_to_list_item(field) for field in fields], total=total, limit=limit, offset=offset)


def get_field(db: Session, field_id: str) -> Field | None:
    return db.get(Field, field_id)
