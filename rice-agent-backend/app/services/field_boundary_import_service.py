from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import geopandas as gpd
from pyproj import Geod
from shapely.geometry import MultiPolygon, Point, Polygon, mapping
from shapely.ops import polygonize, transform, unary_union
from shapely.validation import make_valid
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import Farm, Field, GrowingSeason, Organization, SoilSamplePoint

MU_PER_SQUARE_METER = 1 / 666.6666666667
GEOD = Geod(ellps="WGS84")
NAME_KEYWORDS = ("name", "名称", "田块", "地块", "plot")
CODE_KEYWORDS = ("code", "编号", "编码", "no", "fid", "objectid")


@dataclass
class ShapefileGroup:
    shp_path: str
    shx_exists: bool
    dbf_exists: bool
    prj_exists: bool
    sidecars: list[str]


@dataclass
class FieldBoundaryDryRun:
    shp_path: str
    file_group: ShapefileGroup
    crs: str | None
    can_transform_to_epsg4326: bool
    feature_count: int
    geometry_types: dict[str, int]
    invalid_geometry_count: int
    empty_geometry_count: int
    bounds: list[float] | None
    fields: list[str]
    name_field_candidates: list[str]
    code_field_candidates: list[str]
    area_mu_range: tuple[float | None, float | None]
    overlap_count: int
    multiple_shp_files: list[str] = field(default_factory=list)

    def to_report(self) -> dict[str, Any]:
        return {
            "shp_path": self.shp_path,
            "file_group": self.file_group.__dict__,
            "crs": self.crs,
            "can_transform_to_epsg4326": self.can_transform_to_epsg4326,
            "feature_count": self.feature_count,
            "geometry_types": self.geometry_types,
            "invalid_geometry_count": self.invalid_geometry_count,
            "empty_geometry_count": self.empty_geometry_count,
            "bounds": self.bounds,
            "fields": self.fields,
            "name_field_candidates": self.name_field_candidates,
            "code_field_candidates": self.code_field_candidates,
            "area_mu_range": self.area_mu_range,
            "overlap_count": self.overlap_count,
            "multiple_shp_files": self.multiple_shp_files,
        }


@dataclass
class FieldImportResult:
    inserted: int = 0
    updated: int = 0
    skipped: int = 0
    farm_id: str | None = None
    organization_id: str | None = None
    season_id: str | None = None
    soil_match: dict[str, int] = field(default_factory=dict)
    dry_run: dict[str, Any] = field(default_factory=dict)


def stable_id(prefix: str, value: str) -> str:
    digest = hashlib.sha1(value.encode("utf-8")).hexdigest()[:14]
    return f"{prefix}_{digest}"


def scan_shapefile_group(shp_path: str | Path) -> ShapefileGroup:
    path = Path(shp_path)
    sidecars = sorted(str(item) for item in path.parent.glob(f"{path.stem}.*"))
    return ShapefileGroup(
        shp_path=str(path),
        shx_exists=path.with_suffix(".shx").exists(),
        dbf_exists=path.with_suffix(".dbf").exists(),
        prj_exists=path.with_suffix(".prj").exists(),
        sidecars=sidecars,
    )


def list_shapefiles(directory: str | Path) -> list[str]:
    path = Path(directory)
    if not path.exists():
        return []
    return sorted(str(item) for item in path.glob("*.shp"))


def _candidate_fields(columns: list[str], keywords: tuple[str, ...]) -> list[str]:
    result: list[str] = []
    for column in columns:
        lowered = column.lower()
        if any(keyword.lower() in lowered or keyword in column for keyword in keywords):
            result.append(column)
    return result


def _repair_geometry(geom: Any) -> Any:
    if geom is None or geom.is_empty:
        return geom
    if geom.is_valid:
        return geom
    repaired = make_valid(geom)
    if repaired is None or repaired.is_empty or not repaired.is_valid:
        repaired = geom.buffer(0)
    return repaired


def _force_2d(geom: Any) -> Any:
    if geom is None or geom.is_empty:
        return geom
    return transform(lambda x, y, z=None: (x, y), geom)


