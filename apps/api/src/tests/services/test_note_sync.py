"""Caderno — base da sincronização (design §6.3): contador por pessoa,
revisões, lápides e o preenchimento da migração ``d5e7f9a1b3c6``."""

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid1, uuid4

import pytest
from fastapi import HTTPException
from sqlmodel import select

from src.db.communities.discussions import Discussion  # noqa: F401 (FK de note no metadata)
from src.db.notes import Note, NoteCollection, NoteSyncCounter, NoteTombstone
from src.services.notes.sync import (
    add_tombstones,
    purge_old_tombstones,
    reserve_seqs,
    touch_collections,
    touch_notes,
    validate_client_uuid,
)

NOW = "2026-12-11T12:00:00+00:00"


def _note(user_id, n=0, **extra):
    return Note(
        note_uuid=f"note_{uuid4()}", user_id=user_id, org_id=1, title=f"n{n}",
        created_at=NOW, updated_at=NOW, **extra,
    )


def _col(user_id, **extra):
    return NoteCollection(
        collection_uuid=f"notecol_{uuid4()}", user_id=user_id, org_id=1, name="c",
        created_at=NOW, updated_at=NOW, **extra,
    )


async def _counter(db, user_id):
    return (await db.execute(select(NoteSyncCounter).where(NoteSyncCounter.user_id == user_id))).scalars().first()


async def test_reserve_seqs_per_user(db, admin_user, regular_user):
    assert await reserve_seqs(db, 1, 1) == [1]
    assert await reserve_seqs(db, 1, 3) == [2, 3, 4]
    assert await reserve_seqs(db, 2, 1) == [1]
    await db.commit()
    assert (await _counter(db, 1)).last_seq == 4


async def test_touch_notes_revision_and_seq(db, regular_user):
    note = _note(2)
    db.add(note)
    await db.flush()
    await touch_notes(db, [note], created=True)
    await db.commit()
    assert (note.revision, note.change_seq) == (1, 1)
    await touch_notes(db, [note])
    await db.commit()
    assert (note.revision, note.change_seq) == (2, 2)


async def test_touch_mixed_tables_share_counter(db, regular_user):
    note, col = _note(2), _col(2)
    db.add_all([note, col])
    await db.flush()
    await touch_notes(db, [note], created=True)
    await touch_collections(db, [col], created=True)
    await add_tombstones(db, 2, 1, "note", [f"note_{uuid4()}"])
    await db.commit()
    tomb = (await db.execute(select(NoteTombstone))).scalars().one()
    assert (note.change_seq, col.change_seq, tomb.change_seq) == (1, 2, 3)
    assert col.revision == 1


def test_validate_client_uuid():
    good = f"note_{uuid4()}"
    assert validate_client_uuid(good, "note") == good
    col = f"notecol_{uuid4()}"
    assert validate_client_uuid(col, "notecol") == col
    for bad in ["note_123", str(uuid4()), f"notecol_{uuid4()}", f"note_{uuid1()}", f"note_{str(uuid4()).upper()}"]:
        with pytest.raises(HTTPException) as exc:
            validate_client_uuid(bad, "note")
        assert exc.value.status_code == 422


async def test_purge_old_tombstones_records_boundary(db, regular_user):
    await add_tombstones(db, 2, 1, "note", [f"note_{uuid4()}"])
    await add_tombstones(db, 2, 1, "note", [f"note_{uuid4()}"])
    await db.commit()
    old, new = (await db.execute(select(NoteTombstone).order_by(NoteTombstone.change_seq))).scalars().all()
    old.deleted_at = (datetime.now(timezone.utc) - timedelta(days=91)).isoformat()
    db.add(old)
    await db.commit()
    assert await purge_old_tombstones(db, user_id=2) == 1
    await db.commit()
    left = (await db.execute(select(NoteTombstone))).scalars().all()
    assert [t.uuid for t in left] == [new.uuid]
    assert (await _counter(db, 2)).purged_through == 1


def _load_migration():
    path = Path(__file__).resolve().parents[3] / "migrations" / "versions" / "d5e7f9a1b3c6_sincronia_caderno.py"
    spec = importlib.util.spec_from_file_location("mig_sincronia", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


async def test_migration_backfill(db, admin_user, regular_user):
    mig = _load_migration()
    n1, n2, n3 = _note(1, 1), _note(2, 2), _note(1, 3)
    c1, c2 = _col(1), _col(2)
    db.add_all([n1, n2, n3, c1, c2])
    await db.commit()
    await db.run_sync(lambda s: mig._backfill(s.connection()))
    await db.commit()
    for obj in (n1, n2, n3, c1, c2):
        await db.refresh(obj)
    assert (n1.change_seq, n3.change_seq, c1.change_seq) == (1, 2, 3)
    assert (n2.change_seq, c2.change_seq) == (1, 2)
    assert {n1.revision, n2.revision, c1.revision} == {1}
    assert (await _counter(db, 1)).last_seq == 3
    assert (await _counter(db, 2)).last_seq == 2
    # idempotente
    await db.run_sync(lambda s: mig._backfill(s.connection()))
    await db.commit()
    await db.refresh(n3)
    assert n3.change_seq == 2
    assert (await _counter(db, 1)).last_seq == 3
