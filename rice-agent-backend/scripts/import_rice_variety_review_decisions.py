"""Strict, local-SQLite-only importer for scoped rice-variety review workbooks."""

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


IMPORTABLE_DRY_RUN_STATUSES = {"READY", "READY_WITH_BLOCKED"}


def _is_importable_dry_run(status: object) -> bool:
    return status in IMPORTABLE_DRY_RUN_STATUSES


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Dry-run and import a scoped rice-variety review workbook")
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--org-id", default="org_demo")
    parser.add_argument(
        "--review-scope",
        action="append",
        choices=("VARIETY_IDENTITY", "APPROVAL_METADATA"),
        help="Import only the selected review scope; may be repeated.",
    )
    parser.add_argument("--report", type=Path)
    parser.add_argument("--execute", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if not args.database_url.startswith("sqlite:///"):
        raise SystemExit("safety gate: only an explicit local SQLite database is accepted")
    if not args.workbook.is_file():
        raise SystemExit("review workbook is missing")

    from app.services.rice_variety_review_service import dry_run_review_workbook, import_review_workbook

    engine = create_engine(args.database_url, connect_args={"check_same_thread": False}, future=True)
    try:
        with Session(engine) as db:
            dry_run = dry_run_review_workbook(
                db,
                workbook_path=args.workbook,
                org_id=args.org_id,
                review_scopes=set(args.review_scope) if args.review_scope else None,
            )
            output: dict[str, object] = {"dry_run": dry_run, "import": None}
            if _is_importable_dry_run(dry_run.get("status")) and args.execute:
                output["import"] = import_review_workbook(
                    db,
                    workbook_path=args.workbook,
                    org_id=args.org_id,
                    review_scopes=set(args.review_scope) if args.review_scope else None,
                )
    finally:
        engine.dispose()

    serialized = json.dumps(output, ensure_ascii=False, indent=2, default=str)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)
    return 0 if _is_importable_dry_run(dry_run.get("status")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
