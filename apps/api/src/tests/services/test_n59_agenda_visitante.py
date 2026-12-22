"""N59: a Agenda (N45) fecha junto com a comunidade.

Visitante (sem login) recebe lista vazia e 404 no evento e no ``.ics``; a
lista de confirmados continua negada; as regiões (só nomes) seguem abertas.
Quem está logado, e o token de API, mantêm o comportamento de antes.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from src.db.communities.batepapos import EventCreate
from src.db.user_organizations import UserOrganization
from src.db.users import AnonymousUser, PublicUser, User
from src.services.communities import batepapos


def _now() -> str:
    return str(datetime.now())


def _req() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"",
                    "client": ("127.0.0.1", 1)})


def _em(minutos: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutos)).isoformat()


@pytest.fixture
async def cenario(db, org, admin_user, user_role):
    u = User(id=21, username="leitor", first_name="Leitor", last_name="Teste",
             email="leitor@test.com", password="hashed_password",
             user_uuid="user_leitor", creation_date=_now(), update_date=_now())
    db.add(u)
    await db.commit()
    db.add(UserOrganization(user_id=u.id, org_id=org.id, role_id=user_role.id,
                            creation_date=_now(), update_date=_now()))
    await db.commit()
    membro = PublicUser(id=u.id, username=u.username, first_name=u.first_name,
                        last_name=u.last_name, email=u.email, user_uuid=u.user_uuid)
    ev = await batepapos.create_event(_req(), db, admin_user, org.id, EventCreate(
        title="Encontro de teste", mode="online", starts_at=_em(2 * 24 * 60),
        meeting_url="https://meet.example.com/abc"))
    return dict(org=org, admin=admin_user, membro=membro, visitante=AnonymousUser(), ev=ev)


async def test_visitante_recebe_lista_vazia_e_membro_ve(db, cenario):
    c = cenario
    for quando in ("upcoming", "past"):
        assert await batepapos.list_events(db, c["visitante"], c["org"].id, quando) == []
    # Intervalo (calendário) e filtros também ficam vazios.
    assert await batepapos.list_events(
        db, c["visitante"], c["org"].id, start=_em(0), end=_em(10 * 24 * 60)) == []
    ids = {e.event_uuid for e in await batepapos.list_events(db, c["membro"], c["org"].id)}
    assert ids == {c["ev"].event_uuid}


async def test_visitante_nao_abre_o_evento_e_membro_abre(db, cenario):
    c = cenario
    with pytest.raises(HTTPException) as exc:
        await batepapos.get_event(db, c["visitante"], c["ev"].event_uuid)
    assert exc.value.status_code == 404
    assert exc.value.detail == "Event not found"
    assert (await batepapos.get_event(db, c["membro"], c["ev"].event_uuid)).event_uuid == c["ev"].event_uuid


async def test_visitante_nao_baixa_o_ics_e_membro_baixa(db, cenario):
    c = cenario
    with pytest.raises(HTTPException) as exc:
        await batepapos.event_ics(db, c["visitante"], c["ev"].event_uuid)
    assert exc.value.status_code == 404
    _nome, ics = await batepapos.event_ics(db, c["membro"], c["ev"].event_uuid)
    assert ics.startswith("BEGIN:VCALENDAR")


async def test_visitante_nao_ve_confirmados(db, cenario):
    c = cenario
    with pytest.raises(HTTPException) as exc:
        await batepapos.list_attendees(db, c["visitante"], c["ev"].event_uuid)
    assert exc.value.status_code in (401, 403, 404)


async def test_regioes_seguem_abertas_para_visitante(db, cenario):
    regioes = await batepapos.list_regions(db, cenario["org"].id)
    assert regioes and all(r.name for r in regioes)


async def test_evento_inexistente_continua_404_para_todos(db, cenario):
    for quem in (cenario["visitante"], cenario["membro"]):
        with pytest.raises(HTTPException) as exc:
            await batepapos.get_event(db, quem, "event_nao_existe")
        assert exc.value.status_code == 404
