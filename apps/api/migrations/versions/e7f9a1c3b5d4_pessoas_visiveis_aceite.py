"""Pessoas visíveis por padrão: aceite e mês de nascimento (N55, etapa 1)

- ``community_profile_consent``: aceite (versionado) da pessoa por organização,
  único por (user_id, org_id), com revogação opcional.
- ``user.birth_month``: ``AAAA-MM`` (String(7)), nulo; base da checagem de
  maioridade.

Idempotente: se o ``create_all`` já criou a tabela ou a coluna, só o que
falta é criado. O downgrade remove a tabela e a coluna.

Revision ID: e7f9a1c3b5d4
Revises: d5e7f9a1b3c6
Create Date: 2026-12-14

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'e7f9a1c3b5d4'
down_revision: Union[str, None] = 'd5e7f9a1b3c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TABLE = 'community_profile_consent'


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _TABLE not in set(inspector.get_table_names()):
        op.create_table(
            _TABLE,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('version', sa.Integer(), nullable=False),
            sa.Column('accepted_at', sa.String(40), nullable=False, server_default=''),
            sa.Column('revoked_at', sa.String(40), nullable=True),
            sa.UniqueConstraint('user_id', 'org_id', name='uq_community_profile_consent_user_org'),
        )
    user_cols = {c['name'] for c in sa.inspect(bind).get_columns('user')}
    if 'birth_month' not in user_cols:
        op.add_column('user', sa.Column('birth_month', sa.String(7), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _TABLE in set(inspector.get_table_names()):
        op.drop_table(_TABLE)
    user_cols = {c['name'] for c in sa.inspect(bind).get_columns('user')}
    if 'birth_month' in user_cols:
        with op.batch_alter_table('user') as batch:
            batch.drop_column('birth_month')
