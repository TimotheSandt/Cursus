"""culture : autres cours proposés après une question

Revision ID: c4e8a2d6f9b1
Revises: d8b3f6a2c9e4
Create Date: 2026-12-20 04:40:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c4e8a2d6f9b1"
down_revision: Union[str, Sequence[str], None] = "d8b3f6a2c9e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "trivia_questions",
        sa.Column("more_topics", sa.JSON(), server_default="[]", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("trivia_questions", "more_topics")
