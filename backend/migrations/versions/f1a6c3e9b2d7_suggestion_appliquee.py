"""suggestion acceptée : mise à jour de la leçon (état, ce qui a changé)

Revision ID: f1a6c3e9b2d7
Revises: e7c2a9d4f1b8
Create Date: 2026-12-26 03:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1a6c3e9b2d7'
down_revision: Union[str, Sequence[str], None] = 'e7c2a9d4f1b8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('suggestions', sa.Column('apply_status', sa.String(length=10), nullable=True))
    op.add_column('suggestions', sa.Column('apply_note', sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('suggestions', 'apply_note')
    op.drop_column('suggestions', 'apply_status')
