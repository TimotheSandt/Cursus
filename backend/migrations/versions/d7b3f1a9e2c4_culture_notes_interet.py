"""culture : notes d'intérêt des questions (intéressant, moyen, pas intéressant)

Revision ID: d7b3f1a9e2c4
Revises: c5e2a8f4d1b7
Create Date: 2026-12-20 04:50:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d7b3f1a9e2c4"
down_revision: Union[str, Sequence[str], None] = "c5e2a8f4d1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "trivia_ratings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("rating", sa.String(length=20), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["question_id"], ["trivia_questions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "question_id"),
    )
    op.create_index(
        op.f("ix_trivia_ratings_question_id"), "trivia_ratings", ["question_id"], unique=False
    )
    op.create_index(op.f("ix_trivia_ratings_user_id"), "trivia_ratings", ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_trivia_ratings_user_id"), table_name="trivia_ratings")
    op.drop_index(op.f("ix_trivia_ratings_question_id"), table_name="trivia_ratings")
    op.drop_table("trivia_ratings")
