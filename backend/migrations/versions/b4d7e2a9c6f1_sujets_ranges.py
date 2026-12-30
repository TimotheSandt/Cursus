"""culture g : sujets rangés, déplacements annulables, contribution régulière

Revision ID: b4d7e2a9c6f1
Revises: a6e3c8f1d7b4
Create Date: 2026-12-30 03:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b4d7e2a9c6f1'
down_revision: Union[str, Sequence[str], None] = 'a6e3c8f1d7b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'trivia_subjects',
        sa.Column('key', sa.String(length=120), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('alias_of', sa.String(length=120), nullable=True),
        sa.Column('theme', sa.String(length=20), server_default='', nullable=False),
        sa.Column('parent_key', sa.String(length=120), nullable=True),
        sa.Column('personal', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('locked', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('key'),
    )
    op.create_index(op.f('ix_trivia_subjects_alias_of'), 'trivia_subjects', ['alias_of'])
    op.create_table(
        'trivia_subject_moves',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('key', sa.String(length=120), nullable=False),
        sa.Column('from_theme', sa.String(length=20), nullable=False),
        sa.Column('from_parent', sa.String(length=120), nullable=True),
        sa.Column('to_theme', sa.String(length=20), nullable=False),
        sa.Column('to_parent', sa.String(length=120), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_trivia_subject_moves_key'), 'trivia_subject_moves', ['key'])
    op.add_column(
        'user_settings',
        sa.Column('culture_contribute', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('user_settings', 'culture_contribute')
    op.drop_index(op.f('ix_trivia_subject_moves_key'), table_name='trivia_subject_moves')
    op.drop_table('trivia_subject_moves')
    op.drop_index(op.f('ix_trivia_subjects_alias_of'), table_name='trivia_subjects')
    op.drop_table('trivia_subjects')
