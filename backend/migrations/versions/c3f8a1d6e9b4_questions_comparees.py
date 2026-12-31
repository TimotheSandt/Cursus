"""questions de culture générale déjà comparées au reste de la banque

Revision ID: c3f8a1d6e9b4
Revises: a9c4e7b2d5f8
Create Date: 2026-12-31 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f8a1d6e9b4'
down_revision: Union[str, Sequence[str], None] = 'a9c4e7b2d5f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'trivia_questions',
        sa.Column('compared', sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('trivia_questions', 'compared')
