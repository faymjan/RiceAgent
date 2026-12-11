"""Durable submission reservations. No production backfill or task replay."""
from alembic import op
import sqlalchemy as sa

revision = '0013_algorithm_submissions'
down_revision = '0012_user_password_hash'
branch_labels = None
depends_on = None

REVISION_AUDIT = {'purpose': 'Durable idempotency reservations and execution outcomes', 'tables_created': ['algorithm_submissions'], 'columns_changed': [], 'indexes': 'Three unique constraints supply lookup indexes', 'constraints': 'Primary reservation ID; org/user request, idempotency and unresolved fingerprint uniqueness', 'data_preconditions': ['Previous revision applied; no backfill or replay'], 'upgrade_behavior': 'Create empty governance table only', 'downgrade_behavior': 'Refuse when any audit row exists', 'reversibility': 'Empty tables only; otherwise forward fix or backup restore', 'risk_level': 'MEDIUM'}


def upgrade():
    op.create_table('algorithm_submissions',
        sa.Column('reservation_id', sa.String(64), primary_key=True),
        sa.Column('unresolved_fingerprint', sa.String(64), nullable=True),
        *[sa.Column(k, sa.String(n), nullable=False) for k, n in [
            ('org_id',64),('user_id',64),('request_id',128),('idempotency_key',128),
            ('input_fingerprint',64),('tool',64),('mode',64),('state',40)]],
        *[sa.Column(k, sa.String(128), nullable=True) for k in ['previous_result_id','task_id','result_id']],
        sa.Column('envelope_json', sa.Text(), nullable=False),
        sa.Column('outcome_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.UniqueConstraint('org_id','user_id','idempotency_key',name='uq_submission_key'),
        sa.UniqueConstraint('org_id','user_id','request_id',name='uq_submission_request'),
        sa.UniqueConstraint('org_id','user_id','unresolved_fingerprint',name='uq_submission_unresolved'))

def downgrade():
    table = sa.table('algorithm_submissions')
    if op.get_bind().execute(sa.select(sa.literal(1)).select_from(table).limit(1)).first():
        raise RuntimeError('Refusing downgrade: submission audit records must be preserved')
    op.drop_table('algorithm_submissions')
