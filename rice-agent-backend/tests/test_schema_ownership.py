from __future__ import annotations

import importlib.util
from types import SimpleNamespace
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from app.db import models  # noqa: F401
from app.db.base import Base
from app.db.session import init_db
from app.services.field_boundary_import_service import ensure_platform_schema, postgis_report
from scripts import (
    migrate_rice_variety_scoped_review,
    migrate_rice_variety_structured_data,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class _PostgresEngineStub:
    dialect = SimpleNamespace(name="postgresql")


class _MappingResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)


class _ScalarResult:
    def __init__(self, values):
        self._values = values

    def all(self):
        return list(self._values)


class _ReadOnlyPostgresSessionStub:
    bind = _PostgresEngineStub()

    def __init__(self, *, missing_field_code: bool = False, postgis_enabled: bool = True):
        self.statements: list[str] = []
        self.missing_field_code = missing_field_code
        self.postgis_enabled = postgis_enabled

    def execute(self, statement, params=None):
        sql = str(statement).strip()
        self.statements.append(sql)
        if "FROM pg_extension" in sql:
            rows = [{"extname": "postgis", "extversion": "3.6.2"}] if self.postgis_enabled else []
            return _MappingResult(rows)
        if "FROM geometry_columns" in sql:
            return _MappingResult(
                [
                    {"f_table_name": "farms", "f_geometry_column": "geom", "type": "MULTIPOLYGON", "srid": 4326},
                    {"f_table_name": "fields", "f_geometry_column": "geom", "type": "MULTIPOLYGON", "srid": 4326},
                    {"f_table_name": "soil_sample_points", "f_geometry_column": "geom", "type": "POINT", "srid": 4326},
                ]
            )
        raise AssertionError(f"unexpected execute: {sql}")

    def scalar(self, statement):
        sql = str(statement).strip()
        self.statements.append(sql)
        if "PostGIS_Version" in sql:
            return "3.6 USE_GEOS=1 USE_PROJ=1"
        raise AssertionError(f"unexpected scalar: {sql}")

    def scalars(self, statement, params=None):
        sql = str(statement).strip()
        self.statements.append(sql)
        assert "FROM information_schema.columns" in sql
        table_name = params["table_name"]
        columns = {
            "farms": {"geom"},
            "fields": {"field_code", "source_file", "source_layer", "need_manual_review", "geom"},
            "soil_sample_points": {"field_id", "season_id", "geom", "geom_wkt", "need_manual_review"},
        }[table_name]
        if self.missing_field_code and table_name == "fields":
            columns = columns - {"field_code"}
        return _ScalarResult(columns)

    def commit(self):
        raise AssertionError("schema validation must not commit")


def _load_root_script(script_name: str):
    path = REPOSITORY_ROOT / "scripts" / f"{script_name}.py"
    spec = importlib.util.spec_from_file_location(f"schema_ownership_{script_name}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_init_db_rejects_postgresql_before_create_all(monkeypatch):
    called = False

    def _unexpected_create_all(*args, **kwargs):
        nonlocal called
        called = True

    monkeypatch.setattr(Base.metadata, "create_all", _unexpected_create_all)

    with pytest.raises(RuntimeError, match="RUNTIME_SCHEMA_MANAGED_BY_ALEMBIC"):
        init_db(_PostgresEngineStub())

    assert called is False


def test_init_db_allows_disposable_sqlite(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'disposable.sqlite3').as_posix()}", future=True)
    try:
        init_db(engine)
        assert "organizations" in inspect(engine).get_table_names()
        assert len(set(Base.metadata.tables) & set(inspect(engine).get_table_names())) == 33
    finally:
        engine.dispose()


