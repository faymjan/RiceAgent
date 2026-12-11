from __future__ import annotations

import hashlib
import os
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

import pytest
from alembic import command
from alembic.script import ScriptDirectory
from dotenv import dotenv_values
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import Organization, RiceVarietyImportBatch
from app.db.migration_state import require_database_at_expected_head
from scripts.adopt_legacy_pg7_baseline import adopt
from scripts.check_database_migration_state import check_state
from scripts.create_isolated_postgres_database import create as create_isolated_database
from scripts.drop_isolated_postgres_database import drop as drop_isolated_database
from scripts.postgres_legacy_data_fingerprint import fingerprint
from scripts.postgres_migration_preflight import run_preflight
from scripts.postgres_migration_safety import (
    MIGRATION_URL_ENV,
    mark_isolated_database_provenance,
    validate_isolated_migration_target,
)
from scripts.run_isolated_alembic import alembic_config
from scripts.validate_postgres_migration_schema import validate
import scripts.restore_isolated_postgres_snapshot as restore_snapshot


pytestmark = pytest.mark.postgres_migration

BACKEND_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_REVISIONS = [
    "0001_legacy_pg7",
    "0002_align_fields",
    "0003_farms_geometry",
    "0004_runtime_scope",
    "0005_knowledge",
    "0006_agronomic_rules",
    "0007_variety_ingest",
    "0008_variety_identity",
    "0009_variety_facts",
    "0010_variety_review",
    "0011_cultivation_sampling",
    "0012_user_password_hash",
    "0013_algorithm_submissions",
    "0014_source_authority",
]


@pytest.fixture(scope="session")
def postgres_runtime_url() -> URL:
    configured = os.environ.get("RICE_AGENT_POSTGRES_TEST_ADMIN_URL")
    if not configured:
        configured = dotenv_values(BACKEND_ROOT / ".env").get("RICE_AGENT_DATABASE_URL")
    if not configured:
        pytest.fail("PostgreSQL migration tests require RICE_AGENT_POSTGRES_TEST_ADMIN_URL or .env")
    url = make_url(str(configured))
    assert url.drivername.startswith("postgresql")
    assert (url.host or "").casefold() in {"localhost", "127.0.0.1", "::1"}
    assert (url.database or "").casefold() == "rice_agent_platform"
    return url


@pytest.fixture
def isolated_database(postgres_runtime_url: URL) -> Iterator[URL]:
    database_name = f"rice_agent_platform_migration_test_{uuid.uuid4().hex[:12]}"
    target = validate_isolated_migration_target(
        postgres_runtime_url.render_as_string(hide_password=False),
        postgres_runtime_url.set(database=database_name),
    )
    admin_engine = create_engine(
        postgres_runtime_url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        future=True,
    )
    with admin_engine.connect() as connection:
        quoted = connection.dialect.identifier_preparer.quote(database_name)
        connection.exec_driver_sql(f"CREATE DATABASE {quoted}")
        mark_isolated_database_provenance(connection, database_name)
    target_engine = create_engine(target, isolation_level="AUTOCOMMIT", future=True)
    with target_engine.connect() as connection:
        connection.exec_driver_sql("CREATE EXTENSION postgis")
    target_engine.dispose()
    try:
        yield target
    finally:
        with admin_engine.connect() as connection:
            connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname=:name AND pid <> pg_backend_pid()"
                ),
                {"name": database_name},
            )
            quoted = connection.dialect.identifier_preparer.quote(database_name)
            connection.exec_driver_sql(f"DROP DATABASE {quoted}")
        admin_engine.dispose()


@contextmanager
def migration_url(database_url: URL):
    previous = os.environ.get(MIGRATION_URL_ENV)
    os.environ[MIGRATION_URL_ENV] = database_url.render_as_string(hide_password=False)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(MIGRATION_URL_ENV, None)
        else:
            os.environ[MIGRATION_URL_ENV] = previous


