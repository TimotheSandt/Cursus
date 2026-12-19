"""culture générale : banque de questions, parties, réponses, niveaux, révisions

Revision ID: f2c8b5e1d3a9
Revises: c6d2e8a4f190
Create Date: 2026-12-19 05:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f2c8b5e1d3a9'
down_revision: Union[str, Sequence[str], None] = 'c6d2e8a4f190'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'trivia_questions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('theme', sa.String(length=20), nullable=False),
        sa.Column('subject', sa.String(length=120), server_default='', nullable=False),
        sa.Column('subject_key', sa.String(length=120), server_default='', nullable=False),
        sa.Column('difficulty', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('choices', sa.JSON(), nullable=False),
        sa.Column('correct_index', sa.Integer(), nullable=False),
        sa.Column('explanation', sa.Text(), nullable=False),
        sa.Column('topic', sa.String(length=120), server_default='', nullable=False),
        sa.Column('fingerprint', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=10), server_default='active', nullable=False),
        sa.Column('served', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_by', sa.Integer(), nullable=True),
        sa.Column('ai', sa.String(length=120), server_default='', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('fingerprint'),
    )
    op.create_index(op.f('ix_trivia_questions_theme'), 'trivia_questions', ['theme'], unique=False)
    op.create_index(
        op.f('ix_trivia_questions_subject_key'), 'trivia_questions', ['subject_key'], unique=False
    )
    op.create_table(
        'trivia_quizzes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('theme', sa.String(length=20), nullable=True),
        sa.Column('subject', sa.String(length=120), server_default='', nullable=False),
        sa.Column('day', sa.String(length=10), nullable=False),
        sa.Column('level', sa.Integer(), nullable=True),
        sa.Column('question_ids', sa.JSON(), nullable=False),
        sa.Column('correct', sa.Integer(), server_default='0', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_trivia_quizzes_user_id'), 'trivia_quizzes', ['user_id'], unique=False)
    op.create_index(op.f('ix_trivia_quizzes_day'), 'trivia_quizzes', ['day'], unique=False)
    op.create_table(
        'trivia_answers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('quiz_id', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('choice', sa.Integer(), nullable=False),
        sa.Column('correct', sa.Boolean(), nullable=False),
        sa.Column('first', sa.Boolean(), nullable=False),
        sa.Column('answered_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['trivia_questions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['quiz_id'], ['trivia_quizzes.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('quiz_id', 'question_id'),
    )
    op.create_index(op.f('ix_trivia_answers_user_id'), 'trivia_answers', ['user_id'], unique=False)
    op.create_index(
        op.f('ix_trivia_answers_question_id'), 'trivia_answers', ['question_id'], unique=False
    )
    op.create_table(
        'trivia_progress',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('theme', sa.String(length=20), nullable=False),
        sa.Column('level', sa.Integer(), server_default='1', nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'theme'),
    )
    op.create_table(
        'trivia_reviews',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=10), server_default='open', nullable=False),
        sa.Column('streak', sa.Integer(), server_default='0', nullable=False),
        sa.Column('due', sa.String(length=10), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['trivia_questions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'question_id'),
    )
    op.create_index(op.f('ix_trivia_reviews_user_id'), 'trivia_reviews', ['user_id'], unique=False)
    op.create_table(
        'trivia_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('reason', sa.Text(), server_default='', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['trivia_questions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'question_id'),
    )
    op.create_index(op.f('ix_trivia_reports_user_id'), 'trivia_reports', ['user_id'], unique=False)
    op.create_index(
        op.f('ix_trivia_reports_question_id'), 'trivia_reports', ['question_id'], unique=False
    )
    op.create_table(
        'trivia_daily',
        sa.Column('day', sa.String(length=10), nullable=False),
        sa.Column('question_ids', sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint('day'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('trivia_daily')
    op.drop_index(op.f('ix_trivia_reports_question_id'), table_name='trivia_reports')
    op.drop_index(op.f('ix_trivia_reports_user_id'), table_name='trivia_reports')
    op.drop_table('trivia_reports')
    op.drop_index(op.f('ix_trivia_reviews_user_id'), table_name='trivia_reviews')
    op.drop_table('trivia_reviews')
    op.drop_table('trivia_progress')
    op.drop_index(op.f('ix_trivia_answers_question_id'), table_name='trivia_answers')
    op.drop_index(op.f('ix_trivia_answers_user_id'), table_name='trivia_answers')
    op.drop_table('trivia_answers')
    op.drop_index(op.f('ix_trivia_quizzes_day'), table_name='trivia_quizzes')
    op.drop_index(op.f('ix_trivia_quizzes_user_id'), table_name='trivia_quizzes')
    op.drop_table('trivia_quizzes')
    op.drop_index(op.f('ix_trivia_questions_subject_key'), table_name='trivia_questions')
    op.drop_index(op.f('ix_trivia_questions_theme'), table_name='trivia_questions')
    op.drop_table('trivia_questions')
