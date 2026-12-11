"""database-backed user password verifiers

Revision ID: 0012_user_password_hash
Revises: 0011_cultivation_sampling
Create Date: 2026-09-12

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0012_user_password_hash"
down_revision: Union[str, Sequence[str], None] = "0011_cultivation_sampling"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REVISION_AUDIT = {
    "purpose": "support opt-in database-backed multi-account login with PBKDF2 verifiers",
    "tables_created": [],
    "columns_changed": ["users.password_hash"],
    "indexes": "none; login continues to use the existing unique users.username index",
    "constraints": "nullable verifier preserves existing accounts and controlled-auth deployments",
    "data_preconditions": ["no password backfill; accounts remain disabled until explicitly provisioned"],
    "upgrade_behavior": "adds one nullable password verifier column",
    "downgrade_behavior": "refuses to remove the column while any verifier is configured",
    "reversibility": "FULLY_REVERSIBLE_WHILE_NO_DATABASE_PASSWORDS_EXIST",
    "risk_level": "MEDIUM",
}


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(length=512), nullable=True))


def downgrade() -> None:
    configured = op.get_bind().execute(
        sa.text("SELECT COUNT(*) FROM users WHERE password_hash IS NOT NULL")
    ).scalar_one()
    if configured:
        raise RuntimeError(
            "0012_user_password_hash downgrade refused: clear database-backed password verifiers first"
        )
    op.drop_column("users", "password_hash")
