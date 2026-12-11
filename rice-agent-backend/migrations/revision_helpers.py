"""Small, migration-layer-only safety helpers used by revision downgrades."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import text
from sqlalchemy.engine import Connection


def require_empty_tables(connection: Connection, tables: Iterable[str], *, revision: str) -> None:
    """Refuse a downgrade that would discard rows from newly introduced tables."""
    for table in tables:
        if not table.replace("_", "").isalnum():  # static revision constants only
            raise ValueError(f"unsafe table identifier: {table!r}")
        has_rows = connection.execute(
            text(f'SELECT EXISTS (SELECT 1 FROM public."{table}" LIMIT 1)')
        ).scalar_one()
        if has_rows:
            raise RuntimeError(
                f"IRREVERSIBLE_WITH_GUARD: {revision} downgrade would discard data from {table}; "
                "restore a verified database backup instead"
            )
