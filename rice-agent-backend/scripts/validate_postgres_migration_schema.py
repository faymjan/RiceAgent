"""Read-only validation of an isolated migrated PostgreSQL schema against ORM metadata."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from scripts.audit_database_schema_drift import (
    code_schema_inventory,
    compare_code_to_postgres,
    postgres_schema_inventory,
    write_json,
)
from scripts.check_database_migration_state import check_state
from scripts.postgres_migration_safety import validate_isolated_migration_target


def validate(database_name: str, *, runtime_database_url: str | None = None) -> dict[str, object]:
    configured_runtime = runtime_database_url or settings.rice_agent_database_url
    runtime = make_url(configured_runtime)
    target = validate_isolated_migration_target(
        configured_runtime, runtime.set(database=database_name)
    )
    actual = postgres_schema_inventory(target.render_as_string(hide_password=False))
    expected = code_schema_inventory()
    difference = compare_code_to_postgres(expected, actual)
    actionable = [item for item in difference["differences"] if item.get("actionable", True)]
    migration_state = check_state(target)
    postgis = next(
        (item for item in actual["extensions"] if item["name"] == "postgis"), None
    )
    status = (
        "PASS"
        if not actionable
        and actual["application_table_count"] == expected["table_count"]
        and migration_state["match"]
        and postgis is not None
        else "FAIL"
    )
    return {
        "status": status,
        "database": database_name,
        "business_table_count": actual["application_table_count"],
        "migration_framework_table_count": actual["migration_framework_table_count"],
        "extension_table_count": actual["extension_table_count"],
        "postgis": postgis,
        "migration_state": migration_state,
        "schema_diff": difference,
        "actionable_difference_count": len(actionable),
        "actionable_differences": actionable,
        "compatibility": {
            "native_enum_columns": 0,
            "native_json_columns": 0,
            "json_semantic_columns": "TEXT_AS_DECLARED_BY_ORM",
            "datetime_columns": "TIMESTAMP_WITHOUT_TIME_ZONE_AS_DECLARED_BY_ORM",
            "uuid_columns": 0,
        },
        "write_guard": actual["write_guard"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-name", required=True)
    parser.add_argument("--report", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = validate(args.database_name)
    write_json(args.report, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "database": report["database"],
                "business_table_count": report["business_table_count"],
                "actionable_difference_count": report["actionable_difference_count"],
                "migration_head": report["migration_state"]["expected_alembic_head"],
                "writes_executed": 0,
            },
            indent=2,
        )
    )
    raise SystemExit(0 if report["status"] == "PASS" else 1)


if __name__ == "__main__":
    main()
