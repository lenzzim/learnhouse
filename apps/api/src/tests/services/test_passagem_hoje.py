"""``GET /passagem/hoje``: o que o cartão da home recebe."""

from datetime import date, datetime, timezone

import pytest
from fastapi import FastAPI, HTTPException
from httpx import ASGITransport, AsyncClient
from sqlmodel import select

from src.core.events.database import get_db_session
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import Discussion
from src.db.communities.moderacao import UserBlock
from src.db.passagem import STATUS_FALHOU, STATUS_PUBLICADO, DailyPassagePost
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroups import UserGroup
from src.db.users import AnonymousUser, PublicUser
from src.router import v1_router
from src.security.auth import get_current_user
from src.services.passagem import hoje
from src.services.passagem.lista import ItemPassagem, ListaInvalida, ListaPassagem
from src.tests.services.legal_apoio import aceitar
from src.tests.services.test_posts_programados import _espaco, _pessoa

LISTA = ListaPassagem(1, date(2027, 3, 10), (ItemPassagem("MRK.1.1-8", "P1"),))
AGORA = datetime(2027, 3, 10, 12, 0, tzinfo=timezone.utc)
CAMPOS = {"ref", "referencia", "pergunta", "community_uuid", "discussion_uuid", "respostas"}


def _now() -> str:
    return str(datetime.now())


@pytest.fixture(autouse=True)
def lista(monkeypatch):
    monkeypatch.setattr(hoje, "carregar_lista", lambda: LISTA)


@pytest.fixture
async def mundo(db, org, user_role):
    autor = await _pessoa(db, org, id=20, username="igreja", role_id=user_role.id)
    ana = await _pessoa(db, org, id=21, username="ana", role_id=user_role.id)
    bia = await _pessoa(db, org, id=22, username="bia", role_id=user_role.id)
    espaco = await _espaco(db, org, id=30, uuid="community_passagem")
    return dict(org=org, autor=autor, ana=ana, bia=bia, espaco=espaco)


async def _post(db, mundo, **campos) -> Discussion:
    post = Discussion(**{
        "title": "Marcos 1:1-8", "content": "{}", "label": "general",
        "community_id": mundo["espaco"].id, "org_id": mundo["org"].id,
        "author_id": mundo["autor"].id, "discussion_uuid": "discussion_hoje",
        "creation_date": _now(), "update_date": _now(), **campos,
    })
    db.add(post)
    await db.commit()
    await db.refresh(post)
    return post


async def _linha(db, mundo, post, *, dia=date(2027, 3, 10), status=STATUS_PUBLICADO, ref="MRK.1.1-8"):
    db.add(DailyPassagePost(
        org_id=mundo["org"].id, dia=dia, ref=ref, status=status,
        discussion_id=post.id if post else None, created_at=_now(),
    ))
    await db.commit()


async def _comentar(db, post, autor, n, **campos):
    db.add(DiscussionComment(
        discussion_id=post.id, author_id=autor.id, content="oi",
        comment_uuid=f"comment_{n}", creation_date=_now(), update_date=_now(), **campos,
    ))
    await db.commit()


async def _obter(db, mundo, quem="ana", agora=AGORA):
    return await hoje.obter_passagem_hoje(db, mundo[quem], mundo["org"].id, agora)


async def test_sem_post_204(db, mundo):
    assert await _obter(db, mundo) is None


async def test_com_post(db, mundo):
    await _linha(db, mundo, await _post(db, mundo))
    lido = await _obter(db, mundo)
    assert lido.model_dump() == {
        "ref": "MRK.1.1-8", "referencia": "Marcos 1:1-8", "pergunta": "P1",
        "community_uuid": "community_passagem", "discussion_uuid": "discussion_hoje",
        "respostas": 0,
    }


async def test_respostas_conta_pessoas(db, mundo):
    post = await _post(db, mundo)
    await _linha(db, mundo, post)
    await _comentar(db, post, mundo["ana"], 1)
    await _comentar(db, post, mundo["ana"], 2)
    await _comentar(db, post, mundo["bia"], 3)
    await _comentar(db, post, mundo["autor"], 4)
    escondido = PublicUser(id=99, username="x", first_name="x", last_name="x", email="x@t.com", user_uuid="u_x")
    await _comentar(db, post, escondido, 5, moderation_state="hidden")
    assert (await _obter(db, mundo)).respostas == 2


async def test_respostas_ignora_quem_a_pessoa_bloqueou(db, mundo):
    post = await _post(db, mundo)
    await _linha(db, mundo, post)
    await _comentar(db, post, mundo["bia"], 1)
    db.add(UserBlock(org_id=mundo["org"].id, blocker_id=mundo["ana"].id, blocked_id=mundo["bia"].id,
                     creation_date=_now()))
    await db.commit()
    assert (await _obter(db, mundo)).respostas == 0
    assert (await _obter(db, mundo, "autor")).respostas == 1


