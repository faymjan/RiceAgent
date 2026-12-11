from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description="Dry-run a scoped rice-variety review workbook without importing it")
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--workbook", required=True)
    parser.add_argument("--org-id", default="org_demo")
    parser.add_argument("--report")
    args = parser.parse_args()
    if not args.database_url.startswith("sqlite:///"):
        raise SystemExit("safety gate: review dry-run only accepts an explicit local SQLite database")
    from app.services.rice_variety_review_service import dry_run_review_workbook

    engine = create_engine(args.database_url, connect_args={"check_same_thread": False}, future=True)
    try:
        with Session(engine) as db:
            result = dry_run_review_workbook(db, workbook_path=args.workbook, org_id=args.org_id)
    finally:
        engine.dispose()
    output = json.dumps(result, ensure_ascii=False, indent=2)
    if args.report:
        Path(args.report).write_text(output + "\n", encoding="utf-8")
    print(output)
    return 0 if result["status"] != "INVALID" else 2


if __name__ == "__main__":
    raise SystemExit(main())
