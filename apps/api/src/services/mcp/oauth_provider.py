"""Provedor OAuth do MCP do Discipulei (N58, parte 2).

Implementa ``OAuthAuthorizationServerProvider`` do SDK ``mcp``. O SDK cuida de
PKCE (compara o ``code_challenge`` guardado no código com o verificador), do
vencimento (``expires_at`` em segundos desde a época) e do formato HTTP; aqui
ficam só o armazenamento e as regras.

Fluxo:
1. ``authorize`` grava um ``mcp_auth_request`` (10 min) e devolve o endereço da
   tela de conectar do site. Nada de pessoa é decidido aqui.
2. A tela (Task 3) cria a ``mcp_connection`` quando a pessoa aprova e chama
   :func:`emitir_codigo`, que devolve o código em claro uma única vez.
3. ``exchange_authorization_code`` troca o código (uso único, 5 min) por um
   token de acesso (1 h) e um de renovação (30 dias).
4. A renovação gira a cada uso. Apresentar uma renovação já revogada derruba a
   conexão inteira (``revoked_reason = "reuso_renovacao"``).

Identificação da pessoa: o ``AccessToken`` do SDK tem ``subject``; o
``connection_uuid`` vai nele (``client_id`` continua sendo o do cliente OAuth).
Quem precisa da conexão (Task 4) lê ``access_token.subject``.

Segredos (código, acesso, renovação) têm 256 bits (``secrets.token_urlsafe(32)``)
e são guardados só como SHA-256; nunca vão para log.
"""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    OAuthAuthorizationServerProvider,
    RefreshToken,
    RegistrationError,
    TokenError,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from sqlalchemy import update
from sqlmodel import select

from src.db.mcp import (
    REVOGADO_REUSO,
    REVOGADO_USUARIO,
    TOKEN_ACESSO,
    TOKEN_RENOVACAO,
    McpAuthCode,
    McpAuthRequest,
    McpClient,
    McpConnection,
    McpToken,
)
from src.services.mcp.config import (
    ACESSO_TTL,
    CODIGO_TTL,
    ESCOPOS,
    PEDIDO_TTL,
    RENOVACAO_TTL,
    hash_token,
    redirect_uri_permitido,
    url_publica,
    url_recurso_mcp,
)

_FORMATO = "%Y-%m-%dT%H:%M:%SZ"


def _agora() -> datetime:
    return datetime.now(timezone.utc)


def _texto(momento: datetime) -> str:
    return momento.strftime(_FORMATO)


def _epoch(texto: str) -> int:
    return int(datetime.strptime(texto, _FORMATO).replace(tzinfo=timezone.utc).timestamp())


def _segredo() -> str:
    return secrets.token_urlsafe(32)


async def emitir_codigo(db, conexao: McpConnection, pedido: McpAuthRequest) -> str:
    """Cria o código de autorização da conexão aprovada e o devolve em claro.

    Chamado pela tela de conectar depois que a pessoa aprovou. O código vale
    5 minutos, é de uso único e só o hash fica no banco. Os escopos são os que
    a pessoa marcou (``conexao.scopes``); o resto vem do pedido original.
    """
    params = pedido.params or {}
    codigo = _segredo()
    db.add(
        McpAuthCode(
            code_hash=hash_token(codigo),
            connection_id=conexao.id,
            client_id=pedido.client_id,
            redirect_uri=params["redirect_uri"],
            redirect_uri_provided_explicitly=bool(params.get("redirect_uri_provided_explicitly", True)),
            code_challenge=params["code_challenge"],
            scopes=list(conexao.scopes or []),
            resource=params.get("resource"),
            expires_at=_texto(_agora() + timedelta(seconds=CODIGO_TTL)),
        )
    )
    await db.commit()
    return codigo


async def _revogar_conexao(db, conexao_id: int, motivo: str) -> None:
    """Revoga a conexão e todos os tokens dela (idempotente)."""
    agora = _texto(_agora())
    await db.execute(
        update(McpConnection)
        .where(McpConnection.id == conexao_id, McpConnection.revoked_at.is_(None))
        .values(revoked_at=agora, revoked_reason=motivo)
    )
    await db.execute(
        update(McpToken)
        .where(McpToken.connection_id == conexao_id, McpToken.revoked_at.is_(None))
        .values(revoked_at=agora)
    )
    await db.commit()


