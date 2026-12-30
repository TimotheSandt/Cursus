"""connexion avec un service extérieur (Google, GitHub, Discord)

Revision ID: d3a7c1e9f5b2
Revises: c8e2a6f4d1b9
Create Date: 2026-12-30 01:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd3a7c1e9f5b2'
down_revision: Union[str, Sequence[str], None] = 'c8e2a6f4d1b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'login_providers',
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('client_id', sa.String(length=300), nullable=False),
        sa.Column('secret', sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint('kind'),
    )
    op.create_table(
        'login_identities',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('kind', sa.String(length=20), nullable=False),
        sa.Column('subject', sa.String(length=255), nullable=False),
        sa.Column('email', sa.String(length=320), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('kind', 'subject'),
        sa.UniqueConstraint('user_id', 'kind'),
    )
    op.alter_column('users', 'password_hash', existing_type=sa.String(length=300), nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    # Comptes sans mot de passe : une valeur qu'aucun mot de passe ne vérifie.
    op.execute("UPDATE users SET password_hash = '!' WHERE password_hash IS NULL")
    op.alter_column('users', 'password_hash', existing_type=sa.String(length=300), nullable=False)
    op.drop_table('login_identities')
    op.drop_table('login_providers')
