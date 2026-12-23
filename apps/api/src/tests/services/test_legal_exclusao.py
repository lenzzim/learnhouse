"""Exclusão completa da conta, guiada pelo metadata (N60, tarefa 7)."""

from datetime import datetime

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func
from sqlmodel import SQLModel, select

from src.core.events.database import get_db_session, import_all_models
from src.db.api_tokens import APIToken
from src.db.bible_marks import BibleVerseMark
from src.db.communities.batepapos import CommunityEvent, CommunityEventRsvp
from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussion_reactions import DiscussionReaction
from src.db.communities.discussions import Discussion
from src.db.communities.social import (
    CommunityNotification,
    CommunityProfile,
    CommunityProfileConsent,
    UserFollow,
)
from src.db.legal import AccountDeletionRequest, TermsAcceptance
from src.db.notes import Note, NoteAttachment, NoteCollection, NoteSyncCounter, NoteTag, NoteTagMap
from src.db.user_audit_events import UserAuditEvent
from src.db.user_organizations import UserOrganization
from src.db.users import User
from src.routers.legal import router as legal_router
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.legal import exclusao, pedidos
from src.services.legal.exclusao import DELETION_RULES, EXTRA_USER_COLUMNS, delete_account

NOW = str(datetime.now())
KEY = "1/2/abc123.png"


def _user_fk_columns() -> set[str]:
    import_all_models()
    return {
        f"{t.name}.{fk.parent.name}"
        for t in SQLModel.metadata.tables.values()
        for fk in t.foreign_keys
        if fk.column.table.name == "user" and fk.column.name == "id"
    }


# ---------------------------------------------------------------------------
# Registro de regras
# ---------------------------------------------------------------------------


def test_every_user_fk_has_a_rule():
    fks = _user_fk_columns()
    faltando = fks - DELETION_RULES.keys()
    assert not faltando, f"tabelas sem regra de exclusão: {sorted(faltando)}"
    assert not (DELETION_RULES.keys() - fks), "regra para coluna que não existe"


def test_rules_have_reasons():
    assert all(acao in ("delete", "keep") and motivo.strip() for acao, motivo in DELETION_RULES.values())
    assert all(acao in ("delete", "keep") and motivo.strip() for acao, motivo in EXTRA_USER_COLUMNS.values())


def test_keep_rules_are_exactly_the_agreed_ones():
    keep = {k for k, (acao, _) in DELETION_RULES.items() if acao == "keep"}
    assert keep == {
        "board.created_by",
        "playground.created_by",
        "activity.last_modified_by_id",
        "activityversion.created_by_id",
        "resourceauthor.user_id",
        "community_event.created_by",
        "moderation_case.target_user_id",
        "moderation_case.decided_by",
        "moderation_action.actor_id",
        "webhook_endpoint.created_by_user_id",
        "userorganization.user_id",
        "account_deletion_request.user_id",
        "account_deletion_request.concluded_by",
    }


def test_extra_user_columns_exist_without_fk():
    import_all_models()
    tables = SQLModel.metadata.tables
    for key in EXTRA_USER_COLUMNS:
        table, column = key.split(".")
        assert table in tables, key
        col = tables[table].c[column]
        assert not any(fk.column.table.name == "user" for fk in col.foreign_keys), key
    assert {"code_submission.user_id", "mediasharetoken.created_by_user_id"} <= EXTRA_USER_COLUMNS.keys()


def test_cascade_graph_is_supported():
    """Toda tabela que a cascata alcança tem filhos só com CASCADE/SET NULL na chave única."""
    import_all_models()
    purger = exclusao._Purger(db=None, report=exclusao.DeletionReport())
    pending = [k.split(".")[0] for k, (acao, _) in {**DELETION_RULES, **EXTRA_USER_COLUMNS}.items()
               if acao == "delete"]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        for child, _col, ondelete in purger._children(purger.table(name)):
            assert ondelete in ("CASCADE", "SET NULL"), f"{child.name} -> {name}"
            if ondelete == "CASCADE":
                pending.append(child.name)
    assert {"discussioncomment", "note_tag_map", "trailstep"} <= seen


