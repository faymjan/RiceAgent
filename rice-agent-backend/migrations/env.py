from __future__ import annotations

import sys
import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db import models  # noqa: E402,F401
from app.db.base import Base  # noqa: E402
from app.core.config import settings  # noqa: E402
from scripts.postgres_migration_objects import (  # noqa: E402
    LEGACY_TABLES,
    expected_table_objects,
    unmanaged_user_objects,
)
from scripts.postgres_migration_safety import (  # noqa: E402
    FORMAL_PRODUCTION_AUTHORIZATION_ATTRIBUTE,
    migration_target_url,
    validate_isolated_migration_target,
    validate_formal_production_migration_authorization,
    verify_connected_formal_production_target,
    verify_connected_migration_target,
)

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def _include_object(object_: object, name: str | None, type_: str, reflected: bool, compare_to: object) -> bool:
    del compare_to
    if reflected and type_ in {"table", "index"} and name in {"spatial_ref_sys"}:
        return False
    configured_tables = config.attributes.get("autogenerate_tables")
    selected = {
        item.strip()
        for item in (
            str(configured_tables)
            if configured_tables is not None
            else os.environ.get("RICE_AGENT_ALEMBIC_AUTOGENERATE_TABLES", "")
        ).split(",")
        if item.strip()
    }
    if selected:
        table_name = name if type_ == "table" else getattr(getattr(object_, "table", None), "name", None)
        if table_name and table_name not in selected:
            return False
    return True


def _configure_context(**kwargs: object) -> None:
    context.configure(
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=True,
        include_object=_include_object,
        transactional_ddl=True,
        transaction_per_migration=True,
        version_table="alembic_version",
        version_table_schema="public",
        **kwargs,
    )


def _guarded_url(*, online: bool):
    provided = config.attributes.get("migration_url")
    formal_authorization = config.attributes.get(
        FORMAL_PRODUCTION_AUTHORIZATION_ATTRIBUTE
    )
    if formal_authorization is not None:
        if not online:
            raise RuntimeError(
                "FORMAL_PRODUCTION_AUTHORIZATION_ONLINE_ONLY: offline SQL is forbidden"
            )
        if provided is None:
            raise RuntimeError(
                "FORMAL_PRODUCTION_TARGET_REQUIRED: migration_url must be explicit"
            )
        return validate_formal_production_migration_authorization(
            formal_authorization,
            configured_runtime_database_url=settings.rice_agent_database_url,
            target_database_url=provided,
        )
    if provided is None:
        return migration_target_url()
    return validate_isolated_migration_target(
        settings.rice_agent_database_url, provided
    )


def _stamp_requested() -> bool:
    migration_function = context.get_context().opts.get("fn")
    return "stamp" in getattr(migration_function, "__name__", "").casefold()


def run_migrations_offline() -> None:
    """Render SQL only after the same protected-target name guard passes."""
    url = _guarded_url(online=False)
    _configure_context(
        url=url.render_as_string(hide_password=False),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run against an isolated target or an explicitly authorized production target."""
    url = _guarded_url(online=True)
    formal_authorization = config.attributes.get(
        FORMAL_PRODUCTION_AUTHORIZATION_ATTRIBUTE
    )

    def run_with_connection(connection, *, externally_managed: bool) -> None:
        if formal_authorization is None:
            verify_connected_migration_target(connection, url)
        else:
            verify_connected_formal_production_target(
                connection,
                url,
                formal_authorization,
                configured_runtime_database_url=settings.rice_agent_database_url,
            )
        postgis = connection.execute(
            text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
        ).scalar_one_or_none()
        if postgis is None:
            raise RuntimeError("POSTGIS_PRECONDITION_FAILED: install PostGIS before migrations")

        existing_tables = set(inspect(connection).get_table_names(schema="public"))
        has_version_table = "alembic_version" in existing_tables
        adoption_verified = bool(config.attributes.get("legacy_adoption_verified"))
        unmanaged_objects = set() if has_version_table else unmanaged_user_objects(connection)
        if adoption_verified and unmanaged_objects != expected_table_objects(LEGACY_TABLES):
            raise RuntimeError(
                "LEGACY_BASELINE_ADOPTION_REFUSED: unmanaged object set is not exact"
            )
        if unmanaged_objects and not has_version_table and not adoption_verified:
            raise RuntimeError(
                "UNVERSIONED_NONEMPTY_DATABASE: run postgres_migration_preflight.py "
                "and adopt_legacy_pg7_baseline.py; direct stamp/upgrade is forbidden"
            )

        # The identity/precondition SELECTs start SQLAlchemy's implicit
        # transaction.  End that read-only unit before Alembic takes ownership
        # of the transactional DDL boundary; otherwise connection close would
        # roll the entire migration back.
        if not externally_managed:
            connection.commit()
        _configure_context(connection=connection)
        if _stamp_requested() and not adoption_verified:
            raise RuntimeError("DIRECT_STAMP_FORBIDDEN: use guarded legacy adoption")

        with context.begin_transaction():
            context.run_migrations()

    provided_connection = config.attributes.get("connection")
    if provided_connection is not None:
        run_with_connection(provided_connection, externally_managed=True)
        return

    connectable = create_engine(
        url,
        poolclass=NullPool,
        future=True,
        connect_args={"application_name": "rice_alembic_migration"},
    )
    try:
        with connectable.connect() as connection:
            run_with_connection(connection, externally_managed=False)
    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
