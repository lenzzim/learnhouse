"""Modelo de posts programados (N58, parte 1)."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi import HTTPException
from sqlmodel import select
from starlette.requests import Request

from src.db.communities.communities import Community
from src.db.communities.programados import (
    STATUS_CANCELADO,
    STATUS_PENDENTE,
    STATUS_PUBLICADO,
    ScheduledPost,
    ScheduledPostCreate,
    ScheduledPostUpdate,
)
from src.db.notes import Note
from src.db.roles import Role, RoleTypeEnum
from src.db.user_organizations import UserOrganization
from src.db.usergroups import UserGroup
from src.db.users import PublicUser, User
from src.services.communities import programados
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


# ---------------------------------------------------------------------------
# Agendamento (Task 2)
# ---------------------------------------------------------------------------

AGORA = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)  # 09:00 em Brasília


def _req() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b""})


async def _pessoa(db, org, *, id, username, role_id):
    u = User(
        id=id, username=username, first_name=username.title(), last_name="Teste",
        email=f"{username}@test.com", password="hashed_password",
        user_uuid=f"user_{username}", creation_date=_now(), update_date=_now(),
    )
    db.add(u)
    await db.commit()
    db.add(UserOrganization(user_id=u.id, org_id=org.id, role_id=role_id,
                            creation_date=_now(), update_date=_now()))
    await db.commit()
    return PublicUser(id=u.id, username=u.username, first_name=u.first_name,
                      last_name=u.last_name, email=u.email, user_uuid=u.user_uuid)


async def _espaco(db, org, *, id, uuid, moderation_settings=None):
    c = Community(
        id=id, org_id=org.id, name=f"Espaço {uuid}", description="", public=True,
        thumbnail_image="", community_uuid=uuid, moderation_words=[],
        moderation_settings=moderation_settings,
        creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


@pytest.fixture
async def mundo(db, org, admin_user, regular_user, user_role):
    db.add(Role(id=2, name="Maintainer", org_id=org.id, role_type=RoleTypeEnum.TYPE_ORGANIZATION,
                role_uuid="role_maint", rights={}, creation_date=_now(), update_date=_now()))
    await db.commit()
    mantenedor = await _pessoa(db, org, id=5, username="mantenedor", role_id=2)
    outra = await _pessoa(db, org, id=6, username="outra", role_id=user_role.id)
    geral = await _espaco(db, org, id=10, uuid="community_geral")
    return dict(admin=admin_user, membro=regular_user, mantenedor=mantenedor, outra=outra,
                org=org, geral=geral)


def _novo(local="2026-12-22T07:00", **kw):
    base = dict(title="Título", content="Corpo", label="general", publish_at_local=local)
    base.update(kw)
    return ScheduledPostCreate(**base)


async def _agendar(db, user, community_uuid, data, **kw):
    kw.setdefault("agora", AGORA)
    return await programados.agendar_post(_req(), db, user, community_uuid, data, **kw)


async def test_agendar_grava_utc_e_devolve_local(db, mundo):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo("2026-12-22T07:00"))
    assert r.publish_at == "2026-12-22T10:00:00Z"
    assert r.publish_at_local == "2026-12-22T07:00"
    assert r.status == STATUS_PENDENTE
    assert r.community_uuid == "community_geral"
    assert r.community_name == m["geral"].name
    row = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == r.scheduled_uuid))).one()
    assert row.publish_at == "2026-12-22T10:00:00Z"
    assert row.author_id == m["membro"].id and row.org_id == m["org"].id


async def test_janela_minima_e_maxima(db, mundo):
    m = mundo
    for local in ("2026-12-21T09:04", "2027-03-21T09:01"):
        with pytest.raises(HTTPException) as exc:
            await _agendar(db, m["membro"], "community_geral", _novo(local))
        assert exc.value.status_code == 422
    for local in ("2026-12-21T09:05", "2027-03-21T09:00"):
        r = await _agendar(db, m["membro"], "community_geral", _novo(local))
        assert r.publish_at_local == local
    with pytest.raises(HTTPException) as exc:
        await _agendar(db, m["membro"], "community_geral", _novo("amanha"))
    assert exc.value.status_code == 422


async def test_so_autor_ve_edita_e_cancela(db, mundo):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo())
    assert [x.scheduled_uuid for x in await programados.listar_meus_programados(db, m["membro"], m["org"].id)] == [r.scheduled_uuid]
    assert await programados.listar_meus_programados(db, m["outra"], m["org"].id) == []
    with pytest.raises(HTTPException) as exc:
        await programados.editar_programado(db, m["outra"], r.scheduled_uuid, ScheduledPostUpdate(title="x"), agora=AGORA)
    assert exc.value.status_code == 404
    with pytest.raises(HTTPException) as exc:
        await programados.cancelar_programado(db, m["outra"], r.scheduled_uuid)
    assert exc.value.status_code == 404


async def test_editar_ou_cancelar_fora_de_pendente_da_409(db, mundo):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo())
    row = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == r.scheduled_uuid))).one()
    row.status = STATUS_PUBLICADO
    db.add(row)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await programados.editar_programado(db, m["membro"], r.scheduled_uuid, ScheduledPostUpdate(title="x"), agora=AGORA)
    assert exc.value.status_code == 409
    with pytest.raises(HTTPException) as exc:
        await programados.cancelar_programado(db, m["membro"], r.scheduled_uuid)
    assert exc.value.status_code == 409

    # Cancelar um pendente funciona e sai da lista padrão.
    r2 = await _agendar(db, m["membro"], "community_geral", _novo())
    c = await programados.cancelar_programado(db, m["membro"], r2.scheduled_uuid)
    assert c.status == STATUS_CANCELADO
    padrao = await programados.listar_meus_programados(db, m["membro"], m["org"].id)
    assert r2.scheduled_uuid not in [x.scheduled_uuid for x in padrao]
    todos = await programados.listar_meus_programados(db, m["membro"], m["org"].id, incluir_encerrados=True)
    assert r2.scheduled_uuid in [x.scheduled_uuid for x in todos]


async def test_editar_conteudo_de_nota_vira_texto(db, mundo):
    m = mundo
    db.add(Note(note_uuid="note_a", user_id=m["membro"].id, org_id=m["org"].id, title="Nota",
                content_json="{}", content_text="texto", created_at=_now(), updated_at=_now()))
    db.add(Note(note_uuid="note_lixo", user_id=m["membro"].id, org_id=m["org"].id, title="Lixo",
                created_at=_now(), updated_at=_now(), deleted_at=_now()))
    db.add(Note(note_uuid="note_alheia", user_id=m["outra"].id, org_id=m["org"].id, title="Alheia",
                created_at=_now(), updated_at=_now()))
    await db.commit()

    for uuid in ("note_lixo", "note_alheia", "note_inexistente"):
        with pytest.raises(HTTPException) as exc:
            await _agendar(db, m["membro"], "community_geral",
                           _novo(title="", content="", label="general"), note_uuid=uuid)
        assert exc.value.status_code == 404

    r = await _agendar(db, m["membro"], "community_geral",
                       _novo(title="", content="", label="general"), note_uuid="note_a")
    assert r.source == "nota"
    e = await programados.editar_programado(db, m["membro"], r.scheduled_uuid,
                                            ScheduledPostUpdate(content="novo corpo"), agora=AGORA)
    assert e.source == "texto"
    row = (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == r.scheduled_uuid))).one()
    assert row.content == "novo corpo"


async def test_editar_horario_revalida_janela(db, mundo):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo())
    e = await programados.editar_programado(db, m["membro"], r.scheduled_uuid,
                                            ScheduledPostUpdate(publish_at_local="2026-12-23T08:30"), agora=AGORA)
    assert e.publish_at == "2026-12-23T11:30:00Z"
    with pytest.raises(HTTPException) as exc:
        await programados.editar_programado(db, m["membro"], r.scheduled_uuid,
                                            ScheduledPostUpdate(publish_at_local="2026-12-21T09:01"), agora=AGORA)
    assert exc.value.status_code == 422


async def test_aviso_exige_lider(db, mundo):
    m = mundo
    with pytest.raises(HTTPException) as exc:
        await _agendar(db, m["membro"], "community_geral", _novo(is_aviso=True))
    assert exc.value.status_code == 403
    r = await _agendar(db, m["mantenedor"], "community_geral", _novo(is_aviso=True))
    assert r.is_aviso is True
    assert await programados.eh_lider_do_espaco(db, m["mantenedor"].id, m["geral"]) is True
    assert await programados.eh_lider_do_espaco(db, m["membro"].id, m["geral"]) is False


async def test_limite_de_3_avisos_por_dia_brasilia(db, mundo):
    m = mundo
    for _ in range(3):
        await _agendar(db, m["admin"], "community_geral", _novo("2026-12-22T23:59", is_aviso=True))
    with pytest.raises(HTTPException) as exc:
        await _agendar(db, m["admin"], "community_geral", _novo("2026-12-22T10:00", is_aviso=True))
    assert exc.value.status_code == 429
    assert exc.value.detail == "Limite de 3 avisos por dia neste espaço"
    # 00:01 de 23/12 em Brasília é outro dia, mesmo sendo o mesmo dia em UTC.
    r = await _agendar(db, m["admin"], "community_geral", _novo("2026-12-23T00:01", is_aviso=True))
    assert r.publish_at == "2026-12-23T03:01:00Z"
    # Post comum não conta no limite.
    await _agendar(db, m["admin"], "community_geral", _novo("2026-12-22T10:00"))
    assert await programados.avisos_no_dia(db, m["geral"].id, programados.dia_brasilia("2026-12-23T02:59:00Z")) == 3
    assert programados.dia_brasilia("2026-12-23T02:59:00Z").isoformat() == "2026-12-22"


async def test_nao_membro_ou_sem_permissao_de_publicar_nao_agenda(db, mundo):
    m = mundo
    db.add(UserGroup(id=1, org_id=m["org"].id, name="Autores", description="",
                     usergroup_uuid="usergroup_autores", creation_date=_now(), update_date=_now()))
    await db.commit()
    await _espaco(db, m["org"], id=11, uuid="community_blog",
                  moderation_settings={"post_policy": "group", "post_usergroup_uuid": "usergroup_autores"})
    with pytest.raises(HTTPException) as exc:
        await _agendar(db, m["membro"], "community_blog", _novo())
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        await _agendar(db, m["membro"], "community_inexistente", _novo())
    assert exc.value.status_code in (403, 404)


def test_conversao_de_fuso():
    assert programados.local_para_utc("2026-12-22T07:00") == datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
    assert programados.utc_para_local("2026-12-22T10:00:00Z") == "2026-12-22T07:00"
    with pytest.raises(HTTPException) as exc:
        programados.local_para_utc("22/12/2026 07:00")
    assert exc.value.status_code == 422
