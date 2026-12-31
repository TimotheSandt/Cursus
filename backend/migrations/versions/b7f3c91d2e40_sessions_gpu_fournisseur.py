"""sessions GPU dans les fournisseurs, instances demandées par l'IA

Revision ID: b7f3c91d2e40
Revises: a52c8b8635b8
Create Date: 2026-12-20 06:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7f3c91d2e40"
down_revision: str | Sequence[str] | None = "a52c8b8635b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _add(table: str, column: sa.Column[object]) -> None:
    """Ajoute la colonne si elle manque : une base d'essai (staging) a pu la garder après un
    retour en arrière de alembic_version."""
    names = {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}
    if column.name not in names:
        op.add_column(table, column)


def upgrade() -> None:
    _add("ai_connections", sa.Column("options", sa.JSON(), nullable=True))
    _add("user_settings", sa.Column("gpu_flavors", sa.JSON(), nullable=True))
    _add(
        "user_settings",
        sa.Column("cloud_auto_approve", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    _add(
        "user_settings",
        sa.Column("cloud_auto_max_eur", sa.Float(), server_default="1.0", nullable=False),
    )
    _add("cloud_jobs", sa.Column("flavor", sa.String(length=40), nullable=True))
    _add(
        "cloud_jobs",
        sa.Column("origin", sa.String(length=20), server_default="admin", nullable=False),
    )
    _add("cloud_jobs", sa.Column("reason", sa.Text(), nullable=True))
    _add(
        "cloud_jobs",
        sa.Column("start_minutes", sa.Integer(), server_default="45", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("cloud_jobs", "start_minutes")
    op.drop_column("cloud_jobs", "reason")
    op.drop_column("cloud_jobs", "origin")
    op.drop_column("cloud_jobs", "flavor")
    op.drop_column("user_settings", "cloud_auto_max_eur")
    op.drop_column("user_settings", "cloud_auto_approve")
    op.drop_column("user_settings", "gpu_flavors")
    op.drop_column("ai_connections", "options")
