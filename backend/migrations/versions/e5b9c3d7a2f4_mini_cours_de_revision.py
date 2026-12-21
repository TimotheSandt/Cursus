"""mini cours de révision de l'assistant

Revision ID: e5b9c3d7a2f4
Revises: d2f6a8c4e1b7
Create Date: 2026-12-21 06:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e5b9c3d7a2f4"
down_revision: Union[str, Sequence[str], None] = "d2f6a8c4e1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("coach_sessions", sa.Column("mini", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("coach_sessions", "mini")
