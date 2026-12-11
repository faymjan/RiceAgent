"""Read-only preflight for legacy PostgreSQL migration adoption.

The command never stamps or upgrades a database.  Runtime mode forces a
read-only connection to the configured rice_agent_platform; isolated mode
accepts only a guarded database name and reuses configured credentials without
printing them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from scripts.audit_database_schema_drift import postgres_schema_inventory, write_json
from scripts.postgres_migration_objects import (
    LEGACY_TABLES,
    expected_table_objects,
    unmanaged_user_objects,
)
from scripts.postgres_migration_safety import (
    sanitized_identity,
    validate_isolated_migration_target,
)


BASELINE_PATH = BACKEND_ROOT / "migrations" / "legacy_pg7_schema_fingerprint.json"


def _canonical_hash(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _expected_structural_payload(document: dict[str, Any]) -> dict[str, Any]:
    payload = document["fingerprint_payload"]
    return {
        "schema": payload["schema"],
        "postgresql_version": payload["postgresql_version"],
        "postgis_version": payload["postgis_version"],
        "extensions": payload["extensions"],
        "business_table_count": payload["business_table_count"],
        "business_tables": payload["business_tables"],
    }


def _live_structural_payload(inventory: dict[str, Any]) -> dict[str, Any]:
    extensions = sorted(
        [[item["name"], item["version"], item["schema"]] for item in inventory["extensions"]]
    )
    postgis_version = next(
        (item[1] for item in extensions if item[0] == "postgis"), None
    )
    tables: list[dict[str, Any]] = []
    for table in sorted(
        (
            item
            for item in inventory["tables"]
            if not item.get("extension_owner") and item["table"] in LEGACY_TABLES
        ),
        key=lambda item: item["table"],
    ):
        tables.append(
            {
                "name": table["table"],
                "row_level_security": bool(table["row_level_security"]),
                "columns": [
                    [
                        column["ordinal"],
                        column["name"],
                        column["type"],
                        bool(column["nullable"]),
                        column["default"],
                    ]
                    for column in table["columns"]
                ],
                "primary_key": [
                    table["primary_key"].get("name"),
                    table["primary_key"].get("constrained_columns") or [],
                ],
                "unique_constraints": sorted(
                    [
                        [item.get("name"), item.get("column_names") or []]
                        for item in table["unique_constraints"]
                    ],
                    key=lambda item: item[0] or "",
                ),
                "foreign_keys": sorted(
                    [
                        [
                            item.get("name"),
                            item.get("constrained_columns") or [],
                            item.get("referred_schema") or "public",
                            item.get("referred_table"),
                            item.get("referred_columns") or [],
                            item.get("options") or {},
                        ]
                        for item in table["foreign_keys"]
                    ],
                    key=lambda item: item[0] or "",
                ),
                "indexes": sorted(
                    [
                        [
                            item.get("name"),
                            bool(item.get("unique")),
                            item.get("column_names") or [],
                            item.get("include_columns") or [],
                            item.get("duplicates_constraint"),
                        ]
                        for item in table["indexes"]
                    ],
                    key=lambda item: item[0] or "",
                ),
                "geometry_columns": [
                    [
                        item["column_name"],
                        item["geometry_type"],
                        int(item["srid"]),
                        int(item["coordinate_dimension"]),
                    ]
                    for item in table.get("geometry_columns", [])
                ],
            }
        )
    return {
        "schema": "public",
        "postgresql_version": inventory["server_version"],
        "postgis_version": postgis_version,
        "extensions": extensions,
        "business_table_count": len(tables),
        "business_tables": tables,
    }


def _read_only_data_preconditions(database_url: URL) -> dict[str, Any]:
    engine = create_engine(
        database_url,
        future=True,
        connect_args={
            "options": "-c default_transaction_read_only=on",
            "application_name": "rice_migration_preflight_read_only",
        },
    )
    try:
        with engine.connect() as connection:
            if connection.exec_driver_sql("SHOW transaction_read_only").scalar_one() != "on":
                raise RuntimeError("READ_ONLY_GUARD_FAILED")
            table_names = set(inspect(connection).get_table_names(schema="public"))
            row_counts: dict[str, int] = {}
            for table in sorted(LEGACY_TABLES & table_names):
                row_counts[table] = int(
                    connection.exec_driver_sql(
                        f'SELECT count(*) FROM public."{table}"'
                    ).scalar_one()
                )
            duplicate_groups = None
            field_code_index_exists = None
            farm_geometry = None
            fk_orphans = None
            if LEGACY_TABLES <= table_names:
                duplicate_groups = int(
                    connection.execute(
                        text(
                            """
                            SELECT count(*) FROM (
                              SELECT farm_id, field_code
                              FROM public.fields
                              WHERE field_code IS NOT NULL
                              GROUP BY farm_id, field_code
                              HAVING count(*) > 1
                            ) AS duplicate_groups
                            """
                        )
                    ).scalar_one()
                )
                field_code_index_exists = bool(
                    connection.execute(
                        text(
                            """
                            SELECT EXISTS (
                              SELECT 1
                              FROM pg_index i
                              JOIN pg_class t ON t.oid=i.indrelid
                              JOIN pg_namespace n ON n.oid=t.relnamespace
                              WHERE n.nspname='public' AND t.relname='fields'
                                AND i.indisunique=false
                                AND pg_get_indexdef(i.indexrelid) ~ '\\(field_code\\)$'
                            )
                            """
                        )
                    ).scalar_one()
                )
                geometry_row = connection.execute(
                    text(
                        """
                        SELECT type, srid,
                               (SELECT count(*) FROM public.farms WHERE geom IS NULL),
                               (SELECT count(*) FROM public.farms WHERE geom IS NOT NULL)
                        FROM public.geometry_columns
                        WHERE f_table_schema='public' AND f_table_name='farms'
                          AND f_geometry_column='geom'
                        """
                    )
                ).one_or_none()
                farm_geometry = (
                    {
                        "declared_type": geometry_row[0],
                        "srid": int(geometry_row[1]),
                        "null_count": int(geometry_row[2]),
                        "non_null_count": int(geometry_row[3]),
                        "business_semantics": "UNKNOWN",
                        "fabricated_geometry": False,
                    }
                    if geometry_row
                    else None
                )
                orphan_total = connection.execute(
                    text(
                        """
                        SELECT
                          (SELECT count(*) FROM users u LEFT JOIN organizations o ON o.id=u.org_id WHERE o.id IS NULL) +
                          (SELECT count(*) FROM farms f LEFT JOIN organizations o ON o.id=f.org_id WHERE o.id IS NULL) +
                          (SELECT count(*) FROM fields f LEFT JOIN organizations o ON o.id=f.org_id WHERE o.id IS NULL) +
                          (SELECT count(*) FROM fields f LEFT JOIN farms p ON p.id=f.farm_id WHERE p.id IS NULL) +
                          (SELECT count(*) FROM growing_seasons s LEFT JOIN organizations o ON o.id=s.org_id WHERE o.id IS NULL) +
                          (SELECT count(*) FROM growing_seasons s LEFT JOIN farms f ON f.id=s.farm_id WHERE f.id IS NULL) +
                          (SELECT count(*) FROM growing_seasons s LEFT JOIN fields f ON f.id=s.field_id WHERE s.field_id IS NOT NULL AND f.id IS NULL) +
                          (SELECT count(*) FROM soil_sample_points s LEFT JOIN organizations o ON o.id=s.org_id WHERE o.id IS NULL) +
                          (SELECT count(*) FROM soil_sample_points s LEFT JOIN farms f ON f.id=s.farm_id WHERE f.id IS NULL) +
                          (SELECT count(*) FROM soil_sample_points s LEFT JOIN fields f ON f.id=s.field_id WHERE s.field_id IS NOT NULL AND f.id IS NULL) +
                          (SELECT count(*) FROM soil_sample_points s LEFT JOIN growing_seasons g ON g.id=s.season_id WHERE s.season_id IS NOT NULL AND g.id IS NULL) +
                          (SELECT count(*) FROM farm_operation_records r LEFT JOIN organizations o ON o.id=r.org_id WHERE o.id IS NULL) +
                          (SELECT count(*) FROM farm_operation_records r LEFT JOIN farms f ON f.id=r.farm_id WHERE f.id IS NULL) +
                          (SELECT count(*) FROM farm_operation_records r LEFT JOIN fields f ON f.id=r.field_id WHERE f.id IS NULL) +
                          (SELECT count(*) FROM farm_operation_records r LEFT JOIN growing_seasons s ON s.id=r.season_id WHERE r.season_id IS NOT NULL AND s.id IS NULL)
                        """
                    )
                ).scalar_one()
                fk_orphans = int(orphan_total)
            versions = []
            if "alembic_version" in table_names:
                versions = [
                    row[0]
                    for row in connection.execute(
                        text("SELECT version_num FROM public.alembic_version ORDER BY version_num")
                    )
                ]
            unmanaged_objects = unmanaged_user_objects(connection)
            expected_objects = expected_table_objects(LEGACY_TABLES)
            unexpected_objects = unmanaged_objects - expected_objects
            return {
                "verified_transaction_read_only": "on",
                "row_counts": row_counts,
                "fields_unique_duplicate_groups": duplicate_groups,
                "fields_semantic_field_code_index_exists": field_code_index_exists,
                "farms_geometry": farm_geometry,
                "foreign_key_orphan_count": fk_orphans,
                "alembic_versions": versions,
                "unmanaged_user_object_count": len(unmanaged_objects),
                "unexpected_unmanaged_object_count": len(unexpected_objects),
                "unexpected_unmanaged_object_kinds": sorted(
                    {item[2] for item in unexpected_objects}
                ),
                "writes_executed": 0,
            }
    finally:
        engine.dispose()


def load_baseline(path: Path = BASELINE_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def run_preflight(database_url: URL, baseline_path: Path = BASELINE_PATH) -> dict[str, Any]:
    inventory = postgres_schema_inventory(database_url.render_as_string(hide_password=False))
    expected = _expected_structural_payload(load_baseline(baseline_path))
    actual = _live_structural_payload(inventory)
    expected_hash = _canonical_hash(expected)
    actual_hash = _canonical_hash(actual)
    preconditions = _read_only_data_preconditions(database_url)
    actual_tables = {
        item["table"]
        for item in inventory["tables"]
        if not item.get("extension_owner") and item["table"] != "alembic_version"
    }
    schema_match = (
        actual_tables == LEGACY_TABLES
        and actual == expected
        and preconditions["unexpected_unmanaged_object_count"] == 0
    )
    data_ready = (
        preconditions["fields_unique_duplicate_groups"] == 0
        and preconditions["foreign_key_orphan_count"] == 0
        and preconditions["farms_geometry"] is not None
        and preconditions["farms_geometry"]["non_null_count"] == 0
    )
    if preconditions["alembic_versions"]:
        readiness = "ALREADY_MIGRATED"
    elif actual_tables != LEGACY_TABLES or not schema_match:
        readiness = "BLOCKED_SCHEMA_MISMATCH"
    elif not data_ready:
        readiness = "BLOCKED_DATA_PRECONDITION"
    else:
        readiness = "READY_FOR_BASELINE_ADOPTION"
    return {
        "status": readiness,
        "connection_identity": sanitized_identity(database_url).as_dict(),
        "postgresql_version": inventory["server_version"],
        "postgis_version": actual["postgis_version"],
        "current_application_table_count": len(actual_tables),
        "legacy_fingerprint_match": schema_match,
        "expected_structural_sha256": expected_hash,
        "actual_structural_sha256": actual_hash,
        "row_counts": preconditions["row_counts"],
        "unique_preconditions": {
            "fields_farm_id_field_code_duplicate_groups": preconditions[
                "fields_unique_duplicate_groups"
            ],
            "result": (
                "PASS"
                if preconditions["fields_unique_duplicate_groups"] == 0
                else "DUPLICATE_UNIQUE_PRECONDITION_FAILURE"
            ),
        },
        "geometry_preconditions": preconditions["farms_geometry"],
        "fk_health": {
            "orphan_count": preconditions["foreign_key_orphan_count"],
            "result": "PASS" if preconditions["foreign_key_orphan_count"] == 0 else "FAIL",
        },
        "target_migration_state": {
            "versions": preconditions["alembic_versions"],
            "state": "VERSIONED" if preconditions["alembic_versions"] else "UNVERSIONED",
        },
        "unmanaged_object_gate": {
            "actual_user_object_count": preconditions["unmanaged_user_object_count"],
            "expected_legacy_table_object_count": len(LEGACY_TABLES),
            "unexpected_object_count": preconditions[
                "unexpected_unmanaged_object_count"
            ],
            "unexpected_object_kinds": preconditions[
                "unexpected_unmanaged_object_kinds"
            ],
            "result": (
                "PASS"
                if preconditions["unexpected_unmanaged_object_count"] == 0
                else "FAIL"
            ),
        },
        "migration_readiness": readiness,
        "write_guard": {
            "transaction_read_only": preconditions["verified_transaction_read_only"],
            "writes_executed": 0,
        },
    }


def database_url_from_args(args: argparse.Namespace) -> URL:
    if args.runtime_read_only:
        return make_url(settings.rice_agent_database_url)
    runtime = make_url(settings.rice_agent_database_url)
    target = runtime.set(database=args.database_name)
    return validate_isolated_migration_target(settings.rice_agent_database_url, target)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--runtime-read-only", action="store_true")
    target.add_argument("--database-name")
    parser.add_argument("--baseline", type=Path, default=BASELINE_PATH)
    parser.add_argument("--report", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = run_preflight(database_url_from_args(args), args.baseline)
    write_json(args.report, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "connection_identity": report["connection_identity"],
                "legacy_fingerprint_match": report["legacy_fingerprint_match"],
                "migration_readiness": report["migration_readiness"],
                "real_database_writes": 0,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
