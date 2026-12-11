"""cultivation effective sampling bindings

Revision ID: 0011_cultivation_sampling
Revises: 0010_variety_review
Create Date: 2026-09-08

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from migrations.revision_helpers import require_empty_tables


revision: str = "0011_cultivation_sampling"
down_revision: Union[str, Sequence[str], None] = "0010_variety_review"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REVISION_AUDIT = {
    "purpose": "persist explicit effective soil sample selection for cultivation by field and season",
    "tables_created": ["cultivation_sampling_bindings"],
    "columns_changed": [],
    "indexes": "scope and foreign-key lookup indexes",
    "constraints": "PK, org/farm/field/season/sample FKs, and unique field-season binding",
    "data_preconditions": ["no backfill; existing spatial matches are not promoted automatically"],
    "upgrade_behavior": "creates one empty additive binding table",
    "downgrade_behavior": "drops the table only while empty",
    "reversibility": "FULLY_REVERSIBLE_WHILE_EMPTY",
    "risk_level": "MEDIUM",
}


def upgrade() -> None:
    op.create_table(
        "cultivation_sampling_bindings",
        sa.Column("binding_id", sa.String(length=64), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=False),
        sa.Column("farm_id", sa.String(length=64), nullable=False),
        sa.Column("field_id", sa.String(length=64), nullable=False),
        sa.Column("season_id", sa.String(length=64), nullable=False),
        sa.Column("sampling_point_id", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["org_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["farm_id"], ["farms.id"]),
        sa.ForeignKeyConstraint(["field_id"], ["fields.id"]),
        sa.ForeignKeyConstraint(["season_id"], ["growing_seasons.id"]),
        sa.ForeignKeyConstraint(["sampling_point_id"], ["soil_sample_points.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("binding_id"),
        sa.UniqueConstraint("org_id", "field_id", "season_id", name="uq_cultivation_sampling_binding_scope"),
    )
    op.create_index(op.f("ix_cultivation_sampling_bindings_org_id"), "cultivation_sampling_bindings", ["org_id"], unique=False)
    op.create_index(op.f("ix_cultivation_sampling_bindings_farm_id"), "cultivation_sampling_bindings", ["farm_id"], unique=False)
    op.create_index(op.f("ix_cultivation_sampling_bindings_field_id"), "cultivation_sampling_bindings", ["field_id"], unique=False)
    op.create_index(op.f("ix_cultivation_sampling_bindings_season_id"), "cultivation_sampling_bindings", ["season_id"], unique=False)
    op.create_index(op.f("ix_cultivation_sampling_bindings_sampling_point_id"), "cultivation_sampling_bindings", ["sampling_point_id"], unique=False)
    op.create_index(op.f("ix_cultivation_sampling_bindings_created_by"), "cultivation_sampling_bindings", ["created_by"], unique=False)
    op.create_index(
        "ix_cultivation_sampling_binding_scope",
        "cultivation_sampling_bindings",
        ["org_id", "farm_id", "field_id", "season_id"],
        unique=False,
    )


def downgrade() -> None:
    require_empty_tables(
        op.get_bind(),
        ["cultivation_sampling_bindings"],
        revision=revision,
    )
    op.drop_index("ix_cultivation_sampling_binding_scope", table_name="cultivation_sampling_bindings")
    op.drop_index(op.f("ix_cultivation_sampling_bindings_created_by"), table_name="cultivation_sampling_bindings")
    op.drop_index(op.f("ix_cultivation_sampling_bindings_sampling_point_id"), table_name="cultivation_sampling_bindings")
    op.drop_index(op.f("ix_cultivation_sampling_bindings_season_id"), table_name="cultivation_sampling_bindings")
    op.drop_index(op.f("ix_cultivation_sampling_bindings_field_id"), table_name="cultivation_sampling_bindings")
    op.drop_index(op.f("ix_cultivation_sampling_bindings_farm_id"), table_name="cultivation_sampling_bindings")
    op.drop_index(op.f("ix_cultivation_sampling_bindings_org_id"), table_name="cultivation_sampling_bindings")
    op.drop_table("cultivation_sampling_bindings")
