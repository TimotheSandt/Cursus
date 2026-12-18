"""cours : classement des sources par l'IA

Revision ID: e7b2c4d9f1a3
Revises: d5e8a1f3b207
Create Date: 2026-12-18 07:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7b2c4d9f1a3'
down_revision: Union[str, Sequence[str], None] = 'd5e8a1f3b207'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('courses', sa.Column('sources_ranking', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('courses', 'sources_ranking')
