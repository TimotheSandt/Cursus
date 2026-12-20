"""IA de secours classées

Revision ID: a3f9c7e1d5b8
Revises: e1f4b7c2a9d6
Create Date: 2026-12-20 07:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a3f9c7e1d5b8"
down_revision: Union[str, Sequence[str], None] = "e1f4b7c2a9d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "ai_fallbacks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("connection_id", sa.Integer(), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["connection_id"], ["ai_connections.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ai_fallbacks_connection_id"), "ai_fallbacks", ["connection_id"], unique=False
    )
    op.create_index(op.f("ix_ai_fallbacks_user_id"), "ai_fallbacks", ["user_id"], unique=False)
    op.add_column(
        "user_settings",
        sa.Column("fallback_enabled", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "user_settings",
        sa.Column("fallback_up", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("user_settings", "fallback_up")
    op.drop_column("user_settings", "fallback_enabled")
    op.drop_index(op.f("ix_ai_fallbacks_user_id"), table_name="ai_fallbacks")
    op.drop_index(op.f("ix_ai_fallbacks_connection_id"), table_name="ai_fallbacks")
    op.drop_table("ai_fallbacks")
