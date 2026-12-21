"""exercice : chapitre détecté par l'IA ou choisi à la main

Revision ID: a3f6d1c8e2b5
Revises: e4a7c2d9b6f1
Create Date: 2026-12-21 19:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a3f6d1c8e2b5"
down_revision: Union[str, Sequence[str], None] = "e4a7c2d9b6f1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Les chapitres déjà choisis à la main le restent ; les exercices sans chapitre sont
    # rangés par l'IA à la prochaine occasion.
    op.add_column(
        "exercises",
        sa.Column("module_auto", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.execute("UPDATE exercises SET module_auto = false WHERE module_id IS NOT NULL")


def downgrade() -> None:
    op.drop_column("exercises", "module_auto")
