"""usage IA : compte dont c'était le tour dans un contenu à plusieurs

Revision ID: a6e1d9b3f7c2
Revises: f4b8d2c6a1e3
Create Date: 2026-12-30 02:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6e1d9b3f7c2'
down_revision: Union[str, Sequence[str], None] = 'f4b8d2c6a1e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('ai_usage', sa.Column('contributor_id', sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('ai_usage', 'contributor_id')
