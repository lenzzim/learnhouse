"""Caderno — base da sincronização offline (design §6.3).

- ``revision`` de nota e coleção: começa em 1 e sobe a cada gravação; o
  cliente manda ``base_revision`` e o servidor recusa (409) se mudou.
- ``change_seq``: posição da mudança no feed ``/notes/sync``. Vem de um
  contador POR PESSOA (``note_sync_counter``), reservado com UPDATE logo antes
  do commit. A linha fica travada até o commit, então duas gravações da mesma
  pessoa nunca fazem commit fora da ordem dos números, e um aparelho que lê o
  feed no meio delas não pula nenhuma (com uma sequência global isso podia
  acontecer).
- Lápides (``note_tombstone``): nota ou coleção apagada de vez, por 90 dias.

Este módulo não importa ``services/notes/notes.py`` (que importa este).
"""

import re
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Sequence

from fastapi import HTTPException
from sqlalchemy import delete, func, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.notes import TOMBSTONE_DAYS, Note, NoteCollection, NoteSyncCounter, NoteTombstone

_UUID4 = r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
_CLIENT_UUID_RE = {
    "note": re.compile(rf"^note_{_UUID4}$"),
    "notecol": re.compile(rf"^notecol_{_UUID4}$"),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_client_uuid(value: str, prefix: str) -> str:
    """uuid gerado no aparelho: ``note_<uuid4>`` ou ``notecol_<uuid4>``, minúsculo."""
    pattern = _CLIENT_UUID_RE[prefix]
    if not isinstance(value, str) or not pattern.match(value):
        raise HTTPException(status_code=422, detail=f"Invalid {prefix} uuid")
    return value


async def reserve_seqs(db: AsyncSession, user_id: int, n: int) -> List[int]:
    """Reserva ``n`` números seguidos da pessoa (em ordem crescente).

    A linha do contador fica travada até o commit da transação em curso.
    """
    if n <= 0:
        return []
    bump = (
        update(NoteSyncCounter)
        .where(NoteSyncCounter.user_id == user_id)
        .values(last_seq=NoteSyncCounter.last_seq + n)
    )
    res = await db.execute(bump)
    if not res.rowcount:
        try:
            async with db.begin_nested():
                db.add(NoteSyncCounter(user_id=user_id, last_seq=n, purged_through=0))
        except IntegrityError:
            # outra transação criou a linha ao mesmo tempo
            await db.execute(bump)
    last = (await db.execute(
        select(NoteSyncCounter.last_seq).where(NoteSyncCounter.user_id == user_id)
    )).scalar_one()
    return list(range(last - n + 1, last + 1))


async def _assign(db: AsyncSession, items: Sequence, created: bool) -> None:
    by_user: "OrderedDict[int, list]" = OrderedDict()
    for it in items:
        by_user.setdefault(it.user_id, []).append(it)
    for user_id, group in by_user.items():
        seqs = await reserve_seqs(db, user_id, len(group))
        for it, seq in zip(group, seqs):
            it.revision = 1 if created else (it.revision or 0) + 1
            it.change_seq = seq
            db.add(it)


async def touch_notes(db: AsyncSession, notes: Sequence[Note], *, created: bool = False) -> None:
    """Revisão nova e posição no feed para cada nota (chamar logo antes do commit)."""
    await _assign(db, notes, created)


async def touch_collections(db: AsyncSession, cols: Sequence[NoteCollection], *, created: bool = False) -> None:
    await _assign(db, cols, created)


async def add_tombstones(db: AsyncSession, user_id: int, org_id: int, kind: str, uuids: Sequence[str]) -> None:
    if not uuids:
        return
    now = _now_iso()
    seqs = await reserve_seqs(db, user_id, len(uuids))
    for uuid, seq in zip(uuids, seqs):
        db.add(NoteTombstone(uuid=uuid, kind=kind, user_id=user_id, org_id=org_id, change_seq=seq, deleted_at=now))


async def purge_old_tombstones(
    db: AsyncSession,
    user_id: Optional[int] = None,
    now: Optional[datetime] = None,
    days: int = TOMBSTONE_DAYS,
) -> int:
    """Apaga lápides com mais de ``days`` dias e grava, por pessoa, até que
    ``change_seq`` elas foram apagadas (cursor mais antigo → ressincronização)."""
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=days)).isoformat()
    stmt = select(NoteTombstone.user_id, func.max(NoteTombstone.change_seq), func.count()).where(
        NoteTombstone.deleted_at < cutoff
    ).group_by(NoteTombstone.user_id)
    if user_id is not None:
        stmt = stmt.where(NoteTombstone.user_id == user_id)
    rows = (await db.execute(stmt)).all()
    total = 0
    for uid, max_seq, count in rows:
        await db.execute(delete(NoteTombstone).where(
            NoteTombstone.user_id == uid, NoteTombstone.deleted_at < cutoff
        ))
        counter = (await db.execute(
            select(NoteSyncCounter).where(NoteSyncCounter.user_id == uid)
        )).scalars().first()
        if counter is None:
            counter = NoteSyncCounter(user_id=uid, last_seq=max_seq, purged_through=max_seq)
        else:
            counter.purged_through = max(counter.purged_through or 0, max_seq)
        db.add(counter)
        total += count
    return total
