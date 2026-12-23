"""Pedido de exclusão e aviso aos administradores (N60, tarefa 6)."""

from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlmodel import select

from src.db.legal import AccountDeletionRequest
from src.db.user_organizations import UserOrganization
from src.db.users import User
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
