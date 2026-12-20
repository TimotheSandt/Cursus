"""atelier : préparations approfondies d'exercices, réglage workshop_auto

Revision ID: d8f3b6a2c9e4
Revises: d8b3f6a2c9e4
Create Date: 2026-12-20 06:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8f3b6a2c9e4"
down_revision: Union[str, Sequence[str], None] = "d8b3f6a2c9e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "user_settings",
        sa.Column("workshop_auto", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "workshops",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lesson_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("block_index", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("estimate", sa.JSON(), nullable=False),
        sa.Column("steps", sa.JSON(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["lesson_id"], ["lessons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lesson_id", "block_index"),
    )
    op.create_index(op.f("ix_workshops_lesson_id"), "workshops", ["lesson_id"], unique=False)
    op.create_index(op.f("ix_workshops_user_id"), "workshops", ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_workshops_user_id"), table_name="workshops")
    op.drop_index(op.f("ix_workshops_lesson_id"), table_name="workshops")
    op.drop_table("workshops")
    op.drop_column("user_settings", "workshop_auto")