def test_farm_operation_legacy_ensure_rejects_postgresql_before_inspect_or_ddl(
    monkeypatch, capsys
):
    module = _load_root_script("ensure_farm_operation_records_table")
    from app.db import session as session_module
    from app.db.models import FarmOperationRecord

    monkeypatch.setattr(module, "_prepare_backend_imports", lambda: None)
    monkeypatch.setattr(session_module, "get_engine", lambda: _PostgresEngineStub())
    monkeypatch.setattr(
        module,
        "inspect",
        lambda *_: pytest.fail("PostgreSQL guard must run before schema inspection"),
    )
    monkeypatch.setattr(
        FarmOperationRecord.__table__,
        "create",
        lambda *_, **__: pytest.fail("PostgreSQL guard must run before table DDL"),
    )

    assert module.main() == 1
    assert "RUNTIME_SCHEMA_MANAGED_BY_ALEMBIC" in capsys.readouterr().out


def test_fertilizer_legacy_ensure_rejects_postgresql_before_inspect_or_ddl(
    monkeypatch, capsys
):
    module = _load_root_script("ensure_fertilizer_application_records_table")
    from app.db import session as session_module
    from app.db.models import FertilizerApplicationRecord

    monkeypatch.setattr(module, "_prepare_backend_imports", lambda: None)
    monkeypatch.setattr(session_module, "get_engine", lambda: _PostgresEngineStub())
    monkeypatch.setattr(
        module,
        "inspect",
        lambda *_: pytest.fail("PostgreSQL guard must run before schema inspection"),
    )
    monkeypatch.setattr(
        FertilizerApplicationRecord.__table__,
        "create",
        lambda *_, **__: pytest.fail("PostgreSQL guard must run before table DDL"),
    )

    assert module.main() == 1
    assert "RUNTIME_SCHEMA_MANAGED_BY_ALEMBIC" in capsys.readouterr().out


@pytest.mark.parametrize(
    "migration",
    [
        migrate_rice_variety_structured_data,
        migrate_rice_variety_scoped_review,
    ],
)
def test_feature_metadata_migrations_reject_postgresql_before_ddl(monkeypatch, migration):
    monkeypatch.setattr(migration, "get_engine", lambda: _PostgresEngineStub())

    with pytest.raises(RuntimeError, match="RUNTIME_SCHEMA_MANAGED_BY_ALEMBIC"):
        migration.upgrade()
    with pytest.raises(RuntimeError, match="RUNTIME_SCHEMA_MANAGED_BY_ALEMBIC"):
        migration.downgrade(confirmed=True)


def test_feature_metadata_migrations_remain_available_for_offline_sqlite(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'offline.sqlite3').as_posix()}", future=True)
    monkeypatch.setattr(migrate_rice_variety_structured_data, "get_engine", lambda: engine)
    try:
        migrate_rice_variety_structured_data.upgrade()
        migrate_rice_variety_scoped_review.upgrade(engine)
        table_names = set(inspect(engine).get_table_names())
        expected = {
            *migrate_rice_variety_structured_data.TABLE_NAMES,
            *migrate_rice_variety_scoped_review.TABLE_NAMES,
        }
        assert expected <= table_names
    finally:
        engine.dispose()


def test_postgres_platform_schema_validation_is_select_only():
    db = _ReadOnlyPostgresSessionStub()

    report = postgis_report(db)
    ensure_platform_schema(db)

    assert report["enabled"] is True
    assert db.statements
    assert all(statement.lstrip().upper().startswith("SELECT") for statement in db.statements)


def test_postgres_platform_schema_validation_fails_closed_on_drift():
    db = _ReadOnlyPostgresSessionStub(missing_field_code=True)

    with pytest.raises(RuntimeError, match=r"PLATFORM_SCHEMA_NOT_READY:.*fields\(field_code\)"):
        ensure_platform_schema(db)

    assert all(statement.lstrip().upper().startswith("SELECT") for statement in db.statements)


def test_postgis_report_does_not_install_missing_extension():
    db = _ReadOnlyPostgresSessionStub(postgis_enabled=False)

    report = postgis_report(db)

    assert report == {
        "enabled": False,
        "extension": None,
        "version": None,
    }
    assert len(db.statements) == 1
    assert db.statements[0].lstrip().upper().startswith("SELECT")
