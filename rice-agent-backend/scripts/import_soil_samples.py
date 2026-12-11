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
from app.services.soil_import_service import import_soil_samples, parse_soil_excel


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Import soil sample Excel into rice_agent_platform.")
    parser.add_argument("--excel", required=True, help="Path to soil Excel file")
    parser.add_argument("--farm-name", required=True, help="Farm name, e.g. 上海光明农场")
    parser.add_argument("--org-id", default=None, help="Optional organization id")
    parser.add_argument("--year", type=int, required=True, help="Growing season year, e.g. 2024")
    parser.add_argument("--dry-run", action="store_true", help="Parse and report without writing database")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    parsed = parse_soil_excel(args.excel)
    print(json.dumps({"dry_run": bool(args.dry_run), **parsed.to_report()}, ensure_ascii=False, indent=2, default=str))
    if args.dry_run:
        return 0

    engine = get_engine()
    if engine.dialect.name == "sqlite":
        init_db(engine)
    else:
        require_database_at_expected_head(engine)
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        result = import_soil_samples(db, parsed, farm_name=args.farm_name, org_id=args.org_id, year=args.year)
        print(json.dumps(result.__dict__, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
