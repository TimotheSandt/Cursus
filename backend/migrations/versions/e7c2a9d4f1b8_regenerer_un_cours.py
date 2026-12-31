"""cours : régénération (ce qu'on garde, parties déjà faites) et modules très proches

Revision ID: e7c2a9d4f1b8
Revises: c4d9e7a1b6f2
Create Date: 2026-12-25 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7c2a9d4f1b8'
down_revision: Union[str, Sequence[str], None] = 'c4d9e7a1b6f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('courses', sa.Column('regeneration', sa.JSON(), nullable=True))
    op.add_column('modules', sa.Column('similar_to', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('modules', 'similar_to')
    op.drop_column('courses', 'regeneration')
