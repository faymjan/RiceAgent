"""Drop only a loopback, marker-named migration dry-run database."""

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
    validate_isolated_migration_target,
    verify_connected_migration_target,
    verify_isolated_database_provenance,
)


def drop(
    database_name: str,
    *,
    runtime_database_url: str | None = None,
) -> dict[str, object]:
    configured_runtime = runtime_database_url or settings.rice_agent_database_url
    runtime = make_url(configured_runtime)
    validate_isolated_migration_target(
        configured_runtime, runtime.set(database=database_name)
    )
    admin = runtime.set(database="postgres")
    engine = create_engine(admin, isolation_level="AUTOCOMMIT", future=True)
    try:
        with engine.connect() as connection:
            verify_connected_migration_target(
                connection, admin, require_provenance=False
            )
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname=:name"), {"name": database_name}
            ).scalar_one_or_none()
            if not exists:
                return {
                    "status": "ALREADY_ABSENT",
                    "database": database_name,
                    "protected_runtime_database_writes": 0,
                }
            verify_isolated_database_provenance(connection, database_name)
            terminated = connection.execute(
                text(
                    "SELECT count(*) FROM ("
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname=:name AND pid <> pg_backend_pid()"
                    ") AS terminated"
                ),
                {"name": database_name},
            ).scalar_one()
            quoted = connection.dialect.identifier_preparer.quote(database_name)
            connection.exec_driver_sql(f"DROP DATABASE {quoted}")
    finally:
        engine.dispose()
    return {
        "status": "DROPPED",
        "database": database_name,
        "terminated_target_connections": int(terminated),
        "protected_runtime_database_writes": 0,
        "isolated_database_write": "DROP_DATABASE",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-name", required=True)
    parser.add_argument("--report", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = drop(args.database_name)
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
