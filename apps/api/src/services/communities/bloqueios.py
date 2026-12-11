"""Bloquear pessoas (requisito das lojas para conteúdo gerado por usuário).

Regras, todas checadas no servidor:

- **Silencioso**: quem foi bloqueado não recebe aviso nenhum.
- Para **quem bloqueou**, somem os posts e comentários do bloqueado em
  todas as listagens (espaços, feed de quem sigo, perfil, salvos, busca) e a
  leitura direta de um post dele responde 404. Notificações vindas do
  bloqueado (menções) deixam de ser criadas e as antigas somem da lista.
- Na **página Pessoas** o bloqueio vale nos dois sentidos: um não aparece
  para o outro, ninguém segue ninguém e um não consegue mencionar o outro.
  Para o bloqueado, isso é indistinguível de a pessoa ter desligado o perfil.
- Bloquear desfaz o "seguir" nos dois sentidos.
- O **bloqueado não comenta nem reage** no que é de quem o bloqueou (ajuste
  A3 da N53); continua lendo os posts do espaço, que é coletivo.

Este módulo só depende dos modelos, para poder ser usado por ``social``,
``discussions``, ``comments`` e ``membros`` sem import circular.
"""

from __future__ import annotations

from datetime import datetime
from typing import Iterable, List, Optional, Set, Union

from fastapi import HTTPException
from sqlalchemy import or_
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.moderacao import BlockedPersonRead, BlockState, UserBlock
from src.db.communities.social import UserFollow
from src.db.users import AnonymousUser, APITokenUser, PublicUser, User

CurrentUser = Union[PublicUser, AnonymousUser, APITokenUser]


def _now() -> str:
    return str(datetime.now())


async def blocked_ids(db: AsyncSession, viewer_id: int, org_id: int) -> Set[int]:
    """Quem ``viewer_id`` bloqueou nesta org."""
    if not viewer_id:
        return set()
    rows = (await db.execute(
        select(UserBlock.blocked_id).where(UserBlock.blocker_id == viewer_id, UserBlock.org_id == org_id)
    )).scalars().all()
    return set(rows)


async def relation_ids(db: AsyncSession, viewer_id: int, org_id: int) -> Set[int]:
    """Quem ``viewer_id`` bloqueou ou quem bloqueou ``viewer_id`` (página
    Pessoas, seguir e menções valem nos dois sentidos)."""
    if not viewer_id:
        return set()
    rows = (await db.execute(
        select(UserBlock.blocker_id, UserBlock.blocked_id).where(
            UserBlock.org_id == org_id,
            or_(UserBlock.blocker_id == viewer_id, UserBlock.blocked_id == viewer_id),
        )
    )).all()
    out: Set[int] = set()
    for blocker, blocked in rows:
        out.add(blocked if blocker == viewer_id else blocker)
    out.discard(viewer_id)
    return out


INTERACTION_UNAVAILABLE = {
    "code": "INTERACTION_UNAVAILABLE",
    "message": "You can't interact with this content.",
}


async def ensure_can_interact(
    db: AsyncSession, viewer_id: Optional[int], owner_ids: Iterable[Optional[int]], org_id: int
) -> None:
    """Ajuste A3 da N53: quem foi bloqueado não comenta nem reage no que é de
    quem o bloqueou (post ou comentário). Continua lendo: o espaço é
    coletivo. Desfazer uma reação antiga continua livre (quem chama só checa
    ao acrescentar)."""
    if not viewer_id:
        return
    owners = {o for o in owner_ids if o and o != viewer_id}
    if not owners:
        return
    row = (await db.execute(
        select(UserBlock.id).where(
            UserBlock.blocker_id.in_(owners),  # type: ignore[attr-defined]
            UserBlock.blocked_id == viewer_id,
            UserBlock.org_id == org_id,
        )
    )).first()
    if row is not None:
        raise HTTPException(status_code=403, detail=INTERACTION_UNAVAILABLE)


async def has_blocked(db: AsyncSession, blocker_id: int, blocked_id: int, org_id: int) -> bool:
    if not blocker_id or not blocked_id:
        return False
    row = (await db.execute(
        select(UserBlock.id).where(
            UserBlock.blocker_id == blocker_id,
            UserBlock.blocked_id == blocked_id,
            UserBlock.org_id == org_id,
        )
    )).first()
    return row is not None


async def _member_by_uuid(db: AsyncSession, org_id: int, user_uuid: str) -> User:
    from src.services.communities.social import _is_member

    user = (await db.execute(select(User).where(User.user_uuid == user_uuid))).scalars().first()
    if not user or not await _is_member(db, user.id, org_id):
        raise HTTPException(status_code=404, detail="Person not found")
    return user


async def block_person(db: AsyncSession, current_user: CurrentUser, org_id: int, user_uuid: str) -> BlockState:
    from src.services.communities.social import _require_member, _throttle_or_429

    viewer_id = await _require_member(db, current_user, org_id)
    _throttle_or_429(f"social_block:{viewer_id}", 30, 60)
    user = await _member_by_uuid(db, org_id, user_uuid)
    if user.id == viewer_id:
        raise HTTPException(status_code=422, detail="You cannot block yourself")
    if not await has_blocked(db, viewer_id, user.id, org_id):
        db.add(UserBlock(blocker_id=viewer_id, blocked_id=user.id, org_id=org_id, creation_date=_now()))
    # Bloquear desfaz o seguir nos dois sentidos.
    follows = (await db.execute(
        select(UserFollow).where(
            UserFollow.org_id == org_id,
            or_(
                (UserFollow.follower_id == viewer_id) & (UserFollow.followed_id == user.id),
                (UserFollow.follower_id == user.id) & (UserFollow.followed_id == viewer_id),
            ),
        )
    )).scalars().all()
    for f in follows:
        await db.delete(f)
    await db.commit()
    return BlockState(blocked=True)


async def unblock_person(db: AsyncSession, current_user: CurrentUser, org_id: int, user_uuid: str) -> BlockState:
    from src.services.communities.social import _require_member

    viewer_id = await _require_member(db, current_user, org_id)
    user = (await db.execute(select(User).where(User.user_uuid == user_uuid))).scalars().first()
    if user:
        row = (await db.execute(
            select(UserBlock).where(
                UserBlock.blocker_id == viewer_id, UserBlock.blocked_id == user.id, UserBlock.org_id == org_id
            )
        )).scalars().first()
        if row:
            await db.delete(row)
            await db.commit()
    return BlockState(blocked=False)


async def list_blocked(db: AsyncSession, current_user: CurrentUser, org_id: int) -> List[BlockedPersonRead]:
    """"Pessoas bloqueadas" (só a própria pessoa vê a sua lista)."""
    from src.services.communities.social import _require_member

    viewer_id = await _require_member(db, current_user, org_id)
    rows = (await db.execute(
        select(User, UserBlock.creation_date)
        .join(UserBlock, UserBlock.blocked_id == User.id)
        .where(UserBlock.blocker_id == viewer_id, UserBlock.org_id == org_id)
        .order_by(UserBlock.creation_date.desc())  # type: ignore[union-attr]
    )).all()
    return [
        BlockedPersonRead(
            user_uuid=u.user_uuid,
            username=u.username,
            first_name=u.first_name or "",
            last_name=u.last_name or "",
            avatar_image=u.avatar_image or "",
            creation_date=created or "",
        )
        for u, created in rows
    ]
