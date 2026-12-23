"""Caderno Bíblico — API de notas (/api/v1/notes).

O requisito central é privacidade (fé é dado sensível, LGPD art. 11): toda
rota devolve só as notas da própria pessoa; admin da org, moderadores, outros
membros, visitantes e tokens de API recebem 404/401/403 e nunca o conteúdo.
Notas compartilhadas só são lidas com um token válido (hash SHA-256, revogação
imediata) ou, no escopo "members", por membros logados da org.
"""

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from src.core.events.database import get_db_session
from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.notes import Note, NoteCollection, NoteShare, NoteTombstone
from src.db.user_organizations import UserOrganization
from src.db.users import AnonymousUser, APITokenUser, PublicUser, User
from src.routers.notes import router as notes_router
from src.security.auth import get_current_user
from src.tests.services.legal_apoio import aceitar
from src.services.notes.notes import purge_expired_trash
from src.services.notes.sync import purge_old_tombstones


def _doc(text):
    return json.dumps({"type": "doc", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": text}]}
    ]})


async def _make_user(db, *, id, username, org_id, role_id):
    u = User(
        id=id, username=username, first_name=username.capitalize(), last_name="X",
        email=f"{username}@test.com", password="hashed", user_uuid=f"user_{username}",
        creation_date=str(datetime.now()), update_date=str(datetime.now()),
    )
    db.add(u)
    await db.commit()
    if org_id is not None:
        db.add(UserOrganization(
            user_id=id, org_id=org_id, role_id=role_id,
            creation_date=str(datetime.now()), update_date=str(datetime.now()),
        ))
        await db.commit()
    return PublicUser(id=u.id, username=u.username, first_name=u.first_name, last_name=u.last_name,
                      email=u.email, user_uuid=u.user_uuid)


class _Switch:
    def __init__(self, user):
        self.user = user

    def __call__(self):
        return self.user


@pytest.fixture
async def env(db, org, other_org, admin_user, regular_user, user_role):
    other = await _make_user(db, id=3, username="outro", org_id=org.id, role_id=user_role.id)
    outsider = await _make_user(db, id=4, username="estranho", org_id=other_org.id, role_id=user_role.id)
    for _u in (regular_user, admin_user, other, outsider):
        await aceitar(db, _u.id)  # publicar exige aceite atual (N60)
    switch = _Switch(regular_user)
    app = FastAPI()
    app.include_router(notes_router, prefix="/api/v1/notes")
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_current_user] = switch
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield {
            "c": client,
            "as": switch,
            "author": regular_user,
            "admin": admin_user,
            "other": other,
            "outsider": outsider,
            "anon": AnonymousUser(),
            "token": APITokenUser(id=99, org_id=org.id, created_by_user_id=regular_user.id),
            "db": db,
        }
    app.dependency_overrides.clear()


async def _create(e, title="Graça", text="corpo", **extra):
    e["as"].user = e["author"]
    res = await e["c"].post("/api/v1/notes", json={"org_id": 1, "title": title, "content_json": _doc(text), **extra})
    assert res.status_code == 200, res.text
    return res.json()


def _strangers(e):
    return [e["other"], e["admin"], e["outsider"]]


# ---------------------------------------------------------------------------
# CRUD + parse-on-save
# ---------------------------------------------------------------------------


class TestCrud:
    @pytest.mark.asyncio
    async def test_create_read_update_parse(self, env):
        e = env
        n = await _create(e, title="Estudo", text="Ver [[Graça]] e #oração, #Fé")
        assert n["note_uuid"].startswith("note_")
        assert n["visibility"] == "private"
        assert n["kind"] == "note"
        assert sorted(n["tags"]) == ["Fé", "oração"]
        assert n["links"] == [{"target_title": "Graça", "target_note_uuid": None}]

        target = await _create(e, title="graça", text="alvo")
        got = (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}")).json()
        # link pendente resolvido quando a nota-alvo nasce
        assert got["links"][0]["target_note_uuid"] == target["note_uuid"]

        res = await e["c"].put(f"/api/v1/notes/{n['note_uuid']}", json={
            "title": "Estudo 2", "content_json": _doc("Só #paz"),
            "bible_refs": [{"book": "JHN", "chapter": 3, "verse_start": 16}, {"book": "ZZZ", "chapter": 1}],
        })
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["title"] == "Estudo 2"
        assert body["tags"] == ["paz"]
        assert body["links"] == []
        assert body["bible_refs"] == [{"book": "JHN", "chapter": 3, "verse_start": 16, "verse_end": None}]

        # bible_refs omitido: mantém
        res = await e["c"].put(f"/api/v1/notes/{n['note_uuid']}", json={"title": "Estudo 3"})
        assert len(res.json()["bible_refs"]) == 1

    @pytest.mark.asyncio
    async def test_limits_and_kind(self, env):
        e = env
        r = await e["c"].post("/api/v1/notes", json={"org_id": 1, "title": "x" * 301})
        assert r.status_code == 422
        r = await e["c"].post("/api/v1/notes", json={"org_id": 1, "content_json": "x" * 1_000_001})
        assert r.status_code == 422
        r = await e["c"].post("/api/v1/notes", json={"org_id": 1, "kind": "tcd"})
        assert r.status_code == 422

    @pytest.mark.asyncio
    async def test_org_membership_required(self, env):
        e = env
        e["as"].user = e["outsider"]
        r = await e["c"].post("/api/v1/notes", json={"org_id": 1, "title": "x"})
        assert r.status_code == 403
        r = await e["c"].get("/api/v1/notes", params={"org_id": 1})
        assert r.status_code == 403

    @pytest.mark.asyncio
    async def test_list_filters_and_search(self, env):
        e = env
        col = (await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "Virtudes"})).json()
        a = await _create(e, title="Paciência", text="esperar em Deus #virtude", collection_uuid=col["collection_uuid"])
        await _create(e, title="Outra", text="nada aqui")
        r = (await e["c"].get("/api/v1/notes", params={"org_id": 1})).json()
        assert r["total"] == 2 and r["page"] == 1 and r["limit"] == 50
        r = (await e["c"].get("/api/v1/notes", params={"org_id": 1, "collection_uuid": col["collection_uuid"]})).json()
        assert [i["note_uuid"] for i in r["items"]] == [a["note_uuid"]]
        r = (await e["c"].get("/api/v1/notes", params={"org_id": 1, "collection_uuid": "none"})).json()
        assert [i["title"] for i in r["items"]] == ["Outra"]
        r = (await e["c"].get("/api/v1/notes", params={"org_id": 1, "tag": "VIRTUDE"})).json()
        assert [i["title"] for i in r["items"]] == ["Paciência"]
        r = (await e["c"].get("/api/v1/notes", params={"org_id": 1, "q": "ESPERAR deus"})).json()
        assert [i["title"] for i in r["items"]] == ["Paciência"]
        assert r["items"][0]["excerpt"].startswith("esperar")
        r = (await e["c"].get("/api/v1/notes", params={"org_id": 1, "kind": "tcd"})).json()
        assert r["total"] == 0
        r = (await e["c"].get("/api/v1/notes", params={"org_id": 1, "limit": 1, "page": 2})).json()
        assert r["total"] == 2 and len(r["items"]) == 1

    @pytest.mark.asyncio
    async def test_resolve(self, env):
        e = env
        n = await _create(e, title="Santificação")
        r = await e["c"].get("/api/v1/notes/resolve", params={"org_id": 1, "title": "santificação"})
        assert r.status_code == 200 and r.json()["note_uuid"] == n["note_uuid"]
        r = await e["c"].get("/api/v1/notes/resolve", params={"org_id": 1, "title": "nope"})
        assert r.status_code == 404
        e["as"].user = e["other"]
        r = await e["c"].get("/api/v1/notes/resolve", params={"org_id": 1, "title": "santificação"})
        assert r.status_code == 404


