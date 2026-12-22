"""Servidor MCP do Discipulei montado na API (N58, parte 2, Task 4).

``app.py`` só o monta quando :func:`mcp_ligado` é verdadeiro. O pacote ``mcp``
é dependência da API (``pyproject.toml``); sem ``DISCIPULEI_MCP``/
``DISCIPULEI_PUBLIC_URL`` a API sobe com o MCP desligado (nenhuma rota montada).

Endereços (``BASE`` = ``DISCIPULEI_PUBLIC_URL``)
-------------------------------------------------
- Endpoint MCP (streamable HTTP): ``BASE/api/v1/mcp``. É também o ``resource``
  dos tokens (RFC 8707) e o ``resource_server_url``.
- Servidor de autorização: o emissor (``issuer``) é o mesmo ``BASE/api/v1/mcp``.
  O SDK publica ``/authorize``, ``/token``, ``/register`` e ``/revoke`` como
  ``issuer + caminho``, então eles ficam em ``BASE/api/v1/mcp/authorize`` etc.,
  debaixo de ``/api/v1``, que o nginx já manda para a API. Escolhido assim
  para não ocupar caminhos na raiz do domínio (que é do site Next.js).
- Descoberta, que os clientes buscam a partir da raiz do domínio:
  ``/.well-known/oauth-protected-resource/api/v1/mcp`` (RFC 9728, inserção do
  caminho do recurso), ``/.well-known/oauth-authorization-server/api/v1/mcp``
  (RFC 8414, inserção do caminho do emissor) e, para clientes da revisão
  2025-03-26 do MCP, ``/.well-known/oauth-authorization-server`` na raiz. O
  ``docker/nginx.conf`` encaminha esses dois prefixos ``/.well-known/oauth-*``
  à API.

O SDK monta tudo numa app Starlette própria com caminhos relativos à raiz dela
(``/mcp``, ``/authorize``, ``/.well-known/...``). Em vez de montá-la inteira (o
que tomaria ``/`` ou exigiria barra final em ``/api/v1/mcp``), :func:`montar`
registra na app FastAPI só os caminhos públicos acima, cada um encaminhado ao
caminho correspondente da app do SDK. Os middlewares de autenticação do SDK
continuam valendo porque a chamada passa pela app dele.

Ciclo de vida: sub-app montada não roda o próprio ``lifespan``; o ``lifespan``
da API entra em :meth:`PontoMcp.rodando`, que liga o gerenciador de sessões.

Guarda por chamada
------------------
Toda ferramenta é registrada com :func:`ferramenta`, abre uma sessão de banco
com :func:`sessao` e chama :func:`contexto`, que confere limite por minuto,
conexão ativa, elegibilidade (revoga a conexão com ``inelegivel`` se a pessoa
deixou de ser elegível) e as áreas exigidas. As recusas são :class:`RecusaMcp`
(um ``PermissionError``), que :func:`ferramenta` devolve ao cliente como erro
da ferramenta só com a mensagem em português, sem rastro de pilha.

Limite de chamadas: 60 por minuto por conexão, **em memória** do processo.
Vale porque a produção roda um container só com um processo da API; com mais
réplicas ou workers o limite passaria a ser por processo.
"""

import functools
import time
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import date, datetime, time as hora, timedelta, timezone
from typing import Any, AsyncIterator, Awaitable, Callable, Deque, Dict, TypeVar
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, TextContent
from sqlalchemy import func, update
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession
from starlette.routing import Route
from starlette.types import Receive, Scope, Send

from src.db.communities.programados import FUSO
from src.db.mcp import REVOGADO_INELEGIVEL, McpAction, McpConnection
from src.db.users import PublicUser, User
from src.services.mcp.conexoes import pessoa_elegivel
from src.services.mcp.config import (
    ESCOPO_AVISOS,
    ESCOPO_CADERNO,
    ESCOPO_POSTS_MEUS,
    ESCOPO_PUBLICAR,
    CORPO_MAX_BYTES,
    ESCOPOS,
    LIMITE_CHAMADAS_MINUTO,
    url_publica,
    url_recurso_mcp,
)
from src.services.mcp.oauth_provider import DiscipuleiOAuthProvider, _revogar_conexao

