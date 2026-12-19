"""cartes de mémorisation (M10) : cartes d'un cours et répétition espacée par compte

Revision ID: c6d2e8a4f190
Revises: a3f9d2c61e47
Create Date: 2026-12-19 05:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c6d2e8a4f190'
down_revision: Union[str, Sequence[str], None] = 'a3f9d2c61e47'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'flashcards',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('course_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('lesson_id', sa.Integer(), nullable=True),
        sa.Column('front', sa.Text(), nullable=False),
        sa.Column('back', sa.Text(), nullable=False),
        sa.Column('hint', sa.Text(), server_default='', nullable=False),
        sa.Column('notion', sa.String(length=200), nullable=True),
        sa.Column('origin', sa.String(length=10), server_default='ai', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_flashcards_course_id'), 'flashcards', ['course_id'], unique=False)
    op.create_index(op.f('ix_flashcards_user_id'), 'flashcards', ['user_id'], unique=False)
    op.create_table(
        'flashcard_states',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('card_id', sa.Integer(), nullable=False),
        sa.Column('interval', sa.Float(), nullable=False),
        sa.Column('ease', sa.Float(), nullable=False),
        sa.Column('reps', sa.Integer(), nullable=False),
        sa.Column('lapses', sa.Integer(), nullable=False),
        sa.Column('due_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['card_id'], ['flashcards.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'card_id'),
    )
    op.create_index(
        op.f('ix_flashcard_states_card_id'), 'flashcard_states', ['card_id'], unique=False
    )
    op.create_index(
        op.f('ix_flashcard_states_due_at'), 'flashcard_states', ['due_at'], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_flashcard_states_due_at'), table_name='flashcard_states')
    op.drop_index(op.f('ix_flashcard_states_card_id'), table_name='flashcard_states')
    op.drop_table('flashcard_states')
    op.drop_index(op.f('ix_flashcards_user_id'), table_name='flashcards')
    op.drop_index(op.f('ix_flashcards_course_id'), table_name='flashcards')
    op.drop_table('flashcards')