def upgrade(database_url: URL, revision: str = "head") -> None:
    with migration_url(database_url):
        command.upgrade(alembic_config(), revision)


def downgrade(database_url: URL, revision: str) -> None:
    with migration_url(database_url):
        command.downgrade(alembic_config(), revision)


def current_revision(database_url: URL) -> str | None:
    engine = create_engine(database_url, future=True)
    try:
        with engine.connect() as connection:
            tables = set(inspect(connection).get_table_names(schema="public"))
            if "alembic_version" not in tables:
                return None
            return connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
    finally:
        engine.dispose()


def seed_core(connection, *, point_geometry: bool = False) -> None:
    connection.execute(
        text(
            "INSERT INTO organizations (id,name,created_at,updated_at) "
            "VALUES ('org_test','Test Org',now(),now())"
        )
    )
    geometry = "ST_SetSRID(ST_MakePoint(120.0, 31.0),4326)" if point_geometry else "NULL"
    connection.execute(
        text(
            "INSERT INTO farms (id,org_id,name,geom,created_at,updated_at) "
            f"VALUES ('farm_test','org_test','Test Farm',{geometry},now(),now())"
        )
    )


def test_chain_has_single_audited_head_and_fourteen_linear_revisions():
    scripts = ScriptDirectory.from_config(alembic_config())
    assert scripts.get_heads() == ["0014_source_authority"]
    revisions = list(reversed(list(scripts.walk_revisions())))
    assert [item.revision for item in revisions] == EXPECTED_REVISIONS
    required_audit_keys = {
        "purpose",
        "tables_created",
        "columns_changed",
        "indexes",
        "constraints",
        "data_preconditions",
        "upgrade_behavior",
        "downgrade_behavior",
        "reversibility",
        "risk_level",
    }
    assert all(hasattr(item.module, "REVISION_AUDIT") for item in revisions)
    assert all(required_audit_keys <= item.module.REVISION_AUDIT.keys() for item in revisions)
    assert all(item.module.REVISION_AUDIT["risk_level"] in {"LOW", "MEDIUM", "HIGH"} for item in revisions)
    declared_tables = [
        table
        for item in revisions
        for table in item.module.REVISION_AUDIT["tables_created"]
    ]
    assert len(declared_tables) == len(set(declared_tables))
    assert set(declared_tables) == {table.name for table in Base.metadata.sorted_tables}


def test_wrong_target_guard_rejects_runtime_remote_and_unmarked_names(postgres_runtime_url: URL):
    runtime = postgres_runtime_url.render_as_string(hide_password=False)
    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        validate_isolated_migration_target(runtime, postgres_runtime_url)
    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        validate_isolated_migration_target(
            runtime, postgres_runtime_url.set(host="192.0.2.1", database="migration_test_remote")
        )
    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        validate_isolated_migration_target(runtime, postgres_runtime_url.set(database="candidate"))
    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        validate_isolated_migration_target(
            runtime,
            postgres_runtime_url.set(
                database="rice_agent_platform_migration_test_query",
                query={"dbname": "rice_agent_platform"},
            ),
        )
    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        validate_isolated_migration_target(
            runtime,
            postgres_runtime_url.set(
                database="rice_agent_platform_migration_test_query",
                query={"host": "remote.example", "port": "6543"},
            ),
        )


def test_direct_stamp_is_forbidden_even_on_empty_isolated_database(isolated_database: URL):
    with migration_url(isolated_database):
        with pytest.raises(RuntimeError, match="DIRECT_STAMP_FORBIDDEN"):
            command.stamp(alembic_config(), "head")
    assert current_revision(isolated_database) is None


