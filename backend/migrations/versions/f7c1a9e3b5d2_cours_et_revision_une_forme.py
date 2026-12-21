"""une seule forme « cours » (la révision d'examen y est fondue), niveau choisi par l'IA,
révision d'un petit chapitre avec l'assistant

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
    op.add_column("coach_sessions", sa.Column("module_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "coach_sessions_module_id_fkey",
        "coach_sessions",
        "modules",
        ["module_id"],
        ["id"],
        ondelete="CASCADE",
    )
    # Point de départ du cours (une séance « point ») et niveau actuel ; plus de course contre
    # la montre (retirée à la demande de Timothe).
    op.add_column(
        "coach_sessions",
        sa.Column("kind", sa.String(length=10), server_default="seance", nullable=False),
    )
    op.add_column("coach_sessions", sa.Column("assessment", sa.Text(), nullable=True))
    op.add_column("coach_sessions", sa.Column("level_now", sa.Text(), nullable=True))
    op.drop_column("coach_sessions", "race")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column("coach_sessions", sa.Column("race", sa.JSON(), nullable=True))
    op.drop_column("coach_sessions", "level_now")
    op.drop_column("coach_sessions", "assessment")
    op.drop_column("coach_sessions", "kind")
    op.drop_constraint("coach_sessions_module_id_fkey", "coach_sessions", type_="foreignkey")
    op.drop_column("coach_sessions", "module_id")
    op.execute("UPDATE courses SET format = 'revision' WHERE format = 'cours' AND level_auto")
    op.drop_column("courses", "level_auto")
