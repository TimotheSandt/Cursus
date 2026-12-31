"""partage d'une connexion d'IA avec un ami

Revision ID: c5b2e8d4a1f7
Revises: a9c3e7f1b5d2
Create Date: 2026-12-29 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c5b2e8d4a1f7'
down_revision: Union[str, Sequence[str], None] = 'a9c3e7f1b5d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'ai_shares',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('connection_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('limit_usd', sa.Float(), nullable=False),
        sa.Column('paused', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['connection_id'], ['ai_connections.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('connection_id', 'user_id'),
    )
    op.create_index(op.f('ix_ai_shares_user_id'), 'ai_shares', ['user_id'])
    op.create_table(
        'ai_grants',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('context_kind', sa.String(length=10), nullable=False),
        sa.Column('context_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('limit_usd', sa.Float(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('context_kind', 'context_id', 'user_id'),
    )
    op.create_index(op.f('ix_ai_grants_user_id'), 'ai_grants', ['user_id'])
    op.create_table(
        'ai_turns',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('context_kind', sa.String(length=10), nullable=False),
        sa.Column('context_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_ai_turns_context', 'ai_turns', ['context_kind', 'context_id'])
    op.create_index(op.f('ix_ai_turns_user_id'), 'ai_turns', ['user_id'])
    op.add_column('ai_usage', sa.Column('context_kind', sa.String(length=10), nullable=True))
    op.add_column('ai_usage', sa.Column('context_id', sa.Integer(), nullable=True))
    op.add_column('ai_usage', sa.Column('paid_by_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_ai_usage_paid_by_id'), 'ai_usage', ['paid_by_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_ai_usage_paid_by_id'), table_name='ai_usage')
    op.drop_column('ai_usage', 'paid_by_id')
    op.drop_column('ai_usage', 'context_id')
    op.drop_column('ai_usage', 'context_kind')
    op.drop_table('ai_turns')
    op.drop_table('ai_grants')
    op.drop_index(op.f('ix_ai_shares_user_id'), table_name='ai_shares')
    op.drop_table('ai_shares')