def test_guarded_create_and_drop_wrappers(postgres_runtime_url: URL):
    database_name = f"rice_agent_platform_migration_test_{uuid.uuid4().hex[:12]}"
    runtime = postgres_runtime_url.render_as_string(hide_password=False)
    created = False
    try:
        create_report = create_isolated_database(
            database_name, runtime_database_url=runtime
        )
        created = True
        assert create_report["status"] == "CREATED"
        assert create_report["provenance"] == "VERIFIED"
        drop_report = drop_isolated_database(
            database_name, runtime_database_url=runtime
        )
        created = False
        assert drop_report["status"] == "DROPPED"
    finally:
        if created:
            drop_isolated_database(database_name, runtime_database_url=runtime)


def test_drop_rejects_marker_named_database_without_provenance(postgres_runtime_url: URL):
    database_name = f"rice_agent_platform_migration_test_{uuid.uuid4().hex[:12]}"
    runtime = postgres_runtime_url.render_as_string(hide_password=False)
    admin_engine = create_engine(
        postgres_runtime_url.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        future=True,
    )
    try:
        with admin_engine.connect() as connection:
            quoted = connection.dialect.identifier_preparer.quote(database_name)
            connection.exec_driver_sql(f"CREATE DATABASE {quoted}")
        with pytest.raises(RuntimeError, match="ISOLATED_DATABASE_PROVENANCE_REQUIRED"):
            drop_isolated_database(database_name, runtime_database_url=runtime)
    finally:
        with admin_engine.connect() as connection:
            connection.execute(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                    "WHERE datname=:name AND pid <> pg_backend_pid()"
                ),
                {"name": database_name},
            )
            quoted = connection.dialect.identifier_preparer.quote(database_name)
            connection.exec_driver_sql(f"DROP DATABASE IF EXISTS {quoted}")
        admin_engine.dispose()


def test_restore_refuses_wrong_dump_hash_before_database_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    monkeypatch.setattr(restore_snapshot, "PRIVATE_SNAPSHOT_ROOT", tmp_path.resolve())
    dump = tmp_path / "snapshot.dump"
    dump.write_bytes(b"not-a-real-dump")
    with pytest.raises(RuntimeError, match="DUMP_SHA256_MISMATCH"):
        restore_snapshot.restore(
            "rice_agent_platform_migration_test_hash_guard",
            dump,
            tmp_path / "pg_restore.exe",
            "0" * 64,
        )


def test_restore_refuses_untrusted_tool_before_database_creation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
):
    monkeypatch.setattr(restore_snapshot, "PRIVATE_SNAPSHOT_ROOT", tmp_path.resolve())
    dump = tmp_path / "snapshot.dump"
    payload = b"not-a-real-dump"
    dump.write_bytes(payload)
    untrusted_tool = tmp_path / "pg_restore.exe"
    untrusted_tool.write_bytes(b"not-an-executable")
    with pytest.raises(ValueError, match="TRUSTED_PG_RESTORE_REQUIRED"):
        restore_snapshot.restore(
            "rice_agent_platform_migration_test_tool_guard",
            dump,
            untrusted_tool,
            hashlib.sha256(payload).hexdigest(),
        )


def test_empty_database_upgrade_reaches_33_table_head(
    isolated_database: URL, postgres_runtime_url: URL
):
    upgrade(isolated_database)
    report = validate(
        isolated_database.database,
        runtime_database_url=postgres_runtime_url.render_as_string(hide_password=False),
    )
    assert report["status"] == "PASS"
    assert report["business_table_count"] == 35
    assert report["actionable_difference_count"] == 0
    assert report["postgis"]["version"].startswith("3.6")
    engine = create_engine(isolated_database, future=True)
    assert "cultivation_sampling_bindings" in inspect(engine).get_table_names(schema="public")
    assert require_database_at_expected_head(engine) == "0014_source_authority"
    engine.dispose()


def test_second_upgrade_is_idempotent_noop(
    isolated_database: URL, postgres_runtime_url: URL
):
    upgrade(isolated_database)
    runtime = postgres_runtime_url.render_as_string(hide_password=False)
    before = validate(isolated_database.database, runtime_database_url=runtime)
    upgrade(isolated_database)
    after = validate(isolated_database.database, runtime_database_url=runtime)
    assert current_revision(isolated_database) == "0014_source_authority"
    assert after["schema_diff"] == before["schema_diff"]


