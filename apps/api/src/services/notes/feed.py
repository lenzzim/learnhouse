"""Caderno — feed de mudanças ``GET /notes/sync`` (design §6.3).

O aparelho guarda o ``cursor`` da última chamada e pede só o que mudou
depois dele: notas (inclusive na lixeira), coleções e lápides de exclusões
definitivas, tudo em ordem de ``change_seq``.

A ordem das leituras importa: o contador da pessoa é lido ANTES das linhas e
só entram linhas com ``change_seq <= contador``. Uma gravação que ainda não
fez commit tem número maior que o lido (a reserva trava a linha do contador
até o commit), então ela aparece inteira na próxima chamada, nunca pela
metade nem pulada.
"""

from typing import List, Tuple

from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.notes import (
    CollectionSyncItem,
    Note,
    NoteCollection,
    NoteSyncCounter,
    NoteSyncItem,
    NoteTombstone,
    SyncResponse,
    TombstoneItem,
)
from src.services.notes.notes import (
    CurrentUser,
    _collection_uuids,
    _props_out,
    _tags_by_note,
    require_member,
    require_user_id,
)


async def _counter(db: AsyncSession, user_id: int) -> Tuple[int, int]:
    row = (await db.execute(
        select(NoteSyncCounter.last_seq, NoteSyncCounter.purged_through)
        .where(NoteSyncCounter.user_id == user_id)
    )).first()
    if row is None:
        return 0, 0
    return int(row[0] or 0), int(row[1] or 0)


async def sync_feed(db: AsyncSession, current_user: CurrentUser, org_id: int, since: int, limit: int) -> SyncResponse:
    user_id = await require_user_id(current_user)
    await require_member(db, user_id, org_id)

    last_seq, purged_through = await _counter(db, user_id)
    if since > last_seq or 0 < since < purged_through:
        # cursor de outro banco (backup restaurado) ou mais velho que as
        # lápides guardadas: o aparelho precisa baixar tudo de novo
        return SyncResponse(cursor=0, has_more=False, full_resync=True)

    notes = list((await db.execute(
        select(Note).where(
            Note.user_id == user_id, Note.org_id == org_id,
            Note.change_seq > since, Note.change_seq <= last_seq,
        ).order_by(Note.change_seq).limit(limit + 1)
    )).scalars().all())
    cols = list((await db.execute(
        select(NoteCollection).where(
            NoteCollection.user_id == user_id, NoteCollection.org_id == org_id,
            NoteCollection.change_seq > since, NoteCollection.change_seq <= last_seq,
        ).order_by(NoteCollection.change_seq).limit(limit + 1)
    )).scalars().all())
    tombs: List[NoteTombstone] = []
    if since > 0:
        # na primeira carga não há o que apagar no aparelho
        tombs = list((await db.execute(
            select(NoteTombstone).where(
                NoteTombstone.user_id == user_id, NoteTombstone.org_id == org_id,
                NoteTombstone.change_seq > since, NoteTombstone.change_seq <= last_seq,
            ).order_by(NoteTombstone.change_seq).limit(limit + 1)
        )).scalars().all())

    merged = sorted(
        [("note", n) for n in notes] + [("col", c) for c in cols] + [("tomb", t) for t in tombs],
        key=lambda pair: pair[1].change_seq,
    )
    has_more = len(merged) > limit
    kept = merged[:limit]
    cursor = kept[-1][1].change_seq if has_more else last_seq

    kept_notes = [obj for kind, obj in kept if kind == "note"]
    kept_cols = [obj for kind, obj in kept if kind == "col"]
    kept_tombs = [obj for kind, obj in kept if kind == "tomb"]

    tags = await _tags_by_note(db, [n.id for n in kept_notes])
    col_uuids = await _collection_uuids(
        db, [n.collection_id for n in kept_notes] + [c.parent_id for c in kept_cols]
    )

    return SyncResponse(
        notes=[
            NoteSyncItem(
                note_uuid=n.note_uuid, org_id=n.org_id, title=n.title, content_json=n.content_json or "",
                kind=n.kind, tcd_date=n.tcd_date,
                collection_uuid=col_uuids.get(n.collection_id) if n.collection_id else None,
                visibility=n.visibility, properties=_props_out(n.properties), tags=tags.get(n.id, []),
                day=n.day or None, created_day=n.created_day or None,
                revision=n.revision or 1, editor_schema=n.editor_schema or 1, change_seq=n.change_seq,
                created_at=n.created_at, updated_at=n.updated_at, deleted_at=n.deleted_at,
            )
            for n in kept_notes
        ],
        collections=[
            CollectionSyncItem(
                collection_uuid=c.collection_uuid, name=c.name,
                parent_uuid=col_uuids.get(c.parent_id) if c.parent_id else None,
                position=c.position, revision=c.revision or 1, change_seq=c.change_seq,
                created_at=c.created_at, updated_at=c.updated_at,
            )
            for c in kept_cols
        ],
        tombstones=[
            TombstoneItem(uuid=t.uuid, kind=t.kind, change_seq=t.change_seq, deleted_at=t.deleted_at)
            for t in kept_tombs
        ],
        cursor=cursor,
        has_more=has_more,
    )
