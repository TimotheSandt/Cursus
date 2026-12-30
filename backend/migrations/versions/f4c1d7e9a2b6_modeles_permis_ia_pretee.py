"""modèles permis ou interdits sur une IA prêtée

Revision ID: f4c1d7e9a2b6
Revises: b5e9d1c7a3f4
Create Date: 2026-12-30 01:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4c1d7e9a2b6'
down_revision: Union[str, Sequence[str], None] = 'b5e9d1c7a3f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('ai_shares', sa.Column('models_mode', sa.String(length=10), server_default='all', nullable=False))
    op.add_column('ai_shares', sa.Column('models', sa.JSON(), server_default='[]', nullable=False))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('ai_shares', 'models')
    op.drop_column('ai_shares', 'models_mode')
