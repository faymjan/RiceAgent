"""Read-only relational schema inventory and drift comparison.

The PostgreSQL path forces ``default_transaction_read_only=on`` and verifies
that state before inspecting application metadata.  SQLite files are opened
with ``mode=ro&immutable=1``.  Connection secrets are never serialized.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, Float, Integer, String, create_engine, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import Connection, make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.db import models  # noqa: F401
from app.db.base import Base


POSTGRES_SYSTEM_SCHEMAS = {"information_schema", "pg_catalog", "pg_toast"}
MIGRATION_FRAMEWORK_TABLES = {"alembic_version"}
CUSTOM_MIGRATION_TABLES = {
    "scripts/migrate_pdf_knowledge_base.py": {
        "knowledge_documents",
        "knowledge_document_versions",
        "knowledge_pages",
        "knowledge_chunks",
        "knowledge_ingestion_tasks",
        "agronomic_rules",
        "agronomic_rule_versions",
        "agronomic_rule_evidence",
    },
    "scripts/migrate_rice_variety_structured_data.py": {
        "rice_variety_import_batch",
        "rice_variety_source_file",
        "rice_variety_raw_row",
        "rice_variety",
        "rice_variety_name_observation",
        "rice_variety_alias",
        "rice_variety_approval",
        "rice_variety_characteristic_version",
        "rice_variety_cultivation_parameter_version",
        "rice_variety_record_link",
        "rice_variety_data_issue",
    },
    "scripts/migrate_rice_variety_scoped_review.py": {
        "rice_variety_review_batch",
        "rice_variety_evidence_link",
        "rice_variety_review_decision",
    },
}


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default) + "\n",
        encoding="utf-8",
    )


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest().upper()


def sanitized_database_identity(database_url: str) -> dict[str, Any]:
    url = make_url(database_url)
    host = (url.host or "").lower()
    host_class = "localhost" if host in {"localhost", "127.0.0.1", "::1"} else "remote"
    return {
        "driver": url.drivername,
        "host_class": host_class,
        "port": url.port,
        "database": url.database,
        "username_present": bool(url.username),
        "password_present": bool(url.password),
    }


def _migration_sources(table_name: str) -> list[str]:
    return sorted(path for path, tables in CUSTOM_MIGRATION_TABLES.items() if table_name in tables)


def code_schema_inventory() -> dict[str, Any]:
    dialect = postgresql.dialect()
    tables: list[dict[str, Any]] = []
    for name in sorted(Base.metadata.tables):
        table = Base.metadata.tables[name]
        columns = []
        for column in table.columns:
            columns.append(
                {
                    "name": column.name,
                    "type": column.type.compile(dialect=dialect),
                    "nullable": bool(column.nullable),
                    "primary_key": bool(column.primary_key),
                    "server_default": (
                        str(column.server_default.arg) if column.server_default is not None else None
                    ),
                    "python_default_present": column.default is not None,
                    "foreign_keys": sorted(foreign_key.target_fullname for foreign_key in column.foreign_keys),
                }
            )
        unique_constraints = sorted(
            {
                tuple(item.name for item in constraint.columns)
                for constraint in table.constraints
                if constraint.__class__.__name__ == "UniqueConstraint"
            }
        )
        foreign_keys = sorted(
            {
                (
                    tuple(item.parent.name for item in constraint.elements),
                    constraint.referred_table.name,
                    tuple(item.column.name for item in constraint.elements),
                )
                for constraint in table.foreign_key_constraints
            }
        )
        indexes = sorted(
            [
                {
                    "logical_name": str(index.name),
                    "postgres_physical_name": dialect.identifier_preparer.truncate_and_render_index_name(
                        index.name
                    ),
                    "columns": [
                        getattr(expression, "name", str(expression)) for expression in index.expressions
                    ],
                }
                for index in table.indexes
            ],
            key=lambda item: item["logical_name"],
        )
        migration_sources = _migration_sources(name)
        tables.append(
            {
                "logical_table_name": name,
                "physical_table_name": name,
                "model_source": "app/db/models.py",
                "expected_engine": "PostgreSQL/PostGIS or SQLite fallback",
                "creation_method": "ALEMBIC_VERSIONED",
                "migration_sources": migration_sources,
                "columns": columns,
                "primary_key": [column.name for column in table.primary_key.columns],
                "unique_constraints": [list(item) for item in unique_constraints],
                "foreign_keys": [
                    {"columns": list(item[0]), "referred_table": item[1], "referred_columns": list(item[2])}
                    for item in foreign_keys
                ],
                "indexes": indexes,
            }
        )
    return {
        "source": "SQLAlchemy Base.metadata",
        "table_count": len(tables),
        "tables": tables,
        "formal_migration_framework": {
            "name": "Alembic",
            "adoption_baseline": "0001_legacy_pg7",
            "expected_head": "0014_source_authority",
        },
        "custom_migration_files": sorted(CUSTOM_MIGRATION_TABLES),
        "custom_migration_classification": "SQLITE_OFFLINE_ONLY_POSTGRES_REPLACED_BY_ALEMBIC",
    }


def _postgres_table_rows(connection: Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT
                n.nspname AS schema_name,
                c.relname AS table_name,
                pg_get_userbyid(c.relowner) AS owner,
                c.reltuples::bigint AS row_estimate,
                pg_total_relation_size(c.oid) AS total_bytes,
                c.relrowsecurity,
                obj_description(c.oid, 'pg_class') AS comment,
                e.extname AS extension_owner
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            LEFT JOIN pg_depend AS d
              ON d.classid = 'pg_class'::regclass
             AND d.objid = c.oid
             AND d.deptype = 'e'
            LEFT JOIN pg_extension AS e ON e.oid = d.refobjid
            WHERE c.relkind IN ('r', 'p')
              AND n.nspname NOT LIKE 'pg_%'
              AND n.nspname <> 'information_schema'
            ORDER BY n.nspname, c.relname
            """
        )
    ).mappings()
    return [dict(row) for row in rows]


