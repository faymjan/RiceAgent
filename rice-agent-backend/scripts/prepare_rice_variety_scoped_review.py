"""Build and optionally persist the deterministic 20-variety scoped-review shortlist."""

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
from app.db.models import RiceVarietyRawRow, RiceVarietySourceFile
from app.services.rice_variety_review_workflow_service import (
    build_high_value_shortlist,
    persist_review_batch,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--report-dir", type=Path, required=True)
    parser.add_argument("--import-batch-id", required=True)
    parser.add_argument("--org-id", default="org_demo")
    parser.add_argument("--created-by", default="scoped_review_workflow")
    parser.add_argument("--dry-run-only", action="store_true")
    args = parser.parse_args()
    if not args.database_url.startswith("sqlite:///"):
        raise SystemExit("This command is intentionally restricted to an explicit local SQLite development database.")

    engine = create_engine(args.database_url, connect_args={"check_same_thread": False}, future=True)
    try:
        init_db(engine)
        with Session(engine) as db:
            shortlist = build_high_value_shortlist(
                db,
                org_id=args.org_id,
                import_batch_id=args.import_batch_id,
            )
            created = False
            review_batch_id = None
            if not args.dry_run_only:
                review_batch, created = persist_review_batch(
                    db,
                    shortlist=shortlist,
                    org_id=args.org_id,
                    created_by=args.created_by,
                )
                review_batch_id = review_batch.review_batch_id
            selected_raw_ids = {
                raw_id
                for item in [*shortlist["group_a"], *shortlist["group_b"]]
                for raw_id in [*item["characteristic_row_ids"], *item["cultivation_row_ids"]]
            }
            source_files = {
                item.source_file_id: item
                for item in db.query(RiceVarietySourceFile).all()
            }
            selected_raw_rows = []
            if selected_raw_ids:
                for row in (
                    db.query(RiceVarietyRawRow)
                    .filter(RiceVarietyRawRow.raw_row_id.in_(selected_raw_ids))
                    .order_by(RiceVarietyRawRow.source_file_id, RiceVarietyRawRow.source_row_number)
                ):
                    payload = json.loads(row.raw_payload)
                    source_file = source_files[row.source_file_id]
                    selected_raw_rows.append({
                        "raw_row_id": row.raw_row_id,
                        "file_role": source_file.file_role,
                        "source_file_id": row.source_file_id,
                        "sheet_name": row.sheet_name,
                        "source_row_number": row.source_row_number,
                        "raw_row_hash": row.raw_row_hash,
                        "cells": payload.get("cells", []),
                    })
    finally:
        engine.dispose()

    args.report_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "title": shortlist["title"],
        "review_batch_code": shortlist["review_batch_code"],
        "review_batch_id": review_batch_id,
        "created": created,
        "dry_run_only": args.dry_run_only,
        "selection_policy": shortlist["selection_policy"],
        "statistics": shortlist["statistics"],
        "group_a_names": [item["canonical_name"] for item in shortlist["group_a"]],
        "group_b_names": [item["canonical_name"] for item in shortlist["group_b"]],
        "algorithm_default_approved": 0,
    }
    (args.report_dir / "shortlist_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.report_dir / "shortlist_detail.json").write_text(
        json.dumps(shortlist, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.report_dir / "selected_raw_rows.json").write_text(
        json.dumps(selected_raw_rows, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not args.dry_run_only:
        result = {
            "review_batch_id": review_batch_id,
            "review_batch_code": shortlist["review_batch_code"],
            "created": created,
            "status": "PENDING_REVIEW",
            "shortlist_count": shortlist["statistics"]["shortlist_count"],
            "algorithm_default_approved": 0,
        }
        result_name = "review_batch_first_run_result.json" if created else "review_batch_idempotency_result.json"
        (args.report_dir / result_name).write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