def test_password_hash_upgrade_preserves_existing_users_and_guards_downgrade(
    isolated_database: URL,
):
    upgrade(isolated_database, "0011_cultivation_sampling")
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO organizations (id,name,created_at,updated_at) "
                "VALUES ('org_password_migration','Password Migration Org',now(),now())"
            )
        )
        connection.execute(
            text(
                "INSERT INTO users (id,org_id,username,display_name,role,created_at,updated_at) "
                "VALUES ('user_password_migration','org_password_migration','existing_user',"
                "'Existing User','user',now(),now())"
            )
        )
    assert "password_hash" not in {
        column["name"] for column in inspect(engine).get_columns("users", schema="public")
    }
    engine.dispose()

    upgrade(isolated_database)
    engine = create_engine(isolated_database, future=True)
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT username,display_name,role,password_hash FROM users "
                "WHERE id='user_password_migration'"
            )
        ).one()
    assert row == ("existing_user", "Existing User", "user", None)
    assert inspect(engine).get_columns("users", schema="public")[-1]["name"] == "password_hash"

    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE users SET password_hash='configured-verifier' "
                "WHERE id='user_password_migration'"
            )
        )
    engine.dispose()
    with pytest.raises(RuntimeError, match="downgrade refused"):
        downgrade(isolated_database, "0011_cultivation_sampling")
    assert current_revision(isolated_database) == "0012_user_password_hash"

    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE users SET password_hash=NULL WHERE id='user_password_migration'"
            )
        )
    engine.dispose()
    downgrade(isolated_database, "0011_cultivation_sampling")
    engine = create_engine(isolated_database, future=True)
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT username FROM users WHERE id='user_password_migration'")
        ).scalar_one() == "existing_user"
    assert "password_hash" not in {
        column["name"] for column in inspect(engine).get_columns("users", schema="public")
    }
    engine.dispose()


def test_baseline_fingerprint_and_guarded_legacy_adoption(
    isolated_database: URL, postgres_runtime_url: URL
):
    upgrade(isolated_database, "0001_legacy_pg7")
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE alembic_version")
    engine.dispose()

    preflight = run_preflight(isolated_database)
    assert preflight["status"] == "READY_FOR_BASELINE_ADOPTION"
    assert preflight["legacy_fingerprint_match"] is True
    result = adopt(
        isolated_database.database,
        runtime_database_url=postgres_runtime_url.render_as_string(hide_password=False),
    )
    assert result["fingerprint_match"] is True
    assert current_revision(isolated_database) == "0001_legacy_pg7"


def test_direct_stamp_and_adoption_reject_unexpected_legacy_schema(
    isolated_database: URL, postgres_runtime_url: URL
):
    upgrade(isolated_database, "0001_legacy_pg7")
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE alembic_version")
        connection.exec_driver_sql(
            "CREATE FUNCTION public.unexpected_schema_probe() RETURNS integer "
            "LANGUAGE SQL IMMUTABLE AS 'SELECT 1'"
        )
    engine.dispose()
    assert run_preflight(isolated_database)["status"] == "BLOCKED_SCHEMA_MISMATCH"
    with migration_url(isolated_database), pytest.raises(RuntimeError, match="UNVERSIONED_NONEMPTY_DATABASE"):
        command.stamp(alembic_config(), "0001_legacy_pg7")
    with pytest.raises(RuntimeError, match="LEGACY_BASELINE_ADOPTION_REFUSED"):
        adopt(
            isolated_database.database,
            runtime_database_url=postgres_runtime_url.render_as_string(hide_password=False),
        )
    assert current_revision(isolated_database) is None