# ---------------------------------------------------------------------------
# Privacidade: ninguém além do dono
# ---------------------------------------------------------------------------


class TestPrivacy:
    @pytest.mark.asyncio
    async def test_strangers_get_404_on_every_note_path(self, env):
        e = env
        n = await _create(e, title="Segredo", text="confissão #pessoal")
        u = n["note_uuid"]
        for user in _strangers(e):
            e["as"].user = user
            calls = [
                e["c"].get(f"/api/v1/notes/{u}"),
                e["c"].put(f"/api/v1/notes/{u}", json={"title": "hack"}),
                e["c"].delete(f"/api/v1/notes/{u}"),
                e["c"].post(f"/api/v1/notes/{u}/restore"),
                e["c"].delete(f"/api/v1/notes/{u}/permanent"),
                e["c"].get(f"/api/v1/notes/{u}/backlinks"),
                e["c"].get(f"/api/v1/notes/{u}/export"),
                e["c"].get(f"/api/v1/notes/{u}/shares"),
                e["c"].post(f"/api/v1/notes/{u}/shares", json={"scope": "anyone_with_link"}),
                e["c"].post(f"/api/v1/notes/{u}/publish", json={"community_uuid": "community_x"}),
            ]
            for coro in calls:
                r = await coro
                assert r.status_code == 404, (user.username, r.request.url, r.status_code)
                assert "confiss" not in r.text
        e["as"].user = e["author"]
        assert (await e["c"].get(f"/api/v1/notes/{u}")).json()["title"] == "Segredo"

    @pytest.mark.asyncio
    async def test_anon_and_api_token_rejected(self, env):
        e = env
        n = await _create(e)
        for user, codes in ((e["anon"], {401, 403}), (e["token"], {403})):
            e["as"].user = user
            for coro in (
                e["c"].get("/api/v1/notes", params={"org_id": 1}),
                e["c"].get(f"/api/v1/notes/{n['note_uuid']}"),
                e["c"].post("/api/v1/notes", json={"org_id": 1}),
                e["c"].get("/api/v1/notes/collections", params={"org_id": 1}),
                e["c"].get("/api/v1/notes/tags", params={"org_id": 1}),
                e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-21"}),
            ):
                r = await coro
                assert r.status_code in codes, (user, r.request.url, r.status_code)

    @pytest.mark.asyncio
    async def test_lists_tags_collections_scoped_per_user(self, env):
        e = env
        await _create(e, title="Minha", text="#segredo")
        await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "Pecados"})
        for user in (e["other"], e["admin"]):
            e["as"].user = user
            assert (await e["c"].get("/api/v1/notes", params={"org_id": 1})).json()["total"] == 0
            assert (await e["c"].get("/api/v1/notes", params={"org_id": 1, "q": "Minha"})).json()["total"] == 0
            assert (await e["c"].get("/api/v1/notes/tags", params={"org_id": 1})).json() == []
            assert (await e["c"].get("/api/v1/notes/collections", params={"org_id": 1})).json() == []
            tags = (await e["c"].get("/api/v1/notes/tags", params={"org_id": 1})).json()
            assert tags == []
        # tag/coleção de outra pessoa: 404
        e["as"].user = e["author"]
        tag = (await e["c"].get("/api/v1/notes/tags", params={"org_id": 1})).json()[0]
        col = (await e["c"].get("/api/v1/notes/collections", params={"org_id": 1})).json()[0]
        e["as"].user = e["other"]
        assert (await e["c"].put(f"/api/v1/notes/tags/{tag['tag_uuid']}", json={"name": "x"})).status_code == 404
        assert (await e["c"].put(f"/api/v1/notes/collections/{col['collection_uuid']}", json={"name": "x"})).status_code == 404
        assert (await e["c"].delete(f"/api/v1/notes/collections/{col['collection_uuid']}")).status_code == 404
        # nem usar a coleção alheia numa nota própria
        r = await e["c"].post("/api/v1/notes", json={"org_id": 1, "collection_uuid": col["collection_uuid"]})
        assert r.status_code == 404

    @pytest.mark.asyncio
    async def test_backlinks_do_not_leak_other_users(self, env):
        e = env
        target = await _create(e, title="Fé")
        src = await _create(e, title="Fonte", text="ligo [[Fé]]")
        # outra pessoa também tem uma nota que liga [[Fé]]
        e["as"].user = e["other"]
        r = await e["c"].post("/api/v1/notes", json={"org_id": 1, "title": "Dela", "content_json": _doc("[[Fé]]")})
        assert r.status_code == 200
        e["as"].user = e["author"]
        back = (await e["c"].get(f"/api/v1/notes/{target['note_uuid']}/backlinks")).json()
        assert [b["note_uuid"] for b in back] == [src["note_uuid"]]


# ---------------------------------------------------------------------------
# TCD
# ---------------------------------------------------------------------------


class TestTcd:
    @pytest.mark.asyncio
    async def test_get_or_create_idempotent(self, env):
        e = env
        r1 = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-20"})
        assert r1.status_code == 200, r1.text
        r2 = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-20"})
        assert r1.json()["note_uuid"] == r2.json()["note_uuid"]
        assert r1.json()["kind"] == "tcd" and r1.json()["tcd_date"] == "2026-11-20"
        assert r1.json()["title"] == "TCD — 20/11/2026"
        got = await e["c"].get("/api/v1/notes/tcd/2026-11-20", params={"org_id": 1})
        assert got.status_code == 200
        assert (await e["c"].get("/api/v1/notes/tcd/2026-11-19", params={"org_id": 1})).status_code == 404
        # outra pessoa tem o próprio TCD do mesmo dia
        e["as"].user = e["other"]
        assert (await e["c"].get("/api/v1/notes/tcd/2026-11-20", params={"org_id": 1})).status_code == 404
        r3 = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-20"})
        assert r3.json()["note_uuid"] != r1.json()["note_uuid"]

    @pytest.mark.asyncio
    async def test_trashed_tcd_is_restored(self, env):
        e = env
        r1 = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-18"})).json()
        await e["c"].delete(f"/api/v1/notes/{r1['note_uuid']}")
        r2 = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-18"})).json()
        assert r2["note_uuid"] == r1["note_uuid"] and r2["deleted_at"] is None

    @pytest.mark.asyncio
    async def test_invalid_dates(self, env):
        e = env
        future = (datetime.now(timezone.utc) + timedelta(days=3)).strftime("%Y-%m-%d")
        for d in ("2026-13-01", "ontem", future):
            r = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": d})
            assert r.status_code == 422, d

    @pytest.mark.asyncio
    async def test_calendar_and_streak(self, env):
        e = env
        for d in ("2026-11-21", "2026-11-20", "2026-11-19", "2026-11-15", "2026-10-31"):
            t = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": d})).json()
            await e["c"].put(f"/api/v1/notes/{t['note_uuid']}", json={"content_json": _doc("Sl 23")})
        r = (await e["c"].get("/api/v1/notes/tcd-calendar",
                              params={"org_id": 1, "month": "2026-11", "today": "2026-11-21"})).json()
        assert r["dates"] == ["2026-11-15", "2026-11-19", "2026-11-20", "2026-11-21"]
        assert r["streak"] == 3
        # streak ainda vale se hoje não foi escrito (termina ontem)
        r = (await e["c"].get("/api/v1/notes/tcd-calendar",
                              params={"org_id": 1, "month": "2026-11", "today": "2026-11-22"})).json()
        assert r["streak"] == 3
        r = (await e["c"].get("/api/v1/notes/tcd-calendar",
                              params={"org_id": 1, "month": "2026-11", "today": "2026-11-24"})).json()
        assert r["streak"] == 0
        assert (await e["c"].get("/api/v1/notes/tcd-calendar",
                                 params={"org_id": 1, "month": "2026-1"})).status_code == 422

    @pytest.mark.asyncio
    async def test_empty_tcd_does_not_count(self, env):
        e = env
        # dia 2 com texto, dia 3 criado mas vazio, dia 4 só com espaços: só o 2 conta
        t2 = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-02"})).json()
        await e["c"].put(f"/api/v1/notes/{t2['note_uuid']}", json={"content_json": _doc("Leitura do dia")})
        await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-03"})
        t4 = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-04"})).json()
        await e["c"].put(f"/api/v1/notes/{t4['note_uuid']}", json={"content_json": _doc("   ")})
        r = (await e["c"].get("/api/v1/notes/tcd-calendar",
                              params={"org_id": 1, "month": "2026-11", "today": "2026-11-03"})).json()
        assert r["dates"] == ["2026-11-02"]
        assert r["streak"] == 1
        r = (await e["c"].get("/api/v1/notes/tcd-calendar",
                              params={"org_id": 1, "month": "2026-11", "today": "2026-11-04"})).json()
        assert r["streak"] == 0
        # escrever no dia vazio passa a contar
        t3 = (await e["c"].get("/api/v1/notes/tcd/2026-11-03", params={"org_id": 1})).json()
        await e["c"].put(f"/api/v1/notes/{t3['note_uuid']}", json={"content_json": _doc("Jo 1")})
        r = (await e["c"].get("/api/v1/notes/tcd-calendar",
                              params={"org_id": 1, "month": "2026-11", "today": "2026-11-03"})).json()
        assert r["dates"] == ["2026-11-02", "2026-11-03"] and r["streak"] == 2


