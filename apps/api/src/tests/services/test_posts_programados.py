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
from src.tests.services.legal_apoio import aceitar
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
    # N60: publishing needs a current terms acceptance.
    for u in (admin_user, regular_user, mantenedor, outra):
        await aceitar(db, u.id)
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


# ---------------------------------------------------------------------------
# Publicador e aviso (Task 3)
# ---------------------------------------------------------------------------

import json  # noqa: E402

from src.db.communities.discussions import Discussion  # noqa: E402
from src.db.communities.moderacao import UserBlock  # noqa: E402
from src.db.communities.programados import STATUS_FALHOU, STATUS_PUBLICANDO  # noqa: E402
from src.db.courses.courses import Course  # noqa: E402
from src.db.notes import NoteAttachment  # noqa: E402
from src.db.trail_runs import TrailRun  # noqa: E402
from src.db.trails import Trail  # noqa: E402
from src.db.usergroup_resources import UserGroupResource  # noqa: E402
from src.db.usergroup_user import UserGroupUser  # noqa: E402
from src.services.communities import publicador, social  # noqa: E402
from src.services.communities.discussions import (  # noqa: E402
    create_discussion,
    get_discussions_by_community,
    pin_discussion,
)


@pytest.fixture
def sem_efeitos_externos():
    with patch("src.services.communities.discussions.track", new_callable=AsyncMock), \
         patch("src.services.communities.discussions.dispatch_webhooks", new_callable=AsyncMock), \
         patch("src.services.communities.visibility.track", new_callable=AsyncMock), \
         patch("src.services.communities.visibility.dispatch_webhooks", new_callable=AsyncMock):
        yield


def _doc(texto: str, anexo: str = "") -> str:
    content = [{"type": "paragraph", "content": [{"type": "text", "text": texto}]}]
    if anexo:
        content.append({"type": "image", "attrs": {"anexo": anexo}})
    return json.dumps({"type": "doc", "content": content})


async def _row(db, scheduled_uuid: str) -> ScheduledPost:
    return (await db.exec(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == scheduled_uuid))).one()


async def _avisados(db) -> list:
    rows = (await db.exec(select(CommunityNotification).where(CommunityNotification.kind == NOTIFICATION_AVISO))).all()
    return sorted(n.user_id for n in rows)


async def _falhas(db) -> list:
    return list((await db.exec(
        select(CommunityNotification).where(CommunityNotification.kind == NOTIFICATION_PROGRAMADO_FALHOU)
    )).all())


async def _grupo(db, org, *, id, name, resources, members):
    g = UserGroup(id=id, org_id=org.id, name=name, description="",
                  usergroup_uuid=f"usergroup_{name.lower()}", creation_date=_now(), update_date=_now())
    db.add(g)
    await db.commit()
    for uuid in resources:
        db.add(UserGroupResource(usergroup_id=g.id, resource_uuid=uuid, org_id=org.id,
                                 creation_date=_now(), update_date=_now()))
    for user in members:
        db.add(UserGroupUser(usergroup_id=g.id, user_id=user.id, org_id=org.id,
                             creation_date=_now(), update_date=_now()))
    await db.commit()


async def test_request_de_sistema_serve_para_criar_e_fixar(db, mundo, sem_efeitos_externos):
    m = mundo
    d = await create_discussion(publicador.request_de_sistema(), "community_geral", "Oi", "Corpo",
                                "general", m["mantenedor"], db)
    fixado = await pin_discussion(publicador.request_de_sistema(), d.discussion_uuid, True, m["mantenedor"], db)
    assert fixado.is_pinned is True


async def test_titulo_vazio_sem_nota_da_422(db, mundo):
    m = mundo
    for kw in (dict(title=""), dict(title="  ", content="")):
        with pytest.raises(HTTPException) as exc:
            await _agendar(db, m["membro"], "community_geral", _novo(**kw))
        assert exc.value.status_code == 422
        assert exc.value.detail == "O título é obrigatório"
    assert (await db.exec(select(ScheduledPost))).all() == []


