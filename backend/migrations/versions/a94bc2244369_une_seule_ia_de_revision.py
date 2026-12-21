"""une seule IA pour la révision avec l'assistant (cours et révision d'examen)

Revision ID: a94bc2244369
Revises: e5b9c3d7a2f4
Create Date: 2026-12-21 06:21:33.571232

"""

from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "a94bc2244369"
down_revision: Union[str, Sequence[str], None] = "e5b9c3d7a2f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """L'IA « révision d'examen » (coach_exam) devient celle de la révision (coach) quand
    le compte n'en avait pas choisi ; sinon elle est retirée."""
    op.execute(
        "UPDATE ai_roles SET role = 'coach' WHERE role = 'coach_exam' AND user_id NOT IN "
        "(SELECT user_id FROM ai_roles WHERE role = 'coach')"
    )
    op.execute("DELETE FROM ai_roles WHERE role = 'coach_exam'")


def downgrade() -> None:
    """Rien à refaire : sans choix d'examen, la révision d'examen prend l'IA de la révision."""
