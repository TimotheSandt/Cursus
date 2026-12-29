"""cours à plusieurs auteurs

Revision ID: d7e4a1b9c3f6
Revises: c5b2e8d4a1f7
Create Date: 2026-12-29 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7e4a1b9c3f6'
down_revision: Union[str, Sequence[str], None] = 'c5b2e8d4a1f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'course_authors',
        sa.Column('course_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('accepted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('course_id', 'user_id'),
    )
    op.create_index(op.f('ix_course_authors_user_id'), 'course_authors', ['user_id'])
    op.add_column('lessons', sa.Column('written_by_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'lessons_written_by_id_fkey', 'lessons', 'users', ['written_by_id'], ['id'],
        ondelete='SET NULL',
    )
    op.add_column('coach_sessions', sa.Column('ai_payer_id', sa.Integer(), nullable=True))
    op.create_foreign_key(
        'coach_sessions_ai_payer_id_fkey', 'coach_sessions', 'users', ['ai_payer_id'], ['id'],
        ondelete='SET NULL',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('coach_sessions_ai_payer_id_fkey', 'coach_sessions', type_='foreignkey')
    op.drop_column('coach_sessions', 'ai_payer_id')
    op.drop_constraint('lessons_written_by_id_fkey', 'lessons', type_='foreignkey')
    op.drop_column('lessons', 'written_by_id')
    op.drop_index(op.f('ix_course_authors_user_id'), table_name='course_authors')
    op.drop_table('course_authors')
