"""Legacy SQLite-only helper for the fertilizer_application_records table.

Usage from repository root:
    python scripts/ensure_fertilizer_application_records_table.py

PostgreSQL schema evolution belongs to Alembic and is rejected here. For an
offline/disposable SQLite database, the helper creates only the missing table
and never drops tables or clears data.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "rice-agent-backend"
TABLE_NAME = "fertilizer_application_records"


def _prepare_backend_imports() -> None:
    if not BACKEND_DIR.exists():
        raise RuntimeError(f"backend directory not found: {BACKEND_DIR}")
    sys.path.insert(0, str(BACKEND_DIR))
    os.chdir(BACKEND_DIR)


def main() -> int:
    try:
        _prepare_backend_imports()

        from app.db.models import FertilizerApplicationRecord  # noqa: WPS433
        from app.db.session import ensure_sqlite_schema_target, get_engine  # noqa: WPS433

        print(f"checking table {TABLE_NAME}")
        engine = get_engine()
        ensure_sqlite_schema_target(engine, operation=f"legacy {TABLE_NAME} table ensure")
        inspector = inspect(engine)
        if inspector.has_table(TABLE_NAME):
            print(f"already exists: {TABLE_NAME}")
            print("done")
            return 0

        print(f"creating table {TABLE_NAME}")
        FertilizerApplicationRecord.__table__.create(bind=engine, checkfirst=True)

        inspector = inspect(engine)
        if not inspector.has_table(TABLE_NAME):
            raise RuntimeError(f"table was not created: {TABLE_NAME}")

        print(f"created: {TABLE_NAME}")
        print("done")
        return 0
    except (RuntimeError, SQLAlchemyError, OSError) as exc:
        print(f"failed to ensure table {TABLE_NAME}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
