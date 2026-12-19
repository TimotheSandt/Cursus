"""culture : questions vérifiées (réponse confirmée par l'IA)

Revision ID: a7d3e9c1b5f2
Revises: 65dc4a7edd81
Create Date: 2026-12-19 23:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a7d3e9c1b5f2"
down_revision: Union[str, Sequence[str], None] = "65dc4a7edd81"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Les questions déjà en banque ne sont pas vérifiées : elles le seront avant d'être servies.
    op.add_column(
        "trivia_questions",
        sa.Column("checked", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("trivia_questions", "checked")
