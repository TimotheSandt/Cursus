"""cours : format « parcours » (niveaux) ou « cours » (chapitres)

Revision ID: a4f9c1e7d3b2
Revises: a4d1f7c2e9b3
Create Date: 2026-12-19 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4f9c1e7d3b2'
down_revision: Union[str, Sequence[str], None] = 'a4d1f7c2e9b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'courses',
        sa.Column('format', sa.String(length=10), server_default='parcours', nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('courses', 'format')
