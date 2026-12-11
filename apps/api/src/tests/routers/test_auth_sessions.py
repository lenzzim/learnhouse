"""Per-device sessions: logout ends one device, logout-all ends every device,
refresh keeps the session family, and a replayed refresh token kills only the
family it belongs to."""

import time
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.events.database import get_db_session
from src.db.users import APITokenUser
from src.routers.auth import router as auth_router
from src.routers.auth_app import router as auth_app_router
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
    app.include_router(auth_app_router, prefix="/api/v1/auth/app")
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


# --- App sessions (/auth/app/*) ---


async def app_pair(client, web_access):
    r = await client.post("/api/v1/auth/app/sessions", headers=bearer(web_access))
    assert r.status_code == 200
    return r.json()


@pytest.mark.asyncio
async def test_app_session_is_a_separate_family(client, admin_user):
    web = mint_session_tokens(admin_user.email)
    pair = await app_pair(client, web.access_token)
    ref = decode_refresh_token(pair["refresh_token"])
    assert ref["cli"] == "app" and ref["fam"] != web.family
    assert pair["expiry"]
    assert (await me(client, pair["access_token"])).status_code == 200


@pytest.mark.asyncio
async def test_app_session_sets_no_cookie(client, admin_user):
    r = await client.post("/api/v1/auth/app/sessions", headers=bearer(mint_session_tokens(admin_user.email).access_token))
    assert r.status_code == 200 and "set-cookie" not in r.headers


@pytest.mark.asyncio
async def test_app_session_requires_login(client):
    assert (await client.post("/api/v1/auth/app/sessions")).status_code == 401


@pytest.mark.asyncio
async def test_app_session_refuses_api_token(app, client):
    app.dependency_overrides[get_authenticated_user] = lambda: APITokenUser(org_id=1)
    assert (await client.post("/api/v1/auth/app/sessions")).status_code == 403


@pytest.mark.asyncio
async def test_app_refresh_rotates_in_the_body(client, admin_user):
    pair = await app_pair(client, mint_session_tokens(admin_user.email).access_token)
    r = await client.post("/api/v1/auth/app/refresh", json={"refresh_token": pair["refresh_token"]})
    assert r.status_code == 200 and "set-cookie" not in r.headers
    assert decode_refresh_token(r.json()["refresh_token"])["fam"] == decode_refresh_token(pair["refresh_token"])["fam"]
    assert decode_refresh_token(r.json()["refresh_token"])["cli"] == "app"


@pytest.mark.asyncio
async def test_web_refresh_token_is_refused_by_app_refresh(client, admin_user):
    web = mint_session_tokens(admin_user.email)
    r = await client.post("/api/v1/auth/app/refresh", json={"refresh_token": web.refresh_token})
    assert r.status_code == 401
    # o token do navegador não foi consumido: ainda renova pelo cookie
    assert (await refresh_with_cookie(client, web.refresh_token)).status_code == 200


@pytest.mark.asyncio
async def test_concurrent_app_refresh_gets_the_same_pair(client, admin_user):
    pair = await app_pair(client, mint_session_tokens(admin_user.email).access_token)
    body = {"refresh_token": pair["refresh_token"]}
    r1 = await client.post("/api/v1/auth/app/refresh", json=body)
    r2 = await client.post("/api/v1/auth/app/refresh", json=body)
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["access_token"] == r2.json()["access_token"]
    assert r1.json()["refresh_token"] == r2.json()["refresh_token"]


@pytest.mark.asyncio
async def test_stolen_app_refresh_revokes_only_the_app_family(client, admin_user, fake_redis):  # noqa: F811
    web = mint_session_tokens(admin_user.email)
    pair = await app_pair(client, web.access_token)
    body = {"refresh_token": pair["refresh_token"]}
    assert (await client.post("/api/v1/auth/app/refresh", json=body)).status_code == 200
    fake_redis.expire_grace()
    assert (await client.post("/api/v1/auth/app/refresh", json=body)).status_code == 401
    assert (await me(client, pair["access_token"])).status_code == 401
    assert (await me(client, web.access_token)).status_code == 200


@pytest.mark.asyncio
async def test_app_logout_keeps_the_browser_logged_in(client, admin_user):
    web = mint_session_tokens(admin_user.email)
    pair = await app_pair(client, web.access_token)
    r = await client.post("/api/v1/auth/app/logout", json={"refresh_token": pair["refresh_token"]})
    assert r.status_code == 200
    assert (await me(client, pair["access_token"])).status_code == 401
    assert (await me(client, web.access_token)).status_code == 200


@pytest.mark.asyncio
async def test_app_logout_refuses_a_browser_token(client, admin_user):
    web = mint_session_tokens(admin_user.email)
    r = await client.post("/api/v1/auth/app/logout", json={"refresh_token": web.refresh_token})
    assert r.status_code == 401
    assert (await me(client, web.access_token)).status_code == 200


@pytest.mark.asyncio
async def test_password_change_ends_app_sessions(client, admin_user, db):
    from src.db.users import User

    pair = await app_pair(client, mint_session_tokens(admin_user.email).access_token)
    time.sleep(1)
    user = await db.get(User, admin_user.id)
    user.password_changed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(user)
    await db.commit()
    assert (await me(client, pair["access_token"])).status_code == 401
    r = await client.post("/api/v1/auth/app/refresh", json={"refresh_token": pair["refresh_token"]})
    assert r.status_code == 401


@pytest.mark.asyncio
async def test_app_session_refuses_api_token_impersonation_jwt(client, admin_user):
    """The 1-hour JWT an org API token mints for a user (admin impersonation,
    amr=api_token) must not become a 30-day, self-renewing app session."""
    from src.security.session_context import AMR_CLAIM, AUTH_METHOD_API_TOKEN

    impersonation = create_access_token(
        {"sub": admin_user.email, "purpose": "session", AMR_CLAIM: AUTH_METHOD_API_TOKEN},
        expires_delta=timedelta(hours=1),
    )
    r = await client.post("/api/v1/auth/app/sessions", headers=bearer(impersonation))
    assert r.status_code == 403
