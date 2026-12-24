"""Publicador de posts programados e avisos (N58, parte 1).

Publica um ``ScheduledPost`` como se a pessoa publicasse agora, pelos mesmos
serviços da tela (``create_discussion``, ``publish_note``, ``pin_discussion``):
nada de atalho nas checagens de acesso. Quem chama (o agendador da Task 4 ou
``agendar_post`` com ``imediato=True``) já tirou o programado de ``pendente``.

Falha nunca sobe para quem chamou: o programado vira ``falhou`` com um motivo
curto (texto fixo, sem dados de outras pessoas) e o autor recebe uma
notificação ``programado_falhou``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Set
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import insert
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.requests import Request

from src.db.communities.communities import Community
from src.db.communities.discussions import DISCUSSION_VISIBILITY_PUBLIC, Discussion
from src.db.communities.programados import (
    SOURCE_NOTA,
    STATUS_FALHOU,
    STATUS_PENDENTE,
    STATUS_PUBLICADO,
    STATUS_PUBLICANDO,
    ScheduledPost,
)
from src.db.communities.social import (
    NOTIFICATION_AVISO,
    NOTIFICATION_PROGRAMADO_FALHOU,
    CommunityNotification,
)
from src.db.notes import Note, PublishRequest
from src.db.trail_runs import TrailRun
from src.db.user_organizations import UserOrganization
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroup_user import UserGroupUser
from src.db.users import PublicUser, User
from src.security.org_auth import is_org_member
from src.security.rbac.constants import ADMIN_OR_MAINTAINER_ROLE_IDS
from src.services.communities.bloqueios import relation_ids
from src.services.communities.discussions import create_discussion, pin_discussion
from src.services.communities.publicacao import eh_lider_do_espaco
from src.services.legal.portao import check_legal_access
from src.services.mcp.imagens import materializar_imagens_do_programado
from src.services.notes.notes import publish_note

logger = logging.getLogger(__name__)

# Motivos de falha (texto fixo; nunca com dados de outra pessoa).
FALHA_SEM_PERMISSAO = "sem permissão para publicar neste espaço"
FALHA_NOTA = "nota não encontrada"
FALHA_NAO_LIDER = "você não é mais líder deste espaço"
FALHA_MODERACAO = "conteúdo recusado pela moderação"
FALHA_TERMOS = "é preciso aceitar os termos de uso e a política de privacidade vigentes"

_LOTE = 1000


class _Falha(Exception):
    def __init__(self, motivo: str):
        super().__init__(motivo)
        self.motivo = motivo


@dataclass
class _Producao:
    """Id da discussion que ESTA publicação criou (preenchido assim que o
    serviço de criação devolve). Nunca se adivinha por autor/espaço: um post
    manual da mesma pessoa no mesmo intervalo não pode ser adotado."""

    discussion_id: Optional[int] = None


def _agora_texto() -> str:
    return str(datetime.now())


def request_de_sistema() -> Request:
    """``Request`` mínimo (http, sem cabeçalhos) para publicar fora de uma requisição.

    Os serviços de comunidade só usam o ``request`` para guardar o checador
    de acesso em ``request.state`` (cache da própria requisição) e repassá-lo
    a funções que não o leem. Sem cabeçalhos, nenhuma credencial entra por
    aqui: quem publica é o usuário passado explicitamente aos serviços.
    """
    return Request({
        "type": "http",
        "method": "POST",
        "path": "/",
        "headers": [],
        "query_string": b"",
    })


# Memórias de checagem que alguns helpers penduram na sessão (válidas por
# requisição). Uma publicação revalida tudo "agora": não herda respostas
# antigas da mesma sessão (ex.: quem saiu da org depois de agendar).
_CACHES_DA_SESSAO = (
    "_user_org_cache", "_superadmin_cache", "_auth_policy_cache", "_mfa_policy_cache",
)


def _esquecer_caches_da_sessao(db: AsyncSession) -> None:
    for nome in _CACHES_DA_SESSAO:
        cache = getattr(db, nome, None)
        if isinstance(cache, dict):
            cache.clear()


def _motivo(exc: HTTPException) -> str:
    # 400 = conteúdo recusado (filtros). 403/429 (modo lento, limite diário,
    # e-mail não verificado, conta nova) são limites de publicação, não
    # moderação de conteúdo.
    if exc.status_code == 400:
        return FALHA_MODERACAO
    return FALHA_SEM_PERMISSAO


async def autor_para_publicar(
    db: AsyncSession, author_id: int, community: Optional[Community]
) -> PublicUser:
    """Quem assina uma publicação automática, revalidado "agora".

    Lança ``_Falha`` se a pessoa não existe, não tem o aceite vigente, o espaço
    sumiu ou ela não é mais membro da org dele.
    """
    user = (await db.execute(select(User).where(User.id == author_id))).scalars().first()
    if not user:
        raise _Falha(FALHA_SEM_PERMISSAO)
    # N60: publicar é escrita na comunidade; vale o aceite vigente no horário
    # da publicação, não o do agendamento.
    try:
        await check_legal_access(db, user.id, scope="write")
    except HTTPException as exc:
        raise _Falha(FALHA_TERMOS) from exc
    # O mesmo tipo de usuário que ``get_current_user`` entrega às rotas.
    autor = PublicUser(**user.model_dump())
    if not community:
        raise _Falha(FALHA_SEM_PERMISSAO)
    # Membro da org (a leitura de espaço público sozinha não exige).
    if not await is_org_member(autor.id, community.org_id, db):
        raise _Falha(FALHA_SEM_PERMISSAO)
    return autor


async def _publicar(
    request: Request, db: AsyncSession, sp: ScheduledPost, producao: _Producao
) -> Discussion:
    community = (await db.execute(select(Community).where(Community.id == sp.community_id))).scalars().first()
    autor = await autor_para_publicar(db, sp.author_id, community)
    # Antes de criar: aviso de quem deixou de ser líder não sai nem sem fixar.
    if sp.is_aviso and not await eh_lider_do_espaco(db, autor.id, community):
        raise _Falha(FALHA_NAO_LIDER)

    if sp.source == SOURCE_NOTA:
        note = None
        if sp.note_id:
            note = (await db.execute(
                select(Note).where(Note.id == sp.note_id, Note.user_id == autor.id)
            )).scalars().first()
        if not note or note.deleted_at:
            raise _Falha(FALHA_NOTA)
        # Mesmo caminho do "publicar" do Caderno: conteúdo atual da nota,
        # cópia das imagens e a nota passa a apontar para o post.
        def _registrar(criada: Discussion) -> None:
            producao.discussion_id = criada.id

        result = await publish_note(
            request, db, autor, note.note_uuid,
            PublishRequest(community_uuid=community.community_uuid, label=sp.label or None),
            on_discussion=_registrar,
        )
        discussion = (await db.execute(
            select(Discussion).where(Discussion.discussion_uuid == result.discussion_uuid)
        )).scalars().first()
    else:
        read = await create_discussion(
            request, community.community_uuid, sp.title, sp.content or None, sp.label or "general",
            autor, db, emoji=sp.emoji, visibility=DISCUSSION_VISIBILITY_PUBLIC,
        )
        producao.discussion_id = read.id
        discussion = (await db.execute(select(Discussion).where(Discussion.id == read.id))).scalars().first()
    if discussion is None:  # pragma: no cover - acabou de ser criada
        raise _Falha(FALHA_SEM_PERMISSAO)
    # Imagens enviadas por assistente (MCP): viram anexos do post, no fim do
    # conteúdo, pelo mesmo caminho das cópias de ``publish_note``. O post já
    # está no ar: falha aqui só custa as imagens, nunca o post.
    discussion_id, scheduled_uuid = discussion.id, sp.scheduled_uuid
    try:
        await materializar_imagens_do_programado(db, sp, discussion)
    except Exception:
        logger.exception("Programado %s saiu sem as imagens", scheduled_uuid)
        await db.rollback()
        # O rollback expira os objetos: recarrega o post (já gravado) para os
        # passos seguintes (publicado, fixar e notificar o aviso) seguirem normais.
        discussion = (await db.execute(select(Discussion).where(Discussion.id == discussion_id))).scalars().first()
        if discussion is None:  # pragma: no cover - acabou de ser criada
            raise _Falha(FALHA_SEM_PERMISSAO)
    return discussion


async def _discussion_produzida(db: AsyncSession, producao: _Producao) -> Optional[Discussion]:
    if producao.discussion_id is None:
        return None
    return (await db.execute(
        select(Discussion).where(Discussion.id == producao.discussion_id)
    )).scalars().first()


async def _marcar_falha(
    db: AsyncSession, sp: ScheduledPost, motivo: str, notificar: bool = True
) -> ScheduledPost:
    sp.status = STATUS_FALHOU
    sp.failure_reason = motivo
    sp.discussion_id = None
    sp.updated_at = _agora_texto()
    db.add(sp)
    if notificar:
        db.add(CommunityNotification(
            notification_uuid=f"notification_{uuid4()}",
            user_id=sp.author_id,
            org_id=sp.org_id,
            actor_id=sp.author_id,
            kind=NOTIFICATION_PROGRAMADO_FALHOU,
            scheduled_post_id=sp.id,
            creation_date=_agora_texto(),
        ))
    await db.commit()
    await db.refresh(sp)
    return sp


async def publicar_programado(
    db: AsyncSession, sp: ScheduledPost, *, request: Optional[Request] = None, notificar_falha: bool = True
) -> ScheduledPost:
    """Publica agora, revalidando tudo. Nunca levanta exceção para quem chamou.

    ``notificar_falha=False`` (publicação imediata): quem chamou está na
    requisição e mostra o erro na hora; não há sininho de "programado falhou".

    Em falha a sessão sofre ``rollback`` (objetos ORM que quem chamou tinha
    carregado ficam expirados; recarregue-os se precisar). Só
    ``asyncio.CancelledError`` (que não é ``Exception``) atravessa.
    """
    if sp.status not in (STATUS_PENDENTE, STATUS_PUBLICANDO):
        return sp
    scheduled_uuid = sp.scheduled_uuid
    producao = _Producao()
    try:
        return await _publicar_e_marcar(db, sp, request or request_de_sistema(), producao, notificar_falha)
    except Exception:
        logger.exception("Falha ao concluir o programado %s", scheduled_uuid)
        return await _encerrar_com_erro_interno(db, sp, producao, scheduled_uuid, notificar_falha)


async def _encerrar_com_erro_interno(
    db: AsyncSession, sp: ScheduledPost, producao: _Producao, scheduled_uuid: str, notificar_falha: bool = True
) -> ScheduledPost:
    """Melhor esforço quando até o registro do resultado falhou (ex.: banco)."""
    try:
        await db.rollback()
        await db.refresh(sp)
        if sp.status in (STATUS_PENDENTE, STATUS_PUBLICANDO):
            if producao.discussion_id is not None:
                sp.status = STATUS_PUBLICADO
                sp.discussion_id = producao.discussion_id
                sp.failure_reason = None
                sp.updated_at = _agora_texto()
                db.add(sp)
                await db.commit()
                await db.refresh(sp)
            else:
                return await _marcar_falha(db, sp, FALHA_SEM_PERMISSAO, notificar_falha)
    except Exception:
        logger.exception("Não foi possível registrar o resultado do programado %s", scheduled_uuid)
        try:
            await db.rollback()
        except Exception:
            logger.exception("Rollback falhou para o programado %s", scheduled_uuid)
    return sp


async def _publicar_e_marcar(
    db: AsyncSession, sp: ScheduledPost, request: Request, producao: _Producao, notificar_falha: bool = True
) -> ScheduledPost:
    _esquecer_caches_da_sessao(db)
    try:
        discussion = await _publicar(request, db, sp, producao)
    except Exception as exc:
        if isinstance(exc, _Falha):
            motivo = exc.motivo
        elif isinstance(exc, HTTPException):
            motivo = _motivo(exc)
        else:
            logger.exception("Falha inesperada ao publicar o programado %s", sp.scheduled_uuid)
            motivo = FALHA_SEM_PERMISSAO
        await db.rollback()
        await db.refresh(sp)
        # Erro depois de o post já estar no ar (ex.: cópia de imagem da nota):
        # não dá para dizer que falhou; segue como publicado. Só vale o post
        # que esta publicação criou (id registrado), nunca um post alheio.
        discussion = await _discussion_produzida(db, producao)
        if discussion is None:
            return await _marcar_falha(db, sp, motivo, notificar_falha)
        logger.warning("Programado %s saiu, mas com erro depois de publicar", sp.scheduled_uuid)

    # O post já está no ar: daqui em diante nada desfaz o ``publicado``.
    await db.refresh(sp)
    sp.status = STATUS_PUBLICADO
    sp.discussion_id = discussion.id
    sp.failure_reason = None
    sp.updated_at = _agora_texto()
    db.add(sp)
    await db.commit()
    await db.refresh(sp)

    if sp.is_aviso:
        await _fixar_e_notificar(request, db, sp, discussion)
        # O rollback de uma falha ao fixar/notificar expira ``sp``: devolve carregado.
        try:
            await db.refresh(sp)
        except Exception:
            logger.exception("Não consegui recarregar o programado %s após o aviso", sp.scheduled_uuid)
    return sp


async def _fixar_e_notificar(request: Request, db: AsyncSession, sp: ScheduledPost, discussion: Discussion) -> None:
    autor_id = sp.author_id
    try:
        user = (await db.execute(select(User).where(User.id == autor_id))).scalars().first()
        await pin_discussion(request, discussion.discussion_uuid, True, PublicUser(**user.model_dump()), db)
    except Exception:
        logger.exception("Aviso %s publicado mas não fixado", sp.scheduled_uuid)
        await db.rollback()
    try:
        await db.refresh(discussion)
        # Post em revisão pela moderação não notifica ninguém (como as menções).
        if discussion.moderation_state:
            return
        community = (await db.execute(
            select(Community).where(Community.id == discussion.community_id)
        )).scalars().first()
        if community:
            await notificar_aviso(db, discussion, community, autor_id)
    except Exception:
        logger.exception("Aviso %s publicado sem notificações", sp.scheduled_uuid)
        await db.rollback()


async def destinatarios_do_aviso(db: AsyncSession, community: Community, autor_id: int) -> List[int]:
    """Membros da org que leem o espaço, menos o autor e quem tem bloqueio com ele.

    Espelho em lote da regra de leitura de espaços (``check_access`` e o
    gêmeo SQL ``community_read_clause_for_user`` em
    ``security/rbac/resource_access.py``), aplicada aos membros da org:

    - admin/mantenedor da org lê tudo (inclusive desafio sem inscrição);
    - os demais: espaço público, OU espaço sem grupo ligado, OU membro de um
      grupo ligado (``UserGroupResource``/``UserGroupUser``);
    - espaço ligado a curso: além disso, só quem está inscrito (``TrailRun``).

    Menores recebem (não depende do aceite do perfil social).
    """
    membros = (await db.execute(
        select(UserOrganization.user_id, UserOrganization.role_id).where(
            UserOrganization.org_id == community.org_id
        )
    )).all()
    todos: Set[int] = {uid for uid, _ in membros}
    lideres: Set[int] = {uid for uid, role_id in membros if role_id in ADMIN_OR_MAINTAINER_ROLE_IDS}

    grupos = list((await db.execute(
        select(UserGroupResource.usergroup_id).where(
            UserGroupResource.resource_uuid == community.community_uuid
        )
    )).scalars().all())
    if community.public or not grupos:
        leitores = set(todos)
    else:
        no_grupo = set((await db.execute(
            select(UserGroupUser.user_id).where(UserGroupUser.usergroup_id.in_(grupos))  # type: ignore[attr-defined]
        )).scalars().all())
        leitores = todos & no_grupo

    if community.course_id is not None:
        inscritos = set((await db.execute(
            select(TrailRun.user_id).where(TrailRun.course_id == community.course_id)
        )).scalars().all())
        leitores &= inscritos

    leitores |= lideres
    leitores.discard(autor_id)
    leitores -= await relation_ids(db, autor_id, community.org_id)
    return sorted(leitores)


async def notificar_aviso(db: AsyncSession, discussion: Discussion, community: Community, autor_id: int) -> int:
    """Uma notificação ``aviso`` por destinatário, inserida em lote. Devolve quantas."""
    destinatarios = await destinatarios_do_aviso(db, community, autor_id)
    if not destinatarios:
        return 0
    # Idempotente: quem já recebeu este aviso não recebe de novo.
    ja = set((await db.execute(
        select(CommunityNotification.user_id).where(
            CommunityNotification.discussion_id == discussion.id,
            CommunityNotification.kind == NOTIFICATION_AVISO,
        )
    )).scalars().all())
    agora = _agora_texto()
    linhas = [
        {
            "notification_uuid": f"notification_{uuid4()}",
            "user_id": uid,
            "org_id": community.org_id,
            "actor_id": autor_id,
            "kind": NOTIFICATION_AVISO,
            "discussion_id": discussion.id,
            "creation_date": agora,
        }
        for uid in destinatarios if uid not in ja
    ]
    for i in range(0, len(linhas), _LOTE):
        await db.execute(insert(CommunityNotification), linhas[i:i + _LOTE])
    await db.commit()
    return len(linhas)
