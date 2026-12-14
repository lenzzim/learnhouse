"""Pessoas visíveis: data do primeiro aceite (N55, etapa 2)

- ``community_profile_consent.first_accepted_at``: ``String(40)``, nula, mesmo
  formato de ``accepted_at``; preenchida só no primeiro aceite e nunca
  sobrescrita. Backfill: ``first_accepted_at = accepted_at`` onde
  ``accepted_at <> ''``.

Idempotente: se o ``create_all`` já criou a coluna, nada é recriado. O
downgrade remove a coluna.

Revision ID: f9a1c3e5b7d6
Revises: e7f9a1c3b5d4
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'f9a1c3e5b7d6'
down_revision: Union[str, None] = 'e7f9a1c3b5d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TABLE = 'community_profile_consent'
_COLUMN = 'first_accepted_at'


def _columns(bind) -> set:
    inspector = sa.inspect(bind)
    if _TABLE not in set(inspector.get_table_names()):
        return set()
    return {c['name'] for c in inspector.get_columns(_TABLE)}


def upgrade() -> None:
    bind = op.get_bind()
    if _COLUMN not in _columns(bind):
        op.add_column(_TABLE, sa.Column(_COLUMN, sa.String(40), nullable=True))
    op.execute(
        sa.text(
            f"UPDATE {_TABLE} SET {_COLUMN} = accepted_at "
            f"WHERE {_COLUMN} IS NULL AND accepted_at <> ''"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    if _COLUMN in _columns(bind):
        with op.batch_alter_table(_TABLE) as batch:
            batch.drop_column(_COLUMN)