def test_duplicate_unique_precondition_fails_transactionally(isolated_database: URL):
    upgrade(isolated_database, "0001_legacy_pg7")
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        seed_core(connection)
        connection.execute(
            text(
                "INSERT INTO fields "
                "(id,org_id,farm_id,name,field_code,need_manual_review,created_at,updated_at) VALUES "
                "('field_1','org_test','farm_test','Field 1','DUP',false,now(),now()),"
                "('field_2','org_test','farm_test','Field 2','DUP',false,now(),now())"
            )
        )
    engine.dispose()
    with pytest.raises(RuntimeError, match="DUPLICATE_UNIQUE_PRECONDITION_FAILURE"):
        upgrade(isolated_database, "0002_align_fields")
    assert current_revision(isolated_database) == "0001_legacy_pg7"
    engine = create_engine(isolated_database, future=True)
    with engine.connect() as connection:
        assert connection.execute(
            text(
                "SELECT count(*) FROM pg_constraint "
                "WHERE conname='uq_fields_farm_code'"
            )
        ).scalar_one() == 0
        assert connection.execute(
            text("SELECT column_default FROM information_schema.columns WHERE table_name='fields' AND column_name='need_manual_review'")
        ).scalar_one() == "false"
    engine.dispose()


def test_geometry_precondition_preserves_nonnull_point_on_failure(isolated_database: URL):
    upgrade(isolated_database, "0002_align_fields")
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        seed_core(connection, point_geometry=True)
        before = connection.execute(
            text("SELECT encode(ST_AsEWKB(geom),'hex') FROM farms WHERE id='farm_test'")
        ).scalar_one()
    with pytest.raises(RuntimeError, match="BUSINESS_SCHEMA_DECISION_REQUIRED"):
        upgrade(isolated_database, "0003_farms_geometry")
    with engine.connect() as connection:
        after = connection.execute(
            text("SELECT encode(ST_AsEWKB(geom),'hex') FROM farms WHERE id='farm_test'")
        ).scalar_one()
        geometry_type = connection.execute(
            text("SELECT type FROM geometry_columns WHERE f_table_name='farms' AND f_geometry_column='geom'")
        ).scalar_one()
    engine.dispose()
    assert current_revision(isolated_database) == "0002_align_fields"
    assert after == before
    assert geometry_type == "POINT"


def test_legacy_rows_pk_and_geometry_hashes_survive_upgrade_and_downgrade(isolated_database: URL):
    upgrade(isolated_database, "0001_legacy_pg7")
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        seed_core(connection)
        connection.execute(
            text(
                """
                INSERT INTO fields
                  (id,org_id,farm_id,name,field_code,geom,need_manual_review,created_at,updated_at)
                VALUES
                  ('field_test','org_test','farm_test','Field Test','F-1',
                   ST_Multi(ST_GeomFromText('POLYGON((120 31,120.01 31,120.01 31.01,120 31.01,120 31))',4326)),
                   false,now(),now())
                """
            )
        )
    engine.dispose()
    before = fingerprint(isolated_database)
    upgrade(isolated_database)
    after_upgrade = fingerprint(isolated_database)
    assert {
        name: details for name, details in after_upgrade["tables"].items() if name != "users"
    } == {
        name: details for name, details in before["tables"].items() if name != "users"
    }
    users_after_upgrade = dict(after_upgrade["tables"]["users"])
    users_after_upgrade["columns"] = [
        column for column in users_after_upgrade["columns"] if column != "password_hash"
    ]
    assert users_after_upgrade == before["tables"]["users"]
    downgrade(isolated_database, "0001_legacy_pg7")
    after_downgrade = fingerprint(isolated_database)
    assert after_downgrade["tables"] == before["tables"]
    assert current_revision(isolated_database) == "0001_legacy_pg7"


