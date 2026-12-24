"""Passagem do dia: ``daily_passage_post.motivo`` de 40 para 120 caracteres

Os motivos de falha do publicador passam de 40 caracteres (o do aceite dos
termos, por exemplo) e o Postgres recusaria a gravação.

Revision ID: b7d9f1a3c5e8
Revises: a8d0f2b4c6e9
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7d9f1a3c5e8'
down_revision: Union[str, None] = 'a8d0f2b4c6e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _alterar(de: int, para: int) -> None:
    # batch: o SQLite não altera tipo de coluna; no Postgres sai ALTER TABLE normal.
    with op.batch_alter_table('daily_passage_post') as batch:
        batch.alter_column('motivo', existing_type=sa.String(de), type_=sa.String(para), existing_nullable=True)


def upgrade() -> None:
    _alterar(40, 120)


def downgrade() -> None:
    # Postgres recusa encurtar com texto maior na coluna: apara antes.
    op.execute('UPDATE daily_passage_post SET motivo = substr(motivo, 1, 40)')
    _alterar(120, 40)