# ---------------------------------------------------------------------------
# Coleções e tags
# ---------------------------------------------------------------------------


class TestCollectionsTags:
    @pytest.mark.asyncio
    async def test_nested_collections(self, env):
        e = env
        a = (await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "Estudos"})).json()
        b = (await e["c"].post("/api/v1/notes/collections",
                               json={"org_id": 1, "name": "Pecados", "parent_uuid": a["collection_uuid"]})).json()
        assert b["parent_uuid"] == a["collection_uuid"]
        # ciclo
        r = await e["c"].put(f"/api/v1/notes/collections/{a['collection_uuid']}", json={"parent_uuid": b["collection_uuid"]})
        assert r.status_code == 422
        r = await e["c"].put(f"/api/v1/notes/collections/{b['collection_uuid']}", json={"name": "Pecado", "parent_uuid": ""})
        assert r.json()["parent_uuid"] is None and r.json()["name"] == "Pecado"
        await e["c"].put(f"/api/v1/notes/collections/{b['collection_uuid']}", json={"parent_uuid": a["collection_uuid"]})
        n = await _create(e, title="Em A", collection_uuid=a["collection_uuid"])
        cols = {c["name"]: c for c in (await e["c"].get("/api/v1/notes/collections", params={"org_id": 1})).json()}
        assert cols["Estudos"]["note_count"] == 1
        # mover nota para fora
        r = await e["c"].put(f"/api/v1/notes/{n['note_uuid']}", json={"collection_uuid": None})
        assert r.json()["collection_uuid"] is None
        await e["c"].put(f"/api/v1/notes/{n['note_uuid']}", json={"collection_uuid": a["collection_uuid"]})
        # apagar A: filhos sobem para a raiz, notas ficam sem coleção
        assert (await e["c"].delete(f"/api/v1/notes/collections/{a['collection_uuid']}")).status_code == 200
        cols = (await e["c"].get("/api/v1/notes/collections", params={"org_id": 1})).json()
        assert [(c["name"], c["parent_uuid"]) for c in cols] == [("Pecado", None)]
        assert (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}")).json()["collection_uuid"] is None

    @pytest.mark.asyncio
    async def test_tags_list_and_rename_rewrites_content(self, env):
        e = env
        n1 = await _create(e, title="Um", text="sobre #graca hoje")
        await _create(e, title="Dois", text="#graca e #graça")
        tags = {t["name"]: t for t in (await e["c"].get("/api/v1/notes/tags", params={"org_id": 1})).json()}
        assert tags["graca"]["count"] == 2 and tags["graça"]["count"] == 1
        r = await e["c"].put(f"/api/v1/notes/tags/{tags['graca']['tag_uuid']}", json={"name": "graça"})
        assert r.status_code == 200, r.text
        tags = (await e["c"].get("/api/v1/notes/tags", params={"org_id": 1})).json()
        assert [(t["name"], t["count"]) for t in tags] == [("graça", 2)]
        body = (await e["c"].get(f"/api/v1/notes/{n1['note_uuid']}")).json()
        assert "#graça hoje" in body["content_json"]
        assert body["tags"] == ["graça"]


# ---------------------------------------------------------------------------
# Lixeira
# ---------------------------------------------------------------------------


class TestTrash:
    @pytest.mark.asyncio
    async def test_trash_restore_purge(self, env):
        e = env
        n = await _create(e, title="Velha")
        assert (await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}")).json() == {"ok": True}
        assert (await e["c"].get("/api/v1/notes", params={"org_id": 1})).json()["total"] == 0
        trash = (await e["c"].get("/api/v1/notes", params={"org_id": 1, "trash": True})).json()
        assert [i["note_uuid"] for i in trash["items"]] == [n["note_uuid"]]
        # dono ainda lê da lixeira
        assert (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}")).json()["deleted_at"]
        r = await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/restore")
        assert r.status_code == 200 and r.json()["deleted_at"] is None
        # apagar de vez só a partir da lixeira
        assert (await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}/permanent")).status_code == 409
        await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}")
        assert (await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}/permanent")).status_code == 200
        assert (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}")).status_code == 404

    @pytest.mark.asyncio
    async def test_restore_after_30_days_fails_and_purge(self, env):
        e = env
        db = e["db"]
        old = await _create(e, title="Antiga")
        recent = await _create(e, title="Recente")
        await e["c"].delete(f"/api/v1/notes/{old['note_uuid']}")
        await e["c"].delete(f"/api/v1/notes/{recent['note_uuid']}")
        row = (await db.execute(select(Note).where(Note.note_uuid == old["note_uuid"]))).scalars().first()
        row.deleted_at = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
        db.add(row)
        await db.commit()
        assert (await e["c"].post(f"/api/v1/notes/{old['note_uuid']}/restore")).status_code == 410
        purged = await purge_expired_trash(db)
        assert purged == 1
        assert (await e["c"].get(f"/api/v1/notes/{old['note_uuid']}")).status_code == 404
        assert (await e["c"].get(f"/api/v1/notes/{recent['note_uuid']}")).status_code == 200


# ---------------------------------------------------------------------------
# Compartilhamento por link
# ---------------------------------------------------------------------------


