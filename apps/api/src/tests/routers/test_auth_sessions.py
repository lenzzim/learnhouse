"""Per-device sessions: logout ends one device, logout-all ends every device,
refresh keeps the session family, and a replayed refresh token kills only the
family it belongs to."""

import time
from datetime import timedelta

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.events.database import get_db_session
from src.db.users import APITokenUser
from src.routers.auth import router as auth_router
from src.security.auth import (
    JWT_REFRESH_COOKIE_NAME,
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    get_authenticated_user,
    is_session_family_revoked,
)
from src.services.auth.session import mint_session_tokens
from src.tests.security.fake_redis import fake_redis  # noqa: F401


@pytest.fixture
def app(db, fake_redis, monkeypatch):  # noqa: F811
    monkeypatch.setattr("src.routers.auth.check_refresh_rate_limit", lambda request: (True, None))
    app = FastAPI()
    app.include_router(auth_router, prefix="/api/v1/auth")

    @app.get("/me")
    async def me_route(user=Depends(get_authenticated_user)):
        return {"id": user.id}

    app.dependency_overrides[get_db_session] = lambda: db
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


def bearer(tok: str) -> dict:
    return {"Authorization": f"Bearer {tok}"}


async def me(client, tok):
    return await client.get("/me", headers=bearer(tok))


async def refresh_with_cookie(client, tok):
    client.cookies.clear()
    r = await client.get("/api/v1/auth/refresh", cookies={JWT_REFRESH_COOKIE_NAME: tok})
    client.cookies.clear()
    return r


@pytest.mark.asyncio
async def test_logout_ends_only_this_browser(client, admin_user):
    a, b = mint_session_tokens(admin_user.email), mint_session_tokens(admin_user.email)
    r = await client.delete("/api/v1/auth/logout", headers=bearer(a.access_token))
    assert r.status_code == 200
    assert is_session_family_revoked(a.family) and not is_session_family_revoked(b.family)
    assert (await me(client, b.access_token)).status_code == 200
    assert (await me(client, a.access_token)).status_code == 401


@pytest.mark.asyncio
async def test_legacy_logout_still_revokes_everything(client, admin_user):
    legacy = create_access_token({"sub": admin_user.email, "purpose": "session"}, expires_delta=timedelta(hours=1))
    other = mint_session_tokens(admin_user.email)  # emitido antes do logout
    time.sleep(1)  # o corte é em segundos
    await client.delete("/api/v1/auth/logout", headers=bearer(legacy))
    assert (await me(client, other.access_token)).status_code == 401


@pytest.mark.asyncio
async def test_logout_all_ends_every_session(client, admin_user):
    a, b = mint_session_tokens(admin_user.email), mint_session_tokens(admin_user.email)
    time.sleep(1)
    r = await client.post("/api/v1/auth/logout-all", headers=bearer(a.access_token))
    assert r.status_code == 200
    assert (await me(client, b.access_token)).status_code == 401
    assert (await me(client, a.access_token)).status_code == 401


@pytest.mark.asyncio
async def test_logout_all_requires_a_session(client):
    assert (await client.post("/api/v1/auth/logout-all")).status_code == 401


@pytest.mark.asyncio
async def test_logout_all_refuses_api_token(app, client):
    app.dependency_overrides[get_authenticated_user] = lambda: APITokenUser(org_id=1)
    assert (await client.post("/api/v1/auth/logout-all")).status_code == 403


@pytest.mark.asyncio
async def test_cookie_refresh_keeps_family(client, admin_user):
    a = mint_session_tokens(admin_user.email)
    r = await refresh_with_cookie(client, a.refresh_token)
    assert r.status_code == 200
    rotated = decode_refresh_token(r.json()["refresh_token"])
    assert rotated["fam"] == a.family and rotated["cli"] == "web"


@pytest.mark.asyncio
async def test_legacy_refresh_gets_a_family(client, admin_user):
    legacy = create_refresh_token({"sub": admin_user.email, "purpose": "session"})
    r = await refresh_with_cookie(client, legacy)
    assert r.status_code == 200
    rotated = decode_refresh_token(r.json()["refresh_token"])
    assert rotated.get("fam") and rotated["cli"] == "web"


@pytest.mark.asyncio
async def test_refresh_of_revoked_family_is_refused(client, admin_user):
    a = mint_session_tokens(admin_user.email)
    await client.delete("/api/v1/auth/logout", headers=bearer(a.access_token))
    assert (await refresh_with_cookie(client, a.refresh_token)).status_code == 401


@pytest.mark.asyncio
async def test_cookie_replay_after_grace_revokes_only_that_family(client, admin_user, fake_redis):  # noqa: F811
    a, b = mint_session_tokens(admin_user.email), mint_session_tokens(admin_user.email)
    assert (await refresh_with_cookie(client, a.refresh_token)).status_code == 200
    fake_redis.expire_grace()  # simula a janela de 5 minutos vencida
    r = await refresh_with_cookie(client, a.refresh_token)
    assert r.status_code == 401
    assert is_session_family_revoked(a.family)
    assert (await me(client, b.access_token)).status_code == 200
