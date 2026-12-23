"""Apoio compartilhado dos testes das ferramentas MCP (N58, parte 2).

Fixtures ``fabrica`` e ``aplicacao`` (API com o MCP ligado) e helpers que conectam um
assistente de verdade (fluxo OAuth completo) e chamam ferramentas pelo cliente MCP do SDK:
``adulto``, ``conectar``, ``cliente_mcp``, ``texto``, ``chamar``. Importe-os no módulo de teste
(``from src.tests.services.mcp_apoio import *``) para as fixtures valerem lá.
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


async def adulto(db, user, org):
    await consentimento.accept_consent(db, user, org.id, ConsentAccept(birth_month="1990-01", birth_day=15))
    # N60: writing to the community needs a current terms acceptance.
    from src.tests.services.legal_apoio import aceitar

    await aceitar(db, user.id)


async def conectar(application, org, escopos: list[str]) -> str:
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
async def cliente_mcp(application, token: str):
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


def texto(resultado) -> str:
    return "".join(getattr(c, "text", "") for c in resultado.content)



async def chamar(aplicacao, org, escopos, ferramenta, argumentos=None):
    token = await conectar(aplicacao, org, escopos)
    async with cliente_mcp(aplicacao, token) as sessao:
        return await sessao.call_tool(ferramenta, argumentos or {})


__all__ = [
    "BASE", "RECURSO", "REDIRECT", "fabrica", "aplicacao", "adulto", "conectar", "cliente_mcp", "texto", "chamar",
]
