"""birth_day: dia do nascimento (idade exata)

Coluna ``user.birth_day`` (SmallInteger, nula). Sem migração de dados: quem
só tem ``birth_month`` segue na regra do mês.

Idempotente: só adiciona se a coluna ainda não existir (o ``create_all``
pode ter criado antes).

Revision ID: f2a4c6e8b0d1
Revises: c3e5a7b9d1f2
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f2a4c6e8b0d1'
down_revision: Union[str, None] = 'c3e5a7b9d1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column() -> bool:
    insp = sa.inspect(op.get_bind())
    return 'birth_day' in {c['name'] for c in insp.get_columns('user')}


def upgrade() -> None:
    if not _has_column():
        op.add_column('user', sa.Column('birth_day', sa.SmallInteger(), nullable=True))


def downgrade() -> None:
    if _has_column():
        op.drop_column('user', 'birth_day')
