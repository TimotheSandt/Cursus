"""difficulté choisie au lancement d'un quiz, difficulté et nombre de questions d'un salon

Revision ID: d5a8c3f1e7b2
Revises: b4d7e2a9c6f1
Create Date: 2026-12-30 06:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5a8c3f1e7b2'
down_revision: Union[str, Sequence[str], None] = 'b4d7e2a9c6f1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'trivia_quizzes',
        sa.Column('difficulty', sa.String(length=10), server_default='', nullable=False),
    )
    op.add_column(
        'trivia_quizzes', sa.Column('levels', sa.JSON(), server_default='[]', nullable=False)
    )
    op.add_column(
        'quiz_rooms',
        sa.Column('difficulty', sa.String(length=10), server_default='croissante', nullable=False),
    )
    op.add_column(
        'quiz_rooms', sa.Column('question_count', sa.Integer(), server_default='10', nullable=False)
    )
    op.add_column(
        'quiz_rooms', sa.Column('levels', sa.JSON(), server_default='[]', nullable=False)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('quiz_rooms', 'levels')
    op.drop_column('quiz_rooms', 'question_count')
    op.drop_column('quiz_rooms', 'difficulty')
    op.drop_column('trivia_quizzes', 'levels')
    op.drop_column('trivia_quizzes', 'difficulty')
