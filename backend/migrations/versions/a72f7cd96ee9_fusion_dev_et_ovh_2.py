"""fusion dev et ovh 2

Revision ID: a72f7cd96ee9
Revises: 4851b5b3f3ee, a3f6d1c8e2b5
Create Date: 2026-12-22 07:13:27.988559

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a72f7cd96ee9'
down_revision: Union[str, Sequence[str], None] = ('4851b5b3f3ee', 'a3f6d1c8e2b5')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