CAMINHO_MCP = "/api/v1/mcp"

# Nome de cada área como aparece na tela de conectar.
NOMES_AREAS = {
    ESCOPO_CADERNO: "Ler o Caderno",
    ESCOPO_POSTS_MEUS: "Ler e editar meus posts",
    ESCOPO_PUBLICAR: "Publicar e agendar",
    ESCOPO_AVISOS: "Avisos",
}

MSG_RECONECTAR = "Conexão não encontrada ou desfeita. Conecte o assistente de novo pelo Discipulei."
MSG_INELEGIVEL = (
    "Sua conta não pode mais usar assistentes: é preciso ser adulto, ter o aceite da comunidade em dia "
    "e ser membro. A conexão foi desfeita."
)
MSG_LIMITE = "Muitas chamadas em pouco tempo. Espere um minuto e tente de novo."

_FORMATO = "%Y-%m-%dT%H:%M:%SZ"
_TZ = ZoneInfo(FUSO)
# Emissor só para construir o servidor enquanto o ambiente não diz o endereço
# público; :func:`montar` troca pelas configurações reais antes de servir.
_EMISSOR_DESLIGADO = "https://desligado.invalid"

F = TypeVar("F", bound=Callable[..., Awaitable[Any]])


class RecusaMcp(ToolError, PermissionError):
    """Recusa esperada, com mensagem em português para a pessoa.

    Em ferramenta registrada com :func:`ferramenta`, vira um resultado de erro com
    a mensagem exata. Como também é ``ToolError``, numa ferramenta registrada
    direto no SDK a mensagem ainda chega (com o prefixo em inglês do SDK).
    """


def ferramenta(**opcoes: Any) -> Callable[[F], F]:
    """Registra uma ferramenta no ``mcp_server`` (mesmas opções de ``MCPServer.tool``).

    :class:`RecusaMcp` levantada pela ferramenta chega ao cliente como erro da
    ferramenta só com a mensagem (o SDK, sozinho, antepõe
    ``Error executing tool <nome>:``). Qualquer outra exceção segue o SDK: o
    cliente vê só ``Error executing tool <nome>`` e o rastro fica no servidor.
    """

    def decorar(fn: F) -> F:
        @functools.wraps(fn)
        async def envolvida(*args: Any, **kwargs: Any) -> Any:
            try:
                return await fn(*args, **kwargs)
            except RecusaMcp as exc:
                return CallToolResult(content=[TextContent(type="text", text=str(exc))], is_error=True)

        mcp_server.tool(**opcoes)(envolvida)
        return fn

    return decorar


@dataclass
class ContextoMcp:
    user: PublicUser
    user_id: int
    org_id: int
    connection_id: int
    connection_uuid: str
    escopos: set[str]


def _configuracao_auth() -> AuthSettings:
    recurso = url_recurso_mcp() or _EMISSOR_DESLIGADO
    return AuthSettings(
        issuer_url=recurso,
        resource_server_url=recurso,
        client_registration_options=ClientRegistrationOptions(
            enabled=True, valid_scopes=list(ESCOPOS), default_scopes=[]
        ),
        revocation_options=RevocationOptions(enabled=True),
        validate_token_resource=True,
    )


def _seguranca_transporte() -> TransportSecuritySettings:
    """Proteção contra DNS rebinding: só o host e a origem do endereço público."""
    base = urlparse(url_publica() or "")
    host = (base.hostname or "").lower()
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        # O nginx repassa ``$host`` (sem porta); a porta fica livre para dev/testes.
        allowed_hosts=[host, f"{host}:*"],
        allowed_origins=[f"{base.scheme}://{base.netloc}".lower()],
    )


provedor = DiscipuleiOAuthProvider()

