"""révision d'examen : modules « détails », ordre levé par compte (course_unlocks)

Revision ID: b3e7a9d2f5c1
Revises: a3f9c7e1d5b8
Create Date: 2026-12-20 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b3e7a9d2f5c1"
down_revision: Union[str, Sequence[str], None] = "a3f9c7e1d5b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "modules",
        sa.Column("detail", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "course_unlocks",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "course_id"),
    )
    op.create_index(
        op.f("ix_course_unlocks_course_id"), "course_unlocks", ["course_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_course_unlocks_course_id"), table_name="course_unlocks")
    op.drop_table("course_unlocks")
    op.drop_column("modules", "detail")
