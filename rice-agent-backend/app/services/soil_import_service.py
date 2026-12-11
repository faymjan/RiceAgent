from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from statistics import mean, median
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Farm, GrowingSeason, Organization, SoilSamplePoint
from app.services.soil_service import SOIL_METRICS

EXCEL_COLUMN_MAP = {
    "原始编号": "raw_code",
    "行政区划加编号": "sample_code",
    "x": "lon",
    "y": "lat",
    "Ph": "ph",
    "有机质g/kg": "organic_matter_g_kg",
    "碱解氮mg/kg": "alkali_hydrolyzable_n_mg_kg",
    "速效钾mg/kg": "available_k_mg_kg",
    "有效磷mg/kg": "available_p_mg_kg",
    "氮g/kg": "total_n_g_kg",
    "钾 g/kg": "total_k_g_kg",
    "磷 g/kg": "total_p_g_kg",
    "tx": "projected_x",
    "ty": "projected_y",
}

NUMERIC_FIELDS = {
    "lon",
    "lat",
    "ph",
    "organic_matter_g_kg",
    "alkali_hydrolyzable_n_mg_kg",
    "available_k_mg_kg",
    "available_p_mg_kg",
    "total_n_g_kg",
    "total_k_g_kg",
    "total_p_g_kg",
    "projected_x",
    "projected_y",
}


@dataclass
class ParsedSoilWorkbook:
    excel_path: str
    sheet_name: str
    total_rows: int
    importable_rows: list[dict[str, Any]]
    skipped_rows: int
    missing_columns: list[str]
    missing_value_counts: dict[str, int]
    duplicate_sample_codes: list[str]
    lon_range: tuple[float | None, float | None]
    lat_range: tuple[float | None, float | None]
    metric_stats: dict[str, dict[str, float | None]]

    @property
    def importable_count(self) -> int:
        return len(self.importable_rows)

    def to_report(self) -> dict[str, Any]:
        return {
            "excel_path": self.excel_path,
            "sheet_name": self.sheet_name,
            "total_rows": self.total_rows,
            "importable_count": self.importable_count,
            "skipped_rows": self.skipped_rows,
            "missing_columns": self.missing_columns,
            "missing_value_counts": self.missing_value_counts,
            "lon_range": self.lon_range,
            "lat_range": self.lat_range,
            "metric_stats": self.metric_stats,
            "duplicate_sample_code_count": len(self.duplicate_sample_codes),
            "duplicate_sample_codes": self.duplicate_sample_codes[:20],
        }


@dataclass
class ImportResult:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    organization_id: str | None = None
    farm_id: str | None = None
    season_id: str | None = None
    report: dict[str, Any] = field(default_factory=dict)


def _stable_id(prefix: str, value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:14]
    return f"{prefix}_{digest}"


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text.replace(",", ""))
    except ValueError:
        return None


def _point_wkt(lon: float, lat: float) -> str:
    return f"POINT({lon} {lat})"


def _geometry_value(lon: float, lat: float) -> str:
    return f"SRID=4326;POINT({lon} {lat})"


def _range(values: list[float]) -> tuple[float | None, float | None]:
    return (min(values), max(values)) if values else (None, None)


def _stats(values: list[float]) -> dict[str, float | None]:
    if not values:
        return {"min": None, "mean": None, "median": None, "max": None}
    return {"min": min(values), "mean": mean(values), "median": median(values), "max": max(values)}


def parse_soil_excel(excel_path: str | Path) -> ParsedSoilWorkbook:
    path = Path(excel_path)
    workbook = load_workbook(path, data_only=True, read_only=True)
    sheet = workbook[workbook.sheetnames[0]]
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        return ParsedSoilWorkbook(str(path), sheet.title, 0, [], 0, list(EXCEL_COLUMN_MAP), {}, [], (None, None), (None, None), {})

    header = [str(cell).strip() if cell is not None else "" for cell in rows[0]]
    column_indexes = {name: index for index, name in enumerate(header) if name}
    missing_columns = [name for name in EXCEL_COLUMN_MAP if name not in column_indexes]
    importable_rows: list[dict[str, Any]] = []
    missing_value_counts: dict[str, int] = {field: 0 for field in set(EXCEL_COLUMN_MAP.values()) | {"admin_code_sample_id"}}
    seen_codes: set[str] = set()
    duplicate_codes: list[str] = []
    skipped_rows = 0

    for raw_row in rows[1:]:
        mapped: dict[str, Any] = {}
        for source, target in EXCEL_COLUMN_MAP.items():
            value = raw_row[column_indexes[source]] if source in column_indexes and column_indexes[source] < len(raw_row) else None
            mapped[target] = _float(value) if target in NUMERIC_FIELDS else _text(value)
        mapped["admin_code_sample_id"] = mapped.get("sample_code")

        for key, value in mapped.items():
            if value is None or value == "":
                missing_value_counts[key] = missing_value_counts.get(key, 0) + 1

        sample_code = _text(mapped.get("sample_code"))
        lon = mapped.get("lon")
        lat = mapped.get("lat")
        if not sample_code or lon is None or lat is None:
            skipped_rows += 1
            continue
        if sample_code in seen_codes:
            duplicate_codes.append(sample_code)
            skipped_rows += 1
            continue
        seen_codes.add(sample_code)
        mapped["sample_code"] = sample_code
        importable_rows.append(mapped)

    lon_values = [float(row["lon"]) for row in importable_rows if row.get("lon") is not None]
    lat_values = [float(row["lat"]) for row in importable_rows if row.get("lat") is not None]
    metric_stats = {
        definition.key: _stats([float(value) for row in importable_rows if (value := row.get(definition.key)) is not None])
        for definition in SOIL_METRICS
    }
    return ParsedSoilWorkbook(
        excel_path=str(path),
        sheet_name=sheet.title,
        total_rows=max(len(rows) - 1, 0),
        importable_rows=importable_rows,
        skipped_rows=skipped_rows,
        missing_columns=missing_columns,
        missing_value_counts={key: value for key, value in missing_value_counts.items() if value},
        duplicate_sample_codes=duplicate_codes,
        lon_range=_range(lon_values),
        lat_range=_range(lat_values),
        metric_stats=metric_stats,
    )


