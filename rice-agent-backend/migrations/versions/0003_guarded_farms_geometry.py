"""Guarded farms.geom Point-to-MultiPolygon declaration alignment.

Revision ID: 0003_farms_geometry
Revises: 0002_align_fields

The real legacy database has one farm and zero non-null geom values.  No point
is converted, buffered, replaced, or fabricated.  Any non-null geometry makes
this revision fail before DDL and requires a business schema decision.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_farms_geometry"
down_revision: str | None = "0002_align_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REVISION_AUDIT = {
    "purpose": "align farms.geom typmod without inventing farm boundaries",
    "tables_created": [],
    "columns_changed": ["farms.geom Point(4326) -> MultiPolygon(4326)"],
    "indexes": [],
    "constraints": [],
    "data_preconditions": ["farms.geom non-null count must be zero", "SRID must be 4326"],
    "upgrade_behavior": "aborts before DDL if any Point payload exists",
    "downgrade_behavior": "aborts if any MultiPolygon payload exists after upgrade",
    "reversibility": "IRREVERSIBLE_WITH_GUARD",
    "risk_level": "HIGH",
}


def _assert_all_geometry_null(expected_type: str) -> None:
    connection = op.get_bind()
    metadata = connection.execute(
        sa.text(
            """
            SELECT type, srid
            FROM public.geometry_columns
            WHERE f_table_schema = 'public'
              AND f_table_name = 'farms'
              AND f_geometry_column = 'geom'
            """
        )
    ).one_or_none()
    if metadata is None or metadata[0].casefold() != expected_type.casefold() or int(metadata[1]) != 4326:
        raise RuntimeError("GEOMETRY_PRECONDITION_FAILURE: unexpected farms.geom type or SRID")
    non_null = connection.execute(sa.text("SELECT count(*) FROM public.farms WHERE geom IS NOT NULL")).scalar_one()
    if non_null:
        raise RuntimeError(
            "BUSINESS_SCHEMA_DECISION_REQUIRED: farms.geom contains non-null geometry; "
            "automatic spatial conversion is forbidden"
        )


def upgrade() -> None:
    _assert_all_geometry_null("POINT")
    op.execute(
        "ALTER TABLE public.farms ALTER COLUMN geom "
        "TYPE public.geometry(MultiPolygon,4326) "
        "USING geom::public.geometry(MultiPolygon,4326)"
    )


def downgrade() -> None:
    _assert_all_geometry_null("MULTIPOLYGON")
    op.execute(
        "ALTER TABLE public.farms ALTER COLUMN geom "
        "TYPE public.geometry(Point,4326) "
        "USING geom::public.geometry(Point,4326)"
    )