async def _emitir_tokens(db, conexao: McpConnection, client_id: str, scopes: list[str], resource: Optional[str]) -> OAuthToken:
    agora = _agora()
    acesso, renovacao = _segredo(), _segredo()
    for token, tipo, ttl in (
        (acesso, TOKEN_ACESSO, ACESSO_TTL),
        (renovacao, TOKEN_RENOVACAO, RENOVACAO_TTL),
    ):
        db.add(
            McpToken(
                token_hash=hash_token(token),
                kind=tipo,
                connection_id=conexao.id,
                client_id=client_id,
                scopes=list(scopes),
                # O SDK recusa token sem recurso quando valida o recurso.
                resource=resource or url_recurso_mcp(),
                expires_at=_texto(agora + timedelta(seconds=ttl)),
            )
        )
    await db.commit()
    return OAuthToken(
        access_token=acesso,
        expires_in=ACESSO_TTL,
        scope=" ".join(scopes),
        refresh_token=renovacao,
    )


class DiscipuleiOAuthProvider(
    OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken]
):
    """Provedor OAuth com sessão de banco por chamada.

    ``session_factory`` é injetável (testes); por padrão usa a fábrica de
    sessões assíncronas da aplicação.
    """

    def __init__(self, session_factory=None):
        self._session_factory = session_factory

    def _sessao(self):
        if self._session_factory is None:
            from src.core.events.database import _async_session_factory

            self._session_factory = _async_session_factory
        return self._session_factory()

    # -- clientes (cadastro dinâmico) ------------------------------------

    async def get_client(self, client_id: str) -> Optional[OAuthClientInformationFull]:
        async with self._sessao() as db:
            row = (await db.exec(select(McpClient).where(McpClient.client_id == client_id))).first()
        if row is None:
            return None
        return OAuthClientInformationFull.model_validate(row.client_info)

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        if not client_info.client_id:
            raise ValueError("client_id ausente")
        for uri in client_info.redirect_uris or []:
            if not redirect_uri_permitido(str(uri)):
                raise RegistrationError(error="invalid_redirect_uri", error_description="Endereço de retorno não permitido.")
        if not client_info.scope:
            # Sem ``scope`` o SDK não deixaria o cliente pedir nenhum escopo.
            client_info.scope = " ".join(ESCOPOS)
        dados: Any = client_info.model_dump(mode="json")
        async with self._sessao() as db:
            row = (await db.exec(select(McpClient).where(McpClient.client_id == client_info.client_id))).first()
            if row is None:
                db.add(McpClient(client_id=client_info.client_id, client_info=dados, created_at=_texto(_agora())))
            else:
                row.client_info = dados
                db.add(row)
            await db.commit()

    # -- autorização -----------------------------------------------------

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        if not redirect_uri_permitido(str(params.redirect_uri)):
            raise AuthorizeError(error="invalid_request", error_description="Endereço de retorno não permitido.")
        base = url_publica()
        if not base:
            raise AuthorizeError(error="server_error", error_description="Assistentes desligados neste servidor.")
        pedido_uuid = _segredo()
        async with self._sessao() as db:
            db.add(
                McpAuthRequest(
                    request_uuid=pedido_uuid,
                    client_id=client.client_id,
                    params={
                        "redirect_uri": str(params.redirect_uri),
                        "redirect_uri_provided_explicitly": params.redirect_uri_provided_explicitly,
                        "state": params.state,
                        "code_challenge": params.code_challenge,
                        # Sem escopos pedidos, a tela oferece todos.
                        "scopes": list(params.scopes) if params.scopes else list(ESCOPOS),
                        "resource": params.resource or url_recurso_mcp(),
                    },
                    expires_at=_texto(_agora() + timedelta(seconds=PEDIDO_TTL)),
                )
            )
            await db.commit()
        return f"{base}/assistentes/conectar?pedido={pedido_uuid}"

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> Optional[AuthorizationCode]:
        async with self._sessao() as db:
            row = (
                await db.exec(select(McpAuthCode).where(McpAuthCode.code_hash == hash_token(authorization_code)))
            ).first()
            if row is None or row.client_id != client.client_id or row.used_at is not None:
                return None
            if row.expires_at <= _texto(_agora()):
                return None
            conexao = (await db.exec(select(McpConnection).where(McpConnection.id == row.connection_id))).first()
            if conexao is None or conexao.revoked_at is not None:
                return None
        return AuthorizationCode(
            code=authorization_code,
            scopes=list(row.scopes),
            expires_at=float(_epoch(row.expires_at)),
            client_id=row.client_id,
            code_challenge=row.code_challenge,
            redirect_uri=row.redirect_uri,
            redirect_uri_provided_explicitly=row.redirect_uri_provided_explicitly,
            resource=row.resource or url_recurso_mcp(),
            subject=conexao.connection_uuid,
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        async with self._sessao() as db:
            # Marca o uso de forma atômica: só uma troca ganha.
            res = await db.execute(
                update(McpAuthCode)
                .where(
                    McpAuthCode.code_hash == hash_token(authorization_code.code),
                    McpAuthCode.used_at.is_(None),
                )
                .values(used_at=_texto(_agora()))
            )
            await db.commit()
            if (res.rowcount or 0) != 1:
                raise TokenError(error="invalid_grant", error_description="Código já usado ou inexistente.")
            row = (
                await db.exec(select(McpAuthCode).where(McpAuthCode.code_hash == hash_token(authorization_code.code)))
            ).one()
            conexao = (await db.exec(select(McpConnection).where(McpConnection.id == row.connection_id))).first()
            if conexao is None or conexao.revoked_at is not None:
                raise TokenError(error="invalid_grant", error_description="Conexão desfeita.")
            return await _emitir_tokens(db, conexao, row.client_id, list(row.scopes), row.resource)

    # -- renovação -------------------------------------------------------

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> Optional[RefreshToken]:
        async with self._sessao() as db:
            row = (
                await db.exec(
                    select(McpToken).where(
                        McpToken.token_hash == hash_token(refresh_token),
                        McpToken.kind == TOKEN_RENOVACAO,
                    )
                )
            ).first()
            if row is None or row.client_id != client.client_id:
                return None
            conexao = (await db.exec(select(McpConnection).where(McpConnection.id == row.connection_id))).first()
            if conexao is None:
                return None
            if row.revoked_at is not None:
                # Reuso de renovação já trocada/revogada: derruba a conexão inteira.
                await _revogar_conexao(db, conexao.id, REVOGADO_REUSO)
                return None
            if conexao.revoked_at is not None:
                return None
        return RefreshToken(
            token=refresh_token,
            client_id=row.client_id,
            # Já limitado à conexão: o SDK recusa pedido mais largo antes de chegar à troca.
            scopes=[s for s in row.scopes if s in (conexao.scopes or [])],
            expires_at=_epoch(row.expires_at),
            resource=row.resource or url_recurso_mcp(),
            subject=conexao.connection_uuid,
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        async with self._sessao() as db:
            row = (
                await db.exec(select(McpToken).where(McpToken.token_hash == hash_token(refresh_token.token)))
            ).first()
            if row is None:
                raise TokenError(error="invalid_grant", error_description="Renovação inexistente.")
            conexao = (await db.exec(select(McpConnection).where(McpConnection.id == row.connection_id))).first()
            if conexao is None or conexao.revoked_at is not None:
                raise TokenError(error="invalid_grant", error_description="Conexão desfeita.")
            # Valida o escopo antes de consumir a renovação: erro de pedido não queima o token.
            permitidos = set(row.scopes) & set(conexao.scopes or [])
            pedidos = list(scopes) if scopes else [x for x in row.scopes if x in permitidos]
            if any(x not in permitidos for x in pedidos):
                raise TokenError(error="invalid_scope", error_description="Escopo fora do que foi autorizado.")
            # Revogação atômica: uma segunda troca concorrente cai no reuso.
            res = await db.execute(
                update(McpToken)
                .where(McpToken.id == row.id, McpToken.revoked_at.is_(None))
                .values(revoked_at=_texto(_agora()))
            )
            await db.commit()
            if (res.rowcount or 0) != 1:
                await _revogar_conexao(db, row.connection_id, REVOGADO_REUSO)
                raise TokenError(error="invalid_grant", error_description="Renovação já usada.")
            return await _emitir_tokens(db, conexao, row.client_id, pedidos, row.resource)

    # -- acesso ----------------------------------------------------------

    async def load_access_token(self, token: str) -> Optional[AccessToken]:
        async with self._sessao() as db:
            row = (
                await db.exec(
                    select(McpToken).where(
                        McpToken.token_hash == hash_token(token),
                        McpToken.kind == TOKEN_ACESSO,
                    )
                )
            ).first()
            if row is None or row.revoked_at is not None or row.expires_at <= _texto(_agora()):
                return None
            conexao = (await db.exec(select(McpConnection).where(McpConnection.id == row.connection_id))).first()
            if conexao is None or conexao.revoked_at is not None:
                return None
        return AccessToken(
            token=token,
            client_id=row.client_id,
            scopes=[s for s in row.scopes if s in (conexao.scopes or [])],
            expires_at=_epoch(row.expires_at),
            resource=row.resource,
            subject=conexao.connection_uuid,
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        """Revoga o token e, como o SDK recomenda, o par: desfaz a conexão.

        Os tokens não guardam o par, então revogar qualquer um encerra a conexão
        (motivo ``usuario``) e todos os tokens dela. Token inexistente: nada.
        """
        async with self._sessao() as db:
            row = (await db.exec(select(McpToken).where(McpToken.token_hash == hash_token(token.token)))).first()
            if row is None:
                return
            await _revogar_conexao(db, row.connection_id, REVOGADO_USUARIO)
