"""Ferramentas MCP de leitura: Caderno, meus posts e programados (N58, parte 2, Task 5).

Cada teste conecta um assistente de verdade (token emitido pelo provedor, fluxo OAuth
completo) e chama a ferramenta registrada pelo cliente MCP do SDK. Helpers copiados de
``test_mcp_servidor.py`` (sem importar fixtures de outro módulo).
"""

import asyncio
import base64
import hashlib
import importlib
import secrets
import sys
from contextlib import asynccontextmanager
from datetime import date
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlparse

import httpx
import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.communities.social import ConsentAccept
from src.db.mcp import McpAction, McpConnection
from src.security.auth import get_current_user
from src.services.communities import consentimento

BASE = "https://exemplo.test"
RECURSO = f"{BASE}/api/v1/mcp"
REDIRECT = "https://cliente.exemplo.test/retorno"


def _carregar_app():
    if "app" in sys.modules:
        return importlib.reload(sys.modules["app"])
    return importlib.import_module("app")


@pytest.fixture
def fabrica(engine):
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def aplicacao(monkeypatch, fabrica, regular_user):
    monkeypatch.setenv("DISCIPULEI_MCP", "1")
    monkeypatch.setenv("DISCIPULEI_PUBLIC_URL", BASE)
    app_module = _carregar_app()
    from src.services.mcp import servidor

    monkeypatch.setattr(servidor.provedor, "_session_factory", fabrica)
    servidor.limpar_limite_de_chamadas()
    monkeypatch.setattr(app_module, "startup_app", lambda application: AsyncMock())
    monkeypatch.setattr(app_module, "shutdown_app", lambda application: AsyncMock())
    application = app_module.app

    async def _db():
        async with fabrica() as sessao:
            yield sessao

    application.dependency_overrides[get_db_session] = _db
    application.dependency_overrides[get_current_user] = lambda: regular_user
    async with _lifespan_em_tarefa(application):
        yield application
    application.dependency_overrides.clear()


@asynccontextmanager
async def _lifespan_em_tarefa(application):
    """Roda o lifespan numa tarefa só (como o servidor faz).

    O pytest-asyncio monta e desmonta a fixture em tarefas diferentes, e o grupo
    de tarefas do gerenciador de sessões do MCP precisa sair na tarefa em que entrou.
    """
    pronto, parar = asyncio.Event(), asyncio.Event()

    async def correr():
        async with application.router.lifespan_context(application):
            pronto.set()
            await parar.wait()

    tarefa = asyncio.create_task(correr())
    espera = asyncio.create_task(pronto.wait())
    await asyncio.wait({tarefa, espera}, return_when=asyncio.FIRST_COMPLETED)
    if tarefa.done():
        espera.cancel()
        tarefa.result()  # propaga a falha do lifespan
    try:
        yield
    finally:
        parar.set()
        await tarefa


def _http(application) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url=BASE)


def _pkce() -> tuple[str, str]:
    verificador = secrets.token_urlsafe(48)
    desafio = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).decode().rstrip("=")
    return verificador, desafio


async def _adulto(db, user, org):
    await consentimento.accept_consent(db, user, org.id, ConsentAccept(birth_month="1990-01"))


