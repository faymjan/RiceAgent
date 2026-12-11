"""Fingerprint-guarded Alembic baseline adoption for an isolated legacy clone.

This phase deliberately rejects the protected runtime database.  It is the
only supported way to stamp a non-empty, unversioned database.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from alembic import command
from sqlalchemy import create_engine, inspect, text

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from scripts.audit_database_schema_drift import write_json
from scripts.postgres_migration_objects import LEGACY_TABLES
from scripts.postgres_migration_preflight import run_preflight
from scripts.postgres_migration_safety import verify_connected_migration_target
from scripts.run_isolated_alembic import alembic_config, guarded_url_for_database


def adopt(database_name: str, *, runtime_database_url: str | None = None) -> dict[str, object]:
    target = guarded_url_for_database(database_name, runtime_database_url)
    preflight = run_preflight(target)
    if preflight["status"] != "READY_FOR_BASELINE_ADOPTION":
        raise RuntimeError(
            f"LEGACY_BASELINE_ADOPTION_REFUSED: preflight={preflight['status']}"
        )
    engine = create_engine(target, future=True)
    try:
        with engine.connect() as raw_connection:
            connection = raw_connection.execution_options(isolation_level="SERIALIZABLE")
            with connection.begin():
                verify_connected_migration_target(connection, target)
                tables = set(inspect(connection).get_table_names(schema="public")) - {
                    "spatial_ref_sys",
                    "alembic_version",
                }
                if tables != LEGACY_TABLES:
                    raise RuntimeError("LEGACY_BASELINE_ADOPTION_REFUSED: table set changed")
                preparer = connection.dialect.identifier_preparer
                qualified_tables = ", ".join(
                    f"public.{preparer.quote(table)}" for table in sorted(LEGACY_TABLES)
                )
                # SHARE locks block concurrent DML and DDL on all legacy tables
                # while allowing the read-only fingerprint connections below.
                connection.exec_driver_sql(f"LOCK TABLE {qualified_tables} IN SHARE MODE")
                final_preflight = run_preflight(target)
                if final_preflight["status"] != "READY_FOR_BASELINE_ADOPTION":
                    raise RuntimeError(
                        "LEGACY_BASELINE_ADOPTION_REFUSED: locked revalidation failed"
                    )
                config = alembic_config()
                config.attributes["migration_url"] = target
                config.attributes["connection"] = connection
                config.attributes["legacy_adoption_verified"] = True
                command.stamp(config, "0001_legacy_pg7")
                version = connection.execute(
                    text("SELECT version_num FROM public.alembic_version")
                ).scalar_one()
                post_stamp_tables = set(
                    inspect(connection).get_table_names(schema="public")
                ) - {"spatial_ref_sys", "alembic_version"}
                if post_stamp_tables != LEGACY_TABLES:
                    raise RuntimeError(
                        "LEGACY_BASELINE_ADOPTION_VERIFY_FAILED: table set changed"
                    )
    finally:
        engine.dispose()
    if version != "0001_legacy_pg7":
        raise RuntimeError("LEGACY_BASELINE_ADOPTION_VERIFY_FAILED")
    return {
        "status": "BASELINE_ADOPTED",
        "database": database_name,
        "revision": version,
        "fingerprint_match": True,
        "preconditions": "PASS",
        "protected_runtime_database_writes": 0,
        "isolated_database_write": "ALEMBIC_STAMP_ONLY",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-name", required=True)
    parser.add_argument("--report", type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = adopt(args.database_name)
    if args.report:
        write_json(args.report, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
