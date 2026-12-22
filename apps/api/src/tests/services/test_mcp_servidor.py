"""Servidor MCP montado na API, guarda por chamada e fluxo de ponta a ponta (N58, parte 2, Task 4).

A app FastAPI real é recarregada com o ambiente de cada teste (o servidor MCP só
monta com ``DISCIPULEI_MCP=1`` e ``DISCIPULEI_PUBLIC_URL``) e exercitada por
``ASGITransport``. O ``lifespan`` da app roda de verdade (com ``startup_app`` e
``shutdown_app`` trocados por dublês), porque é ele que liga o gerenciador de
sessões do MCP.
"""

from datetime import date
from urllib.parse import urlparse

import pytest
from sqlmodel import select

from src.db.mcp import McpAction, McpConnection
from src.services.communities import consentimento
from src.tests.services.mcp_apoio import (  # noqa: F401  (fixtures)
    BASE,
    RECURSO,
    _carregar_app,
    _http,
    adulto,
    aplicacao,
    cliente_mcp,
    conectar,
    fabrica,
    texto,
)


async def test_fluxo_completo_registra_autoriza_aprova_troca_e_chama(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    token = await conectar(aplicacao, org, ["caderno.ler", "posts.meus"])

    async with cliente_mcp(aplicacao, token) as sessao:
        ferramentas = await sessao.list_tools()
        assert "quem_sou" in {f.name for f in ferramentas.tools}
        resultado = await sessao.call_tool("quem_sou", {})

    assert not resultado.is_error, texto(resultado)
    assert resultado.structured_content == {
        "nome": "Regular User",
        "areas": ["Ler o Caderno", "Ler e editar meus posts"],
    }
    conexao = (await db.exec(select(McpConnection))).one()
    await db.refresh(conexao)
    assert conexao.last_used_at is not None and conexao.revoked_at is None


async def test_sem_token_401_com_www_authenticate_apontando_metadados(aplicacao):
    async with _http(aplicacao) as http:
        resposta = await http.post(
            "/api/v1/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert resposta.status_code == 401
        desafio = resposta.headers["www-authenticate"]
        metadados = f"{BASE}/.well-known/oauth-protected-resource/api/v1/mcp"
        assert desafio.startswith("Bearer ") and f'resource_metadata="{metadados}"' in desafio

        documento = await http.get(urlparse(metadados).path)
        assert documento.status_code == 200
        assert documento.json()["resource"] == RECURSO

        # Token inválido também é recusado sem chegar ao servidor MCP.
        resposta = await http.post(
            "/api/v1/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream", "Authorization": "Bearer nao-existe"},
        )
        assert resposta.status_code == 401


@pytest.fixture
def ferramenta_de_avisos(aplicacao):
    """Ferramenta só de teste que exige a área de avisos (nenhuma real existe ainda)."""
    from src.services.mcp import servidor
    from src.services.mcp.config import ESCOPO_AVISOS

    @servidor.ferramenta(description="Só para teste.")
    async def teste_avisos() -> str:
        async with servidor.sessao() as db:
            await servidor.contexto(db, ESCOPO_AVISOS)
        return "ok"

    yield
    servidor.mcp_server.remove_tool("teste_avisos")


async def test_escopo_faltando_da_erro_claro(aplicacao, ferramenta_de_avisos, db, org, regular_user):
    await adulto(db, regular_user, org)
    token = await conectar(aplicacao, org, ["posts.meus"])

    async with cliente_mcp(aplicacao, token) as sessao:
        resultado = await sessao.call_tool("teste_avisos", {})

    assert resultado.is_error
    assert texto(resultado) == (
        "Esta ação precisa da permissão “Avisos”. Desconecte e conecte de novo liberando essa área."
    )
    # A conexão continua ativa: faltar área não é motivo para desconectar.
    conexao = (await db.exec(select(McpConnection))).one()
    await db.refresh(conexao)
    assert conexao.revoked_at is None


async def test_escopo_faltando_levanta_permission_error(aplicacao, db, org, regular_user, monkeypatch):
    """A guarda pode ser usada fora do SDK: a recusa é um ``PermissionError``."""
    from mcp.server.auth.middleware import auth_context
    from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
    from mcp.server.auth.provider import AccessToken

    from src.services.mcp import servidor

    await adulto(db, regular_user, org)
    await conectar(aplicacao, org, ["posts.meus"])
    conexao = (await db.exec(select(McpConnection))).one()
    acesso = AccessToken(
        token="t", client_id=conexao.client_id, scopes=["posts.meus"], expires_at=None,
        resource=RECURSO, subject=conexao.connection_uuid,
    )
    marca = auth_context.auth_context_var.set(AuthenticatedUser(acesso))
    try:
        ctx = await servidor.contexto(db, "posts.meus")
        assert (ctx.user_id, ctx.org_id, ctx.connection_id) == (regular_user.id, org.id, conexao.id)
        assert ctx.connection_uuid == conexao.connection_uuid and ctx.escopos == {"posts.meus"}
        assert ctx.user.email == regular_user.email
        with pytest.raises(PermissionError, match="Ler o Caderno"):
            await servidor.contexto(db, "posts.meus", "caderno.ler")
    finally:
        auth_context.auth_context_var.reset(marca)


async def test_pessoa_que_revogou_aceite_e_recusada_e_conexao_desativada(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    token = await conectar(aplicacao, org, ["posts.meus"])
    await consentimento.revoke_consent(db, regular_user, org.id)

    async with cliente_mcp(aplicacao, token) as sessao:
        resultado = await sessao.call_tool("quem_sou", {})

    assert resultado.is_error
    assert "conexão foi desfeita" in texto(resultado)
    assert "Traceback" not in texto(resultado)
    conexao = (await db.exec(select(McpConnection))).one()
    await db.refresh(conexao)
    assert conexao.revoked_at is not None and conexao.revoked_reason == "inelegivel"

    # O mesmo token não entra mais.
    async with _http(aplicacao) as http:
        resposta = await http.post(
            "/api/v1/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream", "Authorization": f"Bearer {token}"},
        )
    assert resposta.status_code == 401


async def test_limite_por_minuto(aplicacao, db, org, regular_user):
    await adulto(db, regular_user, org)
    token = await conectar(aplicacao, org, ["posts.meus"])

    async with cliente_mcp(aplicacao, token) as sessao:
        for _ in range(60):
            resultado = await sessao.call_tool("quem_sou", {})
            assert not resultado.is_error, texto(resultado)
        recusado = await sessao.call_tool("quem_sou", {})

    assert recusado.is_error
    assert texto(recusado) == "Muitas chamadas em pouco tempo. Espere um minuto e tente de novo."


async def test_registrar_acao_e_contar_no_dia_de_brasilia(aplicacao, db, org, regular_user):
    from src.services.mcp import servidor

    await adulto(db, regular_user, org)
    await conectar(aplicacao, org, ["posts.publicar"])
    conexao = (await db.exec(select(McpConnection))).one()
    ctx = servidor.ContextoMcp(
        user=regular_user, user_id=regular_user.id, org_id=org.id, connection_id=conexao.id,
        connection_uuid=conexao.connection_uuid, escopos={"posts.publicar"},
    )
    # Ação fora das contadas abaixo: ``created_at`` é o agora real.
    await servidor.registrar_acao(db, ctx, "editar_post", "discussion_exemplo")
    acao = (await db.exec(select(McpAction))).one()
    assert (acao.connection_id, acao.user_id, acao.org_id) == (conexao.id, regular_user.id, org.id)
    assert acao.action == "editar_post" and acao.target_uuid == "discussion_exemplo"
    assert acao.created_at.endswith("Z")

    # 02:30 UTC de 22/12 ainda é 21/12 em Brasília (UTC-3); 03:00 UTC já é 22/12.
    for momento, acao_nome in (
        ("2026-12-22T02:30:00Z", "publicar"),
        ("2026-12-22T03:00:00Z", "publicar"),
        ("2026-12-22T03:00:00Z", "agendar"),
        ("2026-12-23T02:59:59Z", "imagem"),
    ):
        db.add(McpAction(connection_id=conexao.id, user_id=regular_user.id, org_id=org.id,
                         action=acao_nome, created_at=momento))
    db.add(McpAction(connection_id=conexao.id, user_id=999, org_id=org.id, action="publicar",
                     created_at="2026-12-22T12:00:00Z"))
    await db.commit()

    dia = date(2026, 12, 22)
    assert await servidor.acoes_no_dia(db, regular_user.id, ("publicar", "agendar"), dia) == 2
    assert await servidor.acoes_no_dia(db, regular_user.id, ("imagem",), dia) == 1
    assert await servidor.acoes_no_dia(db, regular_user.id, ("publicar",), date(2026, 12, 21)) == 1


async def test_desligado_sem_env_nao_monta(monkeypatch):
    monkeypatch.delenv("DISCIPULEI_MCP", raising=False)
    monkeypatch.delenv("DISCIPULEI_PUBLIC_URL", raising=False)
    application = _carregar_app().app
    async with _http(application) as http:
        assert (await http.post("/api/v1/mcp", json={})).status_code == 404
        assert (await http.get("/.well-known/oauth-protected-resource/api/v1/mcp")).status_code == 404
        assert (await http.get("/.well-known/oauth-authorization-server/api/v1/mcp")).status_code == 404
    assert not hasattr(application.state, "mcp")


async def test_assistentes_desligado_so_responde_o_estado(monkeypatch, fabrica, regular_user):
    from src.core.events.database import get_db_session
    from src.security.auth import get_current_user

    monkeypatch.delenv("DISCIPULEI_MCP", raising=False)
    monkeypatch.delenv("DISCIPULEI_PUBLIC_URL", raising=False)
    application = _carregar_app().app

    async def _db():
        async with fabrica() as s:
            yield s

    application.dependency_overrides[get_db_session] = _db
    application.dependency_overrides[get_current_user] = lambda: regular_user
    try:
        async with _http(application) as http:
            estado = await http.get("/api/v1/assistentes/estado")
            assert estado.status_code == 200 and estado.json() == {"ligado": False}
            assert (await http.get("/api/v1/assistentes", params={"org_id": 1})).status_code == 404
            assert (await http.get("/api/v1/assistentes/pedidos/pedido_x", params={"org_id": 1})).status_code == 404
            assert (await http.post("/api/v1/assistentes/pedidos/pedido_x/aprovar", json={})).status_code == 404
            assert (await http.post("/api/v1/assistentes/pedidos/pedido_x/recusar")).status_code == 404
            assert (await http.post("/api/v1/assistentes/conexao_x/desconectar")).status_code == 404
    finally:
        application.dependency_overrides.clear()


async def test_assistentes_ligado_responde_estado_e_rotas(aplicacao, db, org, regular_user):
    async with _http(aplicacao) as http:
        estado = await http.get("/api/v1/assistentes/estado")
        assert estado.status_code == 200 and estado.json() == {"ligado": True}
        lista = await http.get("/api/v1/assistentes", params={"org_id": org.id})
        assert lista.status_code == 200, lista.text
        pedido = await http.get("/api/v1/assistentes/pedidos/pedido_x", params={"org_id": org.id})
        assert pedido.status_code == 404 and pedido.json()["detail"].startswith("Pedido não encontrado")
