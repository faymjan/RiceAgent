"""Align fields default, uniqueness, and lookup index.

Revision ID: 0002_align_fields
Revises: 0001_legacy_pg7
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_align_fields"
down_revision: str | None = "0001_legacy_pg7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REVISION_AUDIT = {
    "purpose": "align the three low/medium-risk fields schema drifts",
    "tables_created": [],
    "columns_changed": ["fields.need_manual_review server default"],
    "indexes": ["ix_fields_field_code"],
    "constraints": ["uq_fields_farm_code"],
    "data_preconditions": ["no duplicate non-null (farm_id, field_code) groups"],
    "upgrade_behavior": "aborts on duplicates; does not update existing rows",
    "downgrade_behavior": "drops the new index/unique and restores legacy server default false",
    "reversibility": "SCHEMA_REVERSIBLE_DATA_PRESERVED",
    "risk_level": "MEDIUM",
}


def upgrade() -> None:
    connection = op.get_bind()
    duplicate = connection.execute(
        sa.text(
            """
            SELECT farm_id, field_code, count(*)
            FROM public.fields
            WHERE field_code IS NOT NULL
            GROUP BY farm_id, field_code
            HAVING count(*) > 1
            LIMIT 1
            """
        )
    ).first()
    if duplicate is not None:
        raise RuntimeError("DUPLICATE_UNIQUE_PRECONDITION_FAILURE: fields(farm_id, field_code)")

    op.alter_column("fields", "need_manual_review", schema="public", server_default=None)
    op.create_unique_constraint(
        "uq_fields_farm_code", "fields", ["farm_id", "field_code"], schema="public"
    )
    op.create_index("ix_fields_field_code", "fields", ["field_code"], schema="public")


def downgrade() -> None:
    op.drop_index("ix_fields_field_code", table_name="fields", schema="public")
    op.drop_constraint("uq_fields_farm_code", "fields", type_="unique", schema="public")
    op.alter_column(
        "fields",
        "need_manual_review",
        schema="public",
        server_default=sa.text("false"),
    )