def _to_multipolygon(geom: Any) -> MultiPolygon | None:
    if geom is None or geom.is_empty:
        return None
    geom = _force_2d(geom)
    geom = _repair_geometry(geom)
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon):
        return geom
    if geom.geom_type in {"LineString", "MultiLineString"}:
        polygons = list(polygonize(geom))
        return MultiPolygon(polygons) if polygons else None
    polygons = [part for part in getattr(geom, "geoms", []) if isinstance(part, Polygon)]
    return MultiPolygon(polygons) if polygons else None


def _area_mu_4326(geom: Any) -> float | None:
    if geom is None or geom.is_empty:
        return None
    area, _ = GEOD.geometry_area_perimeter(geom)
    return abs(area) * MU_PER_SQUARE_METER


def _geometry_types(gdf: gpd.GeoDataFrame) -> dict[str, int]:
    counts = gdf.geometry.geom_type.value_counts(dropna=False).to_dict()
    return {str(key): int(value) for key, value in counts.items()}


def _overlap_count(geometries: list[Any]) -> int:
    count = 0
    clean = [geom for geom in geometries if geom is not None and not geom.is_empty]
    for index, geom in enumerate(clean):
        for other in clean[index + 1 :]:
            if geom.intersects(other) and geom.intersection(other).area > 0:
                count += 1
    return count


def read_boundary_gdf(shp_path: str | Path) -> gpd.GeoDataFrame:
    group = scan_shapefile_group(shp_path)
    if not group.shx_exists or not group.dbf_exists:
        missing = [suffix for suffix, exists in {".shx": group.shx_exists, ".dbf": group.dbf_exists}.items() if not exists]
        raise ValueError(f"Shapefile sidecars missing: {', '.join(missing)}")
    if not group.prj_exists:
        raise ValueError("Shapefile .prj is missing; CRS is unknown and must not be guessed.")
    gdf = gpd.read_file(shp_path)
    if gdf.crs is None:
        raise ValueError("Shapefile CRS is unknown; .prj exists but cannot be parsed.")
    return gdf


def dry_run_shapefile(shp_path: str | Path) -> FieldBoundaryDryRun:
    path = Path(shp_path)
    group = scan_shapefile_group(path)
    siblings = list_shapefiles(path.parent)
    gdf = read_boundary_gdf(path)
    fields = [column for column in gdf.columns if column != gdf.geometry.name]
    to_4326 = gdf.to_crs(epsg=4326)
    repaired = [_to_multipolygon(geom) for geom in to_4326.geometry]
    areas = [area for geom in repaired if (area := _area_mu_4326(geom)) is not None]
    bounds = [float(value) for value in to_4326.total_bounds] if len(to_4326) else None
    return FieldBoundaryDryRun(
        shp_path=str(path),
        file_group=group,
        crs=str(gdf.crs),
        can_transform_to_epsg4326=True,
        feature_count=int(len(gdf)),
        geometry_types=_geometry_types(gdf),
        invalid_geometry_count=int((~gdf.geometry.is_valid).sum()),
        empty_geometry_count=int(gdf.geometry.is_empty.sum()),
        bounds=bounds,
        fields=fields,
        name_field_candidates=_candidate_fields(fields, NAME_KEYWORDS),
        code_field_candidates=_candidate_fields(fields, CODE_KEYWORDS),
        area_mu_range=(round(min(areas), 4), round(max(areas), 4)) if areas else (None, None),
        overlap_count=_overlap_count(repaired),
        multiple_shp_files=siblings if len(siblings) > 1 else [],
    )


_REQUIRED_PLATFORM_COLUMNS = {
    "farms": {"geom"},
    "fields": {"field_code", "source_file", "source_layer", "need_manual_review", "geom"},
    "soil_sample_points": {"field_id", "season_id", "geom", "geom_wkt", "need_manual_review"},
}

_REQUIRED_GEOMETRY_COLUMNS = {
    ("farms", "geom"): ("MULTIPOLYGON", 4326),
    ("fields", "geom"): ("MULTIPOLYGON", 4326),
    ("soil_sample_points", "geom"): ("POINT", 4326),
}


