"""accord pour apparaître dans le classement de tout le site

Revision ID: d4a8c1f6e9b2
Revises: b2f7d4a9c6e3
Create Date: 2026-12-29 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4a8c1f6e9b2'
down_revision: Union[str, Sequence[str], None] = 'b2f7d4a9c6e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'users',
        sa.Column('public_ranking', sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('users', 'public_ranking')
