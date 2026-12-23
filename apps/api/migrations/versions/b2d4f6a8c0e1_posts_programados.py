"""Posts programados e avisos (N58, parte 1)

- ``scheduled_post``: post ou aviso a publicar num espaço em horário futuro.
- ``community_notification.scheduled_post_id``: aponta para o programado
  (notificação de falha), FK com ``ON DELETE CASCADE``.

Idempotente: se o ``create_all`` já criou a tabela, o índice ou a coluna, só o
que falta é criado. O downgrade remove apenas o que esta migration adicionou.

Revision ID: b2d4f6a8c0e1
Revises: f9a1c3e5b7d6
Create Date: 2026-12-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'b2d4f6a8c0e1'
down_revision: Union[str, None] = 'f9a1c3e5b7d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_TABLE = 'scheduled_post'
_NOTIF = 'community_notification'
_COLUMN = 'scheduled_post_id'


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if _TABLE not in set(inspector.get_table_names()):
        op.create_table(
            _TABLE,
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('scheduled_uuid', sa.String(64), nullable=False),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('author_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('community_id', sa.Integer(), sa.ForeignKey('community.id', ondelete='CASCADE'), nullable=False),
            sa.Column('publish_at', sa.String(40), nullable=False),
            sa.Column('title', sa.String(300), nullable=False, server_default=''),
            sa.Column('content', sa.Text(), nullable=False, server_default=''),
            sa.Column('emoji', sa.String(50), nullable=True),
            sa.Column('label', sa.String(50), nullable=False, server_default=''),
            sa.Column('source', sa.String(10), nullable=False, server_default='texto'),
            sa.Column('note_id', sa.Integer(), sa.ForeignKey('note.id', ondelete='SET NULL'), nullable=True),
            sa.Column('is_aviso', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('status', sa.String(20), nullable=False, server_default='pendente'),
            sa.Column('discussion_id', sa.Integer(), sa.ForeignKey('discussion.id', ondelete='SET NULL'), nullable=True),
            sa.Column('failure_reason', sa.String(200), nullable=True),
            sa.Column('created_via', sa.String(10), nullable=False, server_default='app'),
            sa.Column('connection_id', sa.Integer(), nullable=True),
            sa.Column('created_at', sa.String(40), nullable=False, server_default=''),
            sa.Column('updated_at', sa.String(40), nullable=False, server_default=''),
        )
    indexes = {i['name'] for i in sa.inspect(bind).get_indexes(_TABLE)}
    if 'ix_scheduled_post_scheduled_uuid' not in indexes:
        op.create_index('ix_scheduled_post_scheduled_uuid', _TABLE, ['scheduled_uuid'], unique=True)
    if 'ix_scheduled_post_status_publish_at' not in indexes:
        op.create_index('ix_scheduled_post_status_publish_at', _TABLE, ['status', 'publish_at'])
    if 'ix_scheduled_post_author_org_status' not in indexes:
        op.create_index('ix_scheduled_post_author_org_status', _TABLE, ['author_id', 'org_id', 'status'])

    notif_cols = {c['name'] for c in sa.inspect(bind).get_columns(_NOTIF)}
    if _COLUMN not in notif_cols:
        with op.batch_alter_table(_NOTIF) as batch:
            batch.add_column(sa.Column(_COLUMN, sa.Integer(), nullable=True))
            batch.create_foreign_key(
                'fk_community_notification_scheduled_post', _TABLE, [_COLUMN], ['id'], ondelete='CASCADE'
            )


def downgrade() -> None:
    bind = op.get_bind()
    notif_cols = {c['name'] for c in sa.inspect(bind).get_columns(_NOTIF)}
    if _COLUMN in notif_cols:
        with op.batch_alter_table(_NOTIF) as batch:
            for fk in sa.inspect(bind).get_foreign_keys(_NOTIF):
                if _COLUMN in fk['constrained_columns'] and fk.get('name'):
                    batch.drop_constraint(fk['name'], type_='foreignkey')
            batch.drop_column(_COLUMN)
    if _TABLE in set(sa.inspect(bind).get_table_names()):
        op.drop_table(_TABLE)
