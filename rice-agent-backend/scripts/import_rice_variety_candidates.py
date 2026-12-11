"""Run the SHA-gated rice-variety dry-run and optional local candidate import."""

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

from app.db.session import init_db
from app.services.rice_variety_import_service import (
    build_candidate_bundle,
    import_candidate_bundle,
    write_dry_run_reports,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-root", type=Path, required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--database-url")
    parser.add_argument("--org-id", default="org_demo")
    parser.add_argument("--dry-run-only", action="store_true")
    args = parser.parse_args()

    bundle = build_candidate_bundle(args.batch_root)
    write_dry_run_reports(bundle, args.report_dir)
    if args.dry_run_only:
        print(json.dumps(bundle.summary, ensure_ascii=False, indent=2, default=str))
        return
    if not args.database_url:
        raise SystemExit("--database-url is required unless --dry-run-only is used")
    if not args.database_url.startswith("sqlite:///"):
        raise SystemExit("This command is intentionally restricted to an explicit local SQLite development database.")

    engine = create_engine(args.database_url, connect_args={"check_same_thread": False}, future=True)
    try:
        init_db(engine)
        with Session(engine) as db:
            result = import_candidate_bundle(db, bundle, org_id=args.org_id)
    finally:
        engine.dispose()
    state_result = {
        "batch_id": result["batch_id"],
        "status": result["summary"].get("status", "CANDIDATE_IMPORT_COMPLETE"),
        "database_counts": result["summary"].get("database_counts", {}),
        "approved_count": result["summary"].get("approved_count", 0),
        "verified_from_existing_batch": bool(result["idempotent"]),
    }
    result_path = args.report_dir / "candidate_import_result.json"
    result_path.write_text(json.dumps(state_result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if result["idempotent"]:
        idempotency_path = args.report_dir / "candidate_import_idempotency_result.json"
        idempotency_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