def _postgres_columns(connection: Connection, schema: str, table: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT
                a.attname AS name,
                a.attnum AS ordinal,
                format_type(a.atttypid, a.atttypmod) AS type,
                NOT a.attnotnull AS nullable,
                pg_get_expr(ad.adbin, ad.adrelid) AS default
            FROM pg_attribute AS a
            JOIN pg_class AS c ON c.oid = a.attrelid
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            LEFT JOIN pg_attrdef AS ad ON ad.adrelid = c.oid AND ad.adnum = a.attnum
            WHERE n.nspname = :schema
              AND c.relname = :table
              AND a.attnum > 0
              AND NOT a.attisdropped
            ORDER BY a.attnum
            """
        ),
        {"schema": schema, "table": table},
    ).mappings()
    return [dict(row) for row in rows]


def _postgres_geometry_columns(connection: Connection, schema: str, table: str) -> list[dict[str, Any]]:
    rows = connection.execute(
        text(
            """
            SELECT f_geometry_column AS column_name,
                   type AS geometry_type,
                   srid,
                   coord_dimension AS coordinate_dimension
            FROM public.geometry_columns
            WHERE f_table_schema = :schema
              AND f_table_name = :table
            ORDER BY f_geometry_column
            """
        ),
        {"schema": schema, "table": table},
    ).mappings()
    return [dict(row) for row in rows]


def postgres_schema_inventory(database_url: str) -> dict[str, Any]:
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        raise SystemExit("--postgres-read-only requires a PostgreSQL URL")
    engine = create_engine(
        url,
        connect_args={
            "options": "-c default_transaction_read_only=on",
            "application_name": "rice_schema_audit_read_only",
        },
        future=True,
    )
    try:
        with engine.connect() as connection:
            transaction_read_only = connection.exec_driver_sql("SHOW transaction_read_only").scalar_one()
            if transaction_read_only != "on":
                raise RuntimeError("PostgreSQL safety gate failed: transaction_read_only is not on")
            metadata = connection.execute(
                text(
                    """
                    SELECT current_database(), current_schema(), current_user,
                           current_setting('search_path'), current_setting('server_version')
                    """
                )
            ).one()
            table_rows = _postgres_table_rows(connection)
            inspector = inspect(connection)
            preparer = connection.dialect.identifier_preparer
            tables = []
            for table_row in table_rows:
                schema = table_row["schema_name"]
                table_name = table_row["table_name"]
                exact_count = None
                count_method = "pg_class_estimate"
                if table_row["total_bytes"] <= 50 * 1024 * 1024:
                    qualified = f"{preparer.quote_schema(schema)}.{preparer.quote(table_name)}"
                    exact_count = connection.exec_driver_sql(f"SELECT count(*) FROM {qualified}").scalar_one()
                    count_method = "exact_read_only"
                tables.append(
                    {
                        "schema": schema,
                        "table": table_name,
                        "owner": table_row["owner"],
                        "row_count": exact_count,
                        "row_estimate": table_row["row_estimate"],
                        "row_count_method": count_method,
                        "total_bytes": table_row["total_bytes"],
                        "row_level_security": table_row["relrowsecurity"],
                        "comment": table_row["comment"],
                        "extension_owner": table_row["extension_owner"],
                        "columns": _postgres_columns(connection, schema, table_name),
                        "geometry_columns": _postgres_geometry_columns(
                            connection, schema, table_name
                        ),
                        "primary_key": inspector.get_pk_constraint(table_name, schema=schema),
                        "unique_constraints": inspector.get_unique_constraints(table_name, schema=schema),
                        "foreign_keys": inspector.get_foreign_keys(table_name, schema=schema),
                        "indexes": inspector.get_indexes(table_name, schema=schema),
                    }
                )
            views = []
            for schema in inspector.get_schema_names():
                if schema in POSTGRES_SYSTEM_SCHEMAS or schema.startswith("pg_"):
                    continue
                views.extend({"schema": schema, "view": name} for name in inspector.get_view_names(schema=schema))
            extensions = [
                dict(row)
                for row in connection.execute(
                    text(
                        """
                        SELECT e.extname AS name, e.extversion AS version, n.nspname AS schema
                        FROM pg_extension AS e
                        JOIN pg_namespace AS n ON n.oid = e.extnamespace
                        ORDER BY e.extname
                        """
                    )
                ).mappings()
            ]
            application_tables = [
                table
                for table in tables
                if not table["extension_owner"] and table["table"] not in MIGRATION_FRAMEWORK_TABLES
            ]
            migration_tables = [
                table for table in tables if table["table"] in MIGRATION_FRAMEWORK_TABLES
            ]
            return {
                "connection": sanitized_database_identity(database_url),
                "write_guard": {
                    "default_transaction_read_only": True,
                    "verified_transaction_read_only": transaction_read_only,
                    "writes_executed": 0,
                },
                "database": metadata[0],
                "current_schema": metadata[1],
                "current_user": metadata[2],
                "search_path": metadata[3],
                "server_version": metadata[4],
                "table_count_total": len(tables),
                "application_table_count": len(application_tables),
                "migration_framework_table_count": len(migration_tables),
                "extension_table_count": len([table for table in tables if table["extension_owner"]]),
                "tables": tables,
                "views": sorted(views, key=lambda item: (item["schema"], item["view"])),
                "extensions": extensions,
            }
    finally:
        engine.dispose()


def _canonical_type(value: str) -> str:
    normalized = " ".join(value.lower().replace('"', "").split())
    normalized = normalized.replace(", ", ",")
    replacements = {
        "character varying": "varchar",
        "timestamp without time zone": "timestamp",
        "double precision": "float",
        "boolean": "bool",
        "integer": "int",
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized


def _constraint_column_sets(items: list[dict[str, Any]], key: str = "column_names") -> set[tuple[str, ...]]:
    return {tuple(item.get(key) or []) for item in items}


def compare_code_to_postgres(expected: dict[str, Any], actual: dict[str, Any]) -> dict[str, Any]:
    expected_tables = {item["physical_table_name"]: item for item in expected["tables"]}
    actual_tables = {
        item["table"]: item
        for item in actual["tables"]
        if not item.get("extension_owner") and item["table"] not in MIGRATION_FRAMEWORK_TABLES
    }
    migration_tables = {
        item["table"]: item
        for item in actual["tables"]
        if item["table"] in MIGRATION_FRAMEWORK_TABLES
    }
    extension_tables = {
        item["table"]: item for item in actual["tables"] if item.get("extension_owner")
    }
    differences: list[dict[str, Any]] = []
    for table_name in sorted(expected_tables.keys() - actual_tables.keys()):
        differences.append({"kind": "MISSING_TABLE", "table": table_name})
    for table_name in sorted(actual_tables.keys() - expected_tables.keys()):
        differences.append({"kind": "EXTRA_TABLE", "table": table_name, "classification": "APPLICATION"})
    for table_name, item in sorted(extension_tables.items()):
        if table_name not in expected_tables:
            differences.append(
                {
                    "kind": "EXTRA_TABLE",
                    "table": table_name,
                    "classification": "EXTENSION_MANAGED",
                    "extension_owner": item["extension_owner"],
                    "actionable": False,
                }
            )
    for table_name in sorted(migration_tables):
        if table_name not in expected_tables:
            differences.append(
                {
                    "kind": "EXTRA_TABLE",
                    "table": table_name,
                    "classification": "MIGRATION_FRAMEWORK_MANAGED",
                    "actionable": False,
                }
            )
    for table_name in sorted(expected_tables.keys() & actual_tables.keys()):
        expected_table = expected_tables[table_name]
        actual_table = actual_tables[table_name]
        expected_columns = {item["name"]: item for item in expected_table["columns"]}
        actual_columns = {item["name"]: item for item in actual_table["columns"]}
        for column in sorted(expected_columns.keys() - actual_columns.keys()):
            differences.append({"kind": "MISSING_COLUMN", "table": table_name, "column": column})
        for column in sorted(actual_columns.keys() - expected_columns.keys()):
            differences.append({"kind": "EXTRA_COLUMN", "table": table_name, "column": column})
        for column in sorted(expected_columns.keys() & actual_columns.keys()):
            expected_column = expected_columns[column]
            actual_column = actual_columns[column]
            if _canonical_type(expected_column["type"]) != _canonical_type(actual_column["type"]):
                differences.append(
                    {
                        "kind": "TYPE_MISMATCH",
                        "table": table_name,
                        "column": column,
                        "expected": expected_column["type"],
                        "actual": actual_column["type"],
                    }
                )
            if expected_column["nullable"] != actual_column["nullable"]:
                differences.append(
                    {
                        "kind": "NULLABILITY_MISMATCH",
                        "table": table_name,
                        "column": column,
                        "expected": expected_column["nullable"],
                        "actual": actual_column["nullable"],
                    }
                )
            if expected_column["server_default"] != actual_column["default"]:
                differences.append(
                    {
                        "kind": "DEFAULT_MISMATCH",
                        "table": table_name,
                        "column": column,
                        "expected": expected_column["server_default"],
                        "actual": actual_column["default"],
                    }
                )
        actual_pk = actual_table["primary_key"].get("constrained_columns") or []
        if expected_table["primary_key"] != actual_pk:
            differences.append(
                {
                    "kind": "PK_MISMATCH",
                    "table": table_name,
                    "expected": expected_table["primary_key"],
                    "actual": actual_pk,
                }
            )
        expected_unique = {tuple(item) for item in expected_table["unique_constraints"]}
        actual_unique = _constraint_column_sets(actual_table["unique_constraints"])
        if expected_unique != actual_unique:
            differences.append(
                {
                    "kind": "UNIQUE_MISMATCH",
                    "table": table_name,
                    "expected": sorted(expected_unique),
                    "actual": sorted(actual_unique),
                }
            )
        expected_fks = {
            (tuple(item["columns"]), item["referred_table"], tuple(item["referred_columns"]))
            for item in expected_table["foreign_keys"]
        }
        actual_fks = {
            (
                tuple(item.get("constrained_columns") or []),
                item.get("referred_table"),
                tuple(item.get("referred_columns") or []),
            )
            for item in actual_table["foreign_keys"]
        }
        if expected_fks != actual_fks:
            differences.append(
                {
                    "kind": "FK_MISMATCH",
                    "table": table_name,
                    "expected": sorted(expected_fks),
                    "actual": sorted(actual_fks),
                }
            )
        expected_indexes = {
            (tuple(item["columns"]), False) for item in expected_table["indexes"]
        }
        actual_indexes = {
            (tuple(item.get("column_names") or []), bool(item.get("unique")))
            for item in actual_table["indexes"]
            if not item.get("duplicates_constraint")
        }
        if expected_indexes != actual_indexes:
            differences.append(
                {
                    "kind": "INDEX_MISMATCH",
                    "table": table_name,
                    "comparison": "SEMANTIC_EQUIVALENCE_BY_COLUMNS_AND_UNIQUENESS",
                    "expected": [
                        {"columns": list(columns), "unique": unique}
                        for columns, unique in sorted(expected_indexes)
                    ],
                    "actual": [
                        {"columns": list(columns), "unique": unique}
                        for columns, unique in sorted(actual_indexes)
                    ],
                }
            )
    summary = Counter(item["kind"] for item in differences)
    return {
        "expected_application_table_count": len(expected_tables),
        "actual_application_table_count": len(actual_tables),
        "shared_application_table_count": len(expected_tables.keys() & actual_tables.keys()),
        "missing_application_table_count": len(expected_tables.keys() - actual_tables.keys()),
        "extra_application_table_count": len(actual_tables.keys() - expected_tables.keys()),
        "extension_managed_extra_table_count": len(extension_tables.keys() - expected_tables.keys()),
        "migration_framework_extra_table_count": len(migration_tables.keys() - expected_tables.keys()),
        "summary": dict(sorted(summary.items())),
        "differences": differences,
    }


def _quote_sqlite_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _looks_like_json_column(name: str) -> bool:
    lowered = name.lower()
    return lowered == "json" or lowered.endswith("_json") or lowered.endswith("_ids")


def _looks_like_datetime_column(name: str) -> bool:
    lowered = name.lower()
    return lowered.endswith("_at") or lowered.endswith("_date") or lowered in {
        "effective_from",
        "effective_to",
    }


def sqlite_schema_inventory(path: Path) -> dict[str, Any]:
    resolved = path.resolve(strict=True)
    sidecars = [
        Path(f"{resolved}{suffix}")
        for suffix in ("-wal", "-shm", "-journal")
        if Path(f"{resolved}{suffix}").exists()
    ]
    if sidecars:
        names = ", ".join(item.name for item in sidecars)
        raise RuntimeError(
            "SQLite safety gate failed: static snapshot required; sidecar files exist: " + names
        )
    before_hash = file_sha256(resolved)
    uri = f"file:{resolved.as_posix()}?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        query_only = connection.execute("PRAGMA query_only").fetchone()[0]
        if query_only != 1:
            raise RuntimeError("SQLite safety gate failed: query_only is not enabled")
        quick_check = connection.execute("PRAGMA quick_check").fetchone()[0]
        table_names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        tables = []
        total_rows = 0
        total_invalid_json = 0
        total_invalid_datetime = 0
        total_orphans = 0
        total_duplicate_unique_keys = 0
        total_nullability_violations = 0
        total_overlong_text = 0
        total_invalid_boolean = 0
        total_numeric_storage_mismatch = 0
        for table_name in table_names:
            quoted_table = _quote_sqlite_identifier(table_name)
            row_count = connection.execute(f"SELECT count(*) FROM {quoted_table}").fetchone()[0]
            total_rows += row_count
            columns = [dict(row) for row in connection.execute(f"PRAGMA table_xinfo({quoted_table})")]
            foreign_keys = [dict(row) for row in connection.execute(f"PRAGMA foreign_key_list({quoted_table})")]
            indexes = []
            duplicate_unique_keys = []
            for index_row in connection.execute(f"PRAGMA index_list({quoted_table})"):
                index_item = dict(index_row)
                index_name = index_item["name"]
                quoted_index = _quote_sqlite_identifier(index_name)
                index_columns = [dict(row) for row in connection.execute(f"PRAGMA index_info({quoted_index})")]
                index_item["columns"] = index_columns
                indexes.append(index_item)
                column_names = [item["name"] for item in index_columns if item["name"] is not None]
                if index_item.get("unique") and column_names:
                    column_sql = ", ".join(_quote_sqlite_identifier(item) for item in column_names)
                    non_null = " AND ".join(
                        f"{_quote_sqlite_identifier(item)} IS NOT NULL" for item in column_names
                    )
                    duplicates = connection.execute(
                        f"SELECT count(*) FROM (SELECT {column_sql} FROM {quoted_table} "
                        f"WHERE {non_null} GROUP BY {column_sql} HAVING count(*) > 1)"
                    ).fetchone()[0]
                    if duplicates:
                        duplicate_unique_keys.append({"index": index_name, "groups": duplicates})
                        total_duplicate_unique_keys += duplicates
            orphan_foreign_keys = []
            for foreign_key in foreign_keys:
                local_column = foreign_key["from"]
                remote_table = foreign_key["table"]
                remote_column = foreign_key["to"]
                orphan_count = connection.execute(
                    f"SELECT count(*) FROM {quoted_table} AS child "
                    f"LEFT JOIN {_quote_sqlite_identifier(remote_table)} AS parent "
                    f"ON child.{_quote_sqlite_identifier(local_column)} = "
                    f"parent.{_quote_sqlite_identifier(remote_column)} "
                    f"WHERE child.{_quote_sqlite_identifier(local_column)} IS NOT NULL "
                    f"AND parent.{_quote_sqlite_identifier(remote_column)} IS NULL"
                ).fetchone()[0]
                if orphan_count:
                    orphan_foreign_keys.append(
                        {
                            "column": local_column,
                            "referred_table": remote_table,
                            "referred_column": remote_column,
                            "count": orphan_count,
                        }
                    )
                    total_orphans += orphan_count
            invalid_json = {}
            invalid_datetime = {}
            nullability_violations = {}
            overlong_text = {}
            invalid_boolean = {}
            numeric_storage_mismatch = {}
            expected_table = Base.metadata.tables.get(table_name)
            for column in columns:
                column_name = column["name"]
                quoted_column = _quote_sqlite_identifier(column_name)
                expected_column = (
                    expected_table.columns.get(column_name) if expected_table is not None else None
                )
                if expected_column is not None:
                    if not expected_column.nullable:
                        invalid = connection.execute(
                            f"SELECT count(*) FROM {quoted_table} WHERE {quoted_column} IS NULL"
                        ).fetchone()[0]
                        if invalid:
                            nullability_violations[column_name] = invalid
                            total_nullability_violations += invalid
                    if isinstance(expected_column.type, String) and expected_column.type.length:
                        invalid = connection.execute(
                            f"SELECT count(*) FROM {quoted_table} WHERE {quoted_column} IS NOT NULL "
                            f"AND length({quoted_column}) > ?",
                            (expected_column.type.length,),
                        ).fetchone()[0]
                        if invalid:
                            overlong_text[column_name] = {
                                "limit": expected_column.type.length,
                                "count": invalid,
                            }
                            total_overlong_text += invalid
                    if isinstance(expected_column.type, Boolean):
                        invalid = connection.execute(
                            f"SELECT count(*) FROM {quoted_table} WHERE {quoted_column} IS NOT NULL "
                            f"AND (typeof({quoted_column}) <> 'integer' OR {quoted_column} NOT IN (0, 1))"
                        ).fetchone()[0]
                        if invalid:
                            invalid_boolean[column_name] = invalid
                            total_invalid_boolean += invalid
                    if isinstance(expected_column.type, (Integer, Float)) and not isinstance(
                        expected_column.type, Boolean
                    ):
                        invalid = connection.execute(
                            f"SELECT count(*) FROM {quoted_table} WHERE {quoted_column} IS NOT NULL "
                            f"AND typeof({quoted_column}) NOT IN ('integer', 'real')"
                        ).fetchone()[0]
                        if invalid:
                            numeric_storage_mismatch[column_name] = invalid
                            total_numeric_storage_mismatch += invalid
                if _looks_like_json_column(column_name):
                    invalid = connection.execute(
                        f"SELECT count(*) FROM {quoted_table} WHERE {quoted_column} IS NOT NULL "
                        f"AND typeof({quoted_column})='text' AND json_valid({quoted_column})=0"
                    ).fetchone()[0]
                    if invalid:
                        invalid_json[column_name] = invalid
                        total_invalid_json += invalid
                if _looks_like_datetime_column(column_name):
                    values = connection.execute(
                        f"SELECT {quoted_column} FROM {quoted_table} "
                        f"WHERE {quoted_column} IS NOT NULL AND typeof({quoted_column})='text'"
                    )
                    invalid_count = 0
                    for value_row in values:
                        value = str(value_row[0]).replace("Z", "+00:00")
                        try:
                            if column_name.lower().endswith("_date"):
                                date.fromisoformat(value)
                            else:
                                datetime.fromisoformat(value)
                        except ValueError:
                            invalid_count += 1
                    if invalid_count:
                        invalid_datetime[column_name] = invalid_count
                        total_invalid_datetime += invalid_count
            tables.append(
                {
                    "table": table_name,
                    "row_count": row_count,
                    "columns": columns,
                    "foreign_keys": foreign_keys,
                    "indexes": indexes,
                    "quality_gate": {
                        "invalid_json": invalid_json,
                        "invalid_datetime": invalid_datetime,
                        "orphan_foreign_keys": orphan_foreign_keys,
                        "duplicate_unique_keys": duplicate_unique_keys,
                        "nullability_violations": nullability_violations,
                        "overlong_text": overlong_text,
                        "invalid_boolean": invalid_boolean,
                        "numeric_storage_mismatch": numeric_storage_mismatch,
                    },
                }
            )
    finally:
        connection.close()
    after_hash = file_sha256(resolved)
    if before_hash != after_hash:
        raise RuntimeError("SQLite safety gate failed: file hash changed during read-only audit")
    return {
        "path": str(resolved),
        "size_bytes": resolved.stat().st_size,
        "sha256_before": before_hash,
        "sha256_after": after_hash,
        "write_guard": {
            "mode": "ro+immutable",
            "query_only": True,
            "sidecar_files": [],
            "writes_executed": 0,
        },
        "quick_check": quick_check,
        "table_count": len(tables),
        "total_row_count": total_rows,
        "tables": tables,
        "quality_gate_summary": {
            "invalid_json_values": total_invalid_json,
            "invalid_datetime_values": total_invalid_datetime,
            "orphan_foreign_keys": total_orphans,
            "duplicate_unique_key_groups": total_duplicate_unique_keys,
            "nullability_violations": total_nullability_violations,
            "overlong_text_values": total_overlong_text,
            "invalid_boolean_values": total_invalid_boolean,
            "numeric_storage_type_mismatches": total_numeric_storage_mismatch,
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-from-code", action="store_true")
    parser.add_argument("--postgres-read-only", action="store_true")
    parser.add_argument("--sqlite-path", action="append", type=Path, default=[])
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not (args.expected_from_code or args.postgres_read_only or args.sqlite_path):
        raise SystemExit("Select at least one inventory source")
    expected = code_schema_inventory() if args.expected_from_code else None
    postgres = (
        postgres_schema_inventory(settings.rice_agent_database_url)
        if args.postgres_read_only
        else None
    )
    sqlite_databases = [sqlite_schema_inventory(path) for path in args.sqlite_path]
    if expected is not None:
        write_json(args.output_dir / "CODE_SCHEMA_INVENTORY.json", expected)
    if postgres is not None:
        write_json(args.output_dir / "POSTGRES_SCHEMA_INVENTORY.json", postgres)
    if sqlite_databases:
        write_json(
            args.output_dir / "SQLITE_DATABASE_INVENTORY.json",
            {"database_count": len(sqlite_databases), "databases": sqlite_databases},
        )
    diff = compare_code_to_postgres(expected, postgres) if expected and postgres else None
    if diff is not None:
        write_json(args.output_dir / "POSTGRES_SCHEMA_DIFF.json", diff)
    print(
        json.dumps(
            {
                "status": "PASS",
                "code_tables": expected["table_count"] if expected else None,
                "postgres_application_tables": postgres["application_table_count"] if postgres else None,
                "sqlite_databases": len(sqlite_databases),
                "schema_diff_summary": diff["summary"] if diff else None,
                "real_database_writes": 0,
                "real_sqlite_writes": 0,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
