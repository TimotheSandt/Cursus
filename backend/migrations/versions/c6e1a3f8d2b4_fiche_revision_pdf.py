"""fiche de révision mise en page pour le PDF (structure à cases)

Revision ID: c6e1a3f8d2b4
Revises: b4d8f2a6c9e1
Create Date: 2026-12-21 08:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c6e1a3f8d2b4"
down_revision: Union[str, Sequence[str], None] = "b4d8f2a6c9e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("coach_sessions", sa.Column("sheet_doc", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("coach_sessions", "sheet_doc")
