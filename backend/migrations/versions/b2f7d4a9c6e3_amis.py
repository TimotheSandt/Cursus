"""amis : demandes et amitiés

Revision ID: b2f7d4a9c6e3
Revises: d1f6b3a8e5c9
Create Date: 2026-12-29 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2f7d4a9c6e3'
down_revision: Union[str, Sequence[str], None] = 'd1f6b3a8e5c9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'friendships',
        sa.Column('low_id', sa.Integer(), nullable=False),
        sa.Column('high_id', sa.Integer(), nullable=False),
        sa.Column('requester_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=10), server_default='pending', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('low_id < high_id', name='friendships_order'),
        sa.ForeignKeyConstraint(['low_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['high_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['requester_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('low_id', 'high_id'),
    )
    op.create_index(op.f('ix_friendships_high_id'), 'friendships', ['high_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('friendships')
