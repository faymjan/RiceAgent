"""Versioned source confirmations; preserve superseded/revoked audit records."""
from alembic import op
import sqlalchemy as sa

revision = '0014_source_authority'
down_revision = '0013_algorithm_submissions'
branch_labels = None
depends_on = None


REVISION_AUDIT = {'purpose': 'Versioned source authority with preserved revocation history', 'tables_created': ['source_authorities'], 'columns_changed': [], 'indexes': 'org/kind/resource history lookup; unique active key', 'constraints': 'Primary version ID; unique active key; no FK to file-backed runtime identities', 'data_preconditions': ['Previous revision applied; no backfill or replay'], 'upgrade_behavior': 'Create empty governance table only', 'downgrade_behavior': 'Refuse when any audit row exists', 'reversibility': 'Empty tables only; otherwise forward fix or backup restore', 'risk_level': 'MEDIUM'}


def upgrade():
    op.create_table('source_authorities',
        sa.Column('version', sa.String(64), primary_key=True),
        *[sa.Column(k, sa.String(n), nullable=False) for k, n in [
            ('org_id',64), ('kind',32), ('resource_id',64), ('source_fingerprint',64),
            ('source_ref',256), ('source_version',128), ('confirmed_by',64), ('confirmer_role',60)]],
        sa.Column('active_key', sa.String(64), nullable=True),
        sa.Column('payload_json', sa.Text(), nullable=False),
        sa.Column('confirmed_at', sa.DateTime(), nullable=False),
        sa.Column('invalidated_at', sa.DateTime(), nullable=True),
        sa.Column('invalidation_reason', sa.String(256), nullable=True),
        sa.Column('invalidated_by', sa.String(64), nullable=True),
        sa.UniqueConstraint('active_key', name='uq_source_authority_active'))
    op.create_index('ix_source_authority_history', 'source_authorities', ['org_id','kind','resource_id'])


def downgrade():
    table = sa.table('source_authorities')
    if op.get_bind().execute(sa.select(sa.literal(1)).select_from(table).limit(1)).first():
        raise RuntimeError('Refusing downgrade: source authority audit must be preserved')
    op.drop_index('ix_source_authority_history', table_name='source_authorities')
    op.drop_table('source_authorities')
