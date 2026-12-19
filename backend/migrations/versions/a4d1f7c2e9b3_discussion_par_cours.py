"""assistant : discussion séparée par cours

Revision ID: a4d1f7c2e9b3
Revises: e7b2c4d9f1a3
Create Date: 2026-12-19 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4d1f7c2e9b3'
down_revision: Union[str, Sequence[str], None] = 'e7b2c4d9f1a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('assistant_messages', sa.Column('course_id', sa.Integer(), nullable=True))
    op.create_index(
        op.f('ix_assistant_messages_course_id'), 'assistant_messages', ['course_id'], unique=False
    )
    op.create_foreign_key(
        'fk_assistant_messages_course_id_courses',
        'assistant_messages',
        'courses',
        ['course_id'],
        ['id'],
        ondelete='CASCADE',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(
        'fk_assistant_messages_course_id_courses', 'assistant_messages', type_='foreignkey'
    )
    op.drop_index(op.f('ix_assistant_messages_course_id'), table_name='assistant_messages')
    op.drop_column('assistant_messages', 'course_id')