class TestShares:
    @pytest.mark.asyncio
    async def test_anyone_with_link_flow(self, env):
        e = env
        n = await _create(e, title="Devocional", text="texto compartilhado")
        r = await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/shares", json={"scope": "anyone_with_link"})
        assert r.status_code == 200, r.text
        share = r.json()
        token = share["token"]
        assert len(token) >= 20 and share["share_uuid"].startswith("noteshare_")
        # token nunca é guardado em claro
        rows = (await e["db"].execute(select(NoteShare))).scalars().all()
        assert all(row.token_hash != token and len(row.token_hash) == 64 for row in rows)
        listed = (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}/shares")).json()
        assert listed and "token" not in listed[0] and "token_hash" not in listed[0]
        assert (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}")).json()["visibility"] == "link"

        e["as"].user = e["anon"]
        pub = await e["c"].get(f"/api/v1/notes/shared/{token}")
        assert pub.status_code == 200
        assert pub.json()["title"] == "Devocional" and pub.json()["author_name"] == "Regular"
        assert "note_uuid" not in pub.json()
        assert pub.headers["cache-control"] == "no-store"
        assert "noindex" in pub.headers["x-robots-tag"]
        assert pub.headers["referrer-policy"] == "no-referrer"
        assert (await e["c"].get(f"/api/v1/notes/shared/{token}x")).status_code == 404
        assert (await e["c"].get("/api/v1/notes/shared/abc")).status_code == 404

        e["as"].user = e["author"]
        rv = await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}/shares/{share['share_uuid']}")
        assert rv.status_code == 200
        e["as"].user = e["anon"]
        assert (await e["c"].get(f"/api/v1/notes/shared/{token}")).status_code == 404
        e["as"].user = e["author"]
        assert (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}")).json()["visibility"] == "private"
        assert (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}/shares")).json() == []

    @pytest.mark.asyncio
    async def test_expired_and_trashed(self, env):
        e = env
        n = await _create(e)
        token = (await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/shares",
                                   json={"scope": "anyone_with_link", "expires_in_days": 1})).json()["token"]
        row = (await e["db"].execute(select(NoteShare))).scalars().first()
        row.expires_at = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        e["db"].add(row)
        await e["db"].commit()
        e["as"].user = e["anon"]
        assert (await e["c"].get(f"/api/v1/notes/shared/{token}")).status_code == 404

        e["as"].user = e["author"]
        token2 = (await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/shares",
                                    json={"scope": "anyone_with_link"})).json()["token"]
        await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}")
        e["as"].user = e["anon"]
        assert (await e["c"].get(f"/api/v1/notes/shared/{token2}")).status_code == 404

    @pytest.mark.asyncio
    async def test_members_scope(self, env):
        e = env
        n = await _create(e)
        token = (await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/shares",
                                   json={"scope": "members"})).json()["token"]
        e["as"].user = e["anon"]
        r = await e["c"].get(f"/api/v1/notes/shared/{token}")
        assert r.status_code == 401 and "SHARE_REQUIRES_LOGIN" in r.text
        e["as"].user = e["outsider"]
        assert (await e["c"].get(f"/api/v1/notes/shared/{token}")).status_code == 404
        e["as"].user = e["token"]
        assert (await e["c"].get(f"/api/v1/notes/shared/{token}")).status_code in (401, 404)
        e["as"].user = e["other"]
        assert (await e["c"].get(f"/api/v1/notes/shared/{token}")).status_code == 200

    @pytest.mark.asyncio
    async def test_invalid_scope_and_expiry(self, env):
        e = env
        n = await _create(e)
        assert (await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/shares", json={"scope": "all"})).status_code == 422
        assert (await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/shares",
                                  json={"scope": "members", "expires_in_days": 400})).status_code == 422


# ---------------------------------------------------------------------------
# Exportação, publicação, migração do caderno antigo
# ---------------------------------------------------------------------------


class TestExportPublishMigrate:
    @pytest.mark.asyncio
    async def test_export_markdown(self, env):
        e = env
        n = await _create(e, title="Oração da manhã", text="Senhor, obrigado")
        r = await e["c"].get(f"/api/v1/notes/{n['note_uuid']}/export")
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/markdown")
        assert "oracao-da-manha.md" in r.headers["content-disposition"]
        assert r.text == "# Oração da manhã\n\nSenhor, obrigado\n"

    @pytest.mark.asyncio
    async def test_publish_reuses_discussion_service(self, env):
        e = env
        db = e["db"]
        db.add(Community(id=10, org_id=1, name="Devocionais", description="d", public=True,
                         thumbnail_image="", community_uuid="community_dev", moderation_words=[],
                         creation_date="2024-01-01", update_date="2024-01-01"))
        await db.commit()
        n = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-21"})).json()
        await e["c"].put(f"/api/v1/notes/{n['note_uuid']}", json={"content_json": _doc("Deus é fiel")})
        with patch("src.services.communities.discussions.check_resource_access", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.validate_discussion_content", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.enforce_posting_limits", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.track", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.dispatch_webhooks", new_callable=AsyncMock):
            r = await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/publish", json={"community_uuid": "community_dev"})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["community_uuid"] == "community_dev"
        d = (await db.execute(select(Discussion).where(Discussion.discussion_uuid == out["discussion_uuid"]))).scalars().first()
        assert d.visibility == "public" and d.label == "devocional"
        assert "Deus é fiel" in json.dumps(json.loads(d.content), ensure_ascii=False)
        got = (await e["c"].get(f"/api/v1/notes/{n['note_uuid']}")).json()
        assert got["visibility"] == "community"
        assert got["published_discussion_uuid"] == out["discussion_uuid"]
        assert got["published_community_uuid"] == "community_dev"

    @pytest.mark.asyncio
    async def test_migrate_legacy_copies_only_own_private(self, env):
        e = env
        db = e["db"]
        db.add(Community(id=11, org_id=1, name="C", description="d", public=True, thumbnail_image="",
                         community_uuid="community_c", moderation_words=[],
                         creation_date="2024-01-01", update_date="2024-01-01"))
        await db.commit()

        def disc(uuid, author, vis, content):
            return Discussion(title=f"T {uuid}", content=content, label="devocional", community_id=11, org_id=1,
                              author_id=author, discussion_uuid=uuid, upvote_count=0, edit_count=0,
                              is_pinned=False, is_locked=False, visibility=vis,
                              creation_date="2024-03-01T00:00:00", update_date="2024-03-01T00:00:00")

        db.add_all([
            disc("d1", 2, "private", _doc("minha nota #antiga")),
            disc("d2", 2, "private", "texto puro"),
            disc("d3", 2, "public", _doc("publica")),
            disc("d4", 3, "private", _doc("de outro")),
        ])
        await db.commit()
        r = await e["c"].post("/api/v1/notes/migrate-legacy", params={"org_id": 1})
        assert r.status_code == 200 and r.json() == {"copied": 2}
        assert (await e["c"].post("/api/v1/notes/migrate-legacy", params={"org_id": 1})).json() == {"copied": 0}
        items = (await e["c"].get("/api/v1/notes", params={"org_id": 1})).json()["items"]
        assert sorted(i["title"] for i in items) == ["T d1", "T d2"]
        plain = next(i for i in items if i["title"] == "T d2")
        body = (await e["c"].get(f"/api/v1/notes/{plain['note_uuid']}")).json()
        assert json.loads(body["content_json"])["type"] == "doc"
        assert body["created_at"].startswith("2024-03-01")
        # originais intactos
        d1 = (await db.execute(select(Discussion).where(Discussion.discussion_uuid == "d1"))).scalars().first()
        assert d1.visibility == "private"


# ---------------------------------------------------------------------------
# Dia da nota (página do dia)
# ---------------------------------------------------------------------------


def _hoje_sp():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()


class TestNoteDay:
    @pytest.mark.asyncio
    async def test_create_sets_day_from_local_date(self, env):
        hoje = _hoje_sp()
        n = await _create(env, local_date=hoje)
        assert n["day"] == hoje

    @pytest.mark.asyncio
    async def test_create_with_data_property(self, env):
        n = await _create(env, properties=[{"key": "data", "value": "2026-12-07"}])
        assert n["day"] == "2026-12-07"

    @pytest.mark.asyncio
    async def test_removing_data_property_returns_to_creation_day(self, env):
        e = env
        hoje = _hoje_sp()
        n = await _create(e, local_date=hoje, properties=[{"key": "data", "value": "2026-12-07"}])
        assert n["day"] == "2026-12-07"
        r = await e["c"].put(f"/api/v1/notes/{n['note_uuid']}", json={"properties": []})
        assert r.status_code == 200, r.text
        assert r.json()["day"] == hoje

    @pytest.mark.asyncio
    async def test_tcd_day(self, env):
        e = env
        r = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-12-10"})
        assert r.status_code == 200, r.text
        assert r.json()["day"] == "2026-12-10"


