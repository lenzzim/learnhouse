"""Exclusão completa da conta (N60), guiada pelo metadata do SQLModel.

Cada coluna com chave estrangeira para ``user.id`` tem uma regra em
``DELETION_RULES``: ``delete`` apaga as linhas da pessoa; ``keep`` deixa a
linha, que passa a apontar para a linha ``user`` anonimizada. Um teste percorre
o metadata e falha quando surge uma coluna sem regra, para nenhuma tabela nova
escapar da exclusão.

A cascata é feita aqui, no código, do mesmo jeito que o Postgres faria com o
``ON DELETE`` de cada chave (os testes rodam em SQLite sem ``foreign_keys``).
A linha ``user`` não é apagada: é anonimizada por ``scrub_user_fields``.
"""

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import HTTPException
from sqlalchemy import Table, delete, select, update
from sqlmodel import SQLModel
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.legal import AccountDeletionRequest, DeletionRequestRead
from src.db.user_audit_events import UserAuditEventType
from src.db.users import User
from src.services.admin.admin import scrub_user_fields
from src.services.audit.audit import record_audit_event
from src.services.legal import versoes
from src.services.legal.pedidos import can_conclude

logger = logging.getLogger(__name__)

Action = Literal["delete", "keep"]

_SHARED = "Conteúdo compartilhado com outras pessoas; a autoria fica anônima pela anonimização da linha user."
_MODERATION = "Registro de moderação; denúncias de terceiros ficam, sem o nome da pessoa."
_PERSONAL = "Dado pessoal da conta."

