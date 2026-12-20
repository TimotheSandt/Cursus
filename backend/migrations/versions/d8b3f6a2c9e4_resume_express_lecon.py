"""résumé express devenu leçon condensée : les validations par résumé d'avant sont gardées

Revision ID: d8b3f6a2c9e4
Revises: c5e2a8f4d1b7
Create Date: 2026-12-20 04:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8b3f6a2c9e4"
down_revision: Union[str, Sequence[str], None] = "c5e2a8f4d1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "lesson_progress",
        sa.Column("validates_level", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    # Un résumé express réussi (70 %) validait son niveau : cet acquis reste.
    op.execute(
        """
        UPDATE lesson_progress SET validates_level = TRUE
        WHERE score_total > 0 AND score_correct >= 0.7 * score_total
        AND lesson_id IN (SELECT id FROM lessons WHERE kind = 'recap')
        """
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("lesson_progress", "validates_level")
