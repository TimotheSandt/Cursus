"""instances jetables de l'IA

Revision ID: a52c8b8635b8
Revises: c5e2a8f4d1b7
Create Date: 2026-12-20 05:47:42.305418

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a52c8b8635b8'
down_revision: Union[str, Sequence[str], None] = 'c5e2a8f4d1b7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema. Sans effet si la table existe déjà : une base d'essai (staging) a pu la
    garder après un retour en arrière de alembic_version."""
    if sa.inspect(op.get_bind()).has_table("cloud_jobs"):
        return
    op.create_table(
        'cloud_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('purpose', sa.String(length=40), nullable=False),
        sa.Column('script', sa.Text(), nullable=False),
        sa.Column('minutes', sa.Integer(), nullable=False),
        sa.Column('packages', sa.JSON(), nullable=False),
        sa.Column('instance_id', sa.String(length=64), nullable=True),
        sa.Column('eur_per_hour', sa.Float(), nullable=False),
        sa.Column('estimate_eur', sa.Float(), nullable=False),
        sa.Column('cost_eur', sa.Float(), nullable=True),
        sa.Column('result', sa.JSON(), nullable=True),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('active_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('model', sa.String(length=200), nullable=True),
        sa.Column('endpoint', sa.String(length=300), nullable=True),
        sa.Column('secret', sa.Text(), nullable=True),
        sa.Column('connection_id', sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_cloud_jobs_user_id'), 'cloud_jobs', ['user_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_cloud_jobs_user_id'), table_name='cloud_jobs')
    op.drop_table('cloud_jobs')
