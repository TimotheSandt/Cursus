"""révision avec l'assistant : phase, plan de révision, fiche et course contre la montre

Revision ID: d2f6a8c4e1b7
Revises: c8d4e2a7b9f3
Create Date: 2026-12-21 05:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d2f6a8c4e1b7"
down_revision: Union[str, Sequence[str], None] = "c8d4e2a7b9f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Les séances d'avant n'avaient pas de diagnostic : elles sont en révision.
    op.add_column(
        "coach_sessions",
        sa.Column("phase", sa.String(length=12), server_default="revision", nullable=False),
    )
    op.add_column("coach_sessions", sa.Column("plan", sa.JSON(), nullable=True))
    op.add_column("coach_sessions", sa.Column("sheet", sa.Text(), nullable=True))
    op.add_column("coach_sessions", sa.Column("race", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("coach_sessions", "race")
    op.drop_column("coach_sessions", "sheet")
    op.drop_column("coach_sessions", "plan")
    op.drop_column("coach_sessions", "phase")
