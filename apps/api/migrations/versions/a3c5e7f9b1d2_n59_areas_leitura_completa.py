"""N59: campos de apresentação da área e leitura completa pública do post

- ``community``: ``secao`` (String(20)), ``ordem`` (Integer), ``frase``
  (String(90)), ``icone`` (String(40)) e ``cor`` (String(20)), todos nulos.
- ``discussion.leitura_completa_publica``: Boolean, não nulo, padrão falso.

Idempotente: só cria a coluna que falta. Não preenche dados. O downgrade
remove as colunas.

Revision ID: a3c5e7f9b1d2
Revises: e7f9a1c3b5d4
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'a3c5e7f9b1d2'
down_revision: Union[str, None] = 'e7f9a1c3b5d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _colunas(bind, tabela: str) -> set:
    return {c['name'] for c in sa.inspect(bind).get_columns(tabela)}


def upgrade() -> None:
    bind = op.get_bind()
    existentes = _colunas(bind, 'community')
    novas = (
        ('secao', sa.String(20)),
        ('ordem', sa.Integer()),
        ('frase', sa.String(90)),
        ('icone', sa.String(40)),
        ('cor', sa.String(20)),
    )
    for nome, tipo in novas:
        if nome not in existentes:
            op.add_column('community', sa.Column(nome, tipo, nullable=True))
    if 'leitura_completa_publica' not in _colunas(bind, 'discussion'):
        op.add_column(
            'discussion',
            sa.Column('leitura_completa_publica', sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    bind = op.get_bind()
    existentes = _colunas(bind, 'community')
    for nome in ('secao', 'ordem', 'frase', 'icone', 'cor'):
        if nome in existentes:
            with op.batch_alter_table('community') as batch:
                batch.drop_column(nome)
    if 'leitura_completa_publica' in _colunas(bind, 'discussion'):
        with op.batch_alter_table('discussion') as batch:
            batch.drop_column('leitura_completa_publica')