# ---------------------------------------------------------------------------
# Apoio
# ---------------------------------------------------------------------------


async def _community(db, org) -> Community:
    c = Community(name="Geral", org_id=org.id, community_uuid="community_geral", creation_date=NOW, update_date=NOW)
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _post(db, org, community, author_id: int, uuid: str) -> Discussion:
    d = Discussion(title="Post", content="texto", community_id=community.id, org_id=org.id,
                   author_id=author_id, discussion_uuid=uuid, creation_date=NOW, update_date=NOW)
    db.add(d)
    await db.commit()
    await db.refresh(d)
    return d


async def _comment(db, discussion_id: int, author_id: int, uuid: str) -> DiscussionComment:
    c = DiscussionComment(content="comentário", discussion_id=discussion_id, author_id=author_id,
                          comment_uuid=uuid, creation_date=NOW, update_date=NOW)
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _count(db, model, *where) -> int:
    return (await db.execute(select(func.count()).select_from(model).where(*where))).scalar_one()


@pytest.fixture
def storage(monkeypatch):
    """Nada toca o disco: captura as chamadas de armazenamento e de auditoria."""
    from src.services.courses.transfer import storage_utils
    from src.services.notes import attachments

    calls = {"bytes": [], "dirs": [], "audit": []}

    async def fake_remove_bytes(key):
        calls["bytes"].append(key)

    def fake_delete_dir(path):
        calls["dirs"].append(path)
        return True

    async def fake_audit(**kwargs):
        calls["audit"].append(kwargs)

    monkeypatch.setattr(attachments, "remove_bytes", fake_remove_bytes)
    monkeypatch.setattr(storage_utils, "delete_storage_directory", fake_delete_dir)
    monkeypatch.setattr(exclusao, "record_audit_event", fake_audit)
    monkeypatch.setattr(pedidos, "notify_admins_of_request", lambda *a, **k: None)
    return calls


# ---------------------------------------------------------------------------
# delete_account
# ---------------------------------------------------------------------------