async def test_publica_no_horario_e_so_entao_aparece_no_espaco(db, mundo, sem_efeitos_externos):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo(title="Programado", content="Corpo"))

    for leitor in (m["outra"], m["membro"]):
        antes = await get_discussions_by_community(_req(), "community_geral", leitor, db)
        assert "Programado" not in [d.title for d in antes]

    sp = await _row(db, r.scheduled_uuid)
    sp.status = STATUS_PUBLICANDO
    db.add(sp)
    await db.commit()
    sp = await publicador.publicar_programado(db, sp)
    assert sp.status == STATUS_PUBLICADO and sp.discussion_id and sp.failure_reason is None

    depois = await get_discussions_by_community(_req(), "community_geral", m["outra"], db)
    post = next(d for d in depois if d.title == "Programado")
    assert post.author_id == m["membro"].id and post.id == sp.discussion_id
    assert post.visibility == "public" and post.is_pinned is False
    lista = await programados.listar_meus_programados(db, m["membro"], m["org"].id, incluir_encerrados=True)
    assert lista[0].status == STATUS_PUBLICADO and lista[0].discussion_uuid == post.discussion_uuid


async def test_aviso_imediato_fixa_e_notifica_membros(db, mundo, sem_efeitos_externos):
    m = mundo
    r = await _agendar(db, m["mantenedor"], "community_geral", _novo(None, title="Culto", is_aviso=True),
                       imediato=True)
    assert r.status == STATUS_PUBLICADO and r.discussion_uuid
    d = (await db.exec(select(Discussion).where(Discussion.discussion_uuid == r.discussion_uuid))).one()
    assert d.is_pinned is True and d.author_id == m["mantenedor"].id
    assert await _avisados(db) == sorted([m["admin"].id, m["membro"].id, m["outra"].id])
    rows = (await db.exec(select(CommunityNotification))).all()
    assert all(n.actor_id == m["mantenedor"].id and n.discussion_id == d.id for n in rows)
    assert await _falhas(db) == []


