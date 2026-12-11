"""Shared inventory of non-extension PostgreSQL objects for migration gates."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import text
from sqlalchemy.engine import Connection


LEGACY_TABLES = frozenset(
    {
        "organizations",
        "users",
        "farms",
        "fields",
        "growing_seasons",
        "soil_sample_points",
        "farm_operation_records",
    }
)


def unmanaged_user_objects(connection: Connection) -> set[tuple[str, str, str]]:
    """Return user objects not owned by the allowed base/PostGIS extensions."""
    relations = connection.execute(
        text(
            """
            SELECT n.nspname, c.relname, c.relkind::text
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname <> 'information_schema'
              AND n.nspname NOT LIKE 'pg_%'
              AND c.relkind IN ('r','p','v','m','S','f')
              AND NOT (n.nspname='public' AND c.relname='alembic_version')
              AND NOT EXISTS (
                SELECT 1
                FROM pg_depend AS d
                JOIN pg_extension AS e ON e.oid=d.refobjid
                WHERE d.classid='pg_class'::regclass
                  AND d.objid=c.oid
                  AND d.deptype='e'
              )
            """
        )
    ).all()
    schemas = connection.execute(
        text(
            """
            SELECT n.nspname, '', 'schema'
            FROM pg_namespace AS n
            WHERE n.nspname NOT IN ('public', 'information_schema')
              AND n.nspname NOT LIKE 'pg_%'
              AND NOT EXISTS (
                SELECT 1
                FROM pg_depend AS d
                JOIN pg_extension AS e ON e.oid=d.refobjid
                WHERE d.classid='pg_namespace'::regclass
                  AND d.objid=n.oid
                  AND d.deptype='e'
              )
            """
        )
    ).all()
    types = connection.execute(
        text(
            """
            SELECT n.nspname, t.typname, 'type'
            FROM pg_type AS t
            JOIN pg_namespace AS n ON n.oid=t.typnamespace
            WHERE n.nspname <> 'information_schema'
              AND n.nspname NOT LIKE 'pg_%'
              AND t.typtype IN ('d','e')
              AND NOT EXISTS (
                SELECT 1
                FROM pg_depend AS d
                JOIN pg_extension AS e ON e.oid=d.refobjid
                WHERE d.classid='pg_type'::regclass
                  AND d.objid=t.oid
                  AND d.deptype='e'
              )
            """
        )
    ).all()
    routines = connection.execute(
        text(
            """
            SELECT n.nspname, p.proname, 'routine'
            FROM pg_proc AS p
            JOIN pg_namespace AS n ON n.oid=p.pronamespace
            WHERE n.nspname <> 'information_schema'
              AND n.nspname NOT LIKE 'pg_%'
              AND NOT EXISTS (
                SELECT 1
                FROM pg_depend AS d
                JOIN pg_extension AS e ON e.oid=d.refobjid
                WHERE d.classid='pg_proc'::regclass
                  AND d.objid=p.oid
                  AND d.deptype='e'
              )
            """
        )
    ).all()
    extra_extensions = connection.execute(
        text(
            """
            SELECT 'public', e.extname, 'extension'
            FROM pg_extension AS e
            WHERE e.extname NOT IN ('plpgsql', 'postgis')
            """
        )
    ).all()
    namespace_objects = connection.execute(
        text(
            """
            SELECT n.nspname, object_name, object_kind
            FROM (
              SELECT oprnamespace AS namespace_oid, oprname AS object_name,
                     'operator' AS object_kind, 'pg_operator'::regclass AS class_oid,
                     oid AS object_oid
              FROM pg_operator
              UNION ALL
              SELECT collnamespace, collname, 'collation',
                     'pg_collation'::regclass, oid
              FROM pg_collation
              UNION ALL
              SELECT cfgnamespace, cfgname, 'text_search_config',
                     'pg_ts_config'::regclass, oid
              FROM pg_ts_config
              UNION ALL
              SELECT dictnamespace, dictname, 'text_search_dictionary',
                     'pg_ts_dict'::regclass, oid
              FROM pg_ts_dict
              UNION ALL
              SELECT connamespace, conname, 'conversion',
                     'pg_conversion'::regclass, oid
              FROM pg_conversion
            ) AS objects
            JOIN pg_namespace AS n ON n.oid=objects.namespace_oid
            WHERE n.nspname <> 'information_schema'
              AND n.nspname NOT LIKE 'pg_%'
              AND NOT EXISTS (
                SELECT 1
                FROM pg_depend AS d
                JOIN pg_extension AS e ON e.oid=d.refobjid
                WHERE d.classid=objects.class_oid
                  AND d.objid=objects.object_oid
                  AND d.deptype='e'
              )
            """
        )
    ).all()
    return {
        (str(schema), str(name), str(kind))
        for schema, name, kind in [
            *relations,
            *schemas,
            *types,
            *routines,
            *extra_extensions,
            *namespace_objects,
        ]
    }


def expected_table_objects(table_names: Iterable[str]) -> set[tuple[str, str, str]]:
    return {("public", table_name, "r") for table_name in table_names}
