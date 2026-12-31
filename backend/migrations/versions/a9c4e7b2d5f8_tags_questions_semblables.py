"""tags des questions de culture générale, et questions qui font deviner la même chose

Revision ID: a9c4e7b2d5f8
Revises: f1b6d9a4c8e3
Create Date: 2026-12-31 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9c4e7b2d5f8'
down_revision: Union[str, Sequence[str], None] = 'f1b6d9a4c8e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'trivia_questions', sa.Column('tags', sa.JSON(), server_default='[]', nullable=False)
    )
    op.add_column(
        'trivia_questions',
        sa.Column('fact', sa.String(length=32), server_default='', nullable=False),
    )
    op.create_index(op.f('ix_trivia_questions_fact'), 'trivia_questions', ['fact'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_trivia_questions_fact'), table_name='trivia_questions')
    op.drop_column('trivia_questions', 'fact')
    op.drop_column('trivia_questions', 'tags')
