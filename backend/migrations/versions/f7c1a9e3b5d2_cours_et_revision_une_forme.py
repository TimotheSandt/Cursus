"""une seule forme « cours » (la révision d'examen y est fondue), niveau choisi par l'IA

Revision ID: f7c1a9e3b5d2
Revises: e5b9c3d7a2f4
Create Date: 2026-12-21 07:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f7c1a9e3b5d2"
down_revision: Union[str, Sequence[str], None] = "e5b9c3d7a2f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "courses",
        sa.Column("level_auto", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # Une révision d'examen avait son niveau choisi par l'IA : c'est maintenant un cours.
    op.execute("UPDATE courses SET format = 'cours', level_auto = true WHERE format = 'revision'")


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE courses SET format = 'revision' WHERE format = 'cours' AND level_auto")
    op.drop_column("courses", "level_auto")
