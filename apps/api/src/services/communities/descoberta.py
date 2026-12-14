"""Fontes de sugestão de "Pessoas visíveis" (N55, etapa 2).

Cada função devolve ids de candidatos SEM os filtros comuns (consentimento
vigente, bloqueios, grupos restritos, o próprio leitor): quem compõe a lista
final aplica esses filtros em um só lugar. Nada aqui nomeia espaços ou pessoas.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Optional, Set

from fastapi import Request
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import DISCUSSION_VISIBILITY_PUBLIC, Discussion
from src.db.communities.social import CommunityProfileConsent, UserFollow
from src.db.organizations import Organization
from src.db.usergroup_resources import UserGroupResource
from src.security.rbac import readable_communities_clause
from src.services.communities.social import CurrentUser, _following_ids

SUGESTOES_LIMITE_PADRAO = 12
SUGESTOES_LIMITE_MAX = 30
NOVO_MEMBRO_DIAS = 30
ESPACOS_JANELA_DIAS = 90


async def _seguidos_de(db: AsyncSession, org_id: int, user_ids: Set[int]) -> Set[int]:
    """Quem ``user_ids`` segue na org. Único ponto que a etapa 3 vai restringir."""
    if not user_ids:
        return set()
    rows = (await db.execute(
        select(UserFollow.followed_id).where(
            UserFollow.org_id == org_id,
            UserFollow.follower_id.in_(list(user_ids)),  # type: ignore[attr-defined]
        )
    )).scalars().all()
    return set(rows)


async def candidatos_seguidos_por_quem_sigo(db: AsyncSession, org_id: int, viewer_id: int) -> Set[int]:
    return await _seguidos_de(db, org_id, await _following_ids(db, viewer_id, org_id))


async def candidatos_novos_membros(db: AsyncSession, org_id: int, hoje: Optional[date] = None) -> Set[int]:
    """Primeiro aceite dentro da janela; re-aceite não renova (``first_accepted_at``)."""
    corte = ((hoje or date.today()) - timedelta(days=NOVO_MEMBRO_DIAS)).isoformat()
    rows = (await db.execute(
        select(CommunityProfileConsent.user_id).where(
            CommunityProfileConsent.org_id == org_id,
            CommunityProfileConsent.first_accepted_at.is_not(None),  # type: ignore[union-attr]
            CommunityProfileConsent.first_accepted_at >= corte,  # type: ignore[operator]
        )
    )).scalars().all()
    return set(rows)


async def candidatos_mesmos_espacos(
    request: Request,
    db: AsyncSession,
    current_user: CurrentUser,
    org: Organization,
    viewer_id: int,
    hoje: Optional[date] = None,
) -> Set[int]:
    """Autores ativos nos mesmos espaços abertos (legíveis) em que o leitor também participou."""
    corte = ((hoje or date.today()) - timedelta(days=ESPACOS_JANELA_DIAS)).isoformat()
    legivel = await readable_communities_clause(request, db, current_user, org, is_member=True)
    fechados = select(UserGroupResource.resource_uuid)

    base = [
        Discussion.org_id == org.id,
        Community.org_id == org.id,
        Community.community_uuid.not_in(fechados),  # type: ignore[attr-defined]
        legivel,
        Discussion.visibility == DISCUSSION_VISIBILITY_PUBLIC,
        Discussion.moderation_state.is_(None),  # type: ignore[union-attr]
    ]
    posts = (await db.execute(
        select(Discussion.community_id, Discussion.author_id)
        .join(Community, Community.id == Discussion.community_id)
        .where(*base, Discussion.creation_date >= corte)
    )).all()
    comentarios = (await db.execute(
        select(Discussion.community_id, DiscussionComment.author_id)
        .join(Discussion, Discussion.id == DiscussionComment.discussion_id)
        .join(Community, Community.id == Discussion.community_id)
        .where(
            *base,
            DiscussionComment.moderation_state.is_(None),  # type: ignore[union-attr]
            DiscussionComment.creation_date >= corte,
        )
    )).all()

    participantes = {(c, a) for c, a in posts} | {(c, a) for c, a in comentarios}
    meus_espacos = {c for c, a in participantes if a == viewer_id}
    return {a for c, a in participantes if c in meus_espacos}