async def test_aviso_respeita_bloqueio_e_espaco_restrito(db, mundo, user_role, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    maria = await _pessoa(db, org, id=7, username="maria", role_id=user_role.id)
    ana = await _pessoa(db, org, id=8, username="ana", role_id=user_role.id)
    joao = await _pessoa(db, org, id=9, username="joao", role_id=user_role.id)
    # Menor de idade: membro sem aceite do perfil social; recebe aviso igual.
    menor = await _pessoa(db, org, id=12, username="menor", role_id=user_role.id)
    inscrito = await _pessoa(db, org, id=13, username="inscrito", role_id=user_role.id)
    restrita = await _espaco(db, org, id=20, uuid="community_mulheres")
    restrita.public = False
    db.add(restrita)
    await db.commit()
    await _grupo(db, org, id=1, name="Mulheres", resources=["community_mulheres"], members=[maria, ana, menor])

    db.add(Course(id=30, name="Desafio", description="", public=False, published=True,
                  open_to_contributors=False, org_id=org.id, course_uuid="course_desafio",
                  creation_date=_now(), update_date=_now()))
    await db.commit()
    desafio = await _espaco(db, org, id=21, uuid="community_desafio")
    desafio.course_id = 30
    db.add(desafio)
    db.add(Trail(id=100, org_id=org.id, user_id=inscrito.id, trail_uuid="trail_inscrito",
                 creation_date=_now(), update_date=_now()))
    await db.commit()
    db.add(TrailRun(trail_id=100, course_id=30, org_id=org.id, user_id=inscrito.id,
                    creation_date=_now(), update_date=_now()))
    # Bloqueio nos dois sentidos: maria bloqueou o autor; o autor bloqueou joao.
    autor = m["mantenedor"]
    db.add(UserBlock(blocker_id=maria.id, blocked_id=autor.id, org_id=org.id, creation_date=_now()))
    db.add(UserBlock(blocker_id=autor.id, blocked_id=joao.id, org_id=org.id, creation_date=_now()))
    await db.commit()

    geral = await publicador.destinatarios_do_aviso(db, m["geral"], autor.id)
    assert geral == sorted([m["admin"].id, m["membro"].id, m["outra"].id, ana.id, menor.id, inscrito.id])
    so_grupo = await publicador.destinatarios_do_aviso(db, restrita, autor.id)
    assert so_grupo == sorted([m["admin"].id, ana.id, menor.id])
    so_inscritos = await publicador.destinatarios_do_aviso(db, desafio, autor.id)
    assert so_inscritos == sorted([m["admin"].id, inscrito.id])

    # Espelho da regra de leitura: quem não está bloqueado recebe se e só se lê o espaço.
    bloqueados = {maria.id, joao.id, autor.id}
    membros = (await db.exec(select(User).join(UserOrganization, UserOrganization.user_id == User.id)
                             .where(UserOrganization.org_id == org.id))).all()
    for espaco, dest in ((m["geral"], geral), (restrita, so_grupo), (desafio, so_inscritos)):
        for u in membros:
            if u.id in bloqueados:
                continue
            assert (u.id in dest) == await social.user_can_read_community(_req(), db, u, espaco), (espaco.name, u.username)

    # De ponta a ponta no espaço restrito.
    r = await _agendar(db, autor, "community_mulheres", _novo(None, is_aviso=True), imediato=True)
    assert r.status == STATUS_PUBLICADO
    assert await _avisados(db) == so_grupo


async def _perder_org(db, m):
    uo = (await db.exec(select(UserOrganization).where(UserOrganization.user_id == m["membro"].id))).one()
    await db.delete(uo)
    await db.commit()


async def _espaco_vira_grupo(db, m):
    db.add(UserGroup(id=3, org_id=m["org"].id, name="Autores", description="",
                     usergroup_uuid="usergroup_autores", creation_date=_now(), update_date=_now()))
    geral = m["geral"]
    geral.moderation_settings = {"post_policy": "group", "post_usergroup_uuid": "usergroup_autores"}
    db.add(geral)
    await db.commit()


async def _deixa_de_ser_lider(db, m):
    uo = (await db.exec(select(UserOrganization).where(UserOrganization.user_id == m["mantenedor"].id))).one()
    uo.role_id = 4
    db.add(uo)
    await db.commit()


async def _termos_sem_aceite(db, m):
    # The author's acceptance is gone (e.g. new terms version not accepted yet).
    from src.db.legal import TermsAcceptance
    for row in (await db.exec(select(TermsAcceptance).where(TermsAcceptance.user_id == m["membro"].id))).all():
        await db.delete(row)
    await db.commit()


async def _moderacao_recusa(db, m):
    geral = m["geral"]
    geral.moderation_words = ["proibido"]
    db.add(geral)
    await db.commit()


@pytest.mark.parametrize("autor, aviso, mudar, motivo", [
    pytest.param("membro", False, _perder_org, "sem permissão para publicar neste espaço", id="saiu_da_org"),
    pytest.param("membro", False, _espaco_vira_grupo, "sem permissão para publicar neste espaço",
                 id="espaco_virou_grupo"),
    pytest.param("mantenedor", True, _deixa_de_ser_lider, "você não é mais líder deste espaço",
                 id="deixou_de_ser_lider"),
    pytest.param("membro", False, _moderacao_recusa, "conteúdo recusado pela moderação", id="moderacao"),
    pytest.param("membro", False, _termos_sem_aceite,
                 "é preciso aceitar os termos de uso e a política de privacidade vigentes",
                 id="sem_aceite_dos_termos"),
])
async def test_falha_se_perdeu_permissao(db, mundo, sem_efeitos_externos, autor, aviso, mudar, motivo):
    m = mundo
    r = await _agendar(db, m[autor], "community_geral",
                       _novo(title="Algo proibido", content="Corpo", is_aviso=aviso))
    await mudar(db, m)
    sp = await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert sp.status == STATUS_FALHOU
    assert sp.failure_reason == motivo
    assert sp.discussion_id is None
    assert (await db.exec(select(Discussion))).all() == []
    falhas = await _falhas(db)
    assert len(falhas) == 1
    assert falhas[0].user_id == m[autor].id and falhas[0].scheduled_post_id == sp.id
    assert falhas[0].discussion_id is None
    assert await _avisados(db) == []


async def test_nota_programada_usa_conteudo_atual_e_copia_imagens(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    membro = m["membro"]
    anexo = "noteatt_00000000-0000-0000-0000-000000000001"
    db.add(Note(note_uuid="note_tcd", user_id=membro.id, org_id=org.id, title="Tempo com Deus",
                content_json=_doc("versão antiga"), content_text="versão antiga",
                created_at=_now(), updated_at=_now()))
    db.add(Note(note_uuid="note_vai_pro_lixo", user_id=membro.id, org_id=org.id, title="Lixo",
                content_json=_doc("x"), content_text="x", created_at=_now(), updated_at=_now()))
    await db.commit()
    vazio = dict(title="", content="", label="devocional")
    r = await _agendar(db, membro, "community_geral", _novo(**vazio), note_uuid="note_tcd")
    r_lixo = await _agendar(db, membro, "community_geral", _novo(**vazio), note_uuid="note_vai_pro_lixo")

    # Depois de agendar: a nota é editada e ganha uma imagem; a outra vai para a lixeira.
    nota = (await db.exec(select(Note).where(Note.note_uuid == "note_tcd"))).one()
    db.add(NoteAttachment(attachment_uuid=anexo, user_id=membro.id, org_id=org.id, scope="note",
                          note_id=nota.id, storage_key="1/2/imagem.png", mime="image/png", size=3,
                          created_at=_now()))
    nota.content_json = _doc("versão nova", anexo)
    nota.title = "Tempo com Deus de hoje"
    db.add(nota)
    lixo = (await db.exec(select(Note).where(Note.note_uuid == "note_vai_pro_lixo"))).one()
    lixo.deleted_at = _now()
    db.add(lixo)
    await db.commit()

    with patch("src.services.notes.attachments.load_bytes", new=AsyncMock(return_value=b"png")), \
         patch("src.services.notes.attachments.store_bytes", new=AsyncMock()) as guardar:
        sp = await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert sp.status == STATUS_PUBLICADO
    d = (await db.exec(select(Discussion).where(Discussion.id == sp.discussion_id))).one()
    assert d.title == "Tempo com Deus de hoje" and d.label == "devocional"
    assert "versão nova" in d.content and "versão antiga" not in d.content
    assert anexo not in d.content
    copia = (await db.exec(select(NoteAttachment).where(NoteAttachment.discussion_id == d.id))).one()
    assert copia.scope == "discussion" and copia.attachment_uuid in d.content
    guardar.assert_awaited_once()

    sp_lixo = await publicador.publicar_programado(db, await _row(db, r_lixo.scheduled_uuid))
    assert sp_lixo.status == STATUS_FALHOU and sp_lixo.failure_reason == "nota não encontrada"
    assert len(await _falhas(db)) == 1


async def test_notificacoes_listam_aviso_e_falha(db, mundo, sem_efeitos_externos):
    m = mundo
    # Falha faz rollback da sessão (objetos ORM carregados expiram): guarda o id.
    org_id = m["org"].id
    r = await _agendar(db, m["mantenedor"], "community_geral", _novo(None, title="Aviso", is_aviso=True),
                       imediato=True)
    notas = await social.list_notifications(_req(), db, m["membro"], org_id)
    aviso = next(n for n in notas if n.kind == NOTIFICATION_AVISO)
    assert aviso.discussion_uuid == r.discussion_uuid
    assert aviso.community_uuid == "community_geral"
    assert aviso.actor and aviso.actor.user_uuid == m["mantenedor"].user_uuid

    futuro = await _agendar(db, m["mantenedor"], "community_geral", _novo(title="Reunião", is_aviso=True))
    await _deixa_de_ser_lider(db, m)
    await publicador.publicar_programado(db, await _row(db, futuro.scheduled_uuid))
    notas = await social.list_notifications(_req(), db, m["mantenedor"], org_id)
    falha = next(n for n in notas if n.kind == NOTIFICATION_PROGRAMADO_FALHOU)
    assert falha.scheduled_uuid == futuro.scheduled_uuid
    assert falha.scheduled_title == "Reunião"
    assert falha.actor is None and falha.discussion_uuid == ""
    # Ninguém mais vê a falha de outra pessoa.
    outras = await social.list_notifications(_req(), db, m["membro"], org_id)
    assert [n.kind for n in outras] == [NOTIFICATION_AVISO]


async def test_erro_depois_do_post_no_ar_nao_vira_falha(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    membro = m["membro"]
    anexo = "noteatt_00000000-0000-0000-0000-000000000002"
    db.add(Note(note_uuid="note_img", user_id=membro.id, org_id=org.id, title="Com imagem",
                content_json=_doc("texto", anexo), content_text="texto", created_at=_now(), updated_at=_now()))
    db.add(NoteAttachment(attachment_uuid=anexo, user_id=membro.id, org_id=org.id, scope="note",
                          storage_key="1/2/img.png", mime="image/png", size=3, created_at=_now()))
    await db.commit()
    r = await _agendar(db, membro, "community_geral", _novo(title="", content=""), note_uuid="note_img")
    # O post já saiu quando a cópia da imagem quebra: não pode virar "falhou".
    with patch("src.services.notes.attachments.load_bytes", new=AsyncMock(return_value=b"png")), \
         patch("src.services.notes.attachments.store_bytes", new=AsyncMock(side_effect=OSError("disco"))):
        sp = await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert sp.status == STATUS_PUBLICADO and sp.discussion_id
    assert (await db.exec(select(Discussion))).one().id == sp.discussion_id
    assert await _falhas(db) == []


# ---------------------------------------------------------------------------
# Agendador (Task 4)
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402

from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: E402
from sqlmodel.ext.asyncio.session import AsyncSession  # noqa: E402

from src.services.communities import programados_scheduler as agendador  # noqa: E402

DEPOIS = datetime(2026, 12, 22, 11, 0, tzinfo=timezone.utc)  # 08:00 em Brasília, depois das 07:00


@pytest.fixture
def fabrica(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def test_tick_publica_vencidos_em_ordem_e_ignora_futuros(db, mundo, fabrica, sem_efeitos_externos):
    m = mundo
    tarde = await _agendar(db, m["membro"], "community_geral", _novo("2026-12-22T07:00", title="Tarde"))
    cedo = await _agendar(db, m["membro"], "community_geral", _novo("2026-12-22T06:00", title="Cedo"))
    futuro = await _agendar(db, m["membro"], "community_geral", _novo("2026-12-23T07:00", title="Futuro"))

    assert await agendador.run_tick(DEPOIS, session_factory=fabrica) == 2

    discussoes = (await db.exec(select(Discussion).order_by(Discussion.id))).all()
    assert [d.title for d in discussoes] == ["Cedo", "Tarde"]
    assert (await _row(db, cedo.scheduled_uuid)).status == STATUS_PUBLICADO
    assert (await _row(db, tarde.scheduled_uuid)).status == STATUS_PUBLICADO
    assert (await _row(db, futuro.scheduled_uuid)).status == STATUS_PENDENTE
    # Segundo tique: nada novo.
    assert await agendador.run_tick(DEPOIS, session_factory=fabrica) == 0


async def test_dois_ticks_concorrentes_publicam_uma_vez(db, mundo, fabrica, sem_efeitos_externos):
    m = mundo
    await _agendar(db, m["membro"], "community_geral", _novo("2026-12-22T07:00", title="Uma vez"))

    resultados = await asyncio.gather(
        agendador.run_tick(DEPOIS, session_factory=fabrica),
        agendador.run_tick(DEPOIS, session_factory=fabrica),
    )

    assert sum(resultados) == 1
    assert len((await db.exec(select(Discussion))).all()) == 1


async def test_atrasado_publica_ao_voltar(db, mundo, fabrica, sem_efeitos_externos):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo("2026-12-22T07:00", title="Atrasado"))
    tres_horas_depois = datetime(2026, 12, 22, 13, 0, tzinfo=timezone.utc)  # 3h depois das 10:00Z

    assert await agendador.run_tick(tres_horas_depois, session_factory=fabrica) == 1
    assert (await _row(db, r.scheduled_uuid)).status == STATUS_PUBLICADO


async def test_publicando_preso_volta_para_pendente(db, mundo, fabrica, sem_efeitos_externos):
    m = mundo
    preso = await _agendar(db, m["membro"], "community_geral", _novo("2026-12-23T07:00", title="Preso"))
    recente = await _agendar(db, m["membro"], "community_geral", _novo("2026-12-23T08:00", title="Recente"))
    # Relógio fixo (antes das 07:00 do dia 23): com datetime.now() o teste
    # passava a publicar "Preso" depois de 23/12/2026 e quebrava.
    agora = AGORA
    agora_local = agora.astimezone().replace(tzinfo=None)  # como o agendador compara updated_at
    for r, minutos in ((preso, 11), (recente, 5)):
        sp = await _row(db, r.scheduled_uuid)
        sp.status = STATUS_PUBLICANDO
        sp.updated_at = str(agora_local - timedelta(minutes=minutos))
        db.add(sp)
    await db.commit()

    # Ainda não vencidos: o tique só destrava, não publica.
    assert await agendador.run_tick(agora, session_factory=fabrica) == 0
    await db.rollback()
    assert (await _row(db, preso.scheduled_uuid)).status == STATUS_PENDENTE
    assert (await _row(db, recente.scheduled_uuid)).status == STATUS_PUBLICANDO


async def test_desligado_sem_env(monkeypatch):
    monkeypatch.delenv("DISCIPULEI_POSTS_PROGRAMADOS", raising=False)
    monkeypatch.setattr(agendador, "_task", None)
    assert agendador.posts_programados_ligado() is False
    agendador.start_scheduler()
    assert agendador._task is None

    monkeypatch.setenv("DISCIPULEI_POSTS_PROGRAMADOS", "1")
    assert agendador.posts_programados_ligado() is True
    agendador.start_scheduler()
    try:
        assert agendador._task is not None
    finally:
        await agendador.stop_scheduler()
    assert agendador._task is None


# ---------------------------------------------------------------------------
# Publicador: casos de borda (Task 3b)
# ---------------------------------------------------------------------------

from src.db.communities.programados import STATUS_PENDENTE  # noqa: E402


async def test_falha_nao_adota_post_manual_do_autor(db, mundo, sem_efeitos_externos):
    m = mundo
    autor_id = m["mantenedor"].id
    r = await _agendar(db, m["mantenedor"], "community_geral", _novo(title="Aviso", content="Corpo", is_aviso=True))
    original = publicador.create_discussion

    async def manual_e_recusa(request, community_uuid, title, content, label, user, session, **kw):
        # A pessoa publica um post por conta própria enquanto o programado sai...
        await original(request, community_uuid, "Post manual", "Texto", "general", user, session)
        # ...e o programado é recusado.
        raise HTTPException(status_code=400, detail={"code": "MODERATION_BLOCKED_WORD"})

    with patch.object(publicador, "create_discussion", new=manual_e_recusa):
        sp = await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert sp.status == STATUS_FALHOU
    assert sp.discussion_id is None
    assert sp.failure_reason == "conteúdo recusado pela moderação"
    manual = (await db.exec(select(Discussion).where(Discussion.author_id == autor_id))).one()
    assert manual.title == "Post manual" and not manual.is_pinned
    assert await _avisados(db) == []
    assert len(await _falhas(db)) == 1


@pytest.mark.parametrize("status, esperado", [
    pytest.param(403, "sem permissão para publicar neste espaço", id="403"),
    pytest.param(429, "sem permissão para publicar neste espaço", id="429"),
    pytest.param(400, "conteúdo recusado pela moderação", id="400"),
])
async def test_limite_de_postagem_nao_vira_motivo_de_moderacao(db, mundo, sem_efeitos_externos, status, esperado):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo(title="Oi", content="Corpo"))

    async def recusa(*a, **kw):
        raise HTTPException(status_code=status, detail={"code": "MODERATION_LIMIT"})

    with patch.object(publicador, "create_discussion", new=recusa):
        sp = await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert sp.status == STATUS_FALHOU and sp.failure_reason == esperado


async def test_publicar_programado_nao_levanta_em_erro_de_banco(db, mundo, sem_efeitos_externos):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo(title="Oi", content="Corpo"))
    real = db.commit
    estado = {"falhou": False}

    async def commit_que_quebra_uma_vez():
        # Quebra só ao gravar o resultado (programado já marcado como publicado).
        if not estado["falhou"] and any(
            isinstance(o, ScheduledPost) and o.status == STATUS_PUBLICADO for o in db.dirty
        ):
            estado["falhou"] = True
            raise RuntimeError("banco indisponível")
        await real()

    with patch.object(db, "commit", new=commit_que_quebra_uma_vez):
        sp = await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert estado["falhou"]
    # Nunca fica preso em pendente/publicando: o post saiu, então registra publicado.
    assert sp.status == STATUS_PUBLICADO
    assert sp.discussion_id == (await db.exec(select(Discussion))).one().id


async def test_tick_conta_aviso_publicado_mesmo_se_fixar_falha(db, mundo, fabrica, sem_efeitos_externos):
    m = mundo
    r = await _agendar(db, m["mantenedor"], "community_geral", _novo("2026-12-22T07:00", title="Aviso", is_aviso=True))

    async def fixar_quebra(*a, **kw):
        raise RuntimeError("falha ao fixar")

    with patch.object(publicador, "pin_discussion", new=fixar_quebra):
        assert await agendador.run_tick(DEPOIS, session_factory=fabrica) == 1
    sp = await _row(db, r.scheduled_uuid)
    assert sp.status == STATUS_PUBLICADO and sp.discussion_id


# ---------------------------------------------------------------------------
# Correções da revisão final (F1-F5)
# ---------------------------------------------------------------------------


async def test_f1_aviso_imediato_que_falha_devolve_erro_sem_notificar_falha(db, mundo, sem_efeitos_externos):
    m = mundo

    async def recusa(*a, **kw):
        raise HTTPException(status_code=400, detail={"code": "MODERATION_LIMIT"})

    with patch.object(publicador, "create_discussion", new=recusa):
        with pytest.raises(HTTPException) as exc:
            await _agendar(db, m["mantenedor"], "community_geral",
                           _novo(None, title="Aviso", is_aviso=True), imediato=True)
    assert exc.value.status_code == 400
    assert exc.value.detail == "conteúdo recusado pela moderação"
    assert await _falhas(db) == []
    assert (await db.exec(select(Discussion))).all() == []
    # Nada fica na lista de programados: a pessoa nunca agendou isso.
    assert (await db.exec(select(ScheduledPost))).all() == []


async def test_f1_post_imediato_sem_permissao_devolve_403(db, mundo, sem_efeitos_externos):
    m = mundo

    async def recusa(*a, **kw):
        raise HTTPException(status_code=429, detail={"code": "SLOW_MODE"})

    with patch.object(publicador, "create_discussion", new=recusa):
        with pytest.raises(HTTPException) as exc:
            await _agendar(db, m["membro"], "community_geral", _novo(None), imediato=True)
    assert exc.value.status_code == 403
    assert exc.value.detail == "sem permissão para publicar neste espaço"
    assert await _falhas(db) == []


async def test_f2_conteudo_vazio_agenda_e_publica(db, mundo, sem_efeitos_externos):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo(title="Só título", content=None))
    assert r.status == STATUS_PENDENTE
    sp = await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert sp.status == STATUS_PUBLICADO
    d = (await db.exec(select(Discussion))).one()
    assert d.title == "Só título" and not d.content


