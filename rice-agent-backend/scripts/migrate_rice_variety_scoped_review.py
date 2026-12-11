"""Legacy offline-SQLite helper for scoped review and evidence tables.

PostgreSQL schema evolution belongs to Alembic and is rejected here.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db import models  # noqa: F401
from app.db.base import Base
from sqlalchemy import inspect

from app.db.session import ensure_sqlite_schema_target, get_engine


TABLE_NAMES = [
    "rice_variety_review_batch",
    "rice_variety_evidence_link",
    "rice_variety_review_decision",
]


def upgrade(engine=None) -> None:
    engine = engine or get_engine()
    ensure_sqlite_schema_target(engine, operation="scoped-review metadata migration upgrade")
    for name in TABLE_NAMES:
        Base.metadata.tables[name].create(bind=engine, checkfirst=True)
    columns = {item["name"] for item in inspect(engine).get_columns("rice_variety_evidence_link")}
    additions = {
        "review_scope": "VARCHAR(80)",
        "evidence_details_json": "TEXT NOT NULL DEFAULT '[]'",
    }
    with engine.begin() as connection:
        for column_name, definition in additions.items():
            if column_name not in columns:
                connection.exec_driver_sql(
                    f"ALTER TABLE rice_variety_evidence_link ADD COLUMN {column_name} {definition}"
                )
        connection.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_rice_variety_evidence_link_review_scope "
            "ON rice_variety_evidence_link (review_scope)"
        )


def downgrade(*, confirmed: bool) -> None:
    if not confirmed:
        raise SystemExit("Downgrade requires --confirm-destructive and must never target production implicitly.")
    engine = get_engine()
    ensure_sqlite_schema_target(engine, operation="scoped-review metadata migration downgrade")
    for name in reversed(TABLE_NAMES):
        Base.metadata.tables[name].drop(bind=engine, checkfirst=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--downgrade", action="store_true")
    parser.add_argument("--confirm-destructive", action="store_true")
    args = parser.parse_args()
    if args.downgrade:
        downgrade(confirmed=args.confirm_destructive)
    else:
        upgrade()


if __name__ == "__main__":
    main()
