"""étapes vues (résumé express vu : l'examen du niveau s'ouvre)

Revision ID: c5e2a8f4d1b7
Revises: a7d3e9c1b5f2
Create Date: 2026-12-19 23:40:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c5e2a8f4d1b7"
down_revision: Union[str, Sequence[str], None] = "a7d3e9c1b5f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "lesson_views",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.Integer(), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "lesson_id"),
    )
    op.create_index(
        op.f("ix_lesson_views_lesson_id"), "lesson_views", ["lesson_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_lesson_views_lesson_id"), table_name="lesson_views")
    op.drop_table("lesson_views")
