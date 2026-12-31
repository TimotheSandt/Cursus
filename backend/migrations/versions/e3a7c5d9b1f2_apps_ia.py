"""connecteur ouvert aux autres apps d'IA : nom d'app plus long (adresse d'un site)

Revision ID: e3a7c5d9b1f2
Revises: d5a8c3f1e7b2
Create Date: 2026-12-30 07:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3a7c5d9b1f2'
down_revision: Union[str, Sequence[str], None] = 'd5a8c3f1e7b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('claude_grants') as batch:
        batch.alter_column('client', existing_type=sa.String(20), type_=sa.String(80))


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("UPDATE claude_grants SET client = substr(client, 1, 20)")
    with op.batch_alter_table('claude_grants') as batch:
        batch.alter_column('client', existing_type=sa.String(80), type_=sa.String(20))
