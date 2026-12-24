"""Consentimento e conexões do MCP (N58, parte 2, Task 3)."""

from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import HTTPException
from mcp.server.auth.provider import AuthorizationParams
from mcp.shared.auth import OAuthClientInformationFull
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.social import ConsentAccept
from src.db.mcp import McpAuthCode, McpAuthRequest, McpConnection, McpToken
from src.db.user_organizations import UserOrganization
from src.db.users import PublicUser, User
from src.services.communities import consentimento
from src.services.mcp import conexoes
from src.services.mcp.config import ESCOPO_AVISOS, ESCOPOS
from src.services.mcp.conexoes import AprovarBody
from src.services.mcp.oauth_provider import DiscipuleiOAuthProvider

CLIENT_ID = "cliente-exemplo"
REDIRECT = "https://cliente.exemplo.test/retorno"


@pytest.fixture
def provedor(engine, monkeypatch):
    monkeypatch.setenv("DISCIPULEI_PUBLIC_URL", "https://app.exemplo.test")
    fabrica = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return DiscipuleiOAuthProvider(session_factory=fabrica)


@pytest.fixture
def cliente():
    return OAuthClientInformationFull(
        client_id=CLIENT_ID,
        client_name="Assistente <b>Exemplo</b>",
        redirect_uris=[REDIRECT],
        token_endpoint_auth_method="none",
        scope=" ".join(ESCOPOS),
    )


@pytest.fixture
async def comunidade(db, org):
    c = Community(
        id=10, org_id=org.id, name="Geral", description="", public=True, thumbnail_image="",
        community_uuid="community_geral", moderation_words=[],
        creation_date="2026-11-01", update_date="2026-11-01",
    )
    db.add(c)
    await db.commit()
    return c


async def _pedido(db, provedor, cliente, redirect=REDIRECT, state="estado"):
    await provedor.register_client(cliente)
    params = AuthorizationParams(
        state=state,
        scopes=list(ESCOPOS),
        code_challenge="desafio-exemplo",
        redirect_uri=redirect,
        redirect_uri_provided_explicitly=True,
        resource=None,
    )
    url = await provedor.authorize(cliente, params)
    return url.split("pedido=")[1]


async def _adulto(db, user, org):
    await consentimento.accept_consent(db, user, org.id, ConsentAccept(birth_month="1990-01", birth_day=15))


def _qs(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}


async def _outra_pessoa(db, org, user_role):
    u = User(
        id=50, username="outra", first_name="O", last_name="P", email="outra@test.com",
        password="x", user_uuid="user_outra", creation_date="2026-01-01", update_date="2026-01-01",
    )
    db.add(u)
    await db.commit()
    db.add(UserOrganization(user_id=u.id, org_id=org.id, role_id=user_role.id,
                            creation_date="2026-01-01", update_date="2026-01-01"))
    await db.commit()
    return PublicUser(id=u.id, username=u.username, first_name="O", last_name="P",
                      email=u.email, user_uuid=u.user_uuid)


@pytest.mark.parametrize("caso", ["menor", "sem_idade", "aceite_revogado"])
async def test_menor_sem_idade_sem_aceite_revogado_nao_aprovam(
    db, org, regular_user, comunidade, provedor, cliente, caso
):
    if caso == "menor":
        await consentimento.accept_consent(db, regular_user, org.id, ConsentAccept(birth_month="2020-01", birth_day=15))
    elif caso == "aceite_revogado":
        await _adulto(db, regular_user, org)
        await consentimento.revoke_consent(db, regular_user, org.id)
    pedido = await _pedido(db, provedor, cliente)

    lido = await conexoes.ler_pedido(db, regular_user, pedido, org.id)
    assert lido.elegivel is False

    with pytest.raises(HTTPException) as exc:
        await conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"]))
    assert exc.value.status_code == 403
    assert (await db.exec(select(McpConnection))).all() == []


async def test_avisos_so_oferecido_a_lider(db, org, admin_user, regular_user, comunidade, provedor, cliente):
    await _adulto(db, regular_user, org)
    await _adulto(db, admin_user, org)
    pedido = await _pedido(db, provedor, cliente)

    membro = await conexoes.ler_pedido(db, regular_user, pedido, org.id)
    assert membro.elegivel is True and membro.lider is False
    assert ESCOPO_AVISOS not in membro.escopos_oferecidos
    assert len(membro.escopos_oferecidos) == 3
    assert membro.texto_e_rascunho is True
    assert membro.redirect_host == "cliente.exemplo.test"
    # Nome vem cru do cliente (a web escapa).
    assert membro.client_name == "Assistente <b>Exemplo</b>"

    lider = await conexoes.ler_pedido(db, admin_user, pedido, org.id)
    assert lider.lider is True
    assert set(lider.escopos_oferecidos) == set(ESCOPOS)

    with pytest.raises(HTTPException) as exc:
        await conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=[ESCOPO_AVISOS]))
    assert exc.value.status_code == 422


