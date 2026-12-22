"""Provedor OAuth do MCP (N58, parte 2, Task 2)."""

from datetime import datetime, timedelta, timezone

import pytest
from mcp.server.auth.provider import AuthorizationParams, TokenError
from mcp.shared.auth import OAuthClientInformationFull
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.mcp import (
    REVOGADO_REUSO,
    REVOGADO_USUARIO,
    McpAuthCode,
    McpAuthRequest,
    McpConnection,
    McpToken,
)
from src.services.mcp import oauth_provider
from src.services.mcp.config import ACESSO_TTL, ESCOPOS, RENOVACAO_TTL, hash_token
from src.services.mcp.oauth_provider import DiscipuleiOAuthProvider, emitir_codigo

CLIENT_ID = "cliente-exemplo"
REDIRECT = "https://cliente.exemplo.test/retorno"


@pytest.fixture
def provedor(engine, monkeypatch):
    monkeypatch.setenv("DISCIPULEI_PUBLIC_URL", "https://app.exemplo.test/")
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return DiscipuleiOAuthProvider(session_factory=fabrica)


@pytest.fixture
def cliente():
    return OAuthClientInformationFull(
        client_id=CLIENT_ID,
        redirect_uris=[REDIRECT],
        token_endpoint_auth_method="none",
        scope=" ".join(ESCOPOS),
    )


def _params():
    return AuthorizationParams(
        state="estado",
        scopes=["posts.meus", "posts.publicar"],
        code_challenge="desafio-exemplo",
        redirect_uri=REDIRECT,
        redirect_uri_provided_explicitly=True,
        resource="https://app.exemplo.test/mcp",
    )


