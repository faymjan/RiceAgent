"""Read-only runtime gate for PostgreSQL schema ownership."""

from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


EXPECTED_ALEMBIC_HEAD = "0014_source_authority"


def require_database_at_expected_head(engine: Engine) -> str:
    """Fail before business writes when PostgreSQL is not at the code head."""
    if engine.dialect.name != "postgresql":
        raise RuntimeError(
            "POSTGRESQL_MIGRATION_STATE_REQUIRED: runtime head checks apply only to PostgreSQL"
        )
    with engine.connect() as connection:
        if "alembic_version" not in inspect(connection).get_table_names(schema="public"):
            raise RuntimeError(
                "DATABASE_MIGRATION_REQUIRED: public.alembic_version is missing; "
                f"expected head {EXPECTED_ALEMBIC_HEAD}"
            )
        revisions = [
            row[0]
            for row in connection.execute(
                text("SELECT version_num FROM public.alembic_version ORDER BY version_num")
            )
        ]
    if revisions != [EXPECTED_ALEMBIC_HEAD]:
        raise RuntimeError(
            "DATABASE_MIGRATION_REQUIRED: "
            f"expected {EXPECTED_ALEMBIC_HEAD}, current={revisions or ['UNVERSIONED']}"
        )
    return EXPECTED_ALEMBIC_HEAD
