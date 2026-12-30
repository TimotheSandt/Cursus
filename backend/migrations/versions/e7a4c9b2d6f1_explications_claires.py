"""culture générale : passage mis en avant et explications à revérifier

La vérification juge maintenant aussi si l'explication est claire et désigne le passage qui
montre la réponse (CUL-17) : les questions déjà en banque repassent par elle, une fois, avant
d'être servies de nouveau.

Revision ID: e7a4c9b2d6f1
Revises: c7f2a9d4e1b8
Create Date: 2026-12-30 01:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7a4c9b2d6f1"
down_revision: str | Sequence[str] | None = "c7f2a9d4e1b8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "trivia_questions", sa.Column("highlight", sa.Text(), server_default="", nullable=False)
    )
    questions = sa.table("trivia_questions", sa.column("checked", sa.Boolean))
    op.execute(questions.update().values(checked=False))


def downgrade() -> None:
    op.drop_column("trivia_questions", "highlight")
