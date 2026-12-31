"""espace d'administration : blocage, suspension, signalements, journal, inscriptions

Revision ID: b5d1f8a3c7e9
Revises: d7e4a1b9c3f6
Create Date: 2026-12-29 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b5d1f8a3c7e9'
down_revision: Union[str, Sequence[str], None] = 'd7e4a1b9c3f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('sharing_blocked', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('users', sa.Column('suspended', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.add_column('users', sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('courses', sa.Column('removed_reason', sa.Text(), nullable=True))
    op.create_table(
        'password_resets',
        sa.Column('token_hash', sa.String(length=64), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('token_hash'),
    )
    op.create_index('ix_password_resets_user_id', 'password_resets', ['user_id'])
    op.create_table(
        'instance_settings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('registration_open', sa.Boolean(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'admin_actions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('text', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'course_reports',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('course_id', sa.Integer(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['course_id'], ['courses.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id', 'course_id'),
    )
    op.create_index('ix_course_reports_user_id', 'course_reports', ['user_id'])
    op.create_index('ix_course_reports_course_id', 'course_reports', ['course_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('course_reports')
    op.drop_table('admin_actions')
    op.drop_table('instance_settings')
    op.drop_table('password_resets')
    op.drop_column('courses', 'removed_reason')
    op.drop_column('users', 'last_seen_at')
    op.drop_column('users', 'suspended')
    op.drop_column('users', 'sharing_blocked')
