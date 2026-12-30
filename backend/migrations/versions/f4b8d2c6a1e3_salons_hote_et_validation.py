"""salons : choix à valider, durée de la correction au choix de l'hôte

Revision ID: f4b8d2c6a1e3
Revises: b5e9d1c7a3f4
Create Date: 2026-12-30 01:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4b8d2c6a1e3'
down_revision: Union[str, Sequence[str], None] = 'b5e9d1c7a3f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'quiz_rooms', sa.Column('reveal_seconds', sa.Integer(), server_default='10', nullable=False)
    )
    op.add_column('quiz_room_players', sa.Column('pick', sa.Integer(), nullable=True))
    op.add_column(
        'quiz_room_players', sa.Column('picked_at', sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('quiz_room_players', 'picked_at')
    op.drop_column('quiz_room_players', 'pick')
    op.drop_column('quiz_rooms', 'reveal_seconds')
