"""O post de hoje, para o cartão da home.

Só leitura. Devolve ``None`` (cartão escondido) quando não há o que abrir:
dia sem post, post que falhou, apagado, escondido ou que a pessoa não alcança.
A resposta não leva nome, avatar nem outro dado de pessoa.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlmodel import SQLModel, select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import Discussion
from src.db.passagem import STATUS_PUBLICADO, DailyPassagePost
from src.security.rbac import AccessAction, check_resource_access
from src.services.biblia.referencias import ler_codigo
from src.services.communities.bloqueios import blocked_ids
from src.services.communities.moderacao import ensure_discussion_reachable
from src.services.communities.publicador import request_de_sistema
from src.services.communities.social import _require_member
from src.services.communities.visibility import is_private
from src.services.passagem.lista import ListaInvalida, carregar_lista
from src.services.passagem.publicar import dia_brasilia_de


class PassagemHojeRead(SQLModel):
    ref: str  # código do leitor, ex.: 'MRK.1.1-8'
    referencia: str  # 'Marcos 1:1-8'
    pergunta: str
    community_uuid: str
    discussion_uuid: str
    respostas: int  # pessoas que comentaram, fora o autor do post


def _pergunta(ref: str) -> str:
    try:
        itens = carregar_lista().itens
    except (ListaInvalida, OSError):
        return ""
    return next((item.pergunta for item in itens if item.ref == ref), "")


async def obter_passagem_hoje(
    db: AsyncSession, current_user, org_id: int, agora_utc: Optional[datetime] = None
) -> Optional[PassagemHojeRead]:
    viewer_id = await _require_member(db, current_user, org_id)
    dia = dia_brasilia_de(agora_utc or datetime.now(timezone.utc))
    achado = (await db.execute(
        select(DailyPassagePost.ref, Discussion, Community.community_uuid)
        .join(Discussion, Discussion.id == DailyPassagePost.discussion_id)
        .join(Community, Community.id == Discussion.community_id)
        .where(
            DailyPassagePost.org_id == org_id,
            DailyPassagePost.dia == dia,
            DailyPassagePost.status == STATUS_PUBLICADO,
        )
    )).first()
    if achado is None:
        return None
    ref, post, community_uuid = achado

    # Escondido ou tornado privado: nem o autor nem a Equipe recebem o cartão.
    if post.moderation_state or is_private(post):
        return None
    # Mesmas travas de abrir o post (espaço restrito, autor bloqueado).
    try:
        await check_resource_access(
            request_de_sistema(), db, current_user, community_uuid, AccessAction.READ
        )
        await ensure_discussion_reachable(db, post, current_user)
    except HTTPException:
        return None

    contagem = select(func.count(func.distinct(DiscussionComment.author_id))).where(
        DiscussionComment.discussion_id == post.id,
        DiscussionComment.author_id != post.author_id,
        # Mesmo recorte da contagem do feed: só o que está no ar e de quem a
        # pessoa não bloqueou.
        DiscussionComment.moderation_state.is_(None),  # type: ignore[union-attr]
    )
    bloqueados = await blocked_ids(db, viewer_id, org_id)
    if bloqueados:
        contagem = contagem.where(DiscussionComment.author_id.not_in(bloqueados))  # type: ignore[attr-defined]

    return PassagemHojeRead(
        ref=ref,
        referencia=ler_codigo(ref).formatar(),
        pergunta=_pergunta(ref),
        community_uuid=community_uuid,
        discussion_uuid=post.discussion_uuid,
        respostas=(await db.execute(contagem)).scalar_one(),
    )