async def test_f2_modelo_aceita_content_ausente():
    assert ScheduledPostCreate(title="x", label="general").content is None


async def test_f3_link_bloqueado_recusa_ao_agendar_e_ao_editar(db, org, mundo):
    m = mundo
    await _espaco(db, org, id=11, uuid="community_sem_links", moderation_settings={"block_links": True})
    with pytest.raises(HTTPException) as exc:
        await _agendar(db, m["membro"], "community_sem_links", _novo(content="veja https://exemplo.com/x"))
    assert exc.value.status_code == 400
    assert exc.value.detail["code"] == "MODERATION_LINKS_BLOCKED"
    assert (await db.exec(select(ScheduledPost))).all() == []

    r = await _agendar(db, m["membro"], "community_sem_links", _novo(content="sem link"))
    with pytest.raises(HTTPException) as exc:
        await programados.editar_programado(
            db, m["membro"], r.scheduled_uuid,
            ScheduledPostUpdate(content="agora com https://exemplo.com/x"), agora=AGORA,
        )
    assert exc.value.status_code == 400
    assert (await _row(db, r.scheduled_uuid)).content == "sem link"


async def test_f3_palavra_bloqueada_no_titulo_recusa_ao_agendar(db, mundo):
    m = mundo
    geral = m["geral"]
    geral.moderation_words = ["proibido"]
    db.add(geral)
    await db.commit()
    with pytest.raises(HTTPException) as exc:
        await _agendar(db, m["membro"], "community_geral", _novo(title="Algo proibido"))
    assert exc.value.status_code == 400