DELETION_RULES: dict[str, tuple[Action, str]] = {
    # --- keep ---------------------------------------------------------------
    "board.created_by": ("keep", _SHARED),
    "playground.created_by": ("keep", _SHARED),
    "activity.last_modified_by_id": ("keep", _SHARED),
    "activityversion.created_by_id": ("keep", _SHARED),
    "resourceauthor.user_id": ("keep", _SHARED),
    "community_event.created_by": ("keep", _SHARED),
    "moderation_case.target_user_id": ("keep", _MODERATION),
    "moderation_case.decided_by": ("keep", _MODERATION),
    "moderation_action.actor_id": ("keep", _MODERATION),
    "webhook_endpoint.created_by_user_id": ("keep", "Configuração da organização, sem dado pessoal."),
    "userorganization.user_id": (
        "keep",
        "O vínculo anônimo fica, para o pedido continuar visível no painel da organização (igual a anonymize_user).",
    ),
    "account_deletion_request.user_id": ("keep", "Registro mínimo do pedido, prova de que a exclusão foi feita."),
    "account_deletion_request.concluded_by": ("keep", "Registro mínimo do pedido: quem concluiu."),
    # --- delete: comunidade ---------------------------------------------------
    "discussion.author_id": ("delete", "Posts da pessoa; as respostas de outras pessoas somem junto com o post."),
    "discussioncomment.author_id": ("delete", "Comentários da pessoa, inclusive em posts de outras pessoas."),
    "discussionreaction.user_id": ("delete", "Reações da pessoa."),
    "discussionvote.user_id": ("delete", "Votos da pessoa."),
    "discussioncommentreaction.user_id": ("delete", "Reações da pessoa em comentários."),
    "discussioncommentvote.user_id": ("delete", "Votos da pessoa em comentários."),
    "saved_discussion.user_id": ("delete", "Posts que a pessoa salvou."),
    "community_notification.user_id": ("delete", "Notificações recebidas pela pessoa."),
    "community_notification.actor_id": ("delete", "Notificações que citam a pessoa como autora da ação."),
    "community_report.reporter_id": ("delete", "Denúncias feitas pela pessoa; o caso de moderação continua."),
    "community_profile.user_id": ("delete", "Perfil de comunidade (bio, visibilidade)."),
    "community_profile_consent.user_id": ("delete", "Aceite de Pessoas visíveis (N55)."),
    "scheduled_post.author_id": ("delete", "Posts programados da pessoa (N58); os pendentes não chegam a sair."),
    "mcp_connection.user_id": ("delete", "Assistentes conectados pela pessoa (MCP, N58); os tokens deixam de valer."),
    "community_event_rsvp.user_id": ("delete", "Presença confirmada na Agenda."),
    "community_agenda_pref.user_id": ("delete", "Preferências da Agenda."),
    "community_member_pref.user_id": ("delete", "Preferências de membro da comunidade."),
    "user_follow.follower_id": ("delete", "Quem a pessoa segue."),
    "user_follow.followed_id": ("delete", "Quem segue a pessoa."),
    "user_block.blocker_id": ("delete", "Bloqueios feitos pela pessoa."),
    "user_block.blocked_id": ("delete", "Bloqueios contra a pessoa."),
    # --- delete: Caderno e Bíblia ---------------------------------------------
    "note.user_id": ("delete", "Notas do Caderno."),
    "note_attachment.user_id": ("delete", "Anexos do Caderno; os arquivos saem do armazenamento depois do commit."),
    "note_collection.user_id": ("delete", "Coleções do Caderno."),
    "note_tag.user_id": ("delete", "Etiquetas do Caderno."),
    "note_template.user_id": ("delete", "Modelos de nota da pessoa."),
    "note_tombstone.user_id": ("delete", "Lápides de sincronização do Caderno."),
    "note_sync_counter.user_id": ("delete", "Contador de sincronização do Caderno."),
    "note_share.created_by": ("delete", "Links de compartilhamento de notas criados pela pessoa."),
    "bible_verse_mark.user_id": ("delete", "Destaques e favoritos da Bíblia."),
    # --- delete: cursos e aprendizagem ----------------------------------------
    "assignmentusersubmission.user_id": ("delete", "Entregas de tarefas da pessoa."),
    "assignmenttasksubmission.user_id": ("delete", "Respostas da pessoa em tarefas."),
    "certificateuser.user_id": ("delete", "Certificados emitidos para a pessoa."),
    "trail.user_id": ("delete", "Trilha de aprendizagem da pessoa."),
    "trailrun.user_id": ("delete", "Progresso da pessoa em cursos."),
    "trailstep.user_id": ("delete", "Passos concluídos pela pessoa."),
    "aigeneration.user_id": ("delete", "Histórico de gerações de IA da pessoa."),
    "boardmember.user_id": ("delete", "Participação da pessoa em quadros."),
    "playgroundreaction.user_id": ("delete", "Reações da pessoa em playgrounds."),
    "usergroupuser.user_id": ("delete", "Participação da pessoa em grupos de usuários."),
    # --- delete: conta e segurança --------------------------------------------
    "terms_acceptance.user_id": ("delete", "Aceite dos termos e do dado de fé."),
    "user_audit_event.user_id": ("delete", "Eventos de auditoria antigos guardam IP e navegador."),
    "user_activity_day.user_id": ("delete", "Dias de atividade da pessoa."),
    "email_preference.user_id": ("delete", "Preferências de e-mail."),
    "nudge_send.user_id": ("delete", "Registro de lembretes enviados à pessoa."),
    "usermfa.user_id": ("delete", "Segundo fator de autenticação."),
    "usermfabackupcode.user_id": ("delete", "Códigos de recuperação do segundo fator."),
    "apitoken.created_by_user_id": ("delete", "Tokens de API criados pela pessoa, em todas as organizações."),
    "superadmin_apitoken.created_by_user_id": ("delete", "Tokens de superadmin criados pela pessoa."),
}

# Colunas que guardam o id da pessoa sem chave estrangeira.
EXTRA_USER_COLUMNS: dict[str, tuple[Action, str]] = {
    "code_submission.user_id": ("delete", "Códigos enviados pela pessoa em atividades."),
    "mediasharetoken.created_by_user_id": ("delete", "Links de mídia criados pela pessoa."),
}

# Referências sem chave estrangeira para linhas que a cascata apaga:
# tabela apagada -> [(tabela, coluna)] que vira NULL, como o service faz.
_LOOSE_REFERENCES: dict[str, list[tuple[str, str]]] = {
    "discussioncomment": [("discussion", "accepted_comment_id")],
}

_CHUNK = 500


@dataclass
class DeletionReport:
    rows: dict[str, int] = field(default_factory=dict)
    storage_keys: list[str] = field(default_factory=list)
    user_dir: Optional[str] = None


def _error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _chunks(ids: list, size: int = _CHUNK):
    for i in range(0, len(ids), size):
        yield ids[i:i + size]