async def _day(e, d):
    r = await e["c"].get(f"/api/v1/notes/day/{d}", params={"org_id": 1})
    assert r.status_code == 200, r.text
    return r.json()


async def _note_dates(e, month="2026-12"):
    r = await e["c"].get("/api/v1/notes/tcd-calendar", params={"org_id": 1, "month": month, "today": "2026-12-11"})
    assert r.status_code == 200, r.text
    return r.json()


def _data(d, **extra):
    props = [{"key": "data", "value": d}] + [{"key": k, "value": v} for k, v in extra.items()]
    return {"properties": props}


class TestDayPage:
    @pytest.mark.asyncio
    async def test_day_page_lists_tcd_and_other_notes(self, env):
        e = env
        tcd = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-12-10"})).json()
        await e["c"].put(f"/api/v1/notes/{tcd['note_uuid']}", json={"content_json": _doc("Sl 23")})
        a = await _create(e, title="Culto", **_data("2026-12-10"))
        b = await _create(e, title="Estudo", **_data("2026-12-10"))
        await _create(e, title="Outro dia", **_data("2026-12-09"))
        page = await _day(e, "2026-12-10")
        assert page["date"] == "2026-12-10"
        assert page["tcd"]["note_uuid"] == tcd["note_uuid"]
        assert [n["note_uuid"] for n in page["notes"]] == [a["note_uuid"], b["note_uuid"]]

    @pytest.mark.asyncio
    async def test_day_page_is_private(self, env):
        e = env
        await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-12-10"})
        await _create(e, **_data("2026-12-10"))
        # outra pessoa da org e o admin: página e calendário vazios
        for user in (e["other"], e["admin"]):
            e["as"].user = user
            page = await _day(e, "2026-12-10")
            assert page["tcd"] is None and page["notes"] == [], user.username
            cal = await _note_dates(e)
            assert cal["dates"] == [] and cal["note_dates"] == [], user.username
        # visitante de fora da org: 403
        e["as"].user = e["outsider"]
        r = await e["c"].get("/api/v1/notes/day/2026-12-10", params={"org_id": 1})
        assert r.status_code == 403
        # anônimo e token de API: recusados
        for user, codes in ((e["anon"], {401, 403}), (e["token"], {403})):
            e["as"].user = user
            for url, params in (
                ("/api/v1/notes/day/2026-12-10", {"org_id": 1}),
                ("/api/v1/notes/tcd-calendar", {"org_id": 1, "month": "2026-12", "today": "2026-12-11"}),
            ):
                r = await e["c"].get(url, params=params)
                assert r.status_code in codes, (url, r.status_code)

    @pytest.mark.asyncio
    async def test_trashed_note_leaves_day_and_calendar(self, env):
        e = env
        n = await _create(e, **_data("2026-12-10"))
        await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}")
        assert (await _day(e, "2026-12-10"))["notes"] == []
        assert "2026-12-10" not in (await _note_dates(e))["note_dates"]
        r = await e["c"].post(f"/api/v1/notes/{n['note_uuid']}/restore")
        assert r.status_code == 200, r.text
        assert [x["note_uuid"] for x in (await _day(e, "2026-12-10"))["notes"]] == [n["note_uuid"]]
        assert "2026-12-10" in (await _note_dates(e))["note_dates"]

    @pytest.mark.asyncio
    async def test_empty_tcd_day_with_note(self, env):
        e = env
        tcd = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-12-09"})).json()
        n = await _create(e, title="Culto", **_data("2026-12-09", tipo="Culto"))
        page = await _day(e, "2026-12-09")
        assert page["tcd"]["note_uuid"] == tcd["note_uuid"] and page["tcd"]["excerpt"] == ""
        assert [x["note_uuid"] for x in page["notes"]] == [n["note_uuid"]]
        cal = await _note_dates(e)
        assert "2026-12-09" not in cal["dates"]
        assert "2026-12-09" in cal["note_dates"]

    @pytest.mark.asyncio
    async def test_changing_data_property_moves_note(self, env):
        e = env
        n = await _create(e, **_data("2026-12-07"))
        assert "2026-12-07" in (await _note_dates(e))["note_dates"]
        r = await e["c"].put(f"/api/v1/notes/{n['note_uuid']}", json=_data("2026-12-08"))
        assert r.status_code == 200, r.text
        cal = await _note_dates(e)
        assert "2026-12-07" not in cal["note_dates"] and "2026-12-08" in cal["note_dates"]
        assert [x["note_uuid"] for x in (await _day(e, "2026-12-08"))["notes"]] == [n["note_uuid"]]

    @pytest.mark.asyncio
    async def test_invalid_day(self, env):
        e = env
        r = await e["c"].get("/api/v1/notes/day/2026-13-01", params={"org_id": 1})
        assert r.status_code == 422


# ---------------------------------------------------------------------------
# Sincronização: toda gravação sobe a revisão e o cursor; lápides
# ---------------------------------------------------------------------------


async def _seq(e, model, uuid_field, uuid):
    """``change_seq`` lido direto do banco (coluna, sem o mapa de identidade)."""
    return (await e["db"].execute(
        select(model.change_seq).where(getattr(model, uuid_field) == uuid)
    )).scalar_one()


async def _tombstones(e):
    return [tuple(r) for r in (await e["db"].execute(
        select(NoteTombstone.kind, NoteTombstone.uuid, NoteTombstone.change_seq).order_by(NoteTombstone.change_seq)
    )).all()]


async def _rev(e, note_uuid):
    return (await e["c"].get(f"/api/v1/notes/{note_uuid}")).json()["revision"]


async def _add_community(e):
    e["db"].add(Community(id=10, org_id=1, name="Devocionais", description="d", public=True,
                          thumbnail_image="", community_uuid="community_dev", moderation_words=[],
                          creation_date="2024-01-01", update_date="2024-01-01"))
    await e["db"].commit()