async def _conexao(db, org, user, scopes=("posts.meus", "posts.publicar"), n=1):
    c = McpConnection(
        connection_uuid=f"conexao_{n}",
        user_id=user.id,
        org_id=org.id,
        client_id=CLIENT_ID,
        scopes=list(scopes),
        created_at="2026-12-21T12:00:00Z",
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return c


async def _pedido(db, provedor, cliente):
    url = await provedor.authorize(cliente, _params())
    uuid = url.split("pedido=")[1]
    return (await db.exec(select(McpAuthRequest).where(McpAuthRequest.request_uuid == uuid))).one()


async def _tokens(db, provedor, cliente, org, user, n=1):
    """Conexão aprovada + código trocado. Devolve (conexao, OAuthToken)."""
    conexao = await _conexao(db, org, user, n=n)
    pedido = await _pedido(db, provedor, cliente)
    codigo = await emitir_codigo(db, conexao, pedido)
    ac = await provedor.load_authorization_code(cliente, codigo)
    return conexao, await provedor.exchange_authorization_code(cliente, ac)


async def test_register_e_get_client(provedor, cliente):
    await provedor.register_client(cliente)
    lido = await provedor.get_client(CLIENT_ID)
    assert lido is not None and lido.client_id == CLIENT_ID
    assert await provedor.get_client("outro") is None
    # Cadastro repetido atualiza em vez de duplicar.
    await provedor.register_client(cliente)


async def test_register_client_sem_escopo_libera_os_escopos_do_servidor(provedor):
    c = OAuthClientInformationFull(client_id="sem-escopo", redirect_uris=[REDIRECT], token_endpoint_auth_method="none")
    await provedor.register_client(c)
    assert set((await provedor.get_client("sem-escopo")).scope.split()) == set(ESCOPOS)


async def test_authorize_grava_pedido_e_aponta_para_o_site(db, provedor, cliente):
    url = await provedor.authorize(cliente, _params())
    assert url.startswith("https://app.exemplo.test/assistentes/conectar?pedido=")
    pedido = await _pedido(db, provedor, cliente)
    assert pedido.client_id == CLIENT_ID
    assert pedido.params["redirect_uri"] == REDIRECT
    assert pedido.params["code_challenge"] == "desafio-exemplo"
    assert pedido.params["scopes"] == ["posts.meus", "posts.publicar"]
    assert pedido.params["resource"] == "https://app.exemplo.test/mcp"
    assert pedido.used_at is None
    vence = datetime.strptime(pedido.expires_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    assert timedelta(minutes=9) < vence - datetime.now(timezone.utc) <= timedelta(minutes=10)


async def test_codigo_uso_unico_e_expira(db, provedor, cliente, org, regular_user, monkeypatch):
    conexao = await _conexao(db, org, regular_user)
    pedido = await _pedido(db, provedor, cliente)
    codigo = await emitir_codigo(db, conexao, pedido)

    ac = await provedor.load_authorization_code(cliente, codigo)
    assert ac is not None
    assert ac.code_challenge == "desafio-exemplo"
    assert ac.subject == conexao.connection_uuid
    assert ac.scopes == ["posts.meus", "posts.publicar"]
    assert ac.resource == "https://app.exemplo.test/mcp"
    assert 0 < ac.expires_at - datetime.now(timezone.utc).timestamp() <= 300

    await provedor.exchange_authorization_code(cliente, ac)
    # Usado: some e a segunda troca falha.
    assert await provedor.load_authorization_code(cliente, codigo) is None
    with pytest.raises(TokenError):
        await provedor.exchange_authorization_code(cliente, ac)

    # Outro cliente não enxerga o código.
    codigo2 = await emitir_codigo(db, conexao, pedido)
    outro = OAuthClientInformationFull(client_id="outro", redirect_uris=[REDIRECT], token_endpoint_auth_method="none")
    assert await provedor.load_authorization_code(outro, codigo2) is None

    # Expirado.
    futuro = datetime.now(timezone.utc) + timedelta(minutes=6)
    monkeypatch.setattr(oauth_provider, "_agora", lambda: futuro)
    assert await provedor.load_authorization_code(cliente, codigo2) is None


async def test_troca_codigo_emite_acesso_e_renovacao_com_hash(db, provedor, cliente, org, regular_user):
    conexao, tk = await _tokens(db, provedor, cliente, org, regular_user)
    assert tk.expires_in == ACESSO_TTL
    assert tk.refresh_token and tk.access_token != tk.refresh_token
    assert len(tk.access_token) >= 43  # 256 bits em base64url

    linhas = (await db.exec(select(McpToken))).all()
    assert {l.kind for l in linhas} == {"acesso", "renovacao"}
    guardados = {l.token_hash for l in linhas}
    assert guardados == {hash_token(tk.access_token), hash_token(tk.refresh_token)}
    assert all(t not in (l.token_hash for l in linhas) for t in (tk.access_token, tk.refresh_token))
    renovacao = next(l for l in linhas if l.kind == "renovacao")
    acesso = next(l for l in linhas if l.kind == "acesso")
    assert renovacao.connection_id == acesso.connection_id == conexao.id
    assert renovacao.expires_at > acesso.expires_at
    assert RENOVACAO_TTL > ACESSO_TTL

    codigos = (await db.exec(select(McpAuthCode))).all()
    assert codigos and all(len(c.code_hash) == 64 and c.used_at for c in codigos)

    at = await provedor.load_access_token(tk.access_token)
    assert at is not None
    assert at.subject == conexao.connection_uuid
    assert at.client_id == CLIENT_ID
    assert at.scopes == ["posts.meus", "posts.publicar"]
    assert at.resource == "https://app.exemplo.test/mcp"


async def test_renovacao_rotaciona_e_reuso_revoga_conexao(db, provedor, cliente, org, regular_user):
    conexao, tk = await _tokens(db, provedor, cliente, org, regular_user)

    rt = await provedor.load_refresh_token(cliente, tk.refresh_token)
    assert rt is not None and rt.subject == conexao.connection_uuid
    novo = await provedor.exchange_refresh_token(cliente, rt, rt.scopes)
    assert novo.refresh_token != tk.refresh_token and novo.access_token != tk.access_token
    assert await provedor.load_access_token(novo.access_token) is not None

    # Escopo maior que o autorizado é recusado (e a renovação nova segue valendo).
    rt2 = await provedor.load_refresh_token(cliente, novo.refresh_token)
    with pytest.raises(TokenError):
        await provedor.exchange_refresh_token(cliente, rt2, ["avisos.publicar"])
    # A recusa por escopo não consome a renovação.
    assert await provedor.load_refresh_token(cliente, novo.refresh_token) is not None

    # Reuso da renovação antiga: nega e derruba tudo.
    assert await provedor.load_refresh_token(cliente, tk.refresh_token) is None
    await db.refresh(conexao)
    assert conexao.revoked_at is not None and conexao.revoked_reason == REVOGADO_REUSO
    assert await provedor.load_access_token(novo.access_token) is None
    assert await provedor.load_refresh_token(cliente, novo.refresh_token) is None


async def test_load_refresh_token_limita_escopos_aos_da_conexao(db, provedor, cliente, org, regular_user):
    conexao, tk = await _tokens(db, provedor, cliente, org, regular_user)
    conexao.scopes = ["posts.meus"]
    db.add(conexao)
    await db.commit()
    rt = await provedor.load_refresh_token(cliente, tk.refresh_token)
    assert rt.scopes == ["posts.meus"]


async def test_recurso_padrao_quando_cliente_nao_envia(db, provedor, cliente, org, regular_user):
    from src.services.mcp.config import url_recurso_mcp

    assert url_recurso_mcp() == "https://app.exemplo.test/api/v1/mcp"
    p = _params()
    p.resource = None
    url = await provedor.authorize(cliente, p)
    pedido = (await db.exec(select(McpAuthRequest).where(McpAuthRequest.request_uuid == url.split("pedido=")[1]))).one()
    conexao = await _conexao(db, org, regular_user)
    codigo = await emitir_codigo(db, conexao, pedido)
    ac = await provedor.load_authorization_code(cliente, codigo)
    assert ac.resource == url_recurso_mcp()
    tk = await provedor.exchange_authorization_code(cliente, ac)
    at = await provedor.load_access_token(tk.access_token)
    assert at.resource == url_recurso_mcp()
    rt = await provedor.load_refresh_token(cliente, tk.refresh_token)
    novo = await provedor.exchange_refresh_token(cliente, rt, rt.scopes)
    assert (await provedor.load_access_token(novo.access_token)).resource == url_recurso_mcp()


async def test_troca_concorrente_da_mesma_renovacao_cai_no_reuso(db, provedor, cliente, org, regular_user):
    conexao, tk = await _tokens(db, provedor, cliente, org, regular_user)
    rt = await provedor.load_refresh_token(cliente, tk.refresh_token)
    await provedor.exchange_refresh_token(cliente, rt, rt.scopes)
    with pytest.raises(TokenError):
        await provedor.exchange_refresh_token(cliente, rt, rt.scopes)
    await db.refresh(conexao)
    assert conexao.revoked_reason == REVOGADO_REUSO


async def test_load_access_token_nega_expirado_revogado_ou_conexao_revogada(
    db, provedor, cliente, org, regular_user, monkeypatch
):
    assert await provedor.load_access_token("token-que-nao-existe") is None

    conexao, tk = await _tokens(db, provedor, cliente, org, regular_user)
    assert await provedor.load_access_token(tk.access_token) is not None
    # A renovação não serve como token de acesso.
    assert await provedor.load_access_token(tk.refresh_token) is None

    # Expirado.
    futuro = datetime.now(timezone.utc) + timedelta(seconds=ACESSO_TTL + 5)
    with monkeypatch.context() as m:
        m.setattr(oauth_provider, "_agora", lambda: futuro)
        assert await provedor.load_access_token(tk.access_token) is None

    # Token revogado.
    linha = (await db.exec(select(McpToken).where(McpToken.token_hash == hash_token(tk.access_token)))).one()
    linha.revoked_at = "2026-12-21T12:00:00Z"
    db.add(linha)
    await db.commit()
    assert await provedor.load_access_token(tk.access_token) is None

    # Conexão revogada (token em si intacto).
    conexao2, tk2 = await _tokens(db, provedor, cliente, org, regular_user, n=2)
    assert await provedor.load_access_token(tk2.access_token) is not None
    conexao2.revoked_at = "2026-12-21T12:00:00Z"
    conexao2.revoked_reason = "usuario"
    db.add(conexao2)
    await db.commit()
    assert await provedor.load_access_token(tk2.access_token) is None


async def test_revoke_token(db, provedor, cliente, org, regular_user):
    conexao, tk = await _tokens(db, provedor, cliente, org, regular_user)
    at = await provedor.load_access_token(tk.access_token)
    await provedor.revoke_token(at)
    assert await provedor.load_access_token(tk.access_token) is None
    assert await provedor.load_refresh_token(cliente, tk.refresh_token) is None
    await db.refresh(conexao)
    assert conexao.revoked_reason == REVOGADO_USUARIO

    # Token desconhecido: não faz nada nem erra.
    from mcp.server.auth.provider import AccessToken

    await provedor.revoke_token(AccessToken(token="nada", client_id=CLIENT_ID, scopes=[]))


# -- redirect_uri: só destinos seguros (RFC 8252) ----------------------------

from mcp.server.auth.provider import AuthorizeError, RegistrationError  # noqa: E402

from src.services.mcp.config import redirect_uri_permitido  # noqa: E402

PERMITIDOS = [
    "https://cliente.exemplo.test/retorno",
    "http://localhost:8080/cb",
    "http://127.0.0.1/cb",
    "http://[::1]:9000/cb",
    "com.claude.app:/callback",
]
PROIBIDOS = [
    "javascript:alert(1)//x",
    "JaVaScRiPt:alert(1)",
    " javascript:alert(1)",
    "java\tscript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "vbscript:msgbox(1)",
    "file:///etc/passwd",
    "about:blank",
    "blob:https://x.exemplo.test/abc",
    "http://cliente.exemplo.test/cb",
    "http://localhost.exemplo.test/cb",
    "ftp://cliente.exemplo.test/cb",
    "meuapp:/cb",
    "https:///semhost",
    "",
]


@pytest.mark.parametrize("uri", PERMITIDOS)
def test_redirect_uri_permitido(uri):
    assert redirect_uri_permitido(uri) is True


@pytest.mark.parametrize("uri", PROIBIDOS)
def test_redirect_uri_proibido(uri):
    assert redirect_uri_permitido(uri) is False


def _cliente_com(uri):
    return OAuthClientInformationFull.model_construct(
        client_id="c-redirect",
        redirect_uris=[uri],
        token_endpoint_auth_method="none",
        scope=" ".join(ESCOPOS),
    )


@pytest.mark.parametrize("uri", PROIBIDOS[:9])
async def test_register_client_rejeita_redirect_perigoso(provedor, uri):
    with pytest.raises(RegistrationError):
        await provedor.register_client(_cliente_com(uri))
    assert await provedor.get_client("c-redirect") is None


@pytest.mark.parametrize("uri", PERMITIDOS)
async def test_register_client_aceita_redirect_seguro(provedor, uri):
    await provedor.register_client(_cliente_com(uri))
    assert await provedor.get_client("c-redirect") is not None


async def test_authorize_recusa_redirect_guardado_antes_da_correcao(db, provedor):
    ruim = _cliente_com("javascript:alert(1)//x")
    params = _params()
    params.redirect_uri = "javascript:alert(1)//x"
    with pytest.raises(AuthorizeError):
        await provedor.authorize(ruim, params)
