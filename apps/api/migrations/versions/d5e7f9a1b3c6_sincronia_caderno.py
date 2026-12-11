"""Sincronização do Caderno offline (design §6.3)

- ``revision`` (sobe a cada gravação) e ``change_seq`` (posição no feed
  ``/notes/sync``) em ``note`` e ``note_collection``; ``note.editor_schema``
  (versão do conjunto de blocos do editor que gravou o conteúdo);
- ``note_tombstone``: nota ou coleção apagada de vez (guardada 90 dias);
- ``note_sync_counter``: último ``change_seq`` de cada pessoa e até onde as
  lápides já foram apagadas.

As linhas existentes recebem ``revision = 1`` (padrão da coluna) e números em
ordem por pessoa: primeiro as notas, depois as coleções, cada uma por ``id``.
Idempotente: tabela, coluna ou índice já criado pelo ``create_all`` é pulado,
e o preenchimento só toca linhas com ``change_seq = 0``.

Downgrade: apaga as colunas e as tabelas novas, perdendo revisões, cursores
e lápides (os aparelhos precisam ressincronizar do zero depois).

Revision ID: d5e7f9a1b3c6
Revises: c4d6e8f0a2b5
Create Date: 2026-12-11

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd5e7f9a1b3c6'
down_revision: Union[str, None] = 'c4d6e8f0a2b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NOTE_COLUMNS = (
    ('revision', sa.Integer(), '1'),
    ('change_seq', sa.BigInteger(), '0'),
    ('editor_schema', sa.Integer(), '1'),
)
_COLLECTION_COLUMNS = (
    ('revision', sa.Integer(), '1'),
    ('change_seq', sa.BigInteger(), '0'),
)
_INDEXES = (
    ('ix_note_user_seq', 'note'),
    ('ix_note_collection_user_seq', 'note_collection'),
)


def _backfill(bind) -> None:
    """Numera, por pessoa, as notas e depois as coleções ainda sem número.

    SQL portátil (Postgres em produção, SQLite no teste).
    """
    bind.execute(sa.text(
        "UPDATE note SET change_seq = ("
        "  SELECT COUNT(*) FROM note n2 WHERE n2.user_id = note.user_id AND n2.id <= note.id"
        ") WHERE change_seq = 0"
    ))
    bind.execute(sa.text(
        "UPDATE note_collection SET change_seq = ("
        "  SELECT COUNT(*) FROM note n WHERE n.user_id = note_collection.user_id"
        ") + ("
        "  SELECT COUNT(*) FROM note_collection c2"
        "  WHERE c2.user_id = note_collection.user_id AND c2.id <= note_collection.id"
        ") WHERE change_seq = 0"
    ))
    bind.execute(sa.text(
        "INSERT INTO note_sync_counter (user_id, last_seq, purged_through) "
        "SELECT t.uid, MAX(t.seq), 0 FROM ("
        "  SELECT user_id AS uid, change_seq AS seq FROM note"
        "  UNION ALL SELECT user_id AS uid, change_seq AS seq FROM note_collection"
        ") t WHERE t.uid NOT IN (SELECT user_id FROM note_sync_counter) GROUP BY t.uid"
    ))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    for table, cols in (('note', _NOTE_COLUMNS), ('note_collection', _COLLECTION_COLUMNS)):
        existing = {c['name'] for c in inspector.get_columns(table)}
        for name, type_, default in cols:
            if name not in existing:
                op.add_column(table, sa.Column(name, type_, nullable=False, server_default=default))

    if 'note_tombstone' not in tables:
        op.create_table(
            'note_tombstone',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('uuid', sa.String(64), nullable=False),
            sa.Column('kind', sa.String(12), nullable=False),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('change_seq', sa.BigInteger(), nullable=False, server_default='0'),
            sa.Column('deleted_at', sa.String(40), nullable=False, server_default=''),
        )
    if 'ix_note_tombstone_user_seq' not in {i['name'] for i in sa.inspect(bind).get_indexes('note_tombstone')}:
        op.create_index('ix_note_tombstone_user_seq', 'note_tombstone', ['user_id', 'change_seq'])

    if 'note_sync_counter' not in tables:
        op.create_table(
            'note_sync_counter',
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'),
                      primary_key=True, autoincrement=False),
            sa.Column('last_seq', sa.BigInteger(), nullable=False, server_default='0'),
            sa.Column('purged_through', sa.BigInteger(), nullable=False, server_default='0'),
        )

    for name, table in _INDEXES:
        if name not in {i['name'] for i in sa.inspect(bind).get_indexes(table)}:
            op.create_index(name, table, ['user_id', 'change_seq'])

    _backfill(bind)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    for name, table in _INDEXES:
        if name in {i['name'] for i in inspector.get_indexes(table)}:
            op.drop_index(name, table_name=table)
    for table in ('note_sync_counter', 'note_tombstone'):
        if table in tables:
            op.drop_table(table)
    for table, cols in (('note', _NOTE_COLUMNS), ('note_collection', _COLLECTION_COLUMNS)):
        existing = {c['name'] for c in sa.inspect(bind).get_columns(table)}
        for name, _type, _default in reversed(cols):
            if name in existing:
                op.drop_column(table, name)