mcp_server: MCPServer = MCPServer(
    "Discipulei",
    instructions=(
        "Ferramentas do Discipulei para a própria pessoa que conectou o assistente. "
        "Cada ferramenta só funciona nas áreas que ela liberou."
    ),
    auth_server_provider=provedor,
    auth=_configuracao_auth(),
    # Não mexer na configuração de log da API.
    log_level=None,
)


def sessao():
    """Sessão de banco das ferramentas: a mesma fábrica do provedor (injetável nos testes)."""
    return provedor._sessao()


# -- guarda por chamada -------------------------------------------------------

_chamadas: Dict[str, Deque[float]] = {}


def limpar_limite_de_chamadas() -> None:
    _chamadas.clear()


def _contar_chamada(connection_uuid: str) -> None:
    agora = time.monotonic()
    janela = _chamadas.setdefault(connection_uuid, deque())
    while janela and agora - janela[0] >= 60:
        janela.popleft()
    if len(janela) >= LIMITE_CHAMADAS_MINUTO:
        raise RecusaMcp(MSG_LIMITE)
    janela.append(agora)


def _texto(momento: datetime) -> str:
    return momento.strftime(_FORMATO)


def recusa_de_area(escopo: str) -> RecusaMcp:
    """Recusa de quem não liberou a área ``escopo`` nesta conexão."""
    area = NOMES_AREAS.get(escopo, escopo)
    return RecusaMcp(f"Esta ação precisa da permissão “{area}”. Desconecte e conecte de novo liberando essa área.")


def exigir_alguma(ctx: "ContextoMcp", *escopos: str) -> None:
    """Exige ao menos uma das áreas; sem nenhuma, recusa pela primeira."""
    if not ctx.escopos & set(escopos):
        raise recusa_de_area(escopos[0])


async def contexto(db: AsyncSession, *escopos_exigidos: str) -> ContextoMcp:
    """Confere a chamada atual e devolve quem está chamando.

    Ordem: limite por minuto (pela conexão do token, antes de tocar no banco) →
    conexão ativa → elegibilidade (revoga a conexão com ``inelegivel`` se a
    pessoa deixou de ser elegível) → áreas exigidas. Atualiza
    ``last_used_at`` no máximo uma vez por minuto. Recusa com :class:`RecusaMcp`.
    """
    acesso = get_access_token()
    if acesso is None or not acesso.subject:
        raise RecusaMcp(MSG_RECONECTAR)
    _contar_chamada(acesso.subject)

    conexao = (
        await db.exec(select(McpConnection).where(McpConnection.connection_uuid == acesso.subject))
    ).first()
    if conexao is None or conexao.revoked_at is not None:
        raise RecusaMcp(MSG_RECONECTAR)

    if not await pessoa_elegivel(db, conexao.org_id, conexao.user_id):
        await _revogar_conexao(db, conexao.id, REVOGADO_INELEGIVEL)
        raise RecusaMcp(MSG_INELEGIVEL)

    escopos = set(acesso.scopes) & set(conexao.scopes or [])
    for escopo in escopos_exigidos:
        if escopo not in escopos:
            raise recusa_de_area(escopo)

    usuario = (await db.exec(select(User).where(User.id == conexao.user_id))).first()
    if usuario is None:
        raise RecusaMcp(MSG_RECONECTAR)

    agora = datetime.now(timezone.utc)
    if conexao.last_used_at is None or conexao.last_used_at <= _texto(agora - timedelta(minutes=1)):
        await db.execute(
            update(McpConnection).where(McpConnection.id == conexao.id).values(last_used_at=_texto(agora))
        )
        await db.commit()

    return ContextoMcp(
        user=PublicUser(**usuario.model_dump()),
        user_id=conexao.user_id,
        org_id=conexao.org_id,
        connection_id=conexao.id,
        connection_uuid=conexao.connection_uuid,
        escopos=escopos,
    )


# -- registro de ações --------------------------------------------------------


async def registrar_acao(db: AsyncSession, ctx: ContextoMcp, action: str, target_uuid: str) -> None:
    db.add(
        McpAction(
            connection_id=ctx.connection_id,
            user_id=ctx.user_id,
            org_id=ctx.org_id,
            action=action,
            target_uuid=target_uuid,
            created_at=_texto(datetime.now(timezone.utc)),
        )
    )
    await db.commit()


