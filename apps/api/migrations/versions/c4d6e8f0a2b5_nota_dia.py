"""Dia da nota (página do dia do Caderno, design §6.9)

- ``note.created_day``: dia local (``America/Sao_Paulo``) em que a nota foi
  criada;
- ``note.day``: dia a que a nota pertence — ``tcd_date`` no Tempo com Deus;
  senão a propriedade ``data``/``date`` com data válida ``AAAA-MM-DD``; senão
  ``created_day``;
- índice ``ix_note_user_org_day`` para a página do dia e o calendário.

As notas existentes são preenchidas com uma cópia local da regra de
``src/services/notes/days.py`` (a migração não importa código do app).
Idempotente: colunas e índice já criados pelo ``create_all`` são pulados, e o
preenchimento só toca linhas ainda vazias.

Revision ID: c4d6e8f0a2b5
Revises: b3e5d7f9a1c4
Create Date: 2026-12-11

"""
import json
from datetime import date, datetime
from typing import Sequence, Union
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from alembic import op

revision: str = 'c4d6e8f0a2b5'
down_revision: Union[str, None] = 'b3e5d7f9a1c4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TZ = ZoneInfo('America/Sao_Paulo')
_INDEX = 'ix_note_user_org_day'


def _valid_iso_date(value):
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def _creation_day(created_at):
    try:
        created = datetime.fromisoformat(created_at)
    except (TypeError, ValueError):
        created = datetime.now(ZoneInfo('UTC'))
    if created.tzinfo is None:
        created = created.replace(tzinfo=ZoneInfo('UTC'))
    return created.astimezone(_TZ).date().isoformat()


def _property_day(properties):
    if isinstance(properties, str):
        try:
            properties = json.loads(properties)
        except ValueError:
            return None
    for item in properties or []:
        if isinstance(item, dict) and str(item.get('key', '')).strip().lower() in ('data', 'date'):
            found = _valid_iso_date(str(item.get('value', '')).strip())
            if found:
                return found
    return None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {c['name'] for c in inspector.get_columns('note')}
    for name in ('created_day', 'day'):
        if name not in columns:
            op.add_column('note', sa.Column(name, sa.String(10), nullable=False, server_default=''))
    if _INDEX not in {i['name'] for i in inspector.get_indexes('note')}:
        op.create_index(_INDEX, 'note', ['user_id', 'org_id', 'day'])

    rows = bind.execute(sa.text(
        "SELECT id, kind, tcd_date, properties, created_at, created_day FROM note "
        "WHERE created_day = '' OR day = ''"
    )).fetchall()
    for row in rows:
        created_day = row.created_day or _creation_day(row.created_at)
        if row.kind == 'tcd' and row.tcd_date:
            day = row.tcd_date
        else:
            day = _property_day(row.properties) or created_day
        bind.execute(
            sa.text("UPDATE note SET created_day = :c, day = :d WHERE id = :i"),
            {'c': created_day, 'd': day, 'i': row.id},
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _INDEX in {i['name'] for i in inspector.get_indexes('note')}:
        op.drop_index(_INDEX, table_name='note')
    columns = {c['name'] for c in inspector.get_columns('note')}
    for name in ('day', 'created_day'):
        if name in columns:
            op.drop_column('note', name)