def ensure_demo_scope(db: Session, *, farm_name: str, year: int, org_id: str | None = None) -> tuple[Organization, Farm, GrowingSeason]:
    organization_id = org_id or "org_demo"
    organization = db.get(Organization, organization_id)
    if not organization:
        organization = Organization(id=organization_id, name="Demo Organization")
        db.add(organization)

    farm = db.scalar(select(Farm).where(Farm.org_id == organization_id, Farm.name == farm_name))
    if not farm:
        farm = Farm(id=_stable_id("farm", f"{organization_id}:{farm_name}"), org_id=organization_id, name=farm_name)
        db.add(farm)
    db.flush()

    season_name = f"{year} 水稻季"
    season = db.scalar(
        select(GrowingSeason).where(
            GrowingSeason.org_id == organization_id,
            GrowingSeason.farm_id == farm.id,
            GrowingSeason.field_id.is_(None),
            GrowingSeason.year == year,
            GrowingSeason.season_name == season_name,
        )
    )
    if not season:
        season = GrowingSeason(
            id=_stable_id("season", f"{farm.id}:{year}:{season_name}"),
            org_id=organization_id,
            farm_id=farm.id,
            field_id=None,
            year=year,
            crop="rice",
            season_name=season_name,
            status="active",
        )
        db.add(season)
    db.flush()
    return organization, farm, season


def import_soil_samples(db: Session, parsed: ParsedSoilWorkbook, *, farm_name: str, year: int, org_id: str | None = None) -> ImportResult:
    organization, farm, season = ensure_demo_scope(db, farm_name=farm_name, year=year, org_id=org_id)
    result = ImportResult(organization_id=organization.id, farm_id=farm.id, season_id=season.id, report=parsed.to_report())

    for row in parsed.importable_rows:
        sample_code = str(row["sample_code"])
        lon = float(row["lon"])
        lat = float(row["lat"])
        values = {
            "org_id": organization.id,
            "farm_id": farm.id,
            "field_id": None,
            "season_id": season.id,
            "sample_code": sample_code,
            "raw_code": row.get("raw_code"),
            "admin_code_sample_id": row.get("admin_code_sample_id"),
            "lon": lon,
            "lat": lat,
            "geom": _geometry_value(lon, lat),
            "geom_wkt": _point_wkt(lon, lat),
            "projected_x": row.get("projected_x"),
            "projected_y": row.get("projected_y"),
            "ph": row.get("ph"),
            "organic_matter_g_kg": row.get("organic_matter_g_kg"),
            "alkali_hydrolyzable_n_mg_kg": row.get("alkali_hydrolyzable_n_mg_kg"),
            "available_k_mg_kg": row.get("available_k_mg_kg"),
            "available_p_mg_kg": row.get("available_p_mg_kg"),
            "total_n_g_kg": row.get("total_n_g_kg"),
            "total_k_g_kg": row.get("total_k_g_kg"),
            "total_p_g_kg": row.get("total_p_g_kg"),
            "source_file": parsed.excel_path,
            "confidence_level": "medium",
            "need_manual_review": False,
        }
        existing = db.scalar(select(SoilSamplePoint).where(SoilSamplePoint.sample_code == sample_code))
        if existing:
            for key, value in values.items():
                setattr(existing, key, value)
            result.updated += 1
        else:
            db.add(SoilSamplePoint(id=_stable_id("soil", sample_code), **values))
            result.inserted += 1

    result.skipped = parsed.skipped_rows
    db.commit()
    return result
