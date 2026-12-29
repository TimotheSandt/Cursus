"""écrire ses cours depuis l'app Claude : accès accordés à l'app

Revision ID: b5e9d1c7a3f4
Revises: d7e4a1b9c3f6
Create Date: 2026-12-29 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b5e9d1c7a3f4'
down_revision: Union[str, Sequence[str], None] = 'd7e4a1b9c3f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'claude_grants',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('client', sa.String(length=20), nullable=False),
        sa.Column('access_hash', sa.String(length=64), nullable=False),
        sa.Column('access_expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('refresh_hash', sa.String(length=64), nullable=False),
        sa.Column('refresh_expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('previous_refresh_hash', sa.String(length=64), nullable=True),
        sa.Column('refreshed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('access_hash'),
        sa.UniqueConstraint('refresh_hash'),
    )
    op.create_index(op.f('ix_claude_grants_user_id'), 'claude_grants', ['user_id'])
    op.create_index(
        op.f('ix_claude_grants_previous_refresh_hash'), 'claude_grants', ['previous_refresh_hash']
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_claude_grants_previous_refresh_hash'), table_name='claude_grants')
    op.drop_index(op.f('ix_claude_grants_user_id'), table_name='claude_grants')
    op.drop_table('claude_grants')
