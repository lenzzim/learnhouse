"""Termos, privacidade e exclusão de conta (N60)

- ``terms_acceptance``: aceite por usuário, append-only.
- ``account_deletion_request``: pedido de exclusão de conta (pending/done/canceled).
- ``user.terms_legacy``: marca toda conta existente no deploy como "antiga".

Idempotente: se o ``create_all`` já criou tabela ou coluna, só o que falta é
criado. O downgrade remove as tabelas e a coluna.

Revision ID: f2b4d6e8a0c3
Revises: e7f9a1c3b5d4
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'f2b4d6e8a0c3'
down_revision: Union[str, None] = 'e7f9a1c3b5d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_ACCEPTANCE = 'terms_acceptance'
_DELETION = 'account_deletion_request'


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if _ACCEPTANCE not in tables:
        op.create_table(
            _ACCEPTANCE,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('terms_version', sa.Integer(), nullable=False),
            sa.Column('privacy_version', sa.Integer(), nullable=False),
            sa.Column('faith_consent', sa.Boolean(), nullable=False),
            sa.Column('accepted_at', sa.String(40), nullable=False, server_default=''),
        )
        op.create_index('ix_terms_acceptance_user_id', _ACCEPTANCE, ['user_id'])
    if _DELETION not in tables:
        op.create_table(
            _DELETION,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('request_uuid', sa.String(64), nullable=False),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('status', sa.String(16), nullable=False, server_default='pending'),
            sa.Column('requested_at', sa.String(40), nullable=False, server_default=''),
            sa.Column('canceled_at', sa.String(40), nullable=True),
            sa.Column('concluded_at', sa.String(40), nullable=True),
            sa.Column('concluded_by', sa.Integer(), sa.ForeignKey('user.id', ondelete='SET NULL'), nullable=True),
        )
        op.create_index('ix_account_deletion_request_request_uuid', _DELETION, ['request_uuid'], unique=True)
        op.create_index('ix_account_deletion_request_user_id', _DELETION, ['user_id'])
    user_cols = {c['name'] for c in sa.inspect(bind).get_columns('user')}
    if 'terms_legacy' not in user_cols:
        op.add_column(
            'user',
            sa.Column('terms_legacy', sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        # Toda conta existente no deploy é "antiga".
        op.execute('UPDATE "user" SET terms_legacy = true')


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    for name in (_DELETION, _ACCEPTANCE):
        if name in tables:
            op.drop_table(name)
    user_cols = {c['name'] for c in sa.inspect(bind).get_columns('user')}
    if 'terms_legacy' in user_cols:
        with op.batch_alter_table('user') as batch:
            batch.drop_column('terms_legacy')
