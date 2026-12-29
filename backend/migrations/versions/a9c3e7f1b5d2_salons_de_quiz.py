"""salons de quiz entre amis, pseudo des comptes

Revision ID: a9c3e7f1b5d2
Revises: f1a6c3e9b2d7
Create Date: 2026-12-29 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9c3e7f1b5d2'
down_revision: Union[str, Sequence[str], None] = 'f1a6c3e9b2d7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('users', sa.Column('username', sa.String(length=20), nullable=True))
    op.add_column('users', sa.Column('username_key', sa.String(length=20), nullable=True))
    op.create_unique_constraint('users_username_key_key', 'users', ['username_key'])
    op.create_table(
        'quiz_rooms',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('code', sa.String(length=6), nullable=False),
        sa.Column('host_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=10), nullable=False),
        sa.Column('theme', sa.String(length=20), nullable=True),
        sa.Column('subject', sa.String(length=120), server_default='', nullable=False),
        sa.Column('seconds', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=10), server_default='lobby', nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('question_ids', sa.JSON(), server_default='[]', nullable=False),
        sa.Column('position', sa.Integer(), server_default='0', nullable=False),
        sa.Column('phase', sa.String(length=10), server_default='ready', nullable=False),
        sa.Column('phase_started_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('phase_ends_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['host_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('code'),
    )
    op.create_index(op.f('ix_quiz_rooms_host_id'), 'quiz_rooms', ['host_id'])
    op.create_index(op.f('ix_quiz_rooms_updated_at'), 'quiz_rooms', ['updated_at'])
    op.create_table(
        'quiz_room_players',
        sa.Column('room_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('quiz_id', sa.Integer(), nullable=True),
        sa.Column('score', sa.Integer(), server_default='0', nullable=False),
        sa.Column('last_points', sa.Integer(), server_default='0', nullable=False),
        sa.Column('xp', sa.Integer(), nullable=True),
        sa.Column('joined_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('seen_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['quiz_id'], ['trivia_quizzes.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['room_id'], ['quiz_rooms.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('room_id', 'user_id'),
    )
    op.create_index(op.f('ix_quiz_room_players_user_id'), 'quiz_room_players', ['user_id'])
    op.create_table(
        'quiz_room_invites',
        sa.Column('room_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('from_user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['from_user_id'], ['users.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['room_id'], ['quiz_rooms.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('room_id', 'user_id'),
    )
    op.create_index(op.f('ix_quiz_room_invites_user_id'), 'quiz_room_invites', ['user_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('quiz_room_invites')
    op.drop_table('quiz_room_players')
    op.drop_table('quiz_rooms')
    op.drop_constraint('users_username_key_key', 'users', type_='unique')
    op.drop_column('users', 'username_key')
    op.drop_column('users', 'username')