class TestSyncBumps:
    @pytest.mark.asyncio
    async def test_create_starts_at_revision_1(self, env):
        e = env
        n = await _create(e)
        assert n["revision"] == 1
        assert n["editor_schema"] == 1
        assert await _seq(e, Note, "note_uuid", n["note_uuid"]) > 0

    @pytest.mark.asyncio
    async def test_update_trash_restore_bump(self, env):
        e = env
        n = await _create(e)
        u = n["note_uuid"]
        seqs = [await _seq(e, Note, "note_uuid", u)]
        r = await e["c"].put(f"/api/v1/notes/{u}", json={"title": "Nova"})
        assert r.json()["revision"] == 2
        seqs.append(await _seq(e, Note, "note_uuid", u))
        await e["c"].delete(f"/api/v1/notes/{u}")
        assert await _rev(e, u) == 3
        seqs.append(await _seq(e, Note, "note_uuid", u))
        # apagar de novo uma nota já na lixeira não muda nada
        await e["c"].delete(f"/api/v1/notes/{u}")
        assert await _rev(e, u) == 3
        assert await _seq(e, Note, "note_uuid", u) == seqs[-1]
        r = await e["c"].post(f"/api/v1/notes/{u}/restore")
        assert r.json()["revision"] == 4
        seqs.append(await _seq(e, Note, "note_uuid", u))
        assert seqs == sorted(set(seqs))

    @pytest.mark.asyncio
    async def test_tcd_create_and_restore_bump(self, env):
        e = env
        t = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-18"})).json()
        assert t["revision"] == 1
        u = t["note_uuid"]
        s1 = await _seq(e, Note, "note_uuid", u)
        assert s1 > 0
        await e["c"].delete(f"/api/v1/notes/{u}")
        assert await _rev(e, u) == 2
        s2 = await _seq(e, Note, "note_uuid", u)
        t2 = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-18"})).json()
        assert t2["note_uuid"] == u and t2["deleted_at"] is None and t2["revision"] == 3
        assert s1 < s2 < await _seq(e, Note, "note_uuid", u)
        # pegar o TCD que já existe e está ativo não muda nada
        s3 = await _seq(e, Note, "note_uuid", u)
        t3 = (await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-11-18"})).json()
        assert t3["revision"] == 3 and await _seq(e, Note, "note_uuid", u) == s3

    @pytest.mark.asyncio
    async def test_indirect_changes_bump(self, env):
        e = env
        n1 = await _create(e, title="Um", text="sobre #fe hoje")
        n2 = await _create(e, title="Dois", text="#fe sempre")
        n3 = await _create(e, title="Três", text="sem marcação")
        before = {n["note_uuid"]: await _seq(e, Note, "note_uuid", n["note_uuid"]) for n in (n1, n2, n3)}

        # renomear a tag reescreve as duas notas que a têm
        tags = {t["name"]: t for t in (await e["c"].get("/api/v1/notes/tags", params={"org_id": 1})).json()}
        r = await e["c"].put(f"/api/v1/notes/tags/{tags['fe']['tag_uuid']}", json={"name": "fé"})
        assert r.status_code == 200, r.text
        for n in (n1, n2):
            assert await _rev(e, n["note_uuid"]) == 2
            assert await _seq(e, Note, "note_uuid", n["note_uuid"]) > before[n["note_uuid"]]
        assert await _rev(e, n3["note_uuid"]) == 1
        assert await _seq(e, Note, "note_uuid", n3["note_uuid"]) == before[n3["note_uuid"]]

        # link compartilhado: criar e revogar
        u3 = n3["note_uuid"]
        share = (await e["c"].post(f"/api/v1/notes/{u3}/shares", json={"scope": "anyone_with_link"})).json()
        assert await _rev(e, u3) == 2
        s = await _seq(e, Note, "note_uuid", u3)
        assert s > before[u3]
        await e["c"].delete(f"/api/v1/notes/{u3}/shares/{share['share_uuid']}")
        assert await _rev(e, u3) == 3
        assert await _seq(e, Note, "note_uuid", u3) > s
        s = await _seq(e, Note, "note_uuid", u3)

        # publicar na comunidade
        await _add_community(e)
        with patch("src.services.communities.discussions.check_resource_access", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.validate_discussion_content", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.enforce_posting_limits", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.track", new_callable=AsyncMock), \
             patch("src.services.communities.discussions.dispatch_webhooks", new_callable=AsyncMock):
            r = await e["c"].post(f"/api/v1/notes/{u3}/publish", json={"community_uuid": "community_dev"})
        assert r.status_code == 200, r.text
        assert await _rev(e, u3) == 4
        assert await _seq(e, Note, "note_uuid", u3) > s

        # apagar uma coleção com nota dentro e uma coleção filha
        p = (await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "Pai"})).json()
        a = (await e["c"].post("/api/v1/notes/collections",
                               json={"org_id": 1, "name": "A", "parent_uuid": p["collection_uuid"]})).json()
        b = (await e["c"].post("/api/v1/notes/collections",
                               json={"org_id": 1, "name": "B", "parent_uuid": a["collection_uuid"]})).json()
        inside = await _create(e, title="Dentro", collection_uuid=a["collection_uuid"])
        s_in = await _seq(e, Note, "note_uuid", inside["note_uuid"])
        s_b = await _seq(e, NoteCollection, "collection_uuid", b["collection_uuid"])
        assert (await e["c"].delete(f"/api/v1/notes/collections/{a['collection_uuid']}")).status_code == 200
        got = (await e["c"].get(f"/api/v1/notes/{inside['note_uuid']}")).json()
        assert got["collection_uuid"] is None and got["revision"] == 2
        assert await _seq(e, Note, "note_uuid", inside["note_uuid"]) > s_in
        cols = {c["collection_uuid"]: c for c in
                (await e["c"].get("/api/v1/notes/collections", params={"org_id": 1})).json()}
        assert cols[b["collection_uuid"]]["parent_uuid"] == p["collection_uuid"]
        assert cols[b["collection_uuid"]]["revision"] == 2
        assert cols[p["collection_uuid"]]["revision"] == 1
        assert await _seq(e, NoteCollection, "collection_uuid", b["collection_uuid"]) > s_b
        assert ("collection", a["collection_uuid"]) in [(k, u) for k, u, _ in await _tombstones(e)]

    @pytest.mark.asyncio
    async def test_collection_create_update_bump(self, env):
        e = env
        c = (await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "Estudos"})).json()
        assert c["revision"] == 1
        s1 = await _seq(e, NoteCollection, "collection_uuid", c["collection_uuid"])
        assert s1 > 0
        r = await e["c"].put(f"/api/v1/notes/collections/{c['collection_uuid']}", json={"name": "Estudo"})
        assert r.json()["revision"] == 2
        assert await _seq(e, NoteCollection, "collection_uuid", c["collection_uuid"]) > s1
        listed = (await e["c"].get("/api/v1/notes/collections", params={"org_id": 1})).json()
        assert listed[0]["revision"] == 2

    @pytest.mark.asyncio
    async def test_permanent_delete_and_purge_leave_tombstones(self, env):
        e = env
        db = e["db"]
        n = await _create(e, title="Some")
        await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}")
        assert (await e["c"].delete(f"/api/v1/notes/{n['note_uuid']}/permanent")).status_code == 200
        assert [(k, u) for k, u, _ in await _tombstones(e)] == [("note", n["note_uuid"])]

        old = await _create(e, title="Antiga")
        await e["c"].delete(f"/api/v1/notes/{old['note_uuid']}")
        row = (await db.execute(select(Note).where(Note.note_uuid == old["note_uuid"]))).scalars().first()
        row.deleted_at = (datetime.now(timezone.utc) - timedelta(days=31)).isoformat()
        db.add(row)
        await db.commit()
        assert await purge_expired_trash(db, user_id=e["author"].id) == 1
        assert [(k, u) for k, u, _ in await _tombstones(e)] == [
            ("note", n["note_uuid"]), ("note", old["note_uuid"]),
        ]

    @pytest.mark.asyncio
    async def test_seq_strictly_increasing_per_user_across_tables(self, env):
        e = env
        seqs = []
        a = await _create(e, title="A")
        seqs.append(await _seq(e, Note, "note_uuid", a["note_uuid"]))
        col = (await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "C"})).json()
        seqs.append(await _seq(e, NoteCollection, "collection_uuid", col["collection_uuid"]))
        await e["c"].put(f"/api/v1/notes/{a['note_uuid']}", json={"content_json": _doc("novo")})
        seqs.append(await _seq(e, Note, "note_uuid", a["note_uuid"]))
        b = await _create(e, title="B")
        seqs.append(await _seq(e, Note, "note_uuid", b["note_uuid"]))
        await e["c"].delete(f"/api/v1/notes/{b['note_uuid']}")
        seqs.append(await _seq(e, Note, "note_uuid", b["note_uuid"]))
        await e["c"].delete(f"/api/v1/notes/{b['note_uuid']}/permanent")
        seqs.append((await _tombstones(e))[-1][2])
        assert seqs == sorted(set(seqs)) and len(seqs) == 6

    @pytest.mark.asyncio
    async def test_other_user_counter_independent(self, env):
        e = env
        for i in range(3):
            await _create(e, title=f"Autora {i}")
        e["as"].user = e["other"]
        r = await e["c"].post("/api/v1/notes", json={"org_id": 1, "title": "Minha", "content_json": _doc("x")})
        assert r.status_code == 200, r.text
        assert await _seq(e, Note, "note_uuid", r.json()["note_uuid"]) == 1


# ---------------------------------------------------------------------------
# Sincronização: criação idempotente, gravação condicional, esquema do editor
# ---------------------------------------------------------------------------


