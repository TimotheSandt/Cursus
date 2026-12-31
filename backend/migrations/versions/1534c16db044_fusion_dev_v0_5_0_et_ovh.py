"""fusion dev v0.5.0 et ovh

Revision ID: 1534c16db044
Revises: a72f7cd96ee9, c3f8a1d6e9b4
Create Date: 2026-12-31 22:22:04.324938

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1534c16db044'
down_revision: Union[str, Sequence[str], None] = ('a72f7cd96ee9', 'c3f8a1d6e9b4')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
