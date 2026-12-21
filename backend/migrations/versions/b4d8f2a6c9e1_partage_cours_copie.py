"""partage d'un cours en chapitres par copie, accepté par le receveur ; mise à jour des
documents de la copie à chaque nouveau partage

Revision ID: b4d8f2a6c9e1
Revises: f7c1a9e3b5d2
Create Date: 2026-12-21 08:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b4d8f2a6c9e1"
down_revision: Union[str, Sequence[str], None] = "f7c1a9e3b5d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("courses", sa.Column("copied_from_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "courses_copied_from_id_fkey", "courses", "courses", ["copied_from_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_courses_copied_from_id"), "courses", ["copied_from_id"])
    op.add_column("courses", sa.Column("received_docs", sa.JSON(), nullable=True))
    op.add_column("documents", sa.Column("copied_from_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "documents_copied_from_id_fkey", "documents", "documents", ["copied_from_id"], ["id"],
        ondelete="SET NULL",
    )
    op.create_table(
        "course_offers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("via", sa.String(length=10), nullable=False),
        sa.Column("document_ids", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=10), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["course_id"], ["courses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_course_offers_course_id"), "course_offers", ["course_id"])
    op.create_index(op.f("ix_course_offers_user_id"), "course_offers", ["user_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_course_offers_user_id"), table_name="course_offers")
    op.drop_index(op.f("ix_course_offers_course_id"), table_name="course_offers")
    op.drop_table("course_offers")
    op.drop_constraint("documents_copied_from_id_fkey", "documents", type_="foreignkey")
    op.drop_column("documents", "copied_from_id")
    op.drop_column("courses", "received_docs")
    op.drop_index(op.f("ix_courses_copied_from_id"), table_name="courses")
    op.drop_constraint("courses_copied_from_id_fkey", "courses", type_="foreignkey")
    op.drop_column("courses", "copied_from_id")