def ensure_platform_schema(db: Session) -> None:
    """Validate PostgreSQL schema prerequisites without mutating the database."""

    if db.bind is None or db.bind.dialect.name != "postgresql":
        return

    postgis = postgis_report(db)
    if not postgis["enabled"]:
        raise RuntimeError(
            "PLATFORM_SCHEMA_NOT_READY: PostGIS is required and must be installed outside runtime services"
        )

    missing_columns: dict[str, list[str]] = {}
    for table_name, required_columns in _REQUIRED_PLATFORM_COLUMNS.items():
        actual_columns = set(
            db.scalars(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = current_schema()
                      AND table_name = :table_name
                    """
                ),
                {"table_name": table_name},
            ).all()
        )
        missing = sorted(required_columns - actual_columns)
        if missing:
            missing_columns[table_name] = missing

    if missing_columns:
        detail = ", ".join(
            f"{table_name}({','.join(columns)})"
            for table_name, columns in sorted(missing_columns.items())
        )
        raise RuntimeError(
            "PLATFORM_SCHEMA_NOT_READY: PostgreSQL schema must be migrated before field import; "
            f"missing columns: {detail}"
        )

    geometry_rows = db.execute(
        text(
            """
            SELECT f_table_name, f_geometry_column, type, srid
            FROM geometry_columns
            WHERE f_table_schema = current_schema()
              AND f_table_name IN ('farms', 'fields', 'soil_sample_points')
            """
        )
    ).mappings().all()
    actual_geometry = {
        (str(row["f_table_name"]), str(row["f_geometry_column"])): (
            str(row["type"]).upper(),
            int(row["srid"]),
        )
        for row in geometry_rows
    }
    geometry_mismatches = {
        f"{table_name}.{column_name}": {
            "expected": expected,
            "actual": actual_geometry.get((table_name, column_name)),
        }
        for (table_name, column_name), expected in _REQUIRED_GEOMETRY_COLUMNS.items()
        if actual_geometry.get((table_name, column_name)) != expected
    }
    if geometry_mismatches:
        detail = ", ".join(
            f"{name}=expected{values['expected']!r}/actual{values['actual']!r}"
            for name, values in sorted(geometry_mismatches.items())
        )
        raise RuntimeError(
            "PLATFORM_SCHEMA_NOT_READY: PostgreSQL geometry schema must be migrated before field import; "
            f"{detail}"
        )


def postgis_report(db: Session) -> dict[str, Any]:
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return {"enabled": False, "dialect": db.bind.dialect.name if db.bind else "unknown", "version": None}
    ext = db.execute(text("SELECT extname, extversion FROM pg_extension WHERE extname = 'postgis'")).mappings().first()
    version = db.scalar(text("SELECT PostGIS_Version()")) if ext else None
    return {"enabled": bool(ext), "extension": dict(ext) if ext else None, "version": version}


def ensure_farm_scope(db: Session, *, farm_id: str | None, farm_name: str, year: int, org_id: str | None = None) -> tuple[Organization, Farm, GrowingSeason]:
    if farm_id:
        farm = db.get(Farm, farm_id)
        if not farm:
            organization_id = org_id or "org_demo"
            organization = db.get(Organization, organization_id) or Organization(id=organization_id, name="Demo Organization")
            db.add(organization)
            farm = Farm(id=farm_id, org_id=organization.id, name=farm_name)
            db.add(farm)
        else:
            organization = db.get(Organization, farm.org_id)
            if not organization:
                organization = Organization(id=farm.org_id, name="Demo Organization")
                db.add(organization)
    else:
        organization_id = org_id or "org_demo"
        organization = db.get(Organization, organization_id) or Organization(id=organization_id, name="Demo Organization")
        db.add(organization)
        farm = db.scalar(select(Farm).where(Farm.org_id == organization.id, Farm.name == farm_name))
        if not farm:
            farm = Farm(id=stable_id("farm", f"{organization.id}:{farm_name}"), org_id=organization.id, name=farm_name)
            db.add(farm)
    db.flush()

    season_name = f"{year} 水稻季"
    season = db.scalar(
        select(GrowingSeason).where(
            GrowingSeason.farm_id == farm.id,
            GrowingSeason.field_id.is_(None),
            GrowingSeason.year == year,
            GrowingSeason.season_name == season_name,
        )
    )
    if not season:
        season = GrowingSeason(
            id=stable_id("season", f"{farm.id}:{year}:{season_name}"),
            org_id=farm.org_id,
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


def _value(row: Any, field_name: str | None) -> str | None:
    if not field_name:
        return None
    value = row.get(field_name)
    if value is None:
        return None
    text_value = str(value).strip()
    return text_value or None


def _first_candidate(row: Any, candidates: list[str]) -> str | None:
    for candidate in candidates:
        value = _value(row, candidate)
        if value:
            return value
    return None


def _find_existing_field(db: Session, *, farm_id: str, field_code: str | None, name: str) -> Field | None:
    if field_code:
        existing = db.scalar(select(Field).where(Field.farm_id == farm_id, Field.field_code == field_code))
        if existing:
            return existing
    return db.scalar(select(Field).where(Field.farm_id == farm_id, Field.name == name))


def import_field_boundaries(
    db: Session,
    *,
    shp_path: str | Path,
    farm_name: str,
    year: int,
    farm_id: str | None = None,
    org_id: str | None = None,
    name_field: str | None = None,
    code_field: str | None = None,
    match_soil: bool = True,
) -> FieldImportResult:
    ensure_platform_schema(db)
    dry_run = dry_run_shapefile(shp_path)
    gdf = read_boundary_gdf(shp_path).to_crs(epsg=4326)
    fields = [column for column in gdf.columns if column != gdf.geometry.name]
    name_candidates = [name_field] if name_field else dry_run.name_field_candidates
    code_candidates = [code_field] if code_field else dry_run.code_field_candidates
    organization, farm, season = ensure_farm_scope(db, farm_id=farm_id, farm_name=farm_name, year=year, org_id=org_id)
    result = FieldImportResult(farm_id=farm.id, organization_id=organization.id, season_id=season.id, dry_run=dry_run.to_report())
    raw_names = [
        _first_candidate(row, [item for item in name_candidates if item])
        for _, row in gdf.iterrows()
    ]
    duplicate_names = {name for name in raw_names if name and raw_names.count(name) > 1}
    name_occurrences: dict[str, int] = {}
    global_polygons = list(polygonize(unary_union([_force_2d(geom) for geom in gdf.geometry if geom is not None and not geom.is_empty])))
    used_global_polygon_indexes: set[int] = set()

    def fallback_polygon_for(line_geom: Any) -> MultiPolygon | None:
        if not global_polygons or line_geom is None or line_geom.is_empty:
            return None
        line_2d = _force_2d(line_geom)
        best_index: int | None = None
        best_score = 0.0
        for polygon_index, polygon in enumerate(global_polygons):
            if polygon_index in used_global_polygon_indexes:
                continue
            score = polygon.boundary.intersection(line_2d).length
            if score > best_score:
                best_score = score
                best_index = polygon_index
        if best_index is None or best_score <= 0:
            return None
        used_global_polygon_indexes.add(best_index)
        return MultiPolygon([global_polygons[best_index]])

    for index, row in gdf.iterrows():
        field_code = _first_candidate(row, [item for item in code_candidates if item])
        raw_name = _first_candidate(row, [item for item in name_candidates if item])
        duplicate_needs_review = False
        if raw_name and raw_name in duplicate_names and not field_code:
            name_occurrences[raw_name] = name_occurrences.get(raw_name, 0) + 1
            field_code = f"{Path(shp_path).stem}_{index + 1:03d}"
            name = f"{raw_name}-{name_occurrences[raw_name]}"
            duplicate_needs_review = True
        else:
            name = raw_name or field_code or f"{farm.name}-{index + 1}号田"
        geom = _to_multipolygon(row.geometry)
        fallback_needs_review = False
        if geom is None:
            geom = fallback_polygon_for(row.geometry)
            fallback_needs_review = geom is not None
        if geom is None:
            result.skipped += 1
            continue
        centroid = geom.representative_point()
        boundary_geojson = json.dumps(mapping(geom), ensure_ascii=False)
        values = {
            "org_id": farm.org_id,
            "farm_id": farm.id,
            "field_code": field_code,
            "name": name,
            "area_mu": _area_mu_4326(geom),
            "centroid_lon": float(centroid.x),
            "centroid_lat": float(centroid.y),
            "boundary_geojson": boundary_geojson,
            "geom": f"SRID=4326;{geom.wkt}",
            "source_file": str(shp_path),
            "source_layer": Path(shp_path).stem,
            "need_manual_review": duplicate_needs_review or fallback_needs_review or not geom.is_valid,
        }
        existing = _find_existing_field(db, farm_id=farm.id, field_code=field_code, name=name)
        if existing:
            for key, value in values.items():
                setattr(existing, key, value)
            result.updated += 1
        else:
            db.add(Field(id=stable_id("field", f"{farm.id}:{field_code or name}"), **values))
            result.inserted += 1

    db.commit()
    if match_soil:
        result.soil_match = match_soil_points_to_fields(db, farm_id=farm.id, dry_run=False)
    return result


def _sqlite_match(db: Session, *, farm_id: str, dry_run: bool) -> dict[str, int]:
    from shapely import wkt

    fields = list(db.scalars(select(Field).where(Field.farm_id == farm_id)))
    field_geoms = []
    for field_item in fields:
        geom_text = field_item.geom or ""
        if geom_text.startswith("SRID=4326;"):
            geom_text = geom_text.removeprefix("SRID=4326;")
        if not geom_text:
            continue
        field_geoms.append((field_item.id, wkt.loads(geom_text)))

    matched = unmatched = ambiguous = 0
    for point in db.scalars(select(SoilSamplePoint).where(SoilSamplePoint.farm_id == farm_id)):
        point_geom = Point(point.lon, point.lat)
        hits = [field_id for field_id, geom in field_geoms if geom.contains(point_geom) or geom.intersects(point_geom)]
        if len(hits) == 1:
            matched += 1
            if not dry_run:
                point.field_id = hits[0]
                point.need_manual_review = False
        elif len(hits) > 1:
            ambiguous += 1
            if not dry_run:
                point.field_id = None
                point.need_manual_review = True
        else:
            unmatched += 1
            if not dry_run:
                point.field_id = None
                point.need_manual_review = False
    if not dry_run:
        db.commit()
    return {"matched_count": matched, "unmatched_count": unmatched, "ambiguous_count": ambiguous}


def match_soil_points_to_fields(db: Session, *, farm_id: str, dry_run: bool = False) -> dict[str, int]:
    if db.bind is None or db.bind.dialect.name != "postgresql":
        return _sqlite_match(db, farm_id=farm_id, dry_run=dry_run)

    rows = db.execute(
        text(
            """
            SELECT p.id AS point_id, array_agg(f.id ORDER BY f.id) AS field_ids
            FROM soil_sample_points p
            JOIN fields f
              ON f.farm_id = p.farm_id
             AND f.geom IS NOT NULL
             AND p.geom IS NOT NULL
             AND (ST_Contains(f.geom, p.geom) OR ST_Intersects(f.geom, p.geom))
            WHERE p.farm_id = :farm_id
            GROUP BY p.id
            """
        ),
        {"farm_id": farm_id},
    ).mappings().all()
    hit_map = {row["point_id"]: list(row["field_ids"] or []) for row in rows}
    all_point_ids = list(db.scalars(select(SoilSamplePoint.id).where(SoilSamplePoint.farm_id == farm_id)))
    matched = ambiguous = unmatched = 0
    for point_id in all_point_ids:
        hits = hit_map.get(point_id, [])
        if len(hits) == 1:
            matched += 1
            if not dry_run:
                db.execute(text("UPDATE soil_sample_points SET field_id = :field_id, need_manual_review = false WHERE id = :point_id"), {"field_id": hits[0], "point_id": point_id})
        elif len(hits) > 1:
            ambiguous += 1
            if not dry_run:
                db.execute(text("UPDATE soil_sample_points SET field_id = NULL, need_manual_review = true WHERE id = :point_id"), {"point_id": point_id})
        else:
            unmatched += 1
            if not dry_run:
                db.execute(text("UPDATE soil_sample_points SET field_id = NULL, need_manual_review = false WHERE id = :point_id"), {"point_id": point_id})
    if not dry_run:
        db.commit()
    return {"matched_count": matched, "unmatched_count": unmatched, "ambiguous_count": ambiguous}