async def test_delete_account_removes_personal_content(db, admin_user, regular_user, org, storage):
    uid, other = regular_user.id, admin_user.id
    community = await _community(db, org)

    collection = NoteCollection(collection_uuid="col_1", user_id=uid, org_id=org.id, name="Pasta")
    db.add(collection)
    await db.commit()
    child_collection = NoteCollection(collection_uuid="col_2", user_id=uid, org_id=org.id, name="Sub",
                                      parent_id=collection.id)
    note = Note(note_uuid="note_1", user_id=uid, org_id=org.id, title="Minha nota", collection_id=collection.id)
    tag = NoteTag(tag_uuid="tag_1", user_id=uid, org_id=org.id, name="Fé", name_lower="fé")
    db.add_all([child_collection, note, tag])
    await db.commit()
    db.add_all([
        NoteTagMap(note_id=note.id, tag_id=tag.id),
        NoteSyncCounter(user_id=uid, last_seq=3),
        NoteAttachment(attachment_uuid="noteatt_1", user_id=uid, org_id=org.id, note_id=note.id,
                       storage_key=KEY, mime="image/png"),
        BibleVerseMark(user_id=uid, book="JHN", chapter=3, verse=16, color="verde"),
    ])
    post = await _post(db, org, community, uid, "discussion_a")
    await _comment(db, post.id, uid, "comment_a")
    event = CommunityEvent(title="Bate-papo", org_id=org.id, starts_at="2030-01-01T20:00:00", created_by=other)
    db.add_all([
        DiscussionReaction(discussion_id=post.id, user_id=uid, emoji="🙏"),
        event,
        UserFollow(follower_id=uid, followed_id=other, org_id=org.id, creation_date=NOW),
        UserFollow(follower_id=other, followed_id=uid, org_id=org.id, creation_date=NOW),
        CommunityProfile(user_id=uid, org_id=org.id, visible=True, bio="Servo"),
        CommunityProfileConsent(user_id=uid, org_id=org.id, version=1, accepted_at=NOW),
        APIToken(name="t", org_id=org.id, created_by_user_id=uid, token_uuid="apitoken_1"),
        TermsAcceptance(user_id=uid, terms_version=1, privacy_version=1, faith_consent=True, accepted_at=NOW),
        UserAuditEvent(user_id=uid, event_type="login", ip="203.0.113.9"),
    ])
    await db.commit()
    db.add(CommunityEventRsvp(event_id=event.id, user_id=uid, status="going"))
    await db.commit()

    report = await delete_account(db, uid)
    await db.commit()

    for model, column in [
        (Note, Note.user_id), (NoteAttachment, NoteAttachment.user_id), (NoteCollection, NoteCollection.user_id),
        (NoteTag, NoteTag.user_id), (NoteSyncCounter, NoteSyncCounter.user_id),
        (BibleVerseMark, BibleVerseMark.user_id), (Discussion, Discussion.author_id),
        (DiscussionComment, DiscussionComment.author_id), (DiscussionReaction, DiscussionReaction.user_id),
        (CommunityEventRsvp, CommunityEventRsvp.user_id), (UserFollow, UserFollow.follower_id),
        (UserFollow, UserFollow.followed_id), (CommunityProfile, CommunityProfile.user_id),
        (CommunityProfileConsent, CommunityProfileConsent.user_id), (APIToken, APIToken.created_by_user_id),
        (TermsAcceptance, TermsAcceptance.user_id), (UserAuditEvent, UserAuditEvent.user_id),
    ]:
        assert await _count(db, model, column == uid) == 0, f"{model.__tablename__}.{column.key} sobrou"
    assert await _count(db, NoteTagMap) == 0
    # O encontro é de outra pessoa e continua.
    assert await _count(db, CommunityEvent, CommunityEvent.id == event.id) == 1

    assert report.storage_keys == [KEY]
    assert report.user_dir == "content/users/user_regular"
    assert report.rows["note"] == 1
    assert report.rows["user_follow"] == 2

    user = (await db.execute(select(User).where(User.id == uid))).scalars().one()
    assert user.email == f"deleted-user-{uid}@anonymized.example.com"
    assert user.username == f"deleted_user_{uid}"
    assert user.birth_month is None
    assert user.extra_metadata == {}
    assert user.is_superadmin is False
    # O vínculo anônimo com a organização fica.
    assert await _count(db, UserOrganization, UserOrganization.user_id == uid) == 1


async def test_delete_account_keeps_other_peoples_posts(db, admin_user, regular_user, org, storage):
    a, b = regular_user.id, admin_user.id
    community = await _community(db, org)
    post_b = await _post(db, org, community, b, "discussion_b")
    comment_a = await _comment(db, post_b.id, a, "comment_a_on_b")
    post_a = await _post(db, org, community, a, "discussion_a")
    comment_b = await _comment(db, post_a.id, b, "comment_b_on_a")
    other_b = await _comment(db, post_b.id, b, "comment_b_on_b")
    post_b.accepted_comment_id = comment_a.id
    db.add(post_b)
    db.add(CommunityNotification(notification_uuid="notif_1", user_id=b, org_id=org.id, actor_id=b,
                                 discussion_id=post_a.id, creation_date=NOW))
    await db.commit()

    await delete_account(db, a)
    await db.commit()

    assert await _count(db, Discussion, Discussion.id == post_b.id) == 1
    assert await _count(db, DiscussionComment, DiscussionComment.id == comment_a.id) == 0
    assert await _count(db, Discussion, Discussion.id == post_a.id) == 0
    assert await _count(db, DiscussionComment, DiscussionComment.id == comment_b.id) == 0
    assert await _count(db, DiscussionComment, DiscussionComment.id == other_b.id) == 1
    assert await _count(db, CommunityNotification) == 0
    # A resposta útil apagada não fica apontada no post de B.
    accepted = (await db.execute(
        select(Discussion.accepted_comment_id).where(Discussion.id == post_b.id)
    )).scalar_one()
    assert accepted is None


