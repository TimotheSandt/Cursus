"""révision menée par l'assistant : séances et tours (coach_sessions, coach_turns)

Revision ID: c8d4e2a7b9f3
Revises: b3e7a9d2f5c1
Create Date: 2026-12-20 18:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c8d4e2a7b9f3"
down_revision: Union[str, Sequence[str], None] = "b3e7a9d2f5c1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "coach_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("level_id", sa.Integer(), nullable=True),
        sa.Column("pace", sa.String(length=12), nullable=False),
        sa.Column("goal", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=10), server_default="active", nullable=False),
        sa.Column("covered", sa.JSON(), nullable=False),
        sa.Column("correct", sa.Integer(), server_default="0", nullable=False),
        sa.Column("answered", sa.Integer(), server_default="0", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["level_id"], ["course_levels.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_coach_sessions_user_id"), "coach_sessions", ["user_id"])
    op.create_index(op.f("ix_coach_sessions_course_id"), "coach_sessions", ["course_id"])
    op.create_table(
        "coach_turns",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("content", sa.Text(), server_default="", nullable=False),
        sa.Column("blocks", sa.JSON(), nullable=False),
        sa.Column("lesson_ids", sa.JSON(), nullable=False),
        sa.Column("suggestions", sa.JSON(), nullable=False),
        sa.Column("results", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["session_id"], ["coach_sessions.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_coach_turns_session_id"), "coach_turns", ["session_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_coach_turns_session_id"), table_name="coach_turns")
    op.drop_table("coach_turns")
    op.drop_index(op.f("ix_coach_sessions_course_id"), table_name="coach_sessions")
    op.drop_index(op.f("ix_coach_sessions_user_id"), table_name="coach_sessions")
    op.drop_table("coach_sessions")
