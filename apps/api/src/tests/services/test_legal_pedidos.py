"""Pedido de exclusão e aviso aos administradores (N60, tarefa 6)."""

from datetime import datetime

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from src.core.events.database import get_db_session
from src.db.legal import AccountDeletionRequest
from src.db.user_organizations import UserOrganization
from src.db.users import User
from src.routers.legal import router as legal_router
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.legal import pedidos


@pytest.fixture
def notices(monkeypatch):
    calls = []
    monkeypatch.setattr(pedidos, "notify_admins_of_request", lambda *a, **k: calls.append(a))
    return calls


async def test_request_is_idempotent(db, regular_user, notices):
    first = await pedidos.request_deletion(db, regular_user.id)
    second = await pedidos.request_deletion(db, regular_user.id)
    assert first.request_uuid == second.request_uuid
    rows = (await db.execute(select(AccountDeletionRequest))).scalars().all()
    assert len(rows) == 1
    # sem administrador verificado, nenhum aviso; o ponto é não repetir
    assert notices == []  # sem admin verificado, e nunca repete


async def test_notice_sent_once_on_creation(db, regular_user, admin_user, notices):
    admin = await db.get(User, admin_user.id)
    admin.email_verified = True
    db.add(admin)
    await db.commit()
    await pedidos.request_deletion(db, regular_user.id)
    await pedidos.request_deletion(db, regular_user.id)
    assert len(notices) == 1
    emails, username, url = notices[0]
    assert emails[0][0] == "admin@test.com"
    assert username == "regular"
    assert url.endswith("/dash/users/settings/exclusoes")


async def test_cancel_then_request_again(db, regular_user, notices):
    first = await pedidos.request_deletion(db, regular_user.id)
    canceled = await pedidos.cancel_deletion(db, regular_user.id)
    assert canceled.status == "canceled" and canceled.canceled_at
    again = await pedidos.request_deletion(db, regular_user.id)
    assert again.status == "pending"
    assert again.request_uuid != first.request_uuid
    mine = await pedidos.get_my_deletion_request(db, regular_user.id)
    assert mine.request_uuid == again.request_uuid


async def test_cancel_without_pending_conflicts(db, regular_user):
    with pytest.raises(HTTPException) as exc:
        await pedidos.cancel_deletion(db, regular_user.id)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "DELETION_NOT_PENDING"


async def test_admin_lists_pending_of_own_org(db, admin_user, regular_user, org, notices):
    await pedidos.request_deletion(db, regular_user.id)
    items = await pedidos.list_deletion_requests(db, admin_user.id, org.id, "pending")
    assert [i.username for i in items] == ["regular"]
    assert items[0].can_conclude is True
    assert await pedidos.list_deletion_requests(db, admin_user.id, org.id, "done") == []


async def test_member_cannot_list(db, regular_user, org):
    with pytest.raises(HTTPException) as exc:
        await pedidos.list_deletion_requests(db, regular_user.id, org.id, "pending")
    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "DELETION_FORBIDDEN"


async def test_can_conclude_rules(db, admin_user, regular_user, org, other_org):
    assert await pedidos.can_conclude(db, admin_user.id, regular_user.id) is True
    assert await pedidos.can_conclude(db, admin_user.id, admin_user.id) is False
    db.add(UserOrganization(user_id=regular_user.id, org_id=other_org.id, role_id=2,
                            creation_date=str(datetime.now()), update_date=str(datetime.now())))
    await db.commit()
    assert await pedidos.can_conclude(db, admin_user.id, regular_user.id) is False
    admin = await db.get(User, admin_user.id)
    admin.is_superadmin = True
    db.add(admin)
    await db.commit()
    db.__dict__.pop("_superadmin_cache", None)
    assert await pedidos.can_conclude(db, admin_user.id, regular_user.id) is True


def test_notify_escapes_username(monkeypatch):
    sent = []
    import src.services.email.utils as utils

    monkeypatch.setattr(utils, "send_email", lambda **k: sent.append(k))
    pedidos.notify_admins_of_request([("a@x.com", "Org")], "<b>x</b>", "https://x/dash/users/settings/exclusoes")
    assert len(sent) == 1
    assert "&lt;b&gt;x&lt;/b&gt;" in sent[0]["body"]
    assert "<b>x</b>" not in sent[0]["body"]
    assert sent[0]["subject"] == "Pedido de exclusão de conta no Discipulei"


# ---------------------------------------------------------------------------
# Rotas
# ---------------------------------------------------------------------------

@pytest.fixture
def make_client(db):
    """Cliente HTTP com a sessão de teste e o usuário autenticado escolhido."""
    app = FastAPI()
    app.include_router(legal_router, prefix="/api/v1/legal")
    app.dependency_overrides[get_db_session] = lambda: db

    def build(user):
        app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: user
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    yield build
    app.dependency_overrides.clear()


async def test_route_post_twice_same_request(make_client, regular_user, notices):
    async with make_client(regular_user) as c:
        a = await c.post("/api/v1/legal/deletion-request")
        b = await c.post("/api/v1/legal/deletion-request")
        got = await c.get("/api/v1/legal/deletion-request")
    assert a.status_code == 200 and b.status_code == 200
    assert a.json()["request_uuid"] == b.json()["request_uuid"]
    assert got.json()["request_uuid"] == a.json()["request_uuid"]


async def test_route_delete_cancels(make_client, regular_user, notices):
    async with make_client(regular_user) as c:
        await c.post("/api/v1/legal/deletion-request")
        r = await c.delete("/api/v1/legal/deletion-request")
        again = await c.delete("/api/v1/legal/deletion-request")
    assert r.status_code == 200 and r.json()["status"] == "canceled"
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "DELETION_NOT_PENDING"


async def test_route_admin_list_forbidden_for_member(make_client, regular_user, org):
    async with make_client(regular_user) as c:
        r = await c.get(f"/api/v1/legal/admin/deletion-requests?org_id={org.id}")
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "DELETION_FORBIDDEN"


async def test_route_admin_list_invalid_status(make_client, admin_user, org):
    async with make_client(admin_user) as c:
        r = await c.get(f"/api/v1/legal/admin/deletion-requests?org_id={org.id}&status=bogus")
    assert r.status_code == 422


async def test_route_admin_list_ok(make_client, admin_user, regular_user, org, notices):
    async with make_client(regular_user) as c:
        await c.post("/api/v1/legal/deletion-request")
    async with make_client(admin_user) as c:
        r = await c.get(f"/api/v1/legal/admin/deletion-requests?org_id={org.id}")
    assert r.status_code == 200
    assert [i["username"] for i in r.json()] == ["regular"]
    assert r.json()[0]["can_conclude"] is True
