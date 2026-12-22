"""Modelo de posts programados (N58, parte 1)."""

from datetime import datetime

from sqlmodel import select

from src.db.communities.communities import Community
from src.db.communities.programados import STATUS_PENDENTE, ScheduledPost
from src.db.communities.social import (
    NOTIFICATION_AVISO,
    NOTIFICATION_PROGRAMADO_FALHOU,
    CommunityNotification,
    NotificationRead,
)


def _now() -> str:
    return str(datetime.now())


async def test_scheduled_post_roundtrip(db, org, admin_user):
    comm = Community(
        community_uuid="community_prog", org_id=org.id, name="Geral",
        creation_date=_now(), update_date=_now(),
    )
    db.add(comm)
    await db.commit()
    await db.refresh(comm)

    db.add(ScheduledPost(
        scheduled_uuid="scheduled_abc", org_id=org.id, author_id=admin_user.id,
        community_id=comm.id, publish_at="2026-12-22T10:00:00Z",
        title="Aviso", content="{}", label="Estudo",
        created_at=_now(), updated_at=_now(),
    ))
    await db.commit()

    row = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == "scheduled_abc"))).one()
    assert row.status == STATUS_PENDENTE == "pendente"
    assert row.publish_at == "2026-12-22T10:00:00Z"
    assert row.is_aviso is False
    assert row.source == "texto"
    assert row.created_via == "app"
    assert row.discussion_id is None and row.note_id is None and row.connection_id is None


def test_constantes_e_campos_de_notificacao():
    assert NOTIFICATION_AVISO == "aviso"
    assert NOTIFICATION_PROGRAMADO_FALHOU == "programado_falhou"
    assert "scheduled_post_id" in CommunityNotification.model_fields
    r = NotificationRead(notification_uuid="n", kind="aviso", creation_date="", read=False)
    assert r.scheduled_uuid is None and r.scheduled_title is None
