from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, median
from typing import Literal

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.models import Farm, SoilSamplePoint
from app.schemas.soil import SoilFarmOption, SoilMetricSummary, SoilSamplePointListResponse, SoilSamplePointResponse, SoilSummaryResponse
from app.services import data_scope_service

MatchStatus = Literal["matched", "unmatched", "ambiguous"]


@dataclass(frozen=True)
class SoilMetricDefinition:
    key: str
    unit: str


SOIL_METRICS: tuple[SoilMetricDefinition, ...] = (
    SoilMetricDefinition("ph", ""),
    SoilMetricDefinition("organic_matter_g_kg", "g/kg"),
    SoilMetricDefinition("alkali_hydrolyzable_n_mg_kg", "mg/kg"),
    SoilMetricDefinition("available_k_mg_kg", "mg/kg"),
    SoilMetricDefinition("available_p_mg_kg", "mg/kg"),
    SoilMetricDefinition("total_n_g_kg", "g/kg"),
    SoilMetricDefinition("total_k_g_kg", "g/kg"),
    SoilMetricDefinition("total_p_g_kg", "g/kg"),
)


def _round(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def _metric_summary(values: list[float], unit: str) -> SoilMetricSummary:
    if not values:
        return SoilMetricSummary(unit=unit)
    return SoilMetricSummary(
        min=_round(min(values)),
        mean=_round(mean(values)),
        median=_round(median(values)),
        max=_round(max(values)),
        unit=unit,
    )


def sample_match_status(point: SoilSamplePoint) -> MatchStatus:
    if point.need_manual_review:
        return "ambiguous"
    if point.field_id:
        return "matched"
    return "unmatched"


def sample_match_note(point: SoilSamplePoint) -> str:
    status = sample_match_status(point)
    if status == "matched":
        return "matched to imported field boundary"
    if status == "ambiguous":
        return "matched multiple or uncertain field boundaries; manual review required"
    return "not matched to imported field boundary"


def sample_point_to_response(point: SoilSamplePoint) -> SoilSamplePointResponse:
    return SoilSamplePointResponse(
        id=point.id,
        sample_id=point.sample_code,
        farm_id=point.farm_id,
        field_id=point.field_id,
        season_id=point.season_id,
        sampled_at=point.sampled_at,
        sample_code=point.sample_code,
        match_status=sample_match_status(point),
        match_note=sample_match_note(point),
        raw_code=point.raw_code,
        admin_code_sample_id=point.admin_code_sample_id,
        lon=point.lon,
        lat=point.lat,
        ph=point.ph,
        organic_matter_g_kg=point.organic_matter_g_kg,
        alkali_hydrolyzable_n_mg_kg=point.alkali_hydrolyzable_n_mg_kg,
        available_k_mg_kg=point.available_k_mg_kg,
        available_p_mg_kg=point.available_p_mg_kg,
        organic_matter=point.organic_matter_g_kg,
        available_n=point.alkali_hydrolyzable_n_mg_kg,
        available_p=point.available_p_mg_kg,
        available_k=point.available_k_mg_kg,
        total_n_g_kg=point.total_n_g_kg,
        total_k_g_kg=point.total_k_g_kg,
        total_p_g_kg=point.total_p_g_kg,
        source_file=point.source_file,
        confidence_level=point.confidence_level,
        need_manual_review=point.need_manual_review,
    )


def get_soil_summary(
    db: Session,
    farm_id: str,
    field_id: str | None = None,
    org_id: str | None = None,
) -> SoilSummaryResponse:
    query = select(SoilSamplePoint).where(SoilSamplePoint.farm_id == farm_id)
    if org_id:
        query = data_scope_service.apply_soil_sample_scope(query, org_id)
    if field_id:
        query = query.where(SoilSamplePoint.field_id == field_id)
    points = list(db.scalars(query))
    metrics_summary: dict[str, SoilMetricSummary] = {}
    for definition in SOIL_METRICS:
        values = [float(value) for point in points if (value := getattr(point, definition.key)) is not None]
        metrics_summary[definition.key] = _metric_summary(values, definition.unit)

    lon_values = [point.lon for point in points if point.lon is not None]
    lat_values = [point.lat for point in points if point.lat is not None]
    return SoilSummaryResponse(
        farm_id=farm_id,
        field_id=field_id,
        sample_count=len(points),
        matched_count=sum(1 for point in points if point.field_id),
        unmatched_count=sum(1 for point in points if not point.field_id and not point.need_manual_review),
        ambiguous_count=sum(1 for point in points if point.need_manual_review),
        lon_min=_round(min(lon_values)) if lon_values else None,
        lon_max=_round(max(lon_values)) if lon_values else None,
        lat_min=_round(min(lat_values)) if lat_values else None,
        lat_max=_round(max(lat_values)) if lat_values else None,
        metrics_summary=metrics_summary,
    )


def list_soil_farms(
    db: Session,
    *,
    org_id: str,
    farm_ids: list[str] | None = None,
) -> list[SoilFarmOption]:
    query = (
        data_scope_service.apply_farm_scope(select(Farm.id, Farm.name, func.count(SoilSamplePoint.id)), org_id)
        .join(SoilSamplePoint, SoilSamplePoint.farm_id == Farm.id)
        .group_by(Farm.id, Farm.name)
        .order_by(Farm.name)
    )
    if farm_ids is not None:
        if not farm_ids:
            return []
        query = query.where(Farm.id.in_(farm_ids))
    rows = db.execute(query).all()
    return [
        SoilFarmOption(farm_id=str(farm_id), farm_name=str(name), sample_count=int(sample_count or 0))
        for farm_id, name, sample_count in rows
    ]


def _apply_sample_filters(
    query: Select,
    *,
    farm_id: str,
    org_id: str | None = None,
    field_id: str | None = None,
    match_status: MatchStatus | None = None,
) -> Select:
    query = query.where(SoilSamplePoint.farm_id == farm_id)
    if org_id:
        query = data_scope_service.apply_soil_sample_scope(query, org_id)
    if field_id:
        query = query.where(SoilSamplePoint.field_id == field_id)
    if match_status == "matched":
        query = query.where(SoilSamplePoint.field_id.is_not(None), SoilSamplePoint.need_manual_review.is_(False))
    elif match_status == "unmatched":
        query = query.where(SoilSamplePoint.field_id.is_(None), SoilSamplePoint.need_manual_review.is_(False))
    elif match_status == "ambiguous":
        query = query.where(SoilSamplePoint.need_manual_review.is_(True))
    return query


def list_sample_points(
    db: Session,
    *,
    farm_id: str,
    org_id: str | None = None,
    field_id: str | None = None,
    match_status: MatchStatus | None = None,
    sort: Literal["sample_code", "sampled_at_asc", "sampled_at_desc"] = "sample_code",
    limit: int = 50,
    offset: int = 0,
) -> SoilSamplePointListResponse:
    total = int(
        db.scalar(
            _apply_sample_filters(
                select(func.count()).select_from(SoilSamplePoint),
                farm_id=farm_id,
                org_id=org_id,
                field_id=field_id,
                match_status=match_status,
            )
        )
        or 0
    )
    points = list(
        db.scalars(
            _apply_sample_filters(
                select(SoilSamplePoint),
                farm_id=farm_id,
                org_id=org_id,
                field_id=field_id,
                match_status=match_status,
            )
            .order_by(*_sample_order_by(sort))
            .offset(offset)
            .limit(limit)
        )
    )
    return SoilSamplePointListResponse(
        items=[sample_point_to_response(point) for point in points],
        total=total,
        limit=limit,
        offset=offset,
        sort=sort,
    )


def get_sample_point(db: Session, point_id: str) -> SoilSamplePoint | None:
    return db.get(SoilSamplePoint, point_id)


def _sample_order_by(sort: Literal["sample_code", "sampled_at_asc", "sampled_at_desc"]):
    if sort == "sampled_at_asc":
        return (
            SoilSamplePoint.sampled_at.is_(None),
            SoilSamplePoint.sampled_at.asc(),
            SoilSamplePoint.created_at.asc(),
            SoilSamplePoint.sample_code.asc(),
        )
    if sort == "sampled_at_desc":
        return (
            SoilSamplePoint.sampled_at.is_(None),
            SoilSamplePoint.sampled_at.desc(),
            SoilSamplePoint.created_at.desc(),
            SoilSamplePoint.sample_code.asc(),
        )
    return (SoilSamplePoint.sample_code.asc(),)