async def test_moderation_cases_of_deleted_items_are_forgotten(db, admin_user, regular_user, org, storage):
    from src.db.communities.moderacao import ContentReport, ModerationAction, ModerationCase

    a, b = regular_user.id, admin_user.id
    community = await _community(db, org)
    post_a = await _post(db, org, community, a, "discussion_a")
    post_b = await _post(db, org, community, b, "discussion_b")
    comment_a = await _comment(db, post_b.id, a, "comment_a_on_b")

    def case(uuid, target_type, target_id, evidence=None):
        return ModerationCase(case_uuid=uuid, org_id=org.id, target_type=target_type, target_id=target_id,
                              target_user_id=a, evidence=evidence)

    plain = case("case_plain", "discussion", post_a.id)
    grave = case("case_grave", "comment", comment_a.id, evidence={"content": "cópia"})
    other = case("case_other", "discussion", post_b.id)
    db.add_all([plain, grave, other])
    await db.commit()
    db.add_all([
        ContentReport(org_id=org.id, case_id=plain.id, reporter_id=b, target_type="discussion",
                      target_id=post_a.id, reason="spam"),
        ModerationAction(case_id=plain.id, actor_id=b, action="hide"),
    ])
    await db.commit()

    await delete_account(db, a)
    await db.commit()

    assert await _count(db, ModerationCase, ModerationCase.case_uuid == "case_plain") == 0
    assert await _count(db, ContentReport) == 0
    assert await _count(db, ModerationAction) == 0
    kept = (await db.execute(
        select(ModerationCase.evidence, ModerationCase.status).where(ModerationCase.case_uuid == "case_grave")
    )).one()
    assert kept.evidence["content"] == "cópia"
    assert kept.evidence["item_deleted_at"]
    assert kept.status == "open"
    untouched = (await db.execute(
        select(ModerationCase.evidence).where(ModerationCase.case_uuid == "case_other")
    )).scalar_one()
    assert untouched is None


async def test_conclude_removes_images_of_published_posts(db, admin_user, regular_user, org, storage):
    """As imagens de um post são cópias ``scope='discussion'`` com o user_id do autor."""
    community = await _community(db, org)
    post = await _post(db, org, community, regular_user.id, "discussion_a")
    db.add(NoteAttachment(attachment_uuid="noteatt_pub", user_id=regular_user.id, org_id=org.id,
                          scope="discussion", discussion_id=post.id, storage_key="1/2/pub.png",
                          mime="image/png"))
    await db.commit()
    req = await pedidos.request_deletion(db, regular_user.id)

    await exclusao.conclude_deletion(db, admin_user.id, req.request_uuid, "regular")

    assert storage["bytes"] == ["1/2/pub.png"]
    assert await _count(db, NoteAttachment) == 0


async def test_original_email_is_free_again(db, regular_user, storage):
    await delete_account(db, regular_user.id)
    await db.commit()
    assert await _count(db, User, User.email == "regular@test.com") == 0


# ---------------------------------------------------------------------------
# conclude_deletion
# ---------------------------------------------------------------------------


async def test_conclude_requires_typed_username(db, admin_user, regular_user, org, storage):
    req = await pedidos.request_deletion(db, regular_user.id)
    with pytest.raises(HTTPException) as exc:
        await exclusao.conclude_deletion(db, admin_user.id, req.request_uuid, "errado")
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "DELETION_CONFIRMATION_MISMATCH"
    row = (await db.execute(select(AccountDeletionRequest))).scalars().one()
    assert row.status == "pending"
    assert await _count(db, User, User.email == "regular@test.com") == 1


