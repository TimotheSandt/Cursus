"""cours : parties gardées lors d'une réorientation

Revision ID: a3f9d2c61e47
Revises: a4f9c1e7d3b2
Create Date: 2026-12-19 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3f9d2c61e47'
down_revision: Union[str, Sequence[str], None] = 'a4f9c1e7d3b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('courses', sa.Column('kept_modules', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('courses', 'kept_modules')
