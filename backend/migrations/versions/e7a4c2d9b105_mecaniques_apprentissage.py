"""mécaniques d'apprentissage : XP, badges, carnet d'erreurs, notions des leçons

Revision ID: e7a4c2d9b105
Revises: d5e8a1f3b207
Create Date: 2026-12-18 07:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7a4c2d9b105'
down_revision: Union[str, Sequence[str], None] = 'd5e8a1f3b207'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('lessons', sa.Column('notions', sa.JSON(), nullable=True))
    op.create_table(
        'learner_settings',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('daily_goal', sa.Integer(), server_default='50', nullable=False),
        sa.Column('timezone', sa.String(length=64), server_default='Europe/Paris', nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id'),
    )
    op.create_table(
        'xp_events',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('day', sa.String(length=10), nullable=False),
        sa.Column('amount', sa.Integer(), nullable=False),
        sa.Column('reason', sa.String(length=20), nullable=False),
        sa.Column('lesson_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_xp_events_user_id'), 'xp_events', ['user_id'], unique=False)
    op.create_index(op.f('ix_xp_events_day'), 'xp_events', ['day'], unique=False)
    op.create_table(
        'user_badges',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=40), nullable=False),
        sa.Column('earned_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('user_id', 'code'),
    )
    op.create_table(
        'mistakes',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('lesson_id', sa.Integer(), nullable=False),
        sa.Column('block_key', sa.String(length=10), nullable=False),
        sa.Column('block', sa.JSON(), nullable=False),
        sa.Column('given', sa.Text(), server_default='', nullable=False),
        sa.Column('status', sa.String(length=10), server_default='open', nullable=False),
        sa.Column('streak', sa.Integer(), server_default='0', nullable=False),
        sa.Column('times_wrong', sa.Integer(), server_default='1', nullable=False),
        sa.Column('due', sa.String(length=10), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('reviewed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['lesson_id'], ['lessons.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'lesson_id', 'block_key'),
    )
    op.create_index(op.f('ix_mistakes_user_id'), 'mistakes', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_mistakes_user_id'), table_name='mistakes')
    op.drop_table('mistakes')
    op.drop_table('user_badges')
    op.drop_index(op.f('ix_xp_events_day'), table_name='xp_events')
    op.drop_index(op.f('ix_xp_events_user_id'), table_name='xp_events')
    op.drop_table('xp_events')
    op.drop_table('learner_settings')
    op.drop_column('lessons', 'notions')
