"""revue par niveau entier, génération par section ou niveau

Revision ID: e1f4b7c2a9d6
Revises: c5e2a8f4d1b7
Create Date: 2026-12-20 05:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e1f4b7c2a9d6"
down_revision: Union[str, Sequence[str], None] = "c5e2a8f4d1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "user_settings",
        sa.Column("review_scope", sa.String(length=10), server_default="niveau", nullable=False),
    )
    op.add_column(
        "user_settings",
        sa.Column("generation_unit", sa.String(length=10), server_default="lecon", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("user_settings", "generation_unit")
    op.drop_column("user_settings", "review_scope")