@pytest.mark.parametrize("campos", [{"moderation_state": "hidden"}, {"visibility": "private"}])
async def test_post_fora_do_ar_204(db, mundo, campos):
    """Escondido pela moderação ou virado nota pessoal: nem o autor vê o cartão."""
    await _linha(db, mundo, await _post(db, mundo, **campos))
    assert await _obter(db, mundo) is None
    assert await _obter(db, mundo, "autor") is None


async def test_post_apagado_204(db, mundo):
    await _linha(db, mundo, None)
    assert await _obter(db, mundo) is None


async def test_autor_do_post_bloqueado_204(db, mundo):
    await _linha(db, mundo, await _post(db, mundo))
    db.add(UserBlock(org_id=mundo["org"].id, blocker_id=mundo["ana"].id, blocked_id=mundo["autor"].id,
                     creation_date=_now()))
    await db.commit()
    assert await _obter(db, mundo) is None


async def test_espaco_fechado_para_a_pessoa_204(db, mundo):
    """Comunidade restrita a um grupo: sem cartão para quem não entra nela."""
    await _linha(db, mundo, await _post(db, mundo))
    grupo = UserGroup(org_id=mundo["org"].id, name="Grupo", description="", usergroup_uuid="usergroup_g",
                      creation_date=_now(), update_date=_now())
    db.add(grupo)
    await db.commit()
    await db.refresh(grupo)
    db.add(UserGroupResource(usergroup_id=grupo.id, resource_uuid="community_passagem",
                             org_id=mundo["org"].id, creation_date=_now(), update_date=_now()))
    mundo["espaco"].public = False
    db.add(mundo["espaco"])
    await db.commit()
    assert await _obter(db, mundo) is None


async def test_linha_falhou_204(db, mundo):
    """Autor sem aceite ou fora da org deixa a linha ``falhou``: sem cartão."""
    await _linha(db, mundo, None, status=STATUS_FALHOU)
    assert await _obter(db, mundo) is None


async def test_hoje_e_o_dia_de_brasilia(db, mundo):
    await _linha(db, mundo, await _post(db, mundo), dia=date(2027, 3, 9))
    # 02:59Z do dia 10 ainda é dia 9 em Brasília; 03:00Z já não é.
    assert await _obter(db, mundo, agora=datetime(2027, 3, 10, 2, 59, tzinfo=timezone.utc))
    assert await _obter(db, mundo, agora=datetime(2027, 3, 10, 3, 0, tzinfo=timezone.utc)) is None


async def test_ref_fora_da_lista_ou_lista_quebrada_sem_pergunta(db, mundo, monkeypatch):
    await _linha(db, mundo, await _post(db, mundo), ref="MRK.1.9-13")
    lido = await _obter(db, mundo)
    assert (lido.referencia, lido.pergunta) == ("Marcos 1:9-13", "")

    def quebrada():
        raise ListaInvalida("ruim")

    monkeypatch.setattr(hoje, "carregar_lista", quebrada)
    assert (await _obter(db, mundo)).pergunta == ""


async def test_nao_membro_403(db, mundo, other_org, user_role):
    fora = await _pessoa(db, other_org, id=25, username="fora", role_id=user_role.id)
    with pytest.raises(HTTPException) as erro:
        await hoje.obter_passagem_hoje(db, fora, mundo["org"].id, AGORA)
    assert erro.value.status_code == 403
    with pytest.raises(HTTPException) as erro:
        await hoje.obter_passagem_hoje(db, AnonymousUser(), mundo["org"].id, AGORA)
    assert erro.value.status_code == 401


# ---------------------------------------------------------------------------
# A rota como está montada em ``v1_router``
# ---------------------------------------------------------------------------


async def _get(db, usuario, org_id):
    app = FastAPI()
    app.include_router(v1_router)
    app.dependency_overrides[get_db_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: usuario
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as cliente:
        return await cliente.get(f"/api/v1/passagem/hoje?org_id={org_id}")


async def test_rota_204_sem_corpo_e_200(db, mundo, monkeypatch):
    await aceitar(db, mundo["ana"].id)
    vazio = await _get(db, mundo["ana"], mundo["org"].id)
    assert (vazio.status_code, vazio.content) == (204, b"")

    class Relogio(datetime):
        @classmethod
        def now(cls, tz=None):
            return AGORA

    monkeypatch.setattr(hoje, "datetime", Relogio)
    await _linha(db, mundo, await _post(db, mundo))
    cheio = await _get(db, mundo["ana"], mundo["org"].id)
    assert cheio.status_code == 200
    assert set(cheio.json()) == CAMPOS  # sem nome, avatar ou dado de pessoa


async def test_rota_exige_aceite(db, mundo):
    """Mesmo portão legal dos routers de comunidade."""
    assert (await db.execute(select(DailyPassagePost))).first() is None
    resposta = await _get(db, mundo["ana"], mundo["org"].id)
    assert resposta.status_code == 403
    assert resposta.json()["detail"]["code"] == "TERMS_ACCEPTANCE_REQUIRED"
