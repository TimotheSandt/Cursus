"""copie d'un cours partagé : grands et petits chapitres d'origine (le repartage envoie les
chapitres ajoutés)

Revision ID: d9b3e5a1c7f2
Revises: c6e1a3f8d2b4
Create Date: 2026-12-21 08:20:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d9b3e5a1c7f2"
down_revision: Union[str, Sequence[str], None] = "c6e1a3f8d2b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("course_levels", sa.Column("copied_from_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "course_levels_copied_from_id_fkey", "course_levels", "course_levels",
        ["copied_from_id"], ["id"], ondelete="SET NULL",
    )
    op.add_column("modules", sa.Column("copied_from_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "modules_copied_from_id_fkey", "modules", "modules", ["copied_from_id"], ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("modules_copied_from_id_fkey", "modules", type_="foreignkey")
    op.drop_column("modules", "copied_from_id")
    op.drop_constraint("course_levels_copied_from_id_fkey", "course_levels", type_="foreignkey")
    op.drop_column("course_levels", "copied_from_id")
