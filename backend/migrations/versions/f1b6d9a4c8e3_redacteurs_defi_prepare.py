"""rédacteurs de quiz, défi du jour préparé la veille, questions écrites par un humain

Revision ID: f1b6d9a4c8e3
Revises: d5a8c3f1e7b2
Create Date: 2026-12-30 07:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1b6d9a4c8e3'
down_revision: Union[str, Sequence[str], None] = 'd5a8c3f1e7b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'users',
        sa.Column('quiz_editor', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    )
    op.add_column(
        'trivia_questions',
        sa.Column('human', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    )
    op.add_column(
        'trivia_daily', sa.Column('seen_by', sa.JSON(), server_default='[]', nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('trivia_daily', 'seen_by')
    op.drop_column('trivia_questions', 'human')
    op.drop_column('users', 'quiz_editor')