def _post_note(e, **body):
    return e["c"].post("/api/v1/notes", json={"org_id": 1, "title": "T", "content_json": _doc("x"), **body})


class TestIdempotencyConditions:
    @pytest.mark.asyncio
    async def test_create_with_client_uuid_and_replay(self, env):
        e = env
        u = f"note_{uuid4()}"
        r1 = await _post_note(e, note_uuid=u, title="Primeiro")
        r2 = await _post_note(e, note_uuid=u, title="Outro")
        assert r1.status_code == 200 and r2.status_code == 200, (r1.text, r2.text)
        assert r1.json()["note_uuid"] == u and r2.json()["note_uuid"] == u
        assert r2.json()["title"] == "Primeiro"
        rows = (await e["db"].execute(select(Note.id).where(Note.note_uuid == u))).all()
        assert len(rows) == 1

    @pytest.mark.asyncio
    async def test_replay_of_trashed_note_returns_it_unchanged(self, env):
        e = env
        u = f"note_{uuid4()}"
        await _post_note(e, note_uuid=u, title="Velha")
        await e["c"].delete(f"/api/v1/notes/{u}")
        r = await _post_note(e, note_uuid=u, title="Nova")
        assert r.status_code == 200 and r.json()["deleted_at"] and r.json()["title"] == "Velha"

    @pytest.mark.asyncio
    async def test_client_uuid_of_other_user_is_409_without_leak(self, env):
        e = env
        u = f"note_{uuid4()}"
        await _create(e, title="Segredo da autora", note_uuid=u)
        e["as"].user = e["other"]
        res = await _post_note(e, note_uuid=u, title="Minha")
        assert res.status_code == 409
        assert res.json()["detail"] == "conflict"
        assert "Segredo da autora" not in res.text

    @pytest.mark.asyncio
    async def test_invalid_client_uuid_is_422(self, env):
        e = env
        for bad in ("note_123", "abc", f"notecol_{uuid4()}", f"note_{str(uuid4()).upper()}"):
            r = await _post_note(e, note_uuid=bad)
            assert r.status_code == 422, bad

    @pytest.mark.asyncio
    async def test_collection_create_idempotent(self, env):
        e = env
        u = f"notecol_{uuid4()}"
        r1 = await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "A", "collection_uuid": u})
        r2 = await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "B", "collection_uuid": u})
        assert r1.status_code == 200 and r2.status_code == 200, (r1.text, r2.text)
        assert r1.json()["collection_uuid"] == u and r2.json()["name"] == "A"
        bad = await e["c"].post("/api/v1/notes/collections",
                                json={"org_id": 1, "name": "X", "collection_uuid": f"note_{uuid4()}"})
        assert bad.status_code == 422
        e["as"].user = e["other"]
        r3 = await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "C", "collection_uuid": u})
        assert r3.status_code == 409 and r3.json()["detail"] == "conflict"

    @pytest.mark.asyncio
    async def test_tcd_with_client_uuid(self, env):
        e = env
        u1, u2 = f"note_{uuid4()}", f"note_{uuid4()}"
        r1 = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-12-08", "note_uuid": u1})
        assert r1.status_code == 200, r1.text
        assert r1.json()["note_uuid"] == u1
        r2 = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-12-08", "note_uuid": u2})
        assert r2.json()["note_uuid"] == u1
        bad = await e["c"].post("/api/v1/notes/tcd", json={"org_id": 1, "date": "2026-12-07", "note_uuid": "x"})
        assert bad.status_code == 422

    @pytest.mark.asyncio
    async def test_put_with_stale_base_revision_is_409_with_current(self, env):
        e = env
        n = await _create(e, title="A")
        u = n["note_uuid"]
        r = await e["c"].put(f"/api/v1/notes/{u}", json={"base_revision": 1, "title": "B"})
        assert r.status_code == 200 and r.json()["revision"] == 2
        r = await e["c"].put(f"/api/v1/notes/{u}", json={"base_revision": 1, "title": "C"})
        assert r.status_code == 409
        d = r.json()["detail"]
        assert d["code"] == "revision_conflict" and d["message"] == "revision_conflict"
        assert d["current"]["revision"] == 2 and d["current"]["title"] == "B"
        title = (await e["db"].execute(select(Note.title).where(Note.note_uuid == u))).scalar_one()
        assert title == "B"

    @pytest.mark.asyncio
    async def test_put_without_base_revision_keeps_last_write_wins(self, env):
        e = env
        u = (await _create(e))["note_uuid"]
        assert (await e["c"].put(f"/api/v1/notes/{u}", json={"title": "X"})).status_code == 200
        r = await e["c"].put(f"/api/v1/notes/{u}", json={"title": "Y"})
        assert r.status_code == 200 and r.json()["title"] == "Y"

    @pytest.mark.asyncio
    async def test_trash_and_permanent_with_stale_base_are_409(self, env):
        e = env
        u = (await _create(e))["note_uuid"]
        await e["c"].put(f"/api/v1/notes/{u}", json={"title": "Nova"})
        r = await e["c"].delete(f"/api/v1/notes/{u}", params={"base_revision": 1})
        assert r.status_code == 409 and r.json()["detail"]["code"] == "revision_conflict"
        assert (await e["c"].get(f"/api/v1/notes/{u}")).json()["deleted_at"] is None
        assert (await e["c"].delete(f"/api/v1/notes/{u}", params={"base_revision": 2})).status_code == 200
        r = await e["c"].delete(f"/api/v1/notes/{u}/permanent", params={"base_revision": 2})
        assert r.status_code == 409
        assert (await e["c"].get(f"/api/v1/notes/{u}")).status_code == 200
        assert (await e["c"].delete(f"/api/v1/notes/{u}/permanent", params={"base_revision": 3})).status_code == 200

    @pytest.mark.asyncio
    async def test_conflict_check_after_ownership(self, env):
        e = env
        u = (await _create(e))["note_uuid"]
        e["as"].user = e["other"]
        r = await e["c"].put(f"/api/v1/notes/{u}", json={"base_revision": 99, "title": "Z"})
        assert r.status_code == 404
        assert (await e["c"].delete(f"/api/v1/notes/{u}", params={"base_revision": 99})).status_code == 404

    @pytest.mark.asyncio
    async def test_editor_schema_rules(self, env):
        e = env
        r = await _post_note(e, editor_schema=2)
        assert r.status_code == 200 and r.json()["editor_schema"] == 2
        u = r.json()["note_uuid"]
        old = await e["c"].put(f"/api/v1/notes/{u}", json={"content_json": _doc("a"), "editor_schema": 1})
        assert old.status_code == 409
        assert old.json()["detail"] == {"code": "editor_schema_too_old", "message": "editor_schema_too_old"}
        keep = await e["c"].put(f"/api/v1/notes/{u}", json={"content_json": _doc("b")})
        assert keep.status_code == 200 and keep.json()["editor_schema"] == 2
        up = await e["c"].put(f"/api/v1/notes/{u}", json={"content_json": _doc("c"), "editor_schema": 3})
        assert up.json()["editor_schema"] == 3
        assert (await _post_note(e, editor_schema=0)).status_code == 422
        assert (await e["c"].put(f"/api/v1/notes/{u}", json={"title": "t", "editor_schema": 0})).status_code == 422
        default = await _post_note(e)
        assert default.json()["editor_schema"] == 1


# ---------------------------------------------------------------------------
# Sincronização: feed /notes/sync
# ---------------------------------------------------------------------------


