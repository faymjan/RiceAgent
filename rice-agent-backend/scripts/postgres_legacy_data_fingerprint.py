"""Hash legacy PostgreSQL rows deterministically without exporting row values.

Connections are forced read-only.  Geometry participates through ST_AsEWKB;
the report contains only row counts, column names, and SHA-256 digests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from scripts.audit_database_schema_drift import write_json
from scripts.postgres_migration_preflight import LEGACY_TABLES
from scripts.postgres_migration_safety import (
    sanitized_identity,
    validate_isolated_migration_target,
)


def _digest_lines(lines) -> str:
    digest = hashlib.sha256()
    for line in lines:
        digest.update(line.encode("utf-8"))
        digest.update(b"\n")
    return digest.hexdigest()


def fingerprint(database_url: URL) -> dict[str, object]:
    engine = create_engine(
        database_url,
        future=True,
        connect_args={
            "options": "-c default_transaction_read_only=on",
            "application_name": "rice_legacy_data_fingerprint_read_only",
        },
    )
    tables: dict[str, object] = {}
    try:
        with engine.connect() as connection:
            if connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() != "on":
                raise RuntimeError("READ_ONLY_GUARD_FAILED")
            inspector = inspect(connection)
            existing = set(inspector.get_table_names(schema="public"))
            if not LEGACY_TABLES <= existing:
                raise RuntimeError("LEGACY_TABLES_MISSING")
            preparer = connection.dialect.identifier_preparer
            for table_name in sorted(LEGACY_TABLES):
                columns = [
                    row[0]
                    for row in connection.execute(
                        text(
                            """
                            SELECT a.attname
                            FROM pg_attribute a
                            JOIN pg_class c ON c.oid=a.attrelid
                            JOIN pg_namespace n ON n.oid=c.relnamespace
                            WHERE n.nspname='public' AND c.relname=:table
                              AND a.attnum > 0 AND NOT a.attisdropped
                            ORDER BY a.attnum
                            """
                        ),
                        {"table": table_name},
                    )
                ]
                pk_columns = inspector.get_pk_constraint(
                    table_name, schema="public"
                ).get("constrained_columns") or []
                if not pk_columns:
                    raise RuntimeError(f"PRIMARY_KEY_REQUIRED: {table_name}")
                geometry_columns = [
                    row[0]
                    for row in connection.execute(
                        text(
                            """
                            SELECT f_geometry_column
                            FROM public.geometry_columns
                            WHERE f_table_schema='public' AND f_table_name=:table
                            ORDER BY f_geometry_column
                            """
                        ),
                        {"table": table_name},
                    )
                ]
                quoted_table = preparer.quote(table_name)
                quoted_pks = [preparer.quote(item) for item in pk_columns]
                pk_json = "jsonb_build_array(" + ", ".join(f't.{item}' for item in quoted_pks) + ")::text"
                payload = "to_jsonb(t)"
                for geometry_column in geometry_columns:
                    quoted_geometry = preparer.quote(geometry_column)
                    payload = (
                        f"({payload} - '{geometry_column}') || "
                        f"jsonb_build_object('{geometry_column}', "
                        f"CASE WHEN t.{quoted_geometry} IS NULL THEN NULL "
                        f"ELSE encode(ST_AsEWKB(t.{quoted_geometry}), 'hex') END)"
                    )
                order_by = ", ".join(f"t.{item}" for item in quoted_pks)
                query = (
                    f'SELECT {pk_json} AS pk_json, ({payload})::text AS payload_json '
                    f'FROM public.{quoted_table} AS t ORDER BY {order_by}'
                )
                rows = connection.exec_driver_sql(query).all()
                tables[table_name] = {
                    "row_count": len(rows),
                    "primary_key_columns": pk_columns,
                    "columns": columns,
                    "geometry_hash_representation": (
                        "ST_AsEWKB_HEX" if geometry_columns else "NOT_APPLICABLE"
                    ),
                    "primary_key_set_sha256": _digest_lines(row[0] for row in rows),
                    "row_content_sha256": _digest_lines(row[1] for row in rows),
                }
    finally:
        engine.dispose()
    combined = hashlib.sha256(
        json.dumps(tables, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return {
        "artifact": "legacy_pg7_data_fingerprint_no_row_values",
        "connection_identity": sanitized_identity(database_url).as_dict(),
        "tables": tables,
        "combined_sha256": combined,
        "write_guard": {"transaction_read_only": "on", "writes_executed": 0},
    }


def database_url_from_args(args: argparse.Namespace) -> URL:
    if args.runtime_read_only:
        return make_url(settings.rice_agent_database_url)
    runtime = make_url(settings.rice_agent_database_url)
    return validate_isolated_migration_target(
        settings.rice_agent_database_url, runtime.set(database=args.database_name)
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--runtime-read-only", action="store_true")
    target.add_argument("--database-name")
    parser.add_argument("--report", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = fingerprint(database_url_from_args(args))
    write_json(args.report, report)
    print(
        json.dumps(
            {
                "status": "PASS",
                "connection_identity": report["connection_identity"],
                "combined_sha256": report["combined_sha256"],
                "writes_executed": 0,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
