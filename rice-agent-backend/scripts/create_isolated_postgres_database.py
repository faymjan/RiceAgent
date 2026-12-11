"""Create a provenance-marked loopback database for migration dry-runs only.

PostGIS installation here is isolated-database bootstrap, not an application
runtime schema owner and not part of the Alembic revision chain.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from scripts.audit_database_schema_drift import write_json
from scripts.postgres_migration_safety import (
    mark_isolated_database_provenance,
    sanitized_identity,
    validate_isolated_migration_target,
    verify_connected_migration_target,
)


def create(
    database_name: str,
    *,
    runtime_database_url: str | None = None,
) -> dict[str, object]:
    configured_runtime = runtime_database_url or settings.rice_agent_database_url
    runtime = make_url(configured_runtime)
    if (runtime.database or "").casefold() != "rice_agent_platform":
        raise RuntimeError("CONFIGURED_RUNTIME_IDENTITY_UNEXPECTED")
    target = validate_isolated_migration_target(
        configured_runtime, runtime.set(database=database_name)
    )
    admin = runtime.set(database="postgres")
    admin_engine = create_engine(admin, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as connection:
            verify_connected_migration_target(
                connection, admin, require_provenance=False
            )
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname=:name"),
                {"name": database_name},
            ).scalar_one_or_none()
            if exists:
                raise RuntimeError("ISOLATED_CREATE_TARGET_ALREADY_EXISTS")
            quoted = connection.dialect.identifier_preparer.quote(database_name)
            connection.exec_driver_sql(f"CREATE DATABASE {quoted}")
            mark_isolated_database_provenance(connection, database_name)
    finally:
        admin_engine.dispose()

    target_engine = create_engine(target, isolation_level="AUTOCOMMIT", future=True)
    try:
        with target_engine.connect() as connection:
            verify_connected_migration_target(connection, target)
            connection.exec_driver_sql("CREATE EXTENSION postgis")
            postgis_version = connection.execute(
                text("SELECT extversion FROM pg_extension WHERE extname='postgis'")
            ).scalar_one()
    finally:
        target_engine.dispose()
    return {
        "status": "CREATED",
        "target": sanitized_identity(target).as_dict(),
        "provenance": "VERIFIED",
        "postgis_version": postgis_version,
        "protected_runtime_database_writes": 0,
        "isolated_database_writes": "CREATE_DATABASE_AND_POSTGIS_BOOTSTRAP",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-name", required=True)
    parser.add_argument("--report", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = create(args.database_name)
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