async def _conectar(application, org, escopos: list[str]) -> str:
    """Descoberta → cadastro → autorização → aprovação → token. Devolve o token de acesso."""
    async with _http(application) as http:
        prm = await http.get("/.well-known/oauth-protected-resource/api/v1/mcp")
        assert prm.status_code == 200, prm.text
        assert prm.json()["resource"] == RECURSO
        emissor = prm.json()["authorization_servers"][0].rstrip("/")
        caminho_emissor = urlparse(emissor).path

        meta = await http.get(f"/.well-known/oauth-authorization-server{caminho_emissor}")
        assert meta.status_code == 200, meta.text
        meta = meta.json()
        assert meta["issuer"].rstrip("/") == emissor
        assert set(meta["scopes_supported"]) == {"caderno.ler", "posts.meus", "posts.publicar", "avisos.publicar"}

        cadastro = await http.post(
            meta["registration_endpoint"],
            json={
                "redirect_uris": [REDIRECT],
                "token_endpoint_auth_method": "none",
                "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"],
                "client_name": "Assistente Exemplo",
                "scope": " ".join(escopos),
            },
        )
        assert cadastro.status_code == 201, cadastro.text
        client_id = cadastro.json()["client_id"]

        verificador, desafio = _pkce()
        autorizacao = await http.get(
            meta["authorization_endpoint"],
            params={
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": REDIRECT,
                "code_challenge": desafio,
                "code_challenge_method": "S256",
                "state": "estado-exemplo",
                "scope": " ".join(escopos),
                "resource": RECURSO,
            },
        )
        assert autorizacao.status_code == 302, autorizacao.text
        destino = autorizacao.headers["location"]
        assert destino.startswith(f"{BASE}/assistentes/conectar?pedido=")
        pedido = parse_qs(urlparse(destino).query)["pedido"][0]

        aprovado = await http.post(
            f"/api/v1/assistentes/pedidos/{pedido}/aprovar", json={"org_id": org.id, "escopos": escopos}
        )
        assert aprovado.status_code == 200, aprovado.text
        retorno = parse_qs(urlparse(aprovado.json()["redirect_url"]).query)
        assert retorno["state"] == ["estado-exemplo"]

        token = await http.post(
            meta["token_endpoint"],
            data={
                "grant_type": "authorization_code",
                "code": retorno["code"][0],
                "redirect_uri": REDIRECT,
                "client_id": client_id,
                "code_verifier": verificador,
                "resource": RECURSO,
            },
        )
        assert token.status_code == 200, token.text
        return token.json()["access_token"]


@asynccontextmanager
async def _cliente_mcp(application, token: str):
    """Cliente MCP do SDK sobre streamable HTTP, falando com a app via ASGI."""
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=application),
        base_url=BASE,
        headers={"Authorization": f"Bearer {token}"},
    ) as http:
        async with streamable_http_client(RECURSO, http_client=http) as (leitura, escrita):
            async with ClientSession(leitura, escrita) as sessao:
                await sessao.initialize()
                yield sessao


def _texto(resultado) -> str:
    return "".join(getattr(c, "text", "") for c in resultado.content)


from datetime import datetime

from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.communities.programados import ScheduledPost
from src.db.notes import Note
from src.db.users import User

AMBAS = ["caderno.ler", "posts.meus"]


def _agora() -> str:
    return str(datetime.now())


def _doc(texto: str) -> str:
    return (
        '{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"%s"}]}]}' % texto
    )


async def _nota(db, user_id, org_id, uuid, titulo, texto, *, kind="note", tcd=None, dia="2026-12-21", apagada=None):
    nota = Note(
        note_uuid=uuid, user_id=user_id, org_id=org_id, title=titulo, content_json=_doc(texto),
        content_text=texto, kind=kind, tcd_date=tcd, created_at="2026-12-21T10:00:00Z",
        updated_at="2026-12-21T10:00:00Z", created_day=dia, day=dia, deleted_at=apagada,
    )
    db.add(nota)
    await db.commit()
    return nota