async def test_pedido_expirado_ou_usado_ou_inexistente_da_404(db, org, regular_user, comunidade, provedor, cliente):
    await _adulto(db, regular_user, org)
    pedido = await _pedido(db, provedor, cliente)
    row = (await db.exec(select(McpAuthRequest).where(McpAuthRequest.request_uuid == pedido))).one()
    row.expires_at = "2020-01-01T00:00:00Z"
    db.add(row)
    await db.commit()
    for chamada in (
        conexoes.ler_pedido(db, regular_user, pedido, org.id),
        conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"])),
        conexoes.recusar(db, regular_user, pedido),
        conexoes.ler_pedido(db, regular_user, "nao-existe", org.id),
    ):
        with pytest.raises(HTTPException) as exc:
            await chamada
        assert exc.value.status_code == 404


async def test_aprovar_cria_conexao_e_redireciona_com_codigo_e_state(
    db, org, regular_user, comunidade, provedor, cliente
):
    await _adulto(db, regular_user, org)
    pedido = await _pedido(db, provedor, cliente, redirect=REDIRECT + "?a=1")

    res = await conexoes.aprovar(
        db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus", "posts.meus", "posts.publicar"])
    )
    q = _qs(res.redirect_url)
    assert res.redirect_url.startswith("https://cliente.exemplo.test/retorno?")
    assert q["a"] == "1" and q["state"] == "estado" and q["code"]

    con = (await db.exec(select(McpConnection))).one()
    assert con.user_id == regular_user.id and con.org_id == org.id
    assert con.client_id == CLIENT_ID
    assert con.scopes == ["posts.meus", "posts.publicar"]
    assert con.redirect_host == "cliente.exemplo.test"
    assert con.client_name == "Assistente <b>Exemplo</b>"
    assert con.revoked_at is None

    # O código emitido funciona no provedor e o pedido não vale de novo.
    ac = await provedor.load_authorization_code(cliente, q["code"])
    assert ac is not None and ac.subject == con.connection_uuid
    assert ac.scopes == ["posts.meus", "posts.publicar"]
    row = (await db.exec(select(McpAuthRequest))).one()
    assert row.used_at is not None
    with pytest.raises(HTTPException) as exc:
        await conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"]))
    assert exc.value.status_code == 404
    assert len((await db.exec(select(McpAuthCode))).all()) == 1


async def test_aprovar_sem_state_omite_state(db, org, regular_user, comunidade, provedor, cliente):
    await _adulto(db, regular_user, org)
    pedido = await _pedido(db, provedor, cliente, state=None)
    res = await conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"]))
    q = _qs(res.redirect_url)
    assert "state" not in q and q["code"]


async def test_nome_do_cliente_e_limitado_a_120(db, org, regular_user, comunidade, provedor):
    await _adulto(db, regular_user, org)
    c = OAuthClientInformationFull(
        client_id="longo", client_name="x" * 300, redirect_uris=[REDIRECT], token_endpoint_auth_method="none",
    )
    pedido = await _pedido(db, provedor, c)
    lido = await conexoes.ler_pedido(db, regular_user, pedido, org.id)
    assert len(lido.client_name) == 120
    await conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"]))
    assert len((await db.exec(select(McpConnection))).one().client_name) == 120


@pytest.mark.parametrize("escopos", [[], ["posts.meus", "inventado"], ["inventado"]])
async def test_escopo_nao_oferecido_da_422(db, org, regular_user, comunidade, provedor, cliente, escopos):
    await _adulto(db, regular_user, org)
    pedido = await _pedido(db, provedor, cliente)
    with pytest.raises(HTTPException) as exc:
        await conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=escopos))
    assert exc.value.status_code == 422
    assert (await db.exec(select(McpConnection))).all() == []
    # Pedido continua válido depois de um erro de escopo.
    assert (await db.exec(select(McpAuthRequest))).one().used_at is None


async def test_recusar_redireciona_access_denied(db, org, regular_user, comunidade, provedor, cliente):
    pedido = await _pedido(db, provedor, cliente)
    res = await conexoes.recusar(db, regular_user, pedido)
    q = _qs(res.redirect_url)
    assert q == {"error": "access_denied", "state": "estado"}
    assert (await db.exec(select(McpAuthRequest))).one().used_at is not None
    assert (await db.exec(select(McpConnection))).all() == []
    with pytest.raises(HTTPException) as exc:
        await conexoes.recusar(db, regular_user, pedido)
    assert exc.value.status_code == 404