async def test_conclude_marks_done_and_deletes_files(db, admin_user, regular_user, org, storage):
    db.add(NoteAttachment(attachment_uuid="noteatt_1", user_id=regular_user.id, org_id=org.id,
                          storage_key=KEY, mime="image/png"))
    await db.commit()
    req = await pedidos.request_deletion(db, regular_user.id)

    out = await exclusao.conclude_deletion(db, admin_user.id, req.request_uuid, "  regular ")

    assert out.status == "done" and out.concluded_at
    row = (await db.execute(select(AccountDeletionRequest))).scalars().one()
    assert row.status == "done"
    assert row.concluded_by == admin_user.id
    assert row.user_id == regular_user.id
    assert storage["bytes"] == [KEY]
    assert storage["dirs"] == ["content/users/user_regular"]
    assert storage["audit"] == [{
        "event_type": "account_deleted",
        "user_id": regular_user.id,
        "metadata": {"request_uuid": req.request_uuid, "concluded_by": admin_user.id},
    }]
    assert await _count(db, User, User.email == "regular@test.com") == 0


async def test_conclude_twice_conflicts(db, admin_user, regular_user, org, storage):
    req = await pedidos.request_deletion(db, regular_user.id)
    await exclusao.conclude_deletion(db, admin_user.id, req.request_uuid, "regular")
    with pytest.raises(HTTPException) as exc:
        await exclusao.conclude_deletion(db, admin_user.id, req.request_uuid, "regular")
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "DELETION_NOT_PENDING"


async def test_conclude_closes_every_pending_request_of_the_user(db, admin_user, regular_user, org, storage):
    first = await pedidos.request_deletion(db, regular_user.id)
    # Pedido duplicado por corrida (dois POST ao mesmo tempo).
    db.add(AccountDeletionRequest(request_uuid="delreq_dup", user_id=regular_user.id,
                                  status="pending", requested_at=NOW))
    await db.commit()

    await exclusao.conclude_deletion(db, admin_user.id, first.request_uuid, "regular")

    rows = (await db.execute(select(AccountDeletionRequest))).scalars().all()
    assert len(rows) == 2
    assert {r.status for r in rows} == {"done"}
    assert {r.concluded_by for r in rows} == {admin_user.id}
    assert len({r.concluded_at for r in rows}) == 1


async def test_member_cannot_conclude(db, admin_user, regular_user, org, storage):
    req = await pedidos.request_deletion(db, admin_user.id)
    with pytest.raises(HTTPException) as exc:
        await exclusao.conclude_deletion(db, regular_user.id, req.request_uuid, "admin")
    assert exc.value.status_code == 403
    assert exc.value.detail["code"] == "DELETION_FORBIDDEN"
    assert await _count(db, User, User.email == "admin@test.com") == 1


async def test_conclude_unknown_request_is_404(db, admin_user, storage):
    with pytest.raises(HTTPException) as exc:
        await exclusao.conclude_deletion(db, admin_user.id, "delreq_nao_existe", "x")
    assert exc.value.status_code == 404


# ---------------------------------------------------------------------------
# Rota
# ---------------------------------------------------------------------------


@pytest.fixture
def make_client(db):
    app = FastAPI()
    app.include_router(legal_router, prefix="/api/v1/legal")
    app.dependency_overrides[get_db_session] = lambda: db

    def build(user):
        app.dependency_overrides[get_authenticated_non_api_token_user] = lambda: user
        return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")

    yield build
    app.dependency_overrides.clear()


async def test_route_conclude(make_client, admin_user, regular_user, org, storage):
    async with make_client(regular_user) as c:
        req = (await c.post("/api/v1/legal/deletion-request")).json()
    url = f"/api/v1/legal/admin/deletion-requests/{req['request_uuid']}/conclude"
    async with make_client(regular_user) as c:
        forbidden = await c.post(url, json={"confirmation": "regular"})
    async with make_client(admin_user) as c:
        wrong = await c.post(url, json={"confirmation": "errado"})
        ok = await c.post(url, json={"confirmation": "regular"})
        again = await c.post(url, json={"confirmation": "regular"})
    assert forbidden.status_code == 403
    assert forbidden.json()["detail"]["code"] == "DELETION_FORBIDDEN"
    assert wrong.status_code == 422
    assert wrong.json()["detail"]["code"] == "DELETION_CONFIRMATION_MISMATCH"
    assert ok.status_code == 200 and ok.json()["status"] == "done"
    assert again.status_code == 409
