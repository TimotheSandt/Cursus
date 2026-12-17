"""coûts IA : usage des jetons par appel, tarifs saisis par compte

Revision ID: c3a91f0d7b21
Revises: 83970ed0c543
Create Date: 2026-12-17 09:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3a91f0d7b21'
down_revision: Union[str, Sequence[str], None] = '83970ed0c543'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'ai_usage',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('provider_kind', sa.String(length=30), nullable=False),
        sa.Column('connection', sa.String(length=100), server_default='', nullable=False),
        sa.Column('model', sa.String(length=200), nullable=False),
        sa.Column('purpose', sa.String(length=30), server_default='other', nullable=False),
        sa.Column('course_id', sa.Integer(), nullable=True),
        sa.Column('course_title', sa.String(length=300), nullable=True),
        sa.Column('level_id', sa.Integer(), nullable=True),
        sa.Column('level_title', sa.String(length=300), nullable=True),
        sa.Column('level', sa.String(length=20), nullable=True),
        sa.Column('input_tokens', sa.Integer(), nullable=False),
        sa.Column('output_tokens', sa.Integer(), nullable=False),
        sa.Column('cost_usd', sa.Float(), nullable=True),
        sa.Column('cost_source', sa.String(length=10), server_default='none', nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ai_usage_user_id'), 'ai_usage', ['user_id'], unique=False)
    op.create_index(op.f('ix_ai_usage_created_at'), 'ai_usage', ['created_at'], unique=False)
    op.create_index(op.f('ix_ai_usage_course_id'), 'ai_usage', ['course_id'], unique=False)
    op.create_table(
        'ai_prices',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('model', sa.String(length=200), nullable=False),
        sa.Column('input_per_mtok', sa.Float(), nullable=False),
        sa.Column('output_per_mtok', sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'model'),
    )
    op.create_index(op.f('ix_ai_prices_user_id'), 'ai_prices', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_ai_prices_user_id'), table_name='ai_prices')
    op.drop_table('ai_prices')
    op.drop_index(op.f('ix_ai_usage_course_id'), table_name='ai_usage')
    op.drop_index(op.f('ix_ai_usage_created_at'), table_name='ai_usage')
    op.drop_index(op.f('ix_ai_usage_user_id'), table_name='ai_usage')
    op.drop_table('ai_usage')