class _Purger:
    """Apaga linhas e reproduz o ``ON DELETE`` das chaves que apontam para elas."""

    def __init__(self, db: AsyncSession, report: DeletionReport):
        self.db = db
        self.report = report
        self.tables = SQLModel.metadata.tables
        self.done: dict[str, set] = {}

    def table(self, name: str) -> Table:
        try:
            return self.tables[name]
        except KeyError:
            raise RuntimeError(f"Tabela {name!r} da regra de exclusão não está no metadata") from None

    @staticmethod
    def column(table: Table, name: str):
        """Coluna pelo nome no banco (o mesmo das chaves do registro)."""
        for col in table.columns:
            if col.name == name:
                return col
        raise RuntimeError(f"Coluna {table.name}.{name} da regra de exclusão não existe")

    def _count(self, table: Table, n: int) -> None:
        if n:
            self.report.rows[table.name] = self.report.rows.get(table.name, 0) + n

    @staticmethod
    def _single_pk(table: Table):
        pk = list(table.primary_key.columns)
        return pk[0] if len(pk) == 1 else None

    def _children(self, table: Table):
        pk = self._single_pk(table)
        for child in self.tables.values():
            if child.name == "user":
                continue
            for fk in child.foreign_keys:
                if fk.column.table is not table:
                    continue
                if pk is None or fk.column is not pk:
                    raise RuntimeError(f"{child.name}.{fk.parent.name} aponta para {table.name} fora da chave única")
                yield child, fk.parent, (fk.ondelete or "").upper()

    async def by_column(self, table_name: str, column_name: str, user_id: int) -> None:
        table = self.table(table_name)
        column = self.column(table, column_name)
        pk = self._single_pk(table)
        if pk is None:
            await self._delete_where(table, column, [user_id])
            return
        ids = list((await self.db.execute(select(pk).where(column == user_id))).scalars().all())
        await self.purge(table, ids)

    async def _delete_where(self, table: Table, column, values: list) -> None:
        """Tabela sem chave única: nada pode apontar para ela."""
        if any(True for _ in self._children(table)):
            raise RuntimeError(f"{table.name} tem chave composta e é referenciada")
        for part in _chunks(values):
            result = await self.db.execute(delete(table).where(column.in_(part)))
            self._count(table, result.rowcount or 0)

    async def purge(self, table: Table, ids: list) -> None:
        seen = self.done.setdefault(table.name, set())
        ids = [i for i in dict.fromkeys(ids) if i not in seen]
        if not ids:
            return
        seen.update(ids)
        for child, fk_col, ondelete in self._children(table):
            for part in _chunks(ids):
                if ondelete == "CASCADE":
                    child_pk = self._single_pk(child)
                    if child_pk is None:
                        await self._delete_where(child, fk_col, part)
                        continue
                    child_ids = list(
                        (await self.db.execute(select(child_pk).where(fk_col.in_(part)))).scalars().all()
                    )
                    await self.purge(child, child_ids)
                elif ondelete == "SET NULL":
                    await self.db.execute(update(child).where(fk_col.in_(part)).values({fk_col: None}))
                else:
                    raise RuntimeError(
                        f"{child.name}.{fk_col.name} aponta para {table.name} sem ON DELETE CASCADE/SET NULL"
                    )
        for ref_table, ref_column in _LOOSE_REFERENCES.get(table.name, []):
            ref_col = self.column(self.table(ref_table), ref_column)
            for part in _chunks(ids):
                await self.db.execute(update(ref_col.table).where(ref_col.in_(part)).values({ref_col: None}))
        pk = self._single_pk(table)
        for part in _chunks(ids):
            await self.db.execute(delete(table).where(pk.in_(part)))
        self._count(table, len(ids))


async def delete_account(db: AsyncSession, user_id: int) -> DeletionReport:
    """Apaga tudo o que é da pessoa e anonimiza a linha ``user``. Não faz commit.

    Os arquivos ficam listados no relatório; quem chama os remove depois do commit.
    """
    user = await db.get(User, user_id)
    if user is None:
        raise _error(404, "USER_NOT_FOUND", "Usuário não encontrado.")
    user_uuid = user.user_uuid

    report = DeletionReport()
    purger = _Purger(db, report)
    attachments = purger.table("note_attachment")
    report.storage_keys = list(
        (await db.execute(select(attachments.c.storage_key).where(attachments.c.user_id == user_id))).scalars().all()
    )

    for key, (action, _reason) in {**DELETION_RULES, **EXTRA_USER_COLUMNS}.items():
        if action != "delete":
            continue
        table_name, column_name = key.split(".")
        await purger.by_column(table_name, column_name, user_id)

    await _forget_moderation_cases(db, purger)

    scrub_user_fields(user, _now())
    user.extra_metadata = {}
    user.is_superadmin = False
    db.add(user)
    await db.flush()

    report.user_dir = f"content/users/{user_uuid}" if user_uuid else None
    return report


