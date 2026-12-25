"""niveaux : chemins d'un parcours qui se sépare après le tronc commun

Revision ID: c4d9e7a1b6f2
Revises: a3f6d1c8e2b5
Create Date: 2026-12-25 22:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d9e7a1b6f2'
down_revision: Union[str, Sequence[str], None] = 'a3f6d1c8e2b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('course_levels', sa.Column('path', sa.JSON(), nullable=False, server_default='[]'))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('course_levels', 'path')