async def test_f5_emoji_vai_para_o_post_publicado(db, mundo, sem_efeitos_externos):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo(emoji="🙏"))
    assert (await _row(db, r.scheduled_uuid)).emoji == "🙏"
    await publicador.publicar_programado(db, await _row(db, r.scheduled_uuid))
    assert (await db.exec(select(Discussion))).one().emoji == "🙏"


async def test_f4_leitura_traz_o_conteudo_para_editar(db, mundo):
    m = mundo
    r = await _agendar(db, m["membro"], "community_geral", _novo(content=_doc("Olá")))
    assert r.content == _doc("Olá")
    lista = await programados.listar_meus_programados(db, m["membro"], m["org"].id)
    assert lista[0].content == _doc("Olá")


async def test_agendar_tcd_sem_label_sai_como_devocional(db, mundo, sem_efeitos_externos):
    m, org = mundo, mundo["org"]
    membro = m["membro"]
    db.add(Note(note_uuid="note_tcd_sem_label", user_id=membro.id, org_id=org.id, title="Tempo com Deus",
                content_json=_doc("hoje"), content_text="hoje", kind="tcd",
                created_at=_now(), updated_at=_now()))
    db.add(Note(note_uuid="note_comum_sem_label", user_id=membro.id, org_id=org.id, title="Nota",
                content_json=_doc("outra"), content_text="outra", created_at=_now(), updated_at=_now()))
    await db.commit()
    vazio = dict(title="", content="", label="")
    tcd = await _agendar(db, membro, "community_geral", _novo(**vazio), note_uuid="note_tcd_sem_label")
    comum = await _agendar(db, membro, "community_geral", _novo(**vazio), note_uuid="note_comum_sem_label")
    assert (await _row(db, tcd.scheduled_uuid)).label == ""  # guardado como veio
    sp = await publicador.publicar_programado(db, await _row(db, tcd.scheduled_uuid))
    sp2 = await publicador.publicar_programado(db, await _row(db, comum.scheduled_uuid))
    d = (await db.exec(select(Discussion).where(Discussion.id == sp.discussion_id))).one()
    d2 = (await db.exec(select(Discussion).where(Discussion.id == sp2.discussion_id))).one()
    assert d.label == "devocional"
    assert d2.label == "general"