async def test_lista_so_minhas_conexoes(db, org, user_role, regular_user, comunidade, provedor, cliente):
    outra = await _outra_pessoa(db, org, user_role)
    await _adulto(db, regular_user, org)
    await _adulto(db, outra, org)
    for pessoa in (regular_user, outra):
        p = await _pedido(db, provedor, cliente)
        await conexoes.aprovar(db, pessoa, p, AprovarBody(org_id=org.id, escopos=["posts.meus"]))

    minhas = await conexoes.listar(db, regular_user, org.id)
    assert len(minhas) == 1
    c = minhas[0]
    assert c.ativa is True and c.escopos == ["posts.meus"] and c.revoked_reason is None
    assert c.client_name == "Assistente <b>Exemplo</b>"
    ids_outra = {x.connection_uuid for x in await conexoes.listar(db, outra, org.id)}
    assert c.connection_uuid not in ids_outra


async def test_desconectar_invalida_acesso_e_renovacao_ja_emitidos(
    db, org, regular_user, comunidade, provedor, cliente
):
    await _adulto(db, regular_user, org)
    pedido = await _pedido(db, provedor, cliente)
    res = await conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"]))
    ac = await provedor.load_authorization_code(cliente, _qs(res.redirect_url)["code"])
    tokens = await provedor.exchange_authorization_code(cliente, ac)
    assert await provedor.load_access_token(tokens.access_token) is not None
    assert await provedor.load_refresh_token(cliente, tokens.refresh_token) is not None

    uuid = (await db.exec(select(McpConnection))).one().connection_uuid
    lida = await conexoes.desconectar(db, regular_user, uuid)
    assert lida.ativa is False and lida.revoked_reason == "usuario"

    assert await provedor.load_access_token(tokens.access_token) is None
    assert await provedor.load_refresh_token(cliente, tokens.refresh_token) is None
    tokens_db = (await db.exec(select(McpToken).execution_options(populate_existing=True))).all()
    assert tokens_db and all(t.revoked_at for t in tokens_db)
    assert (await conexoes.listar(db, regular_user, org.id))[0].ativa is False


async def test_desconectar_de_outra_pessoa_ou_inexistente_da_404(
    db, org, user_role, regular_user, comunidade, provedor, cliente
):
    outra = await _outra_pessoa(db, org, user_role)
    await _adulto(db, outra, org)
    pedido = await _pedido(db, provedor, cliente)
    await conexoes.aprovar(db, outra, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"]))
    uuid = (await db.exec(select(McpConnection))).one().connection_uuid

    for alvo in (uuid, "nao-existe"):
        with pytest.raises(HTTPException) as exc:
            await conexoes.desconectar(db, regular_user, alvo)
        assert exc.value.status_code == 404
    assert (await db.exec(select(McpConnection))).one().revoked_at is None


async def test_pessoa_elegivel_e_lider_de_algum_espaco(db, org, admin_user, regular_user, comunidade):
    await _adulto(db, regular_user, org)
    assert await conexoes.pessoa_elegivel(db, org.id, regular_user.id) is True
    assert await conexoes.pessoa_elegivel(db, org.id, admin_user.id) is False
    assert await conexoes.lider_de_algum_espaco(db, org.id, admin_user.id) is True
    assert await conexoes.lider_de_algum_espaco(db, org.id, regular_user.id) is False


async def test_sem_login_da_401(db, org):
    from src.db.users import AnonymousUser

    with pytest.raises(HTTPException) as exc:
        await conexoes.listar(db, AnonymousUser(), org.id)
    assert exc.value.status_code == 401


async def test_pedido_antigo_com_redirect_perigoso_da_404_sem_consumir(db, org, regular_user, comunidade, provedor, cliente):
    await _adulto(db, regular_user, org)
    pedido = await _pedido(db, provedor, cliente)
    row = (await db.exec(select(McpAuthRequest).where(McpAuthRequest.request_uuid == pedido))).one()
    row.params = {**row.params, "redirect_uri": "javascript:alert(1)//x"}
    db.add(row)
    await db.commit()
    for chamada in (
        conexoes.ler_pedido(db, regular_user, pedido, org.id),
        conexoes.aprovar(db, regular_user, pedido, AprovarBody(org_id=org.id, escopos=["posts.meus"])),
        conexoes.recusar(db, regular_user, pedido),
    ):
        with pytest.raises(HTTPException) as exc:
            await chamada
        assert exc.value.status_code == 404
    assert (await db.exec(select(McpConnection))).all() == []
