"""fusion dev et ovh

Revision ID: 4851b5b3f3ee
Revises: b7f3c91d2e40, c8d4e2a7b9f3
Create Date: 2026-12-21 04:11:37.826436

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4851b5b3f3ee'
down_revision: Union[str, Sequence[str], None] = ('b7f3c91d2e40', 'c8d4e2a7b9f3')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
