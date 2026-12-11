"""Run Alembic commands without placing database credentials on the command line.

Only a database name is accepted.  Connection credentials are reused in
process from the configured runtime URL, and the common migration guard rejects
the protected runtime database and any name without an isolation marker.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from scripts.postgres_migration_safety import (
    sanitized_identity,
    validate_isolated_migration_target,
)


def guarded_url_for_database(database_name: str, runtime_database_url: str | None = None):
    configured_runtime = runtime_database_url or settings.rice_agent_database_url
    runtime = make_url(configured_runtime)
    target = runtime.set(database=database_name)
    return validate_isolated_migration_target(configured_runtime, target)


def alembic_config() -> Config:
    return Config(str(BACKEND_ROOT / "alembic.ini"))


def run_command(
    database_name: str,
    action: str,
    revision: str,
    *,
    revision_id: str | None = None,
    message: str | None = None,
    tables: str | None = None,
) -> None:
    target = guarded_url_for_database(database_name)
    config = alembic_config()
    config.attributes["migration_url"] = target
    if action == "upgrade":
        command.upgrade(config, revision)
    elif action == "downgrade":
        command.downgrade(config, revision)
    elif action == "current":
        command.current(config, verbose=True)
    elif action == "heads":
        command.heads(config, verbose=True)
    elif action == "history":
        command.history(config, verbose=True)
    elif action == "revision":
        if not revision_id or not message or not tables:
            raise ValueError("revision requires --revision-id, --message, and --tables")
        config.attributes["autogenerate_tables"] = tables
        command.revision(config, message=message, autogenerate=True, rev_id=revision_id)
    else:  # pragma: no cover - argparse owns this boundary
        raise ValueError(action)
    identity = sanitized_identity(target).as_dict()
    print(
        f"ISOLATED_ALEMBIC_COMMAND=PASS action={action} "
        f"database={identity['database']} host_class={identity['host_class']}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-name", required=True)
    parser.add_argument(
        "action", choices=("upgrade", "downgrade", "current", "heads", "history", "revision")
    )
    parser.add_argument("--revision", default="head")
    parser.add_argument("--revision-id")
    parser.add_argument("--message")
    parser.add_argument("--tables")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_command(
        args.database_name,
        args.action,
        args.revision,
        revision_id=args.revision_id,
        message=args.message,
        tables=args.tables,
    )


if __name__ == "__main__":
    main()
