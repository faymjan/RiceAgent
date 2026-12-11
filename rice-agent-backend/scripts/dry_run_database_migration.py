"""Build the current ORM schema only in an explicitly isolated PostgreSQL DB.

This is an expected-schema reference, not a production migration command.  It
has no production override and refuses the configured runtime database.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.db import models  # noqa: F401
from app.db.base import Base
from scripts.audit_database_schema_drift import (
    code_schema_inventory,
    compare_code_to_postgres,
    postgres_schema_inventory,
    sanitized_database_identity,
    write_json,
)


ISOLATION_MARKERS = ("dryrun", "dry_run", "isolated", "temporary", "test")
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def validate_isolated_target(runtime_database_url: str, target_database_url: str) -> None:
    runtime = make_url(runtime_database_url)
    target = make_url(target_database_url)
    if not target.drivername.startswith("postgresql"):
        raise ValueError("ABORT_REAL_DATABASE_TARGET: target must be PostgreSQL")
    target_host = (target.host or "").lower()
    if target_host not in LOOPBACK_HOSTS:
        raise ValueError("ABORT_REAL_DATABASE_TARGET: dry-run target must be loopback-only")
    database_name = (target.database or "").lower()
    if not any(marker in database_name for marker in ISOLATION_MARKERS):
        raise ValueError("ABORT_REAL_DATABASE_TARGET: database name lacks an isolation marker")
    runtime_host = (runtime.host or "").lower()
    canonical_runtime_host = "loopback" if runtime_host in LOOPBACK_HOSTS else runtime_host
    canonical_target_host = "loopback" if target_host in LOOPBACK_HOSTS else target_host
    runtime_identity = (canonical_runtime_host, runtime.port, runtime.database)
    target_identity = (canonical_target_host, target.port, target.database)
    if runtime_identity == target_identity:
        raise ValueError("ABORT_REAL_DATABASE_TARGET: target equals configured runtime database")
    if canonical_runtime_host == canonical_target_host and runtime.database == target.database:
        raise ValueError("ABORT_REAL_DATABASE_TARGET: target host/database matches runtime")


def run_dry_run(target_database_url: str) -> dict[str, object]:
    validate_isolated_target(settings.rice_agent_database_url, target_database_url)
    engine = create_engine(target_database_url, future=True)
    try:
        with engine.connect() as connection:
            actual_database = connection.execute(text("SELECT current_database()" )).scalar_one()
            configured_database = make_url(target_database_url).database
            if actual_database != configured_database:
                raise RuntimeError("ABORT_REAL_DATABASE_TARGET: connected database differs from target URL")
            existing = set(inspect(connection).get_table_names(schema="public"))
            non_extension = existing - {"spatial_ref_sys"}
            if non_extension:
                raise RuntimeError(
                    "ABORT_REAL_DATABASE_TARGET: isolated target is not empty: "
                    + ", ".join(sorted(non_extension))
                )
            postgis = connection.execute(
                text("SELECT extversion FROM pg_extension WHERE extname='postgis'")
            ).scalar_one_or_none()
            if postgis is None:
                raise RuntimeError("Isolated target requires PostGIS before schema build")
        Base.metadata.create_all(engine)
        expected = code_schema_inventory()
        actual = postgres_schema_inventory(target_database_url)
        diff = compare_code_to_postgres(expected, actual)
        actionable = [
            item
            for item in diff["differences"]
            if item.get("actionable", True) and item["kind"] != "EXTRA_TABLE"
        ]
        return {
            "status": "PASS" if not actionable else "SCHEMA_DIFF_REMAINS",
            "dry_run_kind": "EMPTY_DATABASE_EXPECTED_SCHEMA_REFERENCE",
            "migration_chain_applied": False,
            "orm_metadata_reference_used": True,
            "target": sanitized_database_identity(target_database_url),
            "postgis_version": next(
                item["version"] for item in actual["extensions"] if item["name"] == "postgis"
            ),
            "target_application_table_count": actual["application_table_count"],
            "code_expected_table_count": expected["table_count"],
            "schema_diff": diff,
            "actionable_difference_count": len(actionable),
            "real_database_writes": 0,
            "isolated_test_database_writes": "schema-only",
        }
    finally:
        engine.dispose()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-test-database", required=True)
    parser.add_argument("--report", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    try:
        report = run_dry_run(args.target_test_database)
    except (ValueError, RuntimeError) as exc:
        raise SystemExit(str(exc)) from exc
    write_json(args.report, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "target": report["target"],
                "target_application_table_count": report["target_application_table_count"],
                "actionable_difference_count": report["actionable_difference_count"],
                "real_database_writes": 0,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
