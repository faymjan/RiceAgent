from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

from scripts.audit_database_schema_drift import code_schema_inventory, sqlite_schema_inventory
from scripts.dry_run_database_migration import validate_isolated_target


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_code_schema_inventory_has_current_33_physical_tables():
    inventory = code_schema_inventory()

    assert inventory["table_count"] == 33
    assert {item["physical_table_name"] for item in inventory["tables"]} == {
        "agronomic_rule_evidence",
        "agronomic_rule_versions",
            "agronomic_rules",
            "cultivation_sampling_bindings",
            "farm_operation_records",
        "farms",
        "fertilizer_application_records",
        "fields",
        "growing_seasons",
        "knowledge_chunks",
        "knowledge_document_versions",
        "knowledge_documents",
        "knowledge_ingestion_tasks",
        "knowledge_pages",
        "organizations",
        "rice_variety",
        "rice_variety_alias",
        "rice_variety_approval",
        "rice_variety_characteristic_version",
        "rice_variety_cultivation_parameter_version",
        "rice_variety_data_issue",
        "rice_variety_evidence_link",
        "rice_variety_import_batch",
        "rice_variety_name_observation",
        "rice_variety_raw_row",
        "rice_variety_record_link",
        "rice_variety_review_batch",
        "rice_variety_review_decision",
        "rice_variety_source_file",
        "soil_sample_points",
        "user_farm_assignments",
        "user_field_assignments",
        "users",
    }


@pytest.mark.parametrize(
    "target",
    [
        "postgresql+psycopg://u:p@127.0.0.1:5432/rice_agent_platform",
        "postgresql+psycopg://u:p@localhost:6543/rice_agent_platform",
        "postgresql+psycopg://u:p@192.0.2.1:6543/rice_schema_dryrun",
        "postgresql+psycopg://u:p@127.0.0.1:6543/rice_schema_candidate",
        "sqlite:///schema_dryrun.sqlite3",
    ],
)
def test_dry_run_guard_rejects_runtime_or_unisolated_targets(target: str):
    runtime = "postgresql+psycopg://u:p@127.0.0.1:5432/rice_agent_platform"

    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        validate_isolated_target(runtime, target)


def test_dry_run_guard_accepts_distinct_loopback_isolated_database():
    validate_isolated_target(
        "postgresql+psycopg://u:p@127.0.0.1:5432/rice_agent_platform",
        "postgresql+psycopg://u:p@127.0.0.1:6543/rice_schema_dryrun",
    )


def test_dry_run_guard_normalizes_loopback_aliases_for_runtime_identity():
    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        validate_isolated_target(
            "postgresql+psycopg://u:p@localhost:5432/rice_schema_test",
            "postgresql+psycopg://u:p@127.0.0.1:6543/rice_schema_test",
        )


def test_sqlite_inventory_is_hash_stable_and_reports_quality_gate(tmp_path: Path):
    database = tmp_path / "audit.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            PRAGMA foreign_keys=ON;
            CREATE TABLE parent (id TEXT PRIMARY KEY);
            CREATE TABLE child (
                id TEXT PRIMARY KEY,
                parent_id TEXT REFERENCES parent(id),
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            INSERT INTO parent VALUES ('p1');
            INSERT INTO child VALUES ('c1', 'p1', '{"ok": true}', '2026-08-10T12:00:00');
            """
        )
    before = _sha256(database)

    inventory = sqlite_schema_inventory(database)

    assert inventory["sha256_before"] == inventory["sha256_after"]
    assert _sha256(database) == before
    assert inventory["write_guard"]["writes_executed"] == 0
    assert inventory["quick_check"] == "ok"
    assert inventory["quality_gate_summary"] == {
        "invalid_json_values": 0,
        "invalid_datetime_values": 0,
        "orphan_foreign_keys": 0,
        "duplicate_unique_key_groups": 0,
        "nullability_violations": 0,
        "overlong_text_values": 0,
        "invalid_boolean_values": 0,
        "numeric_storage_type_mismatches": 0,
    }


def test_sqlite_inventory_refuses_active_sidecar_files(tmp_path: Path):
    database = tmp_path / "active.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
    Path(f"{database}-wal").write_bytes(b"active-wal-sentinel")

    with pytest.raises(RuntimeError, match="static snapshot required"):
        sqlite_schema_inventory(database)
