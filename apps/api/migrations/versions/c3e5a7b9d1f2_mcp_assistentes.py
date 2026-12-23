"""MCP: assistentes conectados (N58, parte 2)

Tabelas: ``mcp_client``, ``mcp_auth_request``, ``mcp_connection``,
``mcp_auth_code``, ``mcp_token``, ``mcp_action`` e ``scheduled_post_image``.

Idempotente: cada tabela e índice só é criado se ainda não existir (o
``create_all`` pode ter criado antes). O downgrade remove as sete tabelas.

Revision ID: c3e5a7b9d1f2
Revises: b2d4f6a8c0e1
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'c3e5a7b9d1f2'
down_revision: Union[str, None] = 'b2d4f6a8c0e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Ordem de criação (dependências primeiro); o downgrade usa a ordem inversa.
_TABLES = (
    'mcp_client',
    'mcp_auth_request',
    'mcp_connection',
    'mcp_auth_code',
    'mcp_token',
    'mcp_action',
    'scheduled_post_image',
)


def _create(name: str) -> None:
    fk_conn = lambda: sa.ForeignKey('mcp_connection.id', ondelete='CASCADE')  # noqa: E731
    if name == 'mcp_client':
        op.create_table(
            name,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('client_id', sa.String(100), nullable=False, unique=True),
            sa.Column('client_info', sa.JSON(), nullable=False),
            sa.Column('created_at', sa.String(40), nullable=False, server_default=''),
        )
    elif name == 'mcp_auth_request':
        op.create_table(
            name,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('request_uuid', sa.String(64), nullable=False, unique=True),
            sa.Column('client_id', sa.String(100), nullable=False),
            sa.Column('params', sa.JSON(), nullable=False),
            sa.Column('expires_at', sa.String(40), nullable=False),
            sa.Column('used_at', sa.String(40), nullable=True),
        )
    elif name == 'mcp_connection':
        op.create_table(
            name,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('connection_uuid', sa.String(64), nullable=False, unique=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('client_id', sa.String(100), nullable=False),
            sa.Column('client_name', sa.String(120), nullable=False, server_default=''),
            sa.Column('redirect_host', sa.String(255), nullable=False, server_default=''),
            sa.Column('scopes', sa.JSON(), nullable=False),
            sa.Column('created_at', sa.String(40), nullable=False, server_default=''),
            sa.Column('last_used_at', sa.String(40), nullable=True),
            sa.Column('revoked_at', sa.String(40), nullable=True),
            sa.Column('revoked_reason', sa.String(20), nullable=True),
        )
    elif name == 'mcp_auth_code':
        op.create_table(
            name,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('code_hash', sa.String(64), nullable=False, unique=True),
            sa.Column('connection_id', sa.Integer(), fk_conn(), nullable=False),
            sa.Column('client_id', sa.String(100), nullable=False),
            sa.Column('redirect_uri', sa.Text(), nullable=False),
            sa.Column('redirect_uri_provided_explicitly', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('code_challenge', sa.String(200), nullable=False),
            sa.Column('scopes', sa.JSON(), nullable=False),
            sa.Column('resource', sa.Text(), nullable=True),
            sa.Column('expires_at', sa.String(40), nullable=False),
            sa.Column('used_at', sa.String(40), nullable=True),
        )
    elif name == 'mcp_token':
        op.create_table(
            name,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('token_hash', sa.String(64), nullable=False, unique=True),
            sa.Column('kind', sa.String(10), nullable=False),
            sa.Column('connection_id', sa.Integer(), fk_conn(), nullable=False),
            sa.Column('client_id', sa.String(100), nullable=False),
            sa.Column('scopes', sa.JSON(), nullable=False),
            sa.Column('resource', sa.Text(), nullable=True),
            sa.Column('expires_at', sa.String(40), nullable=False),
            sa.Column('revoked_at', sa.String(40), nullable=True),
        )
    elif name == 'mcp_action':
        op.create_table(
            name,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('connection_id', sa.Integer(), fk_conn(), nullable=False),
            sa.Column('user_id', sa.Integer(), nullable=False),
            sa.Column('org_id', sa.Integer(), nullable=False),
            sa.Column('action', sa.String(30), nullable=False),
            sa.Column('target_uuid', sa.String(64), nullable=True),
            sa.Column('created_at', sa.String(40), nullable=False, server_default=''),
        )
    elif name == 'scheduled_post_image':
        op.create_table(
            name,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column(
                'scheduled_post_id', sa.Integer(),
                sa.ForeignKey('scheduled_post.id', ondelete='CASCADE'), nullable=False,
            ),
            sa.Column('storage_key', sa.String(300), nullable=False),
            sa.Column('mime', sa.String(30), nullable=False),
            sa.Column('size', sa.Integer(), nullable=False),
            sa.Column('created_at', sa.String(40), nullable=False, server_default=''),
        )


def upgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    for name in _TABLES:
        if name not in existing:
            _create(name)
    indexes = {i['name'] for i in sa.inspect(bind).get_indexes('mcp_action')}
    if 'ix_mcp_action_user_action_created' not in indexes:
        op.create_index('ix_mcp_action_user_action_created', 'mcp_action', ['user_id', 'action', 'created_at'])


def downgrade() -> None:
    bind = op.get_bind()
    existing = set(sa.inspect(bind).get_table_names())
    for name in reversed(_TABLES):
        if name in existing:
            op.drop_table(name)
