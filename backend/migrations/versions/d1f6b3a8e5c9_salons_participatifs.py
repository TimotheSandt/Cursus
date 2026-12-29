"""salons participatifs : IA des joueurs à tour de rôle

Revision ID: d1f6b3a8e5c9
Revises: c5b2e8d4a1f7
Create Date: 2026-12-29 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd1f6b3a8e5c9'
down_revision: Union[str, Sequence[str], None] = 'c5b2e8d4a1f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'quiz_rooms',
        sa.Column('shared_ai', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column('quiz_rooms', sa.Column('writer_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'quiz_rooms_writer_id_fkey', 'quiz_rooms', 'users', ['writer_id'], ['id'],
        ondelete='SET NULL',
    )
    # Dépense d'un accord, relue avant chaque appel et à chaque lecture d'un salon.
    op.create_index('ix_ai_usage_context', 'ai_usage', ['context_kind', 'context_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_ai_usage_context', table_name='ai_usage')
    op.drop_constraint('quiz_rooms_writer_id_fkey', 'quiz_rooms', type_='foreignkey')
    op.drop_column('quiz_rooms', 'writer_id')
    op.drop_column('quiz_rooms', 'shared_ai')
