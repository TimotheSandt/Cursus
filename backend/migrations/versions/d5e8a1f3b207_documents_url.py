"""documents : adresse de la page web d'origine

Revision ID: d5e8a1f3b207
Revises: c3a91f0d7b21
Create Date: 2026-12-18 05:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5e8a1f3b207'
down_revision: Union[str, Sequence[str], None] = 'c3a91f0d7b21'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('documents', sa.Column('source_url', sa.String(length=2000), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('documents', 'source_url')
