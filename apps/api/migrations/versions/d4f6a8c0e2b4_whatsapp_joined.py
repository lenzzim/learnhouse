"""WhatsApp: "Sim, entrei" no convite do Hoje

Coluna ``community_member_pref.whatsapp_joined`` (Boolean, padrão false):
quando a pessoa diz que entrou no grupo, o convite da tela Hoje some.

Idempotente: só adiciona a coluna se ela ainda não existir (o ``create_all``
pode ter criado antes). O downgrade remove a coluna.

Revision ID: d4f6a8c0e2b4
Revises: c3e5a7b9d1f2
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'd4f6a8c0e2b4'
down_revision: Union[str, None] = 'c3e5a7b9d1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABELA = 'community_member_pref'
_COLUNA = 'whatsapp_joined'


def _tem_coluna() -> bool:
    colunas = sa.inspect(op.get_bind()).get_columns(_TABELA)
    return any(c['name'] == _COLUNA for c in colunas)


def upgrade() -> None:
    if not _tem_coluna():
        op.add_column(
            _TABELA,
            sa.Column(_COLUNA, sa.Boolean(), nullable=False, server_default=sa.text('false')),
        )


def downgrade() -> None:
    if _tem_coluna():
        op.drop_column(_TABELA, _COLUNA)
