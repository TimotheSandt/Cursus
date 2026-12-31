"""questions en double : comparées, paires à décider, réglage et suppression

Revision ID: c3f8a1d6e9b4
Revises: a9c4e7b2d5f8
Create Date: 2026-12-31 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3f8a1d6e9b4'
down_revision: Union[str, Sequence[str], None] = 'a9c4e7b2d5f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'trivia_questions',
        sa.Column('compared', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        'trivia_questions',
        sa.Column('deleted', sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        'instance_settings',
        sa.Column('doubles_auto', sa.Integer(), server_default='90', nullable=False),
    )
    op.create_table(
        'trivia_twins',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('question_id', sa.Integer(), nullable=False),
        sa.Column('kept_id', sa.Integer(), nullable=False),
        sa.Column('identical', sa.Boolean(), nullable=False),
        sa.Column('confidence', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=10), nullable=False),
        sa.ForeignKeyConstraint(['question_id'], ['trivia_questions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['kept_id'], ['trivia_questions.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('question_id', 'kept_id'),
    )
    for column in ('question_id', 'kept_id', 'status'):
        op.create_index(op.f(f'ix_trivia_twins_{column}'), 'trivia_twins', [column])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('trivia_twins')
    op.drop_column('instance_settings', 'doubles_auto')
    op.drop_column('trivia_questions', 'deleted')
    op.drop_column('trivia_questions', 'compared')
