"""A trava no servidor da comunidade e do Caderno (N60, tarefa 5)."""

from datetime import date

import pytest
from fastapi import Depends, FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient

from src.core.events.database import get_db_session
from src.db.users import AnonymousUser, APITokenUser, SuperadminAPITokenUser, User
from src.routers.communities import discussions as discussions_module
from src.security.auth import get_current_user
from src.services.legal.portao import check_legal_access, legal_gate, subject_user_id
from src.tests.services.legal_apoio import aceitar


def _months_ago(years: int, extra_months: int = 0) -> str:
    t = date.today()
    idx = t.year * 12 + (t.month - 1) - years * 12 - extra_months
    return f"{idx // 12:04d}-{idx % 12 + 1:02d}"


async def _patch_user(db, user_id, **fields):
    user = await db.get(User, user_id)
    for key, value in fields.items():
        setattr(user, key, value)
    db.add(user)
    await db.commit()


async def _code(db, user_id, scope):
    with pytest.raises(HTTPException) as exc:
        await check_legal_access(db, user_id, scope=scope)
    assert exc.value.status_code == 403
    return exc.value.detail["code"]


async def test_write_blocked_without_acceptance(db, regular_user):
    assert await _code(db, regular_user.id, "write") == "TERMS_ACCEPTANCE_REQUIRED"


async def test_legacy_can_read_but_not_write(db, regular_user):
    await _patch_user(db, regular_user.id, terms_legacy=True)
    await check_legal_access(db, regular_user.id, scope="read")
    assert await _code(db, regular_user.id, "write") == "TERMS_ACCEPTANCE_REQUIRED"


async def test_new_account_cannot_read(db, regular_user):
    await _patch_user(db, regular_user.id, terms_legacy=False)
    assert await _code(db, regular_user.id, "read") == "TERMS_ACCEPTANCE_REQUIRED"


async def test_blocked_age_blocks_read_and_write(db, regular_user):
    await _patch_user(db, regular_user.id, birth_month=_months_ago(15, 3), terms_legacy=True)
    assert await _code(db, regular_user.id, "read") == "ACCOUNT_BLOCKED_AGE"
    assert await _code(db, regular_user.id, "write") == "ACCOUNT_BLOCKED_AGE"


async def test_accepted_user_passes(db, regular_user):
    await aceitar(db, regular_user.id)
    await check_legal_access(db, regular_user.id, scope="read")
    await check_legal_access(db, regular_user.id, scope="write")


def test_subject_user_id_variants(regular_user):
    assert subject_user_id(regular_user) == regular_user.id
    assert subject_user_id(APITokenUser(org_id=1, created_by_user_id=7)) == 7
    assert subject_user_id(AnonymousUser()) is None
    assert subject_user_id(SuperadminAPITokenUser(created_by_user_id=3)) is None


def _gated_app(db, area, current_user):
    app = FastAPI()
    app.include_router(discussions_module.router, dependencies=[Depends(legal_gate(area))])
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: current_user
    return app


async def test_api_token_owner_without_acceptance_is_blocked(db, org, regular_user):
    token = APITokenUser(id=99, org_id=org.id, created_by_user_id=regular_user.id)
    app = _gated_app(db, "community", token)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        res = await client.post(
            "/communities/community_x/discussions",
            json={"title": "Oi", "content": "Olá"},
        )
    assert res.status_code == 403
    assert res.json()["detail"]["code"] == "TERMS_ACCEPTANCE_REQUIRED"


async def test_gate_scope_follows_method_for_community(db, regular_user):
    await _patch_user(db, regular_user.id, terms_legacy=True)
    app = _gated_app(db, "community", regular_user)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        read = await client.get("/discussions/labels")
        write = await client.post("/discussions/x/vote")
    assert read.status_code != 403
    assert write.status_code == 403
    assert write.json()["detail"]["code"] == "TERMS_ACCEPTANCE_REQUIRED"


def _flatten(included):
    out = []
    for item in included.effective_candidates():
        out.extend(_flatten(item) if hasattr(item, "effective_candidates") else [item])
    return out


def _effective_routes(router):
    """Rotas efetivas do v1_router (FastAPI resolve os includes de forma preguiçosa)."""
    out = []
    for item in router.routes:
        if hasattr(item, "effective_candidates"):
            out.extend(_flatten(item))
        else:
            out.append(item)
    return out


def test_every_community_and_notes_route_is_gated():
    from src.router import v1_router

    gated = {
        "src.routers.communities.communities": "community",
        "src.routers.communities.discussions": "community",
        "src.routers.communities.social": "community",
        "src.routers.communities.membros": "community",
        "src.routers.communities.moderacao": "community",
        "src.routers.communities.batepapos": "community",
        "src.routers.communities.programados": "community",
        "src.routers.notes": "notes",
        "src.routers.bible_marks": "notes",
    }
    seen = set()
    for route in _effective_routes(v1_router):
        area = gated.get(getattr(route.endpoint, "__module__", ""))
        if area:
            seen.add(route.endpoint.__module__)
            areas = {getattr(d.call, "legal_gate_area", None) for d in route.dependant.dependencies}
            assert area in areas, route.path
    assert seen == set(gated)


def test_legal_router_is_not_gated():
    from src.router import v1_router

    legal = [r for r in _effective_routes(v1_router) if getattr(r, "path", "").startswith("/api/v1/legal")]
    assert legal
    for route in legal:
        assert all(getattr(d.call, "legal_gate_area", None) is None for d in route.dependant.dependencies)


async def test_publish_note_blocked_for_legacy_without_acceptance(db, regular_user):
    from types import SimpleNamespace

    from src.services.notes.notes import publish_note

    await _patch_user(db, regular_user.id, terms_legacy=True)
    data = SimpleNamespace(label=None, community_uuid="community_x")
    with pytest.raises(HTTPException) as exc:
        await publish_note(None, db, regular_user, "note_inexistente", data)
    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "TERMS_ACCEPTANCE_REQUIRED"


async def test_publish_note_gate_lets_accepted_user_through(db, regular_user):
    from types import SimpleNamespace

    from src.services.notes.notes import publish_note

    await _patch_user(db, regular_user.id, terms_legacy=True)
    await aceitar(db, regular_user.id)
    data = SimpleNamespace(label=None, community_uuid="community_x")
    with pytest.raises(HTTPException) as exc:
        await publish_note(None, db, regular_user, "note_inexistente", data)
    assert exc.value.status_code == 404
