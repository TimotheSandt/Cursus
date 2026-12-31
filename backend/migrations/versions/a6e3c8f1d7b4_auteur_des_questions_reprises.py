"""banque de questions : compte qui a rempli un sujet avec des questions reprises

Revision ID: a6e3c8f1d7b4
Revises: a6e1d9b3f7c2
Create Date: 2026-12-30 01:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a6e3c8f1d7b4'
down_revision: Union[str, Sequence[str], None] = 'a6e1d9b3f7c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = 'trivia_question_subjects'


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(TABLE, sa.Column('created_by', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'trivia_question_subjects_created_by_fkey', TABLE, 'users', ['created_by'], ['id'],
        ondelete='SET NULL',
    )
    op.create_index(op.f('ix_trivia_question_subjects_created_by'), TABLE, ['created_by'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_trivia_question_subjects_created_by'), table_name=TABLE)
    op.drop_constraint('trivia_question_subjects_created_by_fkey', TABLE, type_='foreignkey')
    op.drop_column(TABLE, 'created_by')
