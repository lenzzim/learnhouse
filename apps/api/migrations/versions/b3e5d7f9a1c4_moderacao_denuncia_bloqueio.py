"""Denunciar e bloquear: fila de moderação, ocultação automática, filtro de
termos e contato publicado (requisito das lojas para conteúdo gerado por
usuário: Apple 1.2 e política de UGC do Google Play)

- ``moderation_case``: um item sob moderação (post, comentário ou perfil),
  com a situação na fila e a última decisão (quem e quando);
- ``community_report``: denúncias, uma por pessoa por item
  (``uq_community_report_reporter_target``);
- ``moderation_action``: histórico das decisões;
- ``user_block``: bloqueio silencioso entre duas pessoas da org;
- ``moderation_state`` em ``discussion``, ``discussioncomment`` e
  ``community_profile`` (NULL = visível; ocultar nunca apaga);
- ``community_org_settings``: ``moderation_contact_email`` (vazio por
  padrão: o e-mail vem só do painel), ``report_auto_hide_threshold``
  (padrão 3; 0 desliga), ``moderation_filter_terms`` (lista JSON) e
  ``moderators_usergroup_id`` (grupo de moderadores; vazio = só admins
  moderam, N53);
- ``moderation_case.evidence``: cópia do conteúdo nos casos graves (A7 da
  N53). O autor do item (``target_user_id``) é ``SET NULL``: apagar a conta
  não apaga o caso.

Idempotente (o que o ``create_all`` já criou é pulado). O downgrade remove
tudo o que esta migração cria; posts, comentários e perfis continuam lá
(o que estava oculto volta a aparecer, já que o campo deixa de existir).

Revision ID: b3e5d7f9a1c4
Revises: a7c9e1f3b5d2
Create Date: 2026-12-11

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'b3e5d7f9a1c4'
down_revision: Union[str, None] = 'a7c9e1f3b5d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_STATE_TABLES = ('discussion', 'discussioncomment', 'community_profile')

_SETTINGS_COLUMNS = (
    ('moderation_contact_email', lambda: sa.Column(
        'moderation_contact_email', sa.String(254), nullable=False, server_default='')),
    ('report_auto_hide_threshold', lambda: sa.Column(
        'report_auto_hide_threshold', sa.Integer(), nullable=False, server_default='3')),
    ('moderation_filter_terms', lambda: sa.Column(
        'moderation_filter_terms', sa.JSON(), nullable=False, server_default='[]')),
)

_NEW_TABLES = ('moderation_action', 'community_report', 'user_block', 'moderation_case')

_FK_MODERATORS = 'fk_community_org_settings_moderators_usergroup'


def _columns(inspector, table):
    return {c['name'] for c in inspector.get_columns(table)}


def _indexes(inspector, table):
    return {i['name'] for i in inspector.get_indexes(table)}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if 'moderation_case' not in tables:
        op.create_table(
            'moderation_case',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('case_uuid', sa.String(), nullable=False, server_default=''),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('target_type', sa.String(12), nullable=False),
            sa.Column('target_id', sa.Integer(), nullable=False),
            sa.Column('target_user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='SET NULL'), nullable=True),
            sa.Column('status', sa.String(12), nullable=False, server_default='open'),
            sa.Column('flagged_by_filter', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('filter_term', sa.String(100), nullable=False, server_default=''),
            sa.Column('auto_hidden', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('decision', sa.String(12), nullable=True),
            sa.Column('decided_by', sa.Integer(), sa.ForeignKey('user.id', ondelete='SET NULL'), nullable=True),
            sa.Column('decided_at', sa.String(40), nullable=True),
            sa.Column('evidence', sa.JSON(), nullable=True),
            sa.Column('creation_date', sa.String(), nullable=False, server_default=''),
            sa.Column('update_date', sa.String(), nullable=False, server_default=''),
            sa.UniqueConstraint('target_type', 'target_id', name='uq_moderation_case_target'),
        )
    inspector = sa.inspect(bind)
    if 'evidence' not in _columns(inspector, 'moderation_case'):
        op.add_column('moderation_case', sa.Column('evidence', sa.JSON(), nullable=True))
    idx = _indexes(inspector, 'moderation_case')
    if 'ix_moderation_case_org_status' not in idx:
        op.create_index('ix_moderation_case_org_status', 'moderation_case', ['org_id', 'status'])
    if 'ix_moderation_case_case_uuid' not in idx:
        op.create_index('ix_moderation_case_case_uuid', 'moderation_case', ['case_uuid'])

    if 'community_report' not in tables:
        op.create_table(
            'community_report',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('report_uuid', sa.String(), nullable=False, server_default=''),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('case_id', sa.Integer(), sa.ForeignKey('moderation_case.id', ondelete='CASCADE'), nullable=False),
            sa.Column('reporter_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('target_type', sa.String(12), nullable=False),
            sa.Column('target_id', sa.Integer(), nullable=False),
            sa.Column('reason', sa.String(20), nullable=False),
            sa.Column('details', sa.String(500), nullable=False, server_default=''),
            sa.Column('status', sa.String(12), nullable=False, server_default='open'),
            sa.Column('creation_date', sa.String(), nullable=False, server_default=''),
            sa.UniqueConstraint('reporter_id', 'target_type', 'target_id', name='uq_community_report_reporter_target'),
        )
    inspector = sa.inspect(bind)
    idx = _indexes(inspector, 'community_report')
    if 'ix_community_report_case' not in idx:
        op.create_index('ix_community_report_case', 'community_report', ['case_id', 'status'])
    if 'ix_community_report_report_uuid' not in idx:
        op.create_index('ix_community_report_report_uuid', 'community_report', ['report_uuid'])

    if 'moderation_action' not in tables:
        op.create_table(
            'moderation_action',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('case_id', sa.Integer(), sa.ForeignKey('moderation_case.id', ondelete='CASCADE'), nullable=False),
            sa.Column('actor_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='SET NULL'), nullable=True),
            sa.Column('action', sa.String(12), nullable=False),
            sa.Column('creation_date', sa.String(), nullable=False, server_default=''),
        )
    inspector = sa.inspect(bind)
    if 'ix_moderation_action_case' not in _indexes(inspector, 'moderation_action'):
        op.create_index('ix_moderation_action_case', 'moderation_action', ['case_id'])

    if 'user_block' not in tables:
        op.create_table(
            'user_block',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('blocker_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('blocked_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('org_id', sa.Integer(), sa.ForeignKey('organization.id', ondelete='CASCADE'), nullable=False),
            sa.Column('creation_date', sa.String(), nullable=False, server_default=''),
            sa.UniqueConstraint('blocker_id', 'blocked_id', 'org_id', name='uq_user_block'),
        )
    inspector = sa.inspect(bind)
    if 'ix_user_block_blocked' not in _indexes(inspector, 'user_block'):
        op.create_index('ix_user_block_blocked', 'user_block', ['blocked_id', 'org_id'])

    for table in _STATE_TABLES:
        if table in tables and 'moderation_state' not in _columns(inspector, table):
            op.add_column(table, sa.Column('moderation_state', sa.String(20), nullable=True))

    if 'community_org_settings' in tables:
        cols = _columns(inspector, 'community_org_settings')
        for name, factory in _SETTINGS_COLUMNS:
            if name not in cols:
                op.add_column('community_org_settings', factory())
        if 'moderators_usergroup_id' not in cols:
            op.add_column(
                'community_org_settings', sa.Column('moderators_usergroup_id', sa.Integer(), nullable=True)
            )
            # SQLite (testes) não altera constraint fora do modo batch.
            if bind.dialect.name != 'sqlite':
                op.create_foreign_key(
                    _FK_MODERATORS, 'community_org_settings', 'usergroup',
                    ['moderators_usergroup_id'], ['id'], ondelete='SET NULL',
                )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if 'community_org_settings' in tables:
        cols = _columns(inspector, 'community_org_settings')
        if _FK_MODERATORS in {fk.get('name') for fk in inspector.get_foreign_keys('community_org_settings')}:
            op.drop_constraint(_FK_MODERATORS, 'community_org_settings', type_='foreignkey')
        if 'moderators_usergroup_id' in cols:
            op.drop_column('community_org_settings', 'moderators_usergroup_id')
        for name, _factory in reversed(_SETTINGS_COLUMNS):
            if name in cols:
                op.drop_column('community_org_settings', name)

    for table in _STATE_TABLES:
        if table in tables and 'moderation_state' in _columns(inspector, table):
            op.drop_column(table, 'moderation_state')

    for table in _NEW_TABLES:
        if table in tables:
            op.drop_table(table)
