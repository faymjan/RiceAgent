"""Restore a private pg_dump only into a newly created guarded dry-run database."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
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
    verify_isolated_database_provenance,
)


PRIVATE_SNAPSHOT_ROOT = (
    BACKEND_ROOT.parent / ".runtime" / "postgres_migration_chain_20260810" / "private"
).resolve()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def _expected_sha256(value: str) -> str:
    normalized = value.strip().upper()
    if not re.fullmatch(r"[0-9A-F]{64}", normalized):
        raise ValueError("EXPECTED_DUMP_SHA256_INVALID")
    return normalized


def _minimal_subprocess_environment(password: str | None = None) -> dict[str, str]:
    allowed = {
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "PATH",
        "PATHEXT",
        "TEMP",
        "TMP",
        "LANG",
        "LC_ALL",
    }
    environment = {
        key: value for key, value in os.environ.items() if key.upper() in allowed
    }
    if password is not None:
        environment["PGPASSWORD"] = password
        environment["PGCLIENTENCODING"] = "UTF8"
    return environment


def _validate_pg_restore_tool(path: Path) -> tuple[Path, str]:
    tool = path.resolve(strict=True)
    if not tool.is_file() or tool.name.casefold() not in {"pg_restore", "pg_restore.exe"}:
        raise ValueError("TRUSTED_PG_RESTORE_REQUIRED: unexpected executable name")
    workspace_root = BACKEND_ROOT.parent.resolve()
    if tool.is_relative_to(workspace_root):
        raise ValueError("TRUSTED_PG_RESTORE_REQUIRED: executable cannot be inside the workspace")
    suffix = ".exe" if tool.suffix.casefold() == ".exe" else ""
    for sibling in (f"pg_dump{suffix}", f"psql{suffix}"):
        if not (tool.parent / sibling).is_file():
            raise ValueError("TRUSTED_PG_RESTORE_REQUIRED: PostgreSQL toolchain is incomplete")
    completed = subprocess.run(
        [str(tool), "--version"],
        capture_output=True,
        text=True,
        timeout=10,
        env=_minimal_subprocess_environment(),
    )
    version_output = (completed.stdout or completed.stderr).strip()
    match = re.match(r"^pg_restore \(PostgreSQL\) (?P<major>\d+)(?:\.\d+)?", version_output)
    path_parts = {part.casefold() for part in tool.parts}
    if (
        completed.returncode != 0
        or match is None
        or tool.parent.name.casefold() != "bin"
        or "postgresql" not in path_parts
        or match.group("major") not in tool.parts
    ):
        raise ValueError("TRUSTED_PG_RESTORE_REQUIRED: tool layout/version verification failed")
    return tool, version_output


def restore(
    database_name: str,
    dump_path: Path,
    pg_restore_path: Path,
    expected_dump_sha256: str,
) -> dict[str, object]:
    snapshot = dump_path.resolve(strict=True)
    if not snapshot.is_relative_to(PRIVATE_SNAPSHOT_ROOT):
        raise ValueError("PRIVATE_SNAPSHOT_REQUIRED: dump must remain under .runtime/private")
    expected_sha256 = _expected_sha256(expected_dump_sha256)
    observed_sha256 = _sha256(snapshot)
    if observed_sha256 != expected_sha256:
        raise RuntimeError("DUMP_SHA256_MISMATCH: restore refused before database creation")
    tool, tool_version = _validate_pg_restore_tool(pg_restore_path)
    runtime = make_url(settings.rice_agent_database_url)
    if (runtime.database or "").casefold() != "rice_agent_platform":
        raise RuntimeError("CONFIGURED_RUNTIME_IDENTITY_UNEXPECTED")
    target = validate_isolated_migration_target(
        settings.rice_agent_database_url, runtime.set(database=database_name)
    )

    admin = runtime.set(database="postgres")
    admin_engine = create_engine(admin, isolation_level="AUTOCOMMIT", future=True)
    try:
        with admin_engine.connect() as connection:
            admin_identity = verify_connected_migration_target(
                connection, admin, require_provenance=False
            )
            tool_major = re.search(r"\(PostgreSQL\) (\d+)", tool_version)
            server_major = str(admin_identity["postgres_version"]).split(".", 1)[0]
            if tool_major is None or tool_major.group(1) != server_major:
                raise RuntimeError("PG_RESTORE_SERVER_MAJOR_MISMATCH")
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname=:name"), {"name": database_name}
            ).scalar_one_or_none()
            if exists:
                raise RuntimeError("ISOLATED_RESTORE_TARGET_MUST_NOT_EXIST")
            quoted = connection.dialect.identifier_preparer.quote(database_name)
            connection.exec_driver_sql(f"CREATE DATABASE {quoted}")
            mark_isolated_database_provenance(connection, database_name)
    finally:
        admin_engine.dispose()

    if _sha256(snapshot) != expected_sha256:
        raise RuntimeError("DUMP_SHA256_CHANGED_BEFORE_RESTORE")
    environment = _minimal_subprocess_environment(target.password or "")
    command = [
        str(tool),
        "--host",
        target.host or "localhost",
        "--port",
        str(target.port or 5432),
        "--username",
        target.username or "postgres",
        "--dbname",
        database_name,
        "--exit-on-error",
        "--no-owner",
        "--no-acl",
        str(snapshot),
    ]
    started = time.perf_counter()
    completed = subprocess.run(command, env=environment, capture_output=True, text=True)
    restore_seconds = time.perf_counter() - started
    if completed.returncode != 0:
        raise RuntimeError("PG_RESTORE_FAILED: isolated database left intact for inspection")

    target_engine = create_engine(
        target,
        future=True,
        connect_args={
            "options": "-c default_transaction_read_only=on",
            "application_name": "rice_restore_verify_read_only",
        },
    )
    try:
        with target_engine.connect() as connection:
            actual_database = connection.execute(text("SELECT current_database()" )).scalar_one()
            verify_isolated_database_provenance(connection, database_name)
            postgis = connection.execute(
                text("SELECT extversion FROM pg_extension WHERE extname='postgis'")
            ).scalar_one_or_none()
    finally:
        target_engine.dispose()
    if actual_database != database_name or postgis is None:
        raise RuntimeError("RESTORE_IDENTITY_OR_POSTGIS_VERIFY_FAILED")
    final_sha256 = _sha256(snapshot)
    if final_sha256 != expected_sha256:
        raise RuntimeError("DUMP_SHA256_CHANGED_DURING_RESTORE")
    return {
        "status": "RESTORE_PASS",
        "artifact": "LOCAL_PRIVATE_MIGRATION_SNAPSHOT",
        "dump_sha256": final_sha256,
        "dump_size_bytes": snapshot.stat().st_size,
        "pg_restore_version": tool_version,
        "target": sanitized_identity(target).as_dict(),
        "postgis_version": postgis,
        "restore_seconds": round(restore_seconds, 3),
        "protected_runtime_database_writes": 0,
        "isolated_database_writes": "CREATE_DATABASE_AND_RESTORE",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-name", required=True)
    parser.add_argument("--dump", required=True, type=Path)
    parser.add_argument("--pg-restore", required=True, type=Path)
    parser.add_argument("--expected-dump-sha256", required=True)
    parser.add_argument("--report", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = restore(
        args.database_name,
        args.dump,
        args.pg_restore,
        args.expected_dump_sha256,
    )
    write_json(args.report, report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
