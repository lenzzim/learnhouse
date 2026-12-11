"""Session families: every sign-in is its own family of tokens (``fam``),
tagged with the client that holds it (``cli``), and can be revoked alone."""

import pytest
from fastapi import Depends, FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.events.database import get_db_session
from src.security.auth import (
    create_access_token,
    decode_jwt,
    decode_refresh_token,
    get_authenticated_user,
    is_session_family_revoked,
    new_session_family,
    revoke_session_family,
)
from src.security.session_context import AMR_CLAIM, SORG_CLAIM
from src.services.auth.session import mint_app_session, mint_session_tokens
from src.tests.security.fake_redis import fake_redis  # noqa: F401


@pytest.fixture
def app(db):
    app = FastAPI()

    @app.get("/me")
    async def me(user=Depends(get_authenticated_user)):
        return {"id": user.id}

    app.dependency_overrides[get_db_session] = lambda: db
    yield app
    app.dependency_overrides.clear()


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


def test_minted_tokens_carry_family_and_client():
    r = mint_session_tokens("a@x.test")
    acc, ref = decode_jwt(r.access_token), decode_refresh_token(r.refresh_token)
    assert acc["fam"] == ref["fam"] == r.family and len(r.family) >= 16
    assert acc["cli"] == ref["cli"] == "web"


def test_each_login_is_a_new_family():
    assert mint_session_tokens("a@x.test").family != mint_session_tokens("a@x.test").family


def test_app_session_carries_provenance_and_app_client():
    web = decode_jwt(mint_session_tokens("a@x.test", amr="password", org_id=7).access_token)
    app = mint_app_session("a@x.test", web)
    acc = decode_jwt(app.access_token)
    assert acc["cli"] == "app" and acc["fam"] != web["fam"]
    assert acc[AMR_CLAIM] == "password" and acc[SORG_CLAIM] == 7
    assert decode_refresh_token(app.refresh_token)["fam"] == acc["fam"] == app.family


def test_family_revocation_roundtrip(fake_redis):  # noqa: F811
    fam = new_session_family()
    assert is_session_family_revoked(fam) is False
    assert revoke_session_family(fam) is True
    assert is_session_family_revoked(fam) is True
    assert is_session_family_revoked(None) is False


def test_family_check_fails_open_without_redis(monkeypatch):
    monkeypatch.setattr("src.security.auth._get_revocation_redis_client", lambda: None)
    assert revoke_session_family("abc") is False
    assert is_session_family_revoked("abc") is False


@pytest.mark.asyncio
async def test_access_token_of_revoked_family_is_rejected(client, admin_user, fake_redis):  # noqa: F811
    r = mint_session_tokens(admin_user.email)
    h = {"Authorization": f"Bearer {r.access_token}"}
    assert (await client.get("/me", headers=h)).status_code == 200
    revoke_session_family(r.family)
    assert (await client.get("/me", headers=h)).status_code == 401


@pytest.mark.asyncio
async def test_other_family_survives_a_revocation(client, admin_user, fake_redis):  # noqa: F811
    a, b = mint_session_tokens(admin_user.email), mint_session_tokens(admin_user.email)
    revoke_session_family(a.family)
    assert (await client.get("/me", headers={"Authorization": f"Bearer {b.access_token}"})).status_code == 200


@pytest.mark.asyncio
async def test_legacy_access_token_without_family_still_works(client, admin_user, fake_redis):  # noqa: F811
    legacy = create_access_token({"sub": admin_user.email, "purpose": "session"})
    assert (await client.get("/me", headers={"Authorization": f"Bearer {legacy}"})).status_code == 200
