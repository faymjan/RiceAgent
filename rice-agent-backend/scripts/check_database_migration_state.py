"""Read-only check that a PostgreSQL database is at the code's single Alembic head."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from scripts.postgres_migration_safety import (
    sanitized_identity,
    validate_isolated_migration_target,
)
from scripts.run_isolated_alembic import alembic_config


def check_state(database_url) -> dict[str, object]:
    heads = ScriptDirectory.from_config(alembic_config()).get_heads()
    if len(heads) != 1:
        raise RuntimeError(f"EXPECTED_SINGLE_ALEMBIC_HEAD: found {heads}")
    engine = create_engine(
        database_url,
        future=True,
        connect_args={
            "options": "-c default_transaction_read_only=on",
            "application_name": "rice_migration_state_read_only",
        },
    )
    try:
        with engine.connect() as connection:
            if connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() != "on":
                raise RuntimeError("READ_ONLY_GUARD_FAILED")
            tables = set(inspect(connection).get_table_names(schema="public"))
            current = (
                [
                    row[0]
                    for row in connection.execute(
                        text("SELECT version_num FROM public.alembic_version ORDER BY version_num")
                    )
                ]
                if "alembic_version" in tables
                else []
            )
    finally:
        engine.dispose()
    expected = heads[0]
    if current == [expected]:
        status = "CURRENT"
    elif not current:
        status = "UNVERSIONED"
    elif len(current) > 1:
        status = "MULTIPLE_HEADS_IN_DATABASE"
    else:
        status = "BEHIND_OR_DIVERGED"
    return {
        "status": status,
        "connection_identity": sanitized_identity(database_url).as_dict(),
        "expected_alembic_head": expected,
        "database_revisions": current,
        "match": status == "CURRENT",
        "write_guard": {"transaction_read_only": "on", "writes_executed": 0},
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--runtime-read-only", action="store_true")
    target.add_argument("--database-name")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.runtime_read_only:
        url = make_url(settings.rice_agent_database_url)
    else:
        runtime = make_url(settings.rice_agent_database_url)
        url = validate_isolated_migration_target(
            settings.rice_agent_database_url, runtime.set(database=args.database_name)
        )
    report = check_state(url)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["match"] else 2)


if __name__ == "__main__":
    main()
