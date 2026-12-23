"""Fontes de sugestão de "Pessoas visíveis" (N55, etapa 2).

Cada função devolve ids de candidatos SEM os filtros comuns (consentimento
vigente, bloqueios, grupos restritos, o próprio leitor): quem compõe a lista
final aplica esses filtros em um só lugar. Nada aqui nomeia espaços ou pessoas.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional, Set

from fastapi import Request
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import DISCUSSION_VISIBILITY_PUBLIC, Discussion
from src.db.communities.social import CommunityProfileConsent, SuggestionRead, UserFollow
from src.db.organizations import Organization
from src.db.users import User
from src.db.usergroup_resources import UserGroupResource
from src.security.rbac import readable_communities_clause
from src.services.communities.bloqueios import relation_ids
from src.services.communities.consentimento import consented_user_ids
from src.services.communities.social import (
    CurrentUser,
    _follower_counts,
    _following_ids,
    _get_org,
    _person_read,
    _require_member,
    _visibility_for,
    _visible_profiles,
)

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


async def candidatos_seguidos_por_quem_sigo(
    db: AsyncSession, org_id: int, viewer_id: int, meio: Optional[Set[int]] = None
) -> Set[int]:
    """``meio``: intermediários já filtrados (quem vale como ponte); padrão, todos que o leitor segue."""
    if meio is None:
        meio = await _following_ids(db, viewer_id, org_id)
    return await _seguidos_de(db, org_id, meio)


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


_PRIORIDADE = {"followed_by_following": 0, "shared_space": 1, "new_member": 2}


async def suggest_people(
    request: Request,
    db: AsyncSession,
    current_user: CurrentUser,
    org_id: int,
    limit: int = SUGESTOES_LIMITE_PADRAO,
    hoje: Optional[date] = None,
) -> List[SuggestionRead]:
    """Pessoas sugeridas, cada uma com UM motivo (prioridade fixa, nunca por seguidores)."""
    viewer_id = await _require_member(db, current_user, org_id)  # primeiro: as fontes assumem membro
    limit = max(1, min(limit, SUGESTOES_LIMITE_MAX))
    org = await _get_org(db, org_id)
    if viewer_id not in await consented_user_ids(db, org_id, [viewer_id]):
        return []  # sem aceite vigente (menor, sem idade, nunca aceitou, revogou): sem sugestões

    seguindo = await _following_ids(db, viewer_id, org_id)
    bloqueios = await relation_ids(db, viewer_id, org_id)
    # Ponte só vale se for pessoa visível hoje (aceite vigente, perfil no ar) e sem bloqueio.
    meio = (seguindo & set(await _visible_profiles(db, org_id, seguindo))) - bloqueios
    vis_meio = await _visibility_for(db, org_id, viewer_id, meio)  # ponte em grupo restrito alheio vaza a lista dela
    meio = {b for b in meio if vis_meio.can_see(b)}

    por_motivo = (
        ("followed_by_following", await candidatos_seguidos_por_quem_sigo(db, org_id, viewer_id, meio)),
        ("shared_space", await candidatos_mesmos_espacos(request, db, current_user, org, viewer_id, hoje=hoje)),
        ("new_member", await candidatos_novos_membros(db, org_id, hoje=hoje)),
    )
    motivo: Dict[int, str] = {}
    for nome, ids in por_motivo:  # já em ordem de prioridade: o primeiro motivo vence
        for uid in ids:
            motivo.setdefault(uid, nome)

    excluidos = {viewer_id} | seguindo | bloqueios
    candidatos = {uid for uid in motivo if uid not in excluidos}
    perfis = await _visible_profiles(db, org_id, candidatos)
    candidatos &= set(perfis)
    if not candidatos:
        return []
    vis = await _visibility_for(db, org_id, viewer_id, candidatos)
    candidatos = {uid for uid in candidatos if vis.can_see(uid)}
    if not candidatos:
        return []

    usuarios = (await db.execute(
        select(User).where(User.id.in_(list(candidatos)))  # type: ignore[attr-defined]
    )).scalars().all()
    usuarios.sort(key=lambda u: (
        _PRIORIDADE[motivo[u.id]], (u.first_name or "").lower(), (u.last_name or "").lower(), u.id))
    usuarios = usuarios[:limit]
    contagens = await _follower_counts(db, org_id, viewer_id, [u.id for u in usuarios])
    return [
        SuggestionRead(
            **_person_read(u, perfis[u.id], viewer_id=viewer_id, following=seguindo,
                           follower_counts=contagens).model_dump(),
            reason=motivo[u.id],
        )
        for u in usuarios
    ]
