"""option de l'espace admin : autoriser les mots de passe faibles

Revision ID: c8e2a6f4d1b9
Revises: b5e9d1c7a3f4
Create Date: 2026-12-30 00:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c8e2a6f4d1b9'
down_revision: Union[str, Sequence[str], None] = 'b5e9d1c7a3f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'instance_settings',
        sa.Column(
            'allow_weak_passwords', sa.Boolean(), server_default=sa.false(), nullable=False
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('instance_settings', 'allow_weak_passwords')