def test_fields_constraints_index_default_and_foreign_keys(isolated_database: URL):
    upgrade(isolated_database)
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        seed_core(connection)
        connection.execute(
            text(
                "INSERT INTO fields "
                "(id,org_id,farm_id,name,field_code,need_manual_review,created_at,updated_at) "
                "VALUES ('field_1','org_test','farm_test','Field 1','F-1',false,now(),now())"
            )
        )
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO fields "
                    "(id,org_id,farm_id,name,field_code,need_manual_review,created_at,updated_at) "
                    "VALUES ('field_2','org_test','farm_test','Field 2','F-1',false,now(),now())"
                )
            )
    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO users (id,org_id,username,role,created_at,updated_at) "
                    "VALUES ('user_bad','missing','bad','user',now(),now())"
                )
            )
    with engine.connect() as connection:
        default = connection.execute(
            text("SELECT column_default FROM information_schema.columns WHERE table_name='fields' AND column_name='need_manual_review'")
        ).scalar_one()
        index_columns = connection.execute(
            text(
                "SELECT array_agg(a.attname ORDER BY k.ordinality) "
                "FROM pg_index i JOIN pg_class t ON t.oid=i.indrelid "
                "JOIN LATERAL unnest(i.indkey) WITH ORDINALITY k(attnum,ordinality) ON true "
                "JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=k.attnum "
                "WHERE t.relname='fields' AND i.indexrelid='ix_fields_field_code'::regclass"
            )
        ).scalar_one()
    engine.dispose()
    assert default is None
    assert index_columns == ["field_code"]


def test_text_json_and_naive_datetime_roundtrip_on_postgres(isolated_database: URL):
    upgrade(isolated_database)
    engine = create_engine(isolated_database, future=True)
    with Session(engine) as session:
        session.add(Organization(id="org_json", name="JSON Org"))
        session.add(
            RiceVarietyImportBatch(
                import_batch_id="batch_json",
                org_id="org_json",
                batch_code="B-JSON",
                dataset_type="integration",
                source_origin_status="LOCAL",
                provenance_status="VERIFIED",
                usage_rights="TEST_ONLY",
                characteristics_file_sha256="a" * 64,
                cultivation_file_sha256="b" * 64,
                dry_run_summary='{"ok":true}',
            )
        )
        session.commit()
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT dry_run_summary, pg_typeof(dry_run_summary)::text, "
                "pg_typeof(created_at)::text FROM rice_variety_import_batch "
                "WHERE import_batch_id='batch_json'"
            )
        ).one()
    engine.dispose()
    assert row == ('{"ok":true}', "text", "timestamp without time zone")


def test_populated_new_table_blocks_data_losing_downgrade(isolated_database: URL):
    upgrade(isolated_database)
    engine = create_engine(isolated_database, future=True)
    with engine.begin() as connection:
        seed_core(connection)
        connection.execute(
            text(
                "INSERT INTO users (id,org_id,username,role,created_at,updated_at) "
                "VALUES ('user_test','org_test','tester','user',now(),now())"
            )
        )
        connection.execute(
            text(
                "INSERT INTO user_farm_assignments "
                "(assignment_id,org_id,user_id,farm_id,role_on_farm,is_active,created_at,updated_at) "
                "VALUES ('assign_test','org_test','user_test','farm_test','viewer',true,now(),now())"
            )
        )
    engine.dispose()
    with pytest.raises(RuntimeError, match="IRREVERSIBLE_WITH_GUARD"):
        downgrade(isolated_database, "0003_farms_geometry")
    assert current_revision(isolated_database) == "0004_runtime_scope"
    engine = create_engine(isolated_database, future=True)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM user_farm_assignments")).scalar_one() == 1
    engine.dispose()


def test_empty_database_full_downgrade_and_reupgrade(isolated_database: URL):
    upgrade(isolated_database)
    downgrade(isolated_database, "base")
    engine = create_engine(isolated_database, future=True)
    with engine.connect() as connection:
        business = set(inspect(connection).get_table_names(schema="public")) - {
            "spatial_ref_sys",
            "alembic_version",
        }
    engine.dispose()
    assert business == set()
    upgrade(isolated_database)
    assert check_state(isolated_database)["status"] == "CURRENT"
