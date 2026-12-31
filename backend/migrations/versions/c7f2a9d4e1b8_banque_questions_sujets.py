"""banque de questions : questions reprises pour un autre sujet

Revision ID: c7f2a9d4e1b8
Revises: d3a7c1e9f5b2
Create Date: 2026-12-30 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c7f2a9d4e1b8'
down_revision: Union[str, Sequence[str], None] = 'd3a7c1e9f5b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'trivia_question_subjects',
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('subject_key', sa.String(length=120), nullable=False),
        sa.Column('subject', sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['trivia_questions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('question_id', 'subject_key'),
    )
    op.create_index(
        op.f('ix_trivia_question_subjects_subject_key'), 'trivia_question_subjects', ['subject_key']
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f('ix_trivia_question_subjects_subject_key'), table_name='trivia_question_subjects'
    )
    op.drop_table('trivia_question_subjects')
