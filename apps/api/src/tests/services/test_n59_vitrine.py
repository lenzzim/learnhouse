"""N59: vitrine pública das áreas abertas (só metadados, nunca conteúdo)."""

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from src.core.events.database import get_db_session
from src.db.communities.communities import Community
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroups import UserGroup
from src.routers.communities.communities import router as communities_router
from src.services.communities.areas import listar_vitrine

OITO_CHAVES = {"community_uuid", "name", "secao", "ordem", "frase", "icone", "cor", "thumbnail_image"}


def _area(id, org_id, nome, **kw):
    dados = dict(
        id=id, org_id=org_id, name=nome, description="Texto interno", public=True,
        thumbnail_image="capa.png", community_uuid=f"community_{id}", moderation_words=[],
        creation_date="2026-11-01", update_date="2026-11-01",
    )
    dados.update(kw)
    return Community(**dados)


async def _salvar(db, *areas):
    for a in areas:
        db.add(a)
    await db.commit()


async def test_vitrine_so_areas_abertas(db, org, course):
    grupo = UserGroup(id=1, name="Grupo A", description="", org_id=org.id, usergroup_uuid="usergroup_a",
                      creation_date="2026-11-01", update_date="2026-11-01")
    db.add(grupo)
    await db.commit()
    await _salvar(
        db,
        _area(1, org.id, "Área A"),
        _area(2, org.id, "Área restrita"),
        _area(3, org.id, "Área de desafio", course_id=course.id),
        _area(4, org.id, "Área fechada", public=False),
    )
    db.add(UserGroupResource(usergroup_id=grupo.id, resource_uuid="community_2", org_id=org.id,
                             creation_date="2026-11-01", update_date="2026-11-01"))
    await db.commit()

    itens = await listar_vitrine(db, org.id)

    assert [i.community_uuid for i in itens] == ["community_1"]


async def test_vitrine_so_da_org_pedida(db, org, other_org):
    await _salvar(db, _area(1, org.id, "Área A"), _area(2, other_org.id, "Área B"))
    assert [i.community_uuid for i in await listar_vitrine(db, org.id)] == ["community_1"]


async def test_vitrine_ordem(db, org):
    await _salvar(
        db,
        _area(1, org.id, "Nula nova", creation_date="2026-11-09"),
        _area(2, org.id, "Ordem 2", ordem=2),
        _area(3, org.id, "Nula antiga", creation_date="2026-11-02"),
        _area(4, org.id, "Ordem 1", ordem=1),
        _area(5, org.id, "Fixada", ordem=9, moderation_settings={"pinned_at": "2026-11-05T00:00:00.000000+00:00"}),
    )

    itens = await listar_vitrine(db, org.id)

    assert [i.name for i in itens] == ["Fixada", "Ordem 1", "Ordem 2", "Nula antiga", "Nula nova"]


async def test_vitrine_sem_conteudo(db, org):
    await _salvar(db, _area(1, org.id, "Área A", secao="comunidade", ordem=1, frase="Frase A", icone="sun", cor="areia"))

    itens = await listar_vitrine(db, org.id)

    assert set(itens[0].model_dump().keys()) == OITO_CHAVES
    assert itens[0].frase == "Frase A" and itens[0].thumbnail_image == "capa.png"


@pytest.fixture
async def client(db):
    app = FastAPI()
    app.include_router(communities_router, prefix="/api/v1/communities")
    app.dependency_overrides[get_db_session] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_vitrine_rota_sem_login_e_limitada(db, org, client):
    await _salvar(db, _area(1, org.id, "Área A"))
    contagem = {"n": 0}

    def limitador(key, max_attempts, window):
        contagem["n"] += 1
        assert key.startswith("vitrine:") and (max_attempts, window) == (120, 60)
        return contagem["n"] <= 120, contagem["n"], 0

    with patch("src.services.security.rate_limiting.check_rate_limit", side_effect=limitador):
        resp = await client.get(f"/api/v1/communities/org/{org.id}/vitrine")
        assert resp.status_code == 200
        corpo = resp.json()
        assert len(corpo) == 1 and set(corpo[0].keys()) == OITO_CHAVES
        for _ in range(119):
            assert (await client.get(f"/api/v1/communities/org/{org.id}/vitrine")).status_code == 200
        assert (await client.get(f"/api/v1/communities/org/{org.id}/vitrine")).status_code == 429


async def test_vitrine_limite_separado_por_ip_do_visitante(db, org, client):
    await _salvar(db, _area(1, org.id, "Área A"))
    chaves = []

    def limitador(key, max_attempts, window):
        chaves.append(key)
        return True, 1, 0

    url = f"/api/v1/communities/org/{org.id}/vitrine"
    with patch("src.services.security.rate_limiting.check_rate_limit", side_effect=limitador):
        assert (await client.get(url, headers={"X-Forwarded-For": "192.0.2.10"})).status_code == 200
        assert (await client.get(url, headers={"X-Real-IP": "192.0.2.20"})).status_code == 200

    assert chaves == ["vitrine:192.0.2.10", "vitrine:192.0.2.20"]