async def _espaco(db, org_id, uuid, nome):
    c = Community(
        org_id=org_id, name=nome, description="", public=True, thumbnail_image="",
        community_uuid=uuid, moderation_words=[], creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _post(db, espaco, autor_id, uuid, titulo, texto, *, edits=0, fixado=False, criado="2026-12-20 09:00:00"):
    d = Discussion(
        community_id=espaco.id, org_id=espaco.org_id, author_id=autor_id, discussion_uuid=uuid,
        title=titulo, content=_doc(texto), label="general", edit_count=edits, is_pinned=fixado,
        creation_date=criado, update_date=criado,
    )
    db.add(d)
    await db.commit()
    return d


async def _outra_pessoa(db):
    u = User(
        id=50, username="outra", first_name="Outra", last_name="Pessoa", email="outra@exemplo.test",
        password="x", user_uuid="user_outra", creation_date=_agora(), update_date=_agora(),
    )
    db.add(u)
    await db.commit()
    return u


async def _chamar(aplicacao, org, escopos, ferramenta, argumentos=None):
    token = await _conectar(aplicacao, org, escopos)
    async with _cliente_mcp(aplicacao, token) as sessao:
        return await sessao.call_tool(ferramenta, argumentos or {})


def _lista(resultado):
    assert not resultado.is_error, _texto(resultado)
    return resultado.structured_content["result"]


# -- Caderno ------------------------------------------------------------------


async def test_ferramentas_de_leitura_estao_registradas(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    token = await _conectar(aplicacao, org, AMBAS)
    async with _cliente_mcp(aplicacao, token) as sessao:
        nomes = {f.name for f in (await sessao.list_tools()).tools}
    assert {
        "caderno_tempo_com_deus", "caderno_notas_do_dia", "caderno_buscar", "caderno_ler_nota",
        "meus_posts", "ler_post", "meus_programados",
    } <= nomes


async def test_tempo_com_deus_do_dia_em_markdown(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_tcd1", "TCD — 21/12/2026", "Salmo 23 me acalmou",
                kind="tcd", tcd="2026-12-21")
    r = await _chamar(aplicacao, org, AMBAS, "caderno_tempo_com_deus", {"data": "2026-12-21"})
    assert not r.is_error, _texto(r)
    assert r.structured_content == {
        "encontrado": True, "nota": "note_tcd1", "titulo": "TCD — 21/12/2026",
        "texto": "Salmo 23 me acalmou\n", "data": "2026-12-21",
    }


async def test_tcd_inexistente_nao_e_criado(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    r = await _chamar(aplicacao, org, AMBAS, "caderno_tempo_com_deus", {"data": "2026-12-19"})
    assert not r.is_error, _texto(r)
    assert r.structured_content == {"encontrado": False}
    assert (await db.exec(select(Note))).all() == []


async def test_tcd_na_lixeira_conta_como_inexistente_e_continua_na_lixeira(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_tcd_lix", "TCD", "x", kind="tcd", tcd="2026-12-18",
                apagada="2026-12-19T00:00:00Z")
    r = await _chamar(aplicacao, org, AMBAS, "caderno_tempo_com_deus", {"data": "2026-12-18"})
    assert r.structured_content == {"encontrado": False}
    nota = (await db.exec(select(Note))).one()
    await db.refresh(nota)
    assert nota.deleted_at == "2026-12-19T00:00:00Z"


async def test_data_invalida_da_mensagem_em_portugues(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    r = await _chamar(aplicacao, org, AMBAS, "caderno_notas_do_dia", {"data": "ontem"})
    assert r.is_error
    assert _texto(r) == "Data inválida: use o formato AAAA-MM-DD, por exemplo 2026-12-21."


async def test_notas_do_dia(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_a", "Culto", "pregação", kind="note")
    await _nota(db, regular_user.id, org.id, "note_tcd", "TCD", "oi", kind="tcd", tcd="2026-12-21")
    await _nota(db, regular_user.id, org.id, "note_outro_dia", "Outro dia", "x", dia="2026-12-20")
    await _nota(db, regular_user.id, org.id, "note_lixo", "Lixo", "x", apagada="2026-12-21T11:00:00Z")
    itens = _lista(await _chamar(aplicacao, org, AMBAS, "caderno_notas_do_dia", {"data": "2026-12-21"}))
    assert itens == [
        {"nota": "note_tcd", "titulo": "TCD", "tipo": "tcd"},
        {"nota": "note_a", "titulo": "Culto", "tipo": "note"},
    ]


async def test_buscar_sem_lixeira_e_com_limite(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    for i in range(12):
        await _nota(db, regular_user.id, org.id, f"note_f{i}", f"Fé {i}", "texto sobre graça")
    await _nota(db, regular_user.id, org.id, "note_lixo", "Fé na lixeira", "graça", apagada="2026-12-21T11:00:00Z")
    token = await _conectar(aplicacao, org, AMBAS)
    async with _cliente_mcp(aplicacao, token) as sessao:
        padrao = _lista(await sessao.call_tool("caderno_buscar", {"texto": "graça"}))
        tres = _lista(await sessao.call_tool("caderno_buscar", {"texto": "graça", "limite": 3}))
        enorme = _lista(await sessao.call_tool("caderno_buscar", {"texto": "graça", "limite": 9999}))
        vazio = await sessao.call_tool("caderno_buscar", {"texto": "   "})
    assert len(padrao) == 10 and len(tres) == 3 and len(enorme) == 12
    assert all(i["nota"] != "note_lixo" for i in enorme)
    assert set(padrao[0]) == {"nota", "titulo", "trecho"} and "graça" in padrao[0]["trecho"]
    assert vazio.is_error and _texto(vazio) == "Informe o que buscar no Caderno."


async def test_buscar_so_acha_notas_da_propria_pessoa(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    await _nota(db, outra.id, org.id, "note_alheia", "Segredo", "palavra-rara")
    assert _lista(await _chamar(aplicacao, org, AMBAS, "caderno_buscar", {"texto": "palavra-rara"})) == []


async def test_ler_nota(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_x", "Estudo", "João 3:16", dia="2026-12-20")
    r = await _chamar(aplicacao, org, AMBAS, "caderno_ler_nota", {"nota": "note_x"})
    assert not r.is_error, _texto(r)
    assert r.structured_content == {"nota": "note_x", "titulo": "Estudo", "texto": "João 3:16\n", "data": "2026-12-20"}


async def test_nota_e_post_de_outra_pessoa_dao_nao_encontrado(aplicacao, db, org, other_org, regular_user):
    await _adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    await _nota(db, outra.id, org.id, "note_alheia", "Alheia", "x")
    await _nota(db, regular_user.id, other_org.id, "note_outra_org", "Outra org", "x")
    await _nota(db, regular_user.id, org.id, "note_lixeira", "Lixeira", "x", apagada="2026-12-21T11:00:00Z")
    espaco = await _espaco(db, org.id, "community_a", "Geral")
    espaco_b = await _espaco(db, other_org.id, "community_b", "Outro")
    await _post(db, espaco, outra.id, "discussion_alheio", "Alheio", "x")
    await _post(db, espaco_b, regular_user.id, "discussion_outra_org", "Outra org", "x")

    token = await _conectar(aplicacao, org, AMBAS)
    async with _cliente_mcp(aplicacao, token) as sessao:
        notas = [await sessao.call_tool("caderno_ler_nota", {"nota": u})
                 for u in ("note_alheia", "note_outra_org", "note_lixeira", "note_nao_existe")]
        posts = [await sessao.call_tool("ler_post", {"post": u})
                 for u in ("discussion_alheio", "discussion_outra_org", "discussion_nao_existe")]
    for r in notas:
        assert r.is_error and _texto(r) == "Nota não encontrada"
    for r in posts:
        assert r.is_error and _texto(r) == "Post não encontrado"


# -- Posts --------------------------------------------------------------------


async def test_meus_posts_lista_so_os_meus_com_edicoes_restantes(aplicacao, db, org, other_org, regular_user):
    await _adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    a = await _espaco(db, org.id, "community_a", "Geral")
    b = await _espaco(db, org.id, "community_b", "Oração")
    c = await _espaco(db, other_org.id, "community_c", "De fora")
    await _post(db, a, regular_user.id, "discussion_1", "Primeiro", "um", edits=0, criado="2026-12-19 08:00:00")
    await _post(db, b, regular_user.id, "discussion_2", "Segundo", "dois", edits=2, criado="2026-12-20 08:00:00")
    await _post(db, a, outra.id, "discussion_3", "Alheio", "x")
    await _post(db, c, regular_user.id, "discussion_4", "Outra org", "x")

    token = await _conectar(aplicacao, org, AMBAS)
    async with _cliente_mcp(aplicacao, token) as sessao:
        todos = _lista(await sessao.call_tool("meus_posts", {}))
        so_b = _lista(await sessao.call_tool("meus_posts", {"espaco": "community_b"}))
        um = _lista(await sessao.call_tool("meus_posts", {"limite": 1}))
    assert todos == [
        {"post": "discussion_2", "titulo": "Segundo", "espaco": "Oração",
         "criado_em": "2026-12-20 08:00:00", "edicoes_restantes": 0},
        {"post": "discussion_1", "titulo": "Primeiro", "espaco": "Geral",
         "criado_em": "2026-12-19 08:00:00", "edicoes_restantes": 2},
    ]
    assert [p["post"] for p in so_b] == ["discussion_2"]
    assert [p["post"] for p in um] == ["discussion_2"]


async def test_meus_posts_limite_maximo_50(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    a = await _espaco(db, org.id, "community_a", "Geral")
    for i in range(55):
        await _post(db, a, regular_user.id, f"discussion_{i}", f"P{i}", "x", criado=f"2026-12-01 10:{i:02d}:00")
    token = await _conectar(aplicacao, org, AMBAS)
    async with _cliente_mcp(aplicacao, token) as sessao:
        padrao = _lista(await sessao.call_tool("meus_posts", {}))
        enorme = _lista(await sessao.call_tool("meus_posts", {"limite": 500}))
    assert len(padrao) == 20 and len(enorme) == 50


async def test_ler_post(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    a = await _espaco(db, org.id, "community_a", "Geral")
    await _post(db, a, regular_user.id, "discussion_1", "Meu post", "Texto do post", edits=1, fixado=True)
    r = await _chamar(aplicacao, org, AMBAS, "ler_post", {"post": "discussion_1"})
    assert not r.is_error, _texto(r)
    assert r.structured_content == {
        "post": "discussion_1", "titulo": "Meu post", "texto": "Texto do post\n", "espaco": "Geral",
        "edicoes_restantes": 1, "fixado": True,
    }


async def test_meus_programados_so_metadados(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    outra = await _outra_pessoa(db)
    a = await _espaco(db, org.id, "community_a", "Geral")
    for uuid, autor, status in (
        ("scheduled_1", regular_user.id, "pendente"),
        ("scheduled_2", regular_user.id, "publicado"),
        ("scheduled_3", outra.id, "pendente"),
    ):
        db.add(ScheduledPost(
            scheduled_uuid=uuid, org_id=org.id, author_id=autor, community_id=a.id,
            publish_at="2099-12-22T12:00:00Z", title=f"Título {uuid}", content=_doc("segredo do rascunho"),
            label="Estudo", status=status, is_aviso=True, created_at=_agora(), updated_at=_agora(),
        ))
    await db.commit()
    r = await _chamar(aplicacao, org, ["posts.meus"], "meus_programados")
    itens = _lista(r)
    assert itens == [{
        "programado": "scheduled_1", "titulo": "Título scheduled_1", "espaco": "Geral",
        "quando_local": "2099-12-22T09:00", "status": "pendente", "aviso": True, "origem": "texto",
    }]
    assert "segredo" not in _texto(r)


async def test_area_errada_nao_devolve_dado(aplicacao, db, org, regular_user):
    await _adulto(db, regular_user, org)
    await _nota(db, regular_user.id, org.id, "note_x", "Estudo", "conteudo-secreto")
    r = await _chamar(aplicacao, org, ["posts.meus"], "caderno_buscar", {"texto": "conteudo-secreto"})
    assert r.is_error and "Ler o Caderno" in _texto(r) and "conteudo-secreto" not in _texto(r)
    r = await _chamar(aplicacao, org, ["caderno.ler"], "meus_posts")
    assert r.is_error and "Ler e editar meus posts" in _texto(r)