async def acoes_no_dia(db: AsyncSession, user_id: int, actions: tuple[str, ...], dia: date) -> int:
    """Ações da pessoa (via MCP) no dia civil de Brasília ``dia``."""
    inicio = datetime.combine(dia, hora.min, tzinfo=_TZ).astimezone(timezone.utc)
    fim = datetime.combine(dia + timedelta(days=1), hora.min, tzinfo=_TZ).astimezone(timezone.utc)
    total = (
        await db.execute(
            select(func.count())
            .select_from(McpAction)
            .where(
                McpAction.user_id == user_id,
                McpAction.action.in_(list(actions)),  # type: ignore[attr-defined]
                McpAction.created_at >= _texto(inicio),
                McpAction.created_at < _texto(fim),
            )
        )
    ).scalar_one()
    return int(total)


# -- ferramentas --------------------------------------------------------------


@ferramenta(
    description="Mostra o nome da conta conectada e as áreas que a pessoa liberou para este assistente."
)
async def quem_sou() -> dict[str, Any]:
    async with sessao() as db:
        ctx = await contexto(db)
    nome = f"{ctx.user.first_name or ''} {ctx.user.last_name or ''}".strip() or ctx.user.username
    return {"nome": nome, "areas": [NOMES_AREAS[e] for e in ESCOPOS if e in ctx.escopos]}


# -- montagem na API ----------------------------------------------------------


class PontoMcp:
    """A app Starlette do SDK e o gerenciador de sessões dela.

    O gerenciador só pode rodar uma vez; se o ``lifespan`` da API rodar de novo
    (testes), a app do SDK é construída outra vez.
    """

    def __init__(self, servidor: MCPServer):
        self._servidor = servidor
        self._construir()

    def _construir(self) -> None:
        self._servidor.settings.auth = _configuracao_auth()
        self.app = self._servidor.streamable_http_app(
            streamable_http_path="/mcp",
            transport_security=_seguranca_transporte(),
            max_request_body_size=CORPO_MAX_BYTES,
        )
        self._gerente = self._servidor.session_manager
        self._usado = False

    @asynccontextmanager
    async def rodando(self) -> AsyncIterator[None]:
        if self._usado:
            self._construir()
        self._usado = True
        async with self._gerente.run():
            yield


class _Encaminhar:
    """Repassa a requisição à app do SDK com o caminho que ela conhece."""

    def __init__(self, ponto: PontoMcp, caminho: str):
        self._ponto = ponto
        self._caminho = caminho

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        filho = dict(scope, path=self._caminho, raw_path=self._caminho.encode(), root_path="")
        await self._ponto.app(filho, receive, send)


def montar(app: FastAPI) -> PontoMcp:
    """Registra os caminhos públicos do MCP na app e guarda o ponto em ``app.state.mcp``."""
    ponto = PontoMcp(mcp_server)
    caminho_recurso = urlparse(url_recurso_mcp() or "").path  # "/api/v1/mcp"
    rotas = {
        CAMINHO_MCP: "/mcp",
        f"{CAMINHO_MCP}/authorize": "/authorize",
        f"{CAMINHO_MCP}/token": "/token",
        f"{CAMINHO_MCP}/register": "/register",
        f"{CAMINHO_MCP}/revoke": "/revoke",
        f"/.well-known/oauth-authorization-server{caminho_recurso}": "/.well-known/oauth-authorization-server",
        "/.well-known/oauth-authorization-server": "/.well-known/oauth-authorization-server",
        f"/.well-known/oauth-protected-resource{caminho_recurso}": (
            f"/.well-known/oauth-protected-resource{caminho_recurso}"
        ),
    }
    # Na frente das rotas da API, para nenhuma rota genérica sombrear estas.
    for publico, interno in reversed(list(rotas.items())):
        app.router.routes.insert(0, Route(publico, endpoint=_Encaminhar(ponto, interno), include_in_schema=False))
    app.state.mcp = ponto
    return ponto
