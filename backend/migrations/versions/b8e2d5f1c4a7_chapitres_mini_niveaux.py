"""chapitres : mini-niveau (bases, coeur, approfondi) ou partie « aller plus loin »

Revision ID: b8e2d5f1c4a7
Revises: a4f9c1e7d3b2
Create Date: 2026-12-19 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8e2d5f1c4a7'
down_revision: Union[str, Sequence[str], None] = 'a4f9c1e7d3b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('course_levels', sa.Column('part', sa.String(length=12), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('course_levels', 'part')
