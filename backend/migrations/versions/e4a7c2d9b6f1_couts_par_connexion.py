"""coûts par connexion : une connexion renommée garde ses coûts (ai_usage.connection_id)

Revision ID: e4a7c2d9b6f1
Revises: b8e2c6f4a1d9
Create Date: 2026-12-21 18:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e4a7c2d9b6f1"
down_revision: Union[str, Sequence[str], None] = "b8e2c6f4a1d9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Connexions du même compte et du même type que l'appel.
_SAME = "c.user_id = ai_usage.user_id AND c.kind = ai_usage.provider_kind"
# … dont le nom choisi est celui enregistré avec l'appel.
_NAMED = _SAME + " AND c.label <> '' AND c.label = ai_usage.connection"


def _attach(match: str) -> None:
    """Relie les appels sans connexion à la seule connexion qui correspond à `match`."""
    op.execute(
        f"UPDATE ai_usage SET connection_id = "
        f"(SELECT MIN(c.id) FROM ai_connections c WHERE {match}) "
        f"WHERE connection_id IS NULL "
        f"AND (SELECT COUNT(*) FROM ai_connections c WHERE {match}) = 1"
    )


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("ai_usage", sa.Column("connection_id", sa.Integer(), nullable=True))
    # Appels passés : d'abord par nom (connexion nommée encore présente sous ce nom), puis
    # quand le compte n'a qu'une connexion de ce type (cas d'une connexion déjà renommée,
    # ou sans nom). Les autres restent regroupés par nom, comme avant.
    _attach(_NAMED)
    _attach(_SAME)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("ai_usage", "connection_id")