async def _feed(e, since=0, limit=None):
    params = {"org_id": 1, "since": since}
    if limit is not None:
        params["limit"] = limit
    r = await e["c"].get("/api/v1/notes/sync", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _feed_seqs(page):
    return sorted(i["change_seq"] for k in ("notes", "collections", "tombstones") for i in page[k])


class TestSyncFeed:
    @pytest.mark.asyncio
    async def test_feed_initial_lists_everything_in_order(self, env):
        e = env
        a = await _create(e, title="A")
        b = await _create(e, title="B")
        await e["c"].delete(f"/api/v1/notes/{b['note_uuid']}")
        col = (await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": "C"})).json()
        page = await _feed(e)
        assert [n["note_uuid"] for n in page["notes"]] == [a["note_uuid"], b["note_uuid"]]
        assert page["notes"][1]["deleted_at"]
        assert [c["collection_uuid"] for c in page["collections"]] == [col["collection_uuid"]]
        assert page["tombstones"] == [] and page["has_more"] is False and page["full_resync"] is False
        assert page["cursor"] == max(_feed_seqs(page))
        n = page["notes"][0]
        assert n["revision"] == 1 and n["editor_schema"] == 1 and n["title"] == "A"
        assert "content_json" in n and "tags" in n and "properties" in n and "created_day" in n

    @pytest.mark.asyncio
    async def test_feed_since_returns_only_newer(self, env):
        e = env
        a = await _create(e, title="A")
        await _create(e, title="B")
        cursor = (await _feed(e))["cursor"]
        await e["c"].put(f"/api/v1/notes/{a['note_uuid']}", json={"title": "A2"})
        page = await _feed(e, since=cursor)
        assert [(n["note_uuid"], n["revision"], n["title"]) for n in page["notes"]] == [(a["note_uuid"], 2, "A2")]
        assert page["collections"] == [] and page["tombstones"] == []
        assert page["cursor"] > cursor
        assert (await _feed(e, since=page["cursor"]))["notes"] == []

    @pytest.mark.asyncio
    async def test_feed_tombstone_after_permanent_delete(self, env):
        e = env
        a = await _create(e, title="A")
        cursor = (await _feed(e))["cursor"]
        await e["c"].delete(f"/api/v1/notes/{a['note_uuid']}")
        await e["c"].delete(f"/api/v1/notes/{a['note_uuid']}/permanent")
        page = await _feed(e, since=cursor)
        assert page["notes"] == []
        assert [(t["kind"], t["uuid"]) for t in page["tombstones"]] == [("note", a["note_uuid"])]
        assert page["tombstones"][0]["deleted_at"]

    @pytest.mark.asyncio
    async def test_feed_pagination_across_tables(self, env):
        e = env
        expected = set()
        for i in range(3):
            expected.add((await _create(e, title=f"N{i}"))["note_uuid"])
            if i < 2:
                c = (await e["c"].post("/api/v1/notes/collections", json={"org_id": 1, "name": f"C{i}"})).json()
                expected.add(c["collection_uuid"])
        seen, seqs, since, pages = [], [], 0, 0
        while True:
            page = await _feed(e, since=since, limit=2)
            pages += 1
            items = page["notes"] + page["collections"]
            assert len(items) <= 2
            seen += [i.get("note_uuid") or i.get("collection_uuid") for i in items]
            seqs += _feed_seqs(page)
            since = page["cursor"]
            if not page["has_more"]:
                break
            assert pages < 10
        assert sorted(seen) == sorted(expected) and len(seen) == 5
        assert seqs == sorted(set(seqs))

    @pytest.mark.asyncio
    async def test_feed_is_private(self, env):
        e = env
        await _create(e, title="Da autora")
        e["as"].user = e["other"]
        page = await _feed(e)
        assert page["notes"] == [] and page["collections"] == [] and page["cursor"] == 0
        e["as"].user = e["outsider"]
        assert (await e["c"].get("/api/v1/notes/sync", params={"org_id": 1})).status_code == 403
        for user, codes in ((e["anon"], {401, 403}), (e["token"], {403})):
            e["as"].user = user
            r = await e["c"].get("/api/v1/notes/sync", params={"org_id": 1})
            assert r.status_code in codes, (user, r.status_code)

    @pytest.mark.asyncio
    async def test_cursor_beyond_last_seq_requests_full_resync(self, env):
        e = env
        await _create(e)
        cursor = (await _feed(e))["cursor"]
        page = await _feed(e, since=cursor + 1000)
        assert page["full_resync"] is True and page["cursor"] == 0 and page["has_more"] is False
        assert page["notes"] == [] and page["collections"] == [] and page["tombstones"] == []

    @pytest.mark.asyncio
    async def test_cursor_before_purged_tombstones_requests_full_resync(self, env):
        e = env
        db = e["db"]
        a = await _create(e, title="A")
        await _create(e, title="B")
        await e["c"].delete(f"/api/v1/notes/{a['note_uuid']}")
        await e["c"].delete(f"/api/v1/notes/{a['note_uuid']}/permanent")
        row = (await db.execute(select(NoteTombstone))).scalars().first()
        row.deleted_at = (datetime.now(timezone.utc) - timedelta(days=91)).isoformat()
        db.add(row)
        await db.commit()
        assert await purge_old_tombstones(db, user_id=e["author"].id) == 1
        await db.commit()
        page = await _feed(e, since=1)
        assert page["full_resync"] is True and page["notes"] == []
        page = await _feed(e, since=0)
        assert page["full_resync"] is False and [n["title"] for n in page["notes"]] == ["B"]

    @pytest.mark.asyncio
    async def test_limit_bounds(self, env):
        e = env
        for bad in ({"limit": 0}, {"limit": 501}, {"since": -1}):
            r = await e["c"].get("/api/v1/notes/sync", params={"org_id": 1, **bad})
            assert r.status_code == 422, bad

    @pytest.mark.asyncio
    async def test_sync_route_not_shadowed(self, env):
        e = env
        r = await e["c"].get("/api/v1/notes/sync", params={"org_id": 1})
        assert r.status_code == 200, r.text
        assert set(r.json()) >= {"notes", "collections", "tombstones", "cursor", "has_more", "full_resync"}


# ---------------------------------------------------------------------------
# Revisão final: gravação trava a linha da nota (base_revision sem corrida)
# ---------------------------------------------------------------------------


class TestWriteLocks:
    def test_owned_note_stmt_locks_for_update(self):
        from sqlalchemy.dialects import postgresql
        from src.services.notes.notes import _owned_note_stmt
        pg = postgresql.dialect()
        assert "FOR UPDATE" in str(_owned_note_stmt("note_x", 1, for_update=True).compile(dialect=pg))
        assert "FOR UPDATE" not in str(_owned_note_stmt("note_x", 1).compile(dialect=pg))

    @pytest.mark.asyncio
    async def test_write_paths_lock_the_note(self, env):
        from src.services.notes import notes as svc
        e = env
        u = (await _create(e))["note_uuid"]
        real = svc.get_owned_note
        calls = []

        async def spy(db, note_uuid, user_id, for_update=False):
            calls.append(for_update)
            return await real(db, note_uuid, user_id, for_update=for_update)

        async def step(coro):
            calls.clear()
            r = await coro
            assert r.status_code == 200, r.text
            assert calls and all(calls), (r.request.method, r.request.url, calls)

        with patch.object(svc, "get_owned_note", spy):
            await step(e["c"].put(f"/api/v1/notes/{u}", json={"title": "N"}))
            share = e["c"].post(f"/api/v1/notes/{u}/shares", json={"scope": "members"})
            calls.clear()
            r = await share
            assert r.status_code == 200 and calls and all(calls)
            await step(e["c"].delete(f"/api/v1/notes/{u}/shares/{r.json()['share_uuid']}"))
            await step(e["c"].delete(f"/api/v1/notes/{u}"))
            await step(e["c"].post(f"/api/v1/notes/{u}/restore"))
            await e["c"].delete(f"/api/v1/notes/{u}")
            await step(e["c"].delete(f"/api/v1/notes/{u}/permanent"))