async def _forget_moderation_cases(db: AsyncSession, purger: _Purger) -> None:
    """Casos de moderação dos posts e comentários apagados, como ``moderacao.forget_item``.

    ``moderation_case.target_id`` não tem FK. Caso sem evidência sai (as
    denúncias e as ações vão em cascata); caso grave com evidência retida (A7)
    fica e ganha ``item_deleted_at``. Sem commit.
    """
    from src.db.communities.moderacao import TARGET_COMMENT, TARGET_DISCUSSION, ModerationCase

    now = str(datetime.now())  # mesmo formato de moderacao._now
    to_purge: list[int] = []
    for target_type, table_name in ((TARGET_DISCUSSION, "discussion"), (TARGET_COMMENT, "discussioncomment")):
        for part in _chunks(sorted(purger.done.get(table_name, ()))):
            cases = (
                await db.execute(
                    select(ModerationCase).where(
                        ModerationCase.target_type == target_type,
                        ModerationCase.target_id.in_(part),  # type: ignore[attr-defined]
                    )
                )
            ).scalars().all()
            for case in cases:
                if case.evidence is not None:
                    case.evidence = {**case.evidence, "item_deleted_at": now}
                    case.update_date = now
                    db.add(case)
                else:
                    to_purge.append(case.id)
    await purger.purge(purger.table("moderation_case"), to_purge)


def _read(row: AccountDeletionRequest) -> DeletionRequestRead:
    return DeletionRequestRead(
        request_uuid=row.request_uuid,
        status=row.status,
        requested_at=row.requested_at,
        canceled_at=row.canceled_at,
        concluded_at=row.concluded_at,
    )


async def conclude_deletion(
    db: AsyncSession, actor_id: int, request_uuid: str, confirmation: str
) -> DeletionRequestRead:
    """Conclui o pedido: exclusão completa, irreversível. Só admin da organização ou superadmin."""
    req = (
        await db.execute(
            select(AccountDeletionRequest)
            .where(AccountDeletionRequest.request_uuid == request_uuid)
            # Duas conclusões ao mesmo tempo: a segunda espera e recebe 409.
            .with_for_update()
        )
    ).scalars().first()
    if req is None:
        raise _error(404, "DELETION_REQUEST_NOT_FOUND", "Pedido de exclusão não encontrado.")
    if req.status != "pending":
        raise _error(409, versoes.DELETION_NOT_PENDING, "Este pedido de exclusão não está pendente.")
    user_id = req.user_id
    if not await can_conclude(db, actor_id, user_id):
        raise _error(403, versoes.DELETION_FORBIDDEN, "Você não pode concluir este pedido de exclusão.")
    target = await db.get(User, user_id)
    if target is None or (confirmation or "").strip() != target.username:
        raise _error(
            422,
            versoes.DELETION_CONFIRMATION_MISMATCH,
            "Digite o nome de usuário da conta para confirmar a exclusão.",
        )

    report = await delete_account(db, user_id)

    now = _now()
    pending = (
        await db.execute(
            select(AccountDeletionRequest).where(
                AccountDeletionRequest.user_id == user_id, AccountDeletionRequest.status == "pending"
            )
        )
    ).scalars().all()
    for row in pending:  # inclui ``req``; pedidos duplicados por corrida fecham junto
        row.status = "done"
        row.concluded_at = now
        row.concluded_by = actor_id
        db.add(row)
    await db.commit()
    await db.refresh(req)

    await _cleanup_after_commit(report, user_id, request_uuid, actor_id)
    return _read(req)


async def _cleanup_after_commit(report: DeletionReport, user_id: int, request_uuid: str, actor_id: int) -> None:
    """Arquivos, sessão e auditoria. O banco já está gravado; falhas aqui só vão para o log."""
    from src.services.courses.transfer import storage_utils
    from src.services.notes import attachments

    for key in report.storage_keys:
        await attachments.remove_bytes(key)
    if report.user_dir:
        try:
            await asyncio.to_thread(storage_utils.delete_storage_directory, report.user_dir)
        except Exception:
            logger.warning("Exclusão de conta: pasta de arquivos do usuário %s não removida", user_id, exc_info=True)
    try:
        from src.routers.users import _invalidate_session_cache

        _invalidate_session_cache(user_id)
    except Exception:
        pass
    await record_audit_event(
        event_type=UserAuditEventType.ACCOUNT_DELETED,
        user_id=user_id,
        metadata={"request_uuid": request_uuid, "concluded_by": actor_id},
    )
