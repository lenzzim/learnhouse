"""Passagem do dia: configuração por org e registro do post diário

- ``community_org_settings``: ``passagem_community_id`` (espaço que recebe o
  post) e ``passagem_author_id`` (quem assina), ambos nulos = feature desligada;
- ``daily_passage_post``: um registro por organização e dia.

Idempotente: o que o ``create_all`` já tiver criado é pulado. O downgrade
remove tudo o que esta migração cria.

Revision ID: a8d0f2b4c6e9
Revises: d4f6a8c0e2b4
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'a8d0f2b4c6e9'
down_revision: Union[str, None] = 'd4f6a8c0e2b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_SETTINGS = 'community_org_settings'
_TABELA = 'daily_passage_post'
# (coluna, tabela referida)
_COLUNAS = (
    ('passagem_community_id', 'community'),
    ('passagem_author_id', 'user'),
)


def _colunas_existentes() -> set:
    return {c['name'] for c in sa.inspect(op.get_bind()).get_columns(_SETTINGS)}


def upgrade() -> None:
    existentes = _colunas_existentes()
    novas = [(coluna, alvo) for coluna, alvo in _COLUNAS if coluna not in existentes]
    if novas:
        # batch: o SQLite não aceita ADD CONSTRAINT; no Postgres sai ALTER TABLE normal.
        with op.batch_alter_table(_SETTINGS) as batch:
            for coluna, alvo in novas:
                batch.add_column(sa.Column(coluna, sa.Integer(), nullable=True))
                # Mesmo nome que o Postgres daria pelo ``create_all``.
                batch.create_foreign_key(
                    f'{_SETTINGS}_{coluna}_fkey', alvo, [coluna], ['id'], ondelete='SET NULL'
                )

    if not sa.inspect(op.get_bind()).has_table(_TABELA):
        op.create_table(
            _TABELA,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('dia', sa.Date(), nullable=False),
            sa.Column('ref', sa.String(40), nullable=False),
            sa.Column('pergunta', sa.Text(), nullable=False, server_default=''),
            sa.Column('discussion_id', sa.Integer(), sa.ForeignKey('discussion.id', ondelete='SET NULL'),
                      nullable=True),
            sa.Column('status', sa.String(12), nullable=False),
            sa.Column('motivo', sa.String(120), nullable=True),
            sa.Column('created_at', sa.String(), nullable=False, server_default=''),
            sa.UniqueConstraint('org_id', 'dia', name='uq_daily_passage_post_org_dia'),
        )


def downgrade() -> None:
    if sa.inspect(op.get_bind()).has_table(_TABELA):
        op.drop_table(_TABELA)

    existentes = _colunas_existentes()
    presentes = [coluna for coluna, _alvo in _COLUNAS if coluna in existentes]
    if presentes:
        # Remover a coluna leva a chave estrangeira junto (Postgres e batch).
        with op.batch_alter_table(_SETTINGS) as batch:
            for coluna in presentes:
                batch.drop_column(coluna)