async def test_i2_falha_ao_materializar_imagem_nao_tira_fixacao_nem_notificacao_do_aviso(
    db, mundo, sem_efeitos_externos
):
    from src.db.mcp import ScheduledPostImage

    m = mundo
    sp = ScheduledPost(
        scheduled_uuid="scheduled_img_falha", org_id=m["org"].id, author_id=m["mantenedor"].id,
        community_id=m["geral"].id, publish_at="2026-12-21T12:00:00Z", title="Culto", content="",
        is_aviso=True, status=STATUS_PUBLICANDO, created_at=_now(), updated_at=_now(),
    )
    db.add(sp)
    await db.commit()
    db.add(ScheduledPostImage(scheduled_post_id=sp.id, storage_key="1/1/x.png", mime="image/png", size=3,
                              created_at=_now()))
    await db.commit()
    with patch("src.services.notes.attachments.load_bytes", new=AsyncMock(side_effect=RuntimeError("disco"))):
        feito = await publicador.publicar_programado(db, sp)
    assert feito.status == STATUS_PUBLICADO and feito.discussion_id
    d = (await db.exec(select(Discussion).where(Discussion.id == feito.discussion_id))).one()
    await db.refresh(d)
    assert d.is_pinned is True
    assert await _avisados(db) == sorted([m["admin"].id, m["membro"].id, m["outra"].id])
