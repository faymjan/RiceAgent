"""Legacy offline-SQLite schema helper for rice-variety candidate data.

PostgreSQL schema evolution belongs to Alembic and is rejected here. Upgrade
creates only the tables owned by this offline feature. Downgrade is explicit
and destructive.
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
from app.db.session import ensure_sqlite_schema_target, get_engine


TABLE_NAMES = [
    "rice_variety_import_batch",
    "rice_variety_source_file",
    "rice_variety_raw_row",
    "rice_variety",
    "rice_variety_name_observation",
    "rice_variety_alias",
    "rice_variety_approval",
    "rice_variety_characteristic_version",
    "rice_variety_cultivation_parameter_version",
    "rice_variety_record_link",
    "rice_variety_data_issue",
]


def upgrade() -> None:
    engine = get_engine()
    ensure_sqlite_schema_target(engine, operation="rice-variety metadata migration upgrade")
    for name in TABLE_NAMES:
        Base.metadata.tables[name].create(bind=engine, checkfirst=True)


def downgrade(*, confirmed: bool) -> None:
    if not confirmed:
        raise SystemExit("Downgrade requires --confirm-destructive and must never target production implicitly.")
    engine = get_engine()
    ensure_sqlite_schema_target(engine, operation="rice-variety metadata migration downgrade")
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
