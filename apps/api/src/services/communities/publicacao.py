"""Regras de cada espaço na v5 (N44 e N45, 24/11/2026).

Ficam em ``community.moderation_settings`` (JSON que já existe), ao lado das
regras de moderação:

- ``post_policy``: ``"all"`` (todos os membros com leitura publicam, padrão)
  ou ``"group"`` (só um grupo de usuários publica). Admins e mantenedores
  sempre publicam. É o que faz o "Blog do Discipulei" ser lido por todos e
  escrito só pelo grupo de autores.
- ``post_usergroup_uuid``: o grupo de ``post_policy="group"``.
- ``comments_disabled``: desliga comentários de quem não é admin/mantenedor.
- ``not_shareable``: o espaço nunca gera link público (ex.: "Pedidos de
  oração"). Marcado por configuração, nunca pelo nome do espaço.
- ``pinned_at``: quando o espaço foi fixado no topo da lista de espaços (ISO
  8601 em UTC) ou ``null``. Fixados vêm primeiro, na ordem em que foram
  fixados; ex.: "Tempos com Deus" e "Blog do Discipulei".

E o **compartilhamento** de um post (N44): só posts públicos de espaços
públicos, que não são desafio (``course_id``), não são fechados por grupo de
usuários (áreas de Homens e Mulheres e outros restritos), não estão marcados
como "não compartilhável", não são pedidos de oração e cujo autor não
desligou o compartilhamento.

A **leitura completa** no link (N59) soma a isso a opção do autor e a
maioridade dele: ver :func:`leitura_completa_vale`.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import case, exists
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussions import DISCUSSION_VISIBILITY_PUBLIC, Discussion
from src.db.communities.membros import POST_POLICIES, POST_POLICY_ALL, POST_POLICY_GROUP
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroup_user import UserGroupUser
from src.db.usergroups import UserGroup
from src.db.users import User


# Chaves das regras do espaço guardadas em ``moderation_settings``.
SPACE_SETTING_KEYS = ("post_policy", "post_usergroup_uuid", "comments_disabled", "not_shareable", "pinned_at")

# Pedidos de oração nunca saem da comunidade, em nenhum espaço.
NEVER_SHARE_LABELS = frozenset({"oracao"})


def _settings(community: Optional[Community]) -> dict:
    return dict((community.moderation_settings if community else None) or {})


def post_policy(community: Community) -> str:
    value = _settings(community).get("post_policy") or POST_POLICY_ALL
    return value if value in POST_POLICIES else POST_POLICY_ALL


def post_usergroup_uuid(community: Community) -> Optional[str]:
    value = _settings(community).get("post_usergroup_uuid")
    return str(value) if value else None


def comments_disabled(community: Community) -> bool:
    return bool(_settings(community).get("comments_disabled"))


def not_shareable(community: Community) -> bool:
    return bool(_settings(community).get("not_shareable"))


def pinned_at(community: Community) -> Optional[str]:
    value = _settings(community).get("pinned_at")
    return str(value) if value else None


def _iso_utc(moment: datetime) -> str:
    # Largura fixa (sempre com microssegundos e "+00:00") para que a ordem
    # alfabética do texto no banco seja a ordem cronológica.
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f+00:00")


def normalize_pinned_at(value: Any, previous: Any = None) -> Optional[str]:
    """``null``/``false`` desafixa; ``true`` fixa agora (ou mantém a data já
    gravada); texto ISO 8601 é normalizado para UTC."""
    if value is None or value is False or value == "":
        return None
    if value is True:
        if previous:
            return normalize_pinned_at(previous)
        return _iso_utc(datetime.now(timezone.utc))
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            raise HTTPException(status_code=422, detail="pinned_at must be an ISO 8601 timestamp or null")
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return _iso_utc(moment)
    raise HTTPException(status_code=422, detail="pinned_at must be an ISO 8601 timestamp or null")


def pinned_first_order() -> tuple:
    """``ORDER BY`` que põe os espaços fixados primeiro (``pinned_at`` asc).

    Vai antes da ordenação normal da listagem, então a paginação continua
    estável: os fixados ocupam o começo da página 1 e não se repetem.
    """
    pinned = Community.moderation_settings["pinned_at"].as_string()  # type: ignore[index]
    return (case((pinned.is_(None), 1), else_=0), pinned.asc())


async def _is_org_admin(db: AsyncSession, user_id: int, org_id: int) -> bool:
    if not user_id:
        return False
    from src.security.org_auth import is_org_admin

    return await is_org_admin(user_id, org_id, db)


async def is_in_usergroup(db: AsyncSession, user_id: int, org_id: int, usergroup_uuid: Optional[str]) -> bool:
    if not user_id or not usergroup_uuid:
        return False
    row = (await db.execute(
        select(UserGroupUser.id)
        .join(UserGroup, UserGroup.id == UserGroupUser.usergroup_id)
        .where(
            UserGroup.usergroup_uuid == usergroup_uuid,
            UserGroup.org_id == org_id,
            UserGroupUser.user_id == user_id,
        )
    )).first()
    return row is not None


async def can_post(db: AsyncSession, user_id: int, community: Community) -> bool:
    """Pode publicar neste espaço (sem contar a leitura, checada à parte)?"""
    if not user_id:
        return False
    if post_policy(community) != POST_POLICY_GROUP:
        return True
    if await _is_org_admin(db, user_id, community.org_id):
        return True
    return await is_in_usergroup(db, user_id, community.org_id, post_usergroup_uuid(community))


async def ensure_can_post(db: AsyncSession, user_id: int, community: Community) -> None:
    if not await can_post(db, user_id, community):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "COMMUNITY_POST_RESTRICTED",
                "message": "Only the authors of this space can publish here.",
            },
        )


async def eh_lider_do_espaco(db: AsyncSession, user_id: int, community: Community) -> bool:
    """Admin da org ou mantenedor do espaço (a regra de fixar post e de aviso)."""
    if not user_id:
        return False
    from src.security.rbac import authorization_verify_based_on_org_admin_status

    # O checador só usa o ``request`` para log; a regra olha usuário e org.
    return bool(await authorization_verify_based_on_org_admin_status(
        None, user_id, "update", community.community_uuid, db  # type: ignore[arg-type]
    ))


async def can_comment(db: AsyncSession, user_id: int, community: Community) -> bool:
    if not user_id:
        return False
    if not comments_disabled(community):
        return True
    return await _is_org_admin(db, user_id, community.org_id)


async def ensure_can_comment(db: AsyncSession, user_id: int, community: Community) -> None:
    if not await can_comment(db, user_id, community):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "COMMUNITY_COMMENTS_DISABLED",
                "message": "Comments are turned off in this space.",
            },
        )


def validate_space_settings(settings: Optional[dict], previous: Any = None) -> Optional[dict]:
    """Normaliza as chaves v5 que chegam pelo PUT da comunidade."""
    if settings is None:
        return None
    out = dict(settings)
    if "post_policy" in out:
        if out["post_policy"] not in (None, *POST_POLICIES):
            raise HTTPException(status_code=422, detail="post_policy must be 'all' or 'group'")
    for key in ("comments_disabled", "not_shareable"):
        if key in out and out[key] is not None:
            out[key] = bool(out[key])
    if "pinned_at" in out:
        out["pinned_at"] = normalize_pinned_at(out["pinned_at"], previous)
    if out.get("post_policy") == POST_POLICY_GROUP and not out.get("post_usergroup_uuid"):
        raise HTTPException(status_code=422, detail="Choose the user group that can publish in this space")
    return out


async def validate_space_usergroup(db: AsyncSession, org_id: int, settings: Optional[dict]) -> None:
    """O grupo de quem publica precisa ser desta org."""
    uuid = (settings or {}).get("post_usergroup_uuid")
    if not uuid:
        return
    group = (await db.execute(
        select(UserGroup).where(UserGroup.usergroup_uuid == uuid, UserGroup.org_id == org_id)
    )).scalars().first()
    if not group:
        raise HTTPException(status_code=422, detail="User group not found in this organization")


# ---------------------------------------------------------------------------
# Compartilhar (N44)
# ---------------------------------------------------------------------------


def community_group_restricted_clause():
    """Condição SQL: o espaço está ligado a um grupo de usuários (área restrita).

    Mesma regra de ``community_is_shareable``, em forma de consulta, para listas.
    """
    return exists().where(UserGroupResource.resource_uuid == Community.community_uuid)


async def community_is_shareable(db: AsyncSession, community: Community) -> bool:
    if not community.public or community.course_id is not None:
        return False
    if not_shareable(community):
        return False
    restricted = (await db.execute(
        select(UserGroupResource.id).where(UserGroupResource.resource_uuid == community.community_uuid)
    )).first()
    return restricted is None


async def discussion_share_eligible(db: AsyncSession, discussion: Discussion, community: Community) -> bool:
    """O post pode ganhar link público, sem contar a escolha do autor."""
    if (discussion.visibility or DISCUSSION_VISIBILITY_PUBLIC) != DISCUSSION_VISIBILITY_PUBLIC:
        return False
    # Fora do ar pela moderação (denúncias ou filtro de termos): nunca sai.
    if discussion.moderation_state:
        return False
    if (discussion.label or "") in NEVER_SHARE_LABELS:
        return False
    return await community_is_shareable(db, community)


async def discussion_is_shareable(db: AsyncSession, discussion: Discussion, community: Community) -> bool:
    if discussion.share_disabled:
        return False
    return await discussion_share_eligible(db, discussion, community)


async def author_is_adult(db: AsyncSession, discussion: Discussion) -> bool:
    """O autor do post é adulto hoje (N55: mês desconhecido ou inválido = menor)."""
    from src.services.communities.consentimento import is_adult

    row = (await db.execute(
        select(User.birth_month, User.birth_day).where(User.id == discussion.author_id)
    )).first()
    if row is None:
        return False
    return is_adult(row[0], date.today(), row[1])


async def leitura_completa_vale(db: AsyncSession, discussion: Discussion, community: Optional[Community]) -> bool:
    """Leitura completa do link público (N59), conferida a cada leitura.

    Vale só se o autor ligou a opção, o post **ainda** é compartilhável e o
    autor **ainda** é adulto. Única regra usada pelo ``/compartilhado`` e pelas
    imagens do post para o visitante; não copie.
    """
    if not discussion.leitura_completa_publica or community is None:
        return False
    if not await discussion_is_shareable(db, discussion, community):
        return False
    return await author_is_adult(db, discussion)
