from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.migration_state import require_database_at_expected_head
from app.db.session import get_engine, get_session_factory, init_db
from app.services.field_boundary_import_service import (
    dry_run_shapefile,
    import_field_boundaries,
    list_shapefiles,
    match_soil_points_to_fields,
    postgis_report,
    scan_shapefile_group,
)

DEFAULT_SHP_DIR = BACKEND_ROOT / "data" / "imports" / "spatial" / "field_boundaries" / "shanghai_guangming"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import field boundary Shapefile into rice_agent_platform.")
    parser.add_argument("--shp", required=False, help="Path to .shp file")
    parser.add_argument("--farm-id", default=None, help="Existing farm id, e.g. farm_77cbd7acf9e64d")
    parser.add_argument("--farm-name", required=True, help="Farm name, e.g. 上海光明农场")
    parser.add_argument("--org-id", default=None, help="Optional organization id")
    parser.add_argument("--year", type=int, required=True, help="Growing season year, e.g. 2024")
    parser.add_argument("--name-field", default=None, help="Optional Shapefile field used as field name")
    parser.add_argument("--code-field", default=None, help="Optional Shapefile field used as field code")
    parser.add_argument("--dry-run", action="store_true", help="Inspect Shapefile without writing database")
    parser.add_argument("--match-soil-only", action="store_true", help="Only match existing soil_sample_points to imported fields")
    parser.add_argument("--skip-soil-match", action="store_true", help="Do not match soil points after field import")
    return parser.parse_args()


def resolve_shp_arg(shp: str | None) -> Path:
    if shp:
        return Path(shp)
    candidates = list_shapefiles(DEFAULT_SHP_DIR)
    if len(candidates) == 1:
        return Path(candidates[0])
    print(
        json.dumps(
            {
                "default_directory": str(DEFAULT_SHP_DIR),
                "shp_files": candidates,
                "message": "Please pass --shp when no Shapefile or multiple Shapefiles are present.",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    raise SystemExit(2)


def main() -> int:
    args = parse_args()
    shp_path = resolve_shp_arg(args.shp)
    directory_shps = list_shapefiles(shp_path.parent)
    file_group = scan_shapefile_group(shp_path)

    if args.dry_run:
        report = dry_run_shapefile(shp_path).to_report()
        report["directory_shp_files"] = directory_shps
        print(json.dumps({"dry_run": True, **report}, ensure_ascii=False, indent=2, default=str))
        return 0

    engine = get_engine()
    if engine.dialect.name == "sqlite":
        init_db(engine)
    else:
        require_database_at_expected_head(engine)
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        postgis = postgis_report(db)
        if db.bind is not None and db.bind.dialect.name == "postgresql" and not postgis.get("enabled"):
            print(json.dumps({"postgis": postgis, "error": "PostGIS extension is not enabled"}, ensure_ascii=False, indent=2, default=str))
            return 1

        if args.match_soil_only:
            if not args.farm_id:
                raise SystemExit("--farm-id is required with --match-soil-only")
            match = match_soil_points_to_fields(db, farm_id=args.farm_id, dry_run=False)
            print(json.dumps({"postgis": postgis, "soil_match": match}, ensure_ascii=False, indent=2, default=str))
            return 0

        result = import_field_boundaries(
            db,
            shp_path=shp_path,
            farm_id=args.farm_id,
            farm_name=args.farm_name,
            org_id=args.org_id,
            year=args.year,
            name_field=args.name_field,
            code_field=args.code_field,
            match_soil=not args.skip_soil_match,
        )
        print(
            json.dumps(
                {
                    "postgis": postgis,
                    "file_group": file_group.__dict__,
                    "directory_shp_files": directory_shps,
                    "farm_id": result.farm_id,
                    "organization_id": result.organization_id,
                    "season_id": result.season_id,
                    "inserted": result.inserted,
                    "updated": result.updated,
                    "skipped": result.skipped,
                    "soil_match": result.soil_match,
                    "dry_run_summary": result.dry_run,
                },
                ensure_ascii=False,
                indent=2,
                default=str,
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
