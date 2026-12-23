"""Consentimento e conexões do MCP (N58, parte 2, Task 3).

A tela do site (sessão normal) aprova ou recusa o pedido de autorização que o
provedor OAuth gravou, e a pessoa vê e desfaz as conexões dela. Nada aqui
fala com o assistente: a resposta é só o endereço de retorno que o site abre.
"""

import secrets
from datetime import datetime, timezone
from typing import List, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import update
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.mcp import REVOGADO_USUARIO, McpAuthRequest, McpClient, McpConnection
from src.db.users import APITokenUser
from src.services.communities.consentimento import consented_user_ids
from src.services.communities.publicacao import eh_lider_do_espaco
from src.services.mcp.config import ESCOPO_AVISOS, ESCOPOS, TEXTO_CONECTAR_E_RASCUNHO, redirect_uri_permitido
from src.services.mcp.oauth_provider import _revogar_conexao, emitir_codigo

NOME_MAX = 120
_FORMATO = "%Y-%m-%dT%H:%M:%SZ"
# Limite da checagem "é líder de algum espaço" (a regra hoje é da org inteira).
_ESPACOS_CHECADOS = 20


class PedidoRead(BaseModel):
    client_name: str
    redirect_host: str
    elegivel: bool
    lider: bool
    escopos_oferecidos: List[str]
    texto_e_rascunho: bool


class AprovarBody(BaseModel):
    org_id: int
    escopos: List[str]


class RedirectRead(BaseModel):
    redirect_url: str


class ConexaoRead(BaseModel):
    connection_uuid: str
    client_name: str
    escopos: List[str]
    created_at: str
    last_used_at: Optional[str] = None
    ativa: bool
    revoked_reason: Optional[str] = None


def _agora() -> str:
    return datetime.now(timezone.utc).strftime(_FORMATO)


def _pessoa(current_user) -> int:
    """Só pessoas logadas na sessão do site; token de API não conecta assistente."""
    if isinstance(current_user, APITokenUser):
        raise HTTPException(status_code=401, detail="Entre na sua conta para continuar.")
    uid = int(getattr(current_user, "id", 0) or 0)
    if not uid:
        raise HTTPException(status_code=401, detail="Entre na sua conta para continuar.")
    return uid


async def pessoa_elegivel(db: AsyncSession, org_id: int, user_id: int) -> bool:
    """Adulta, com aceite vigente e membro da org."""
    return user_id in await consented_user_ids(db, org_id, [user_id])


async def lider_de_algum_espaco(db: AsyncSession, org_id: int, user_id: int) -> bool:
    """Líder (admin da org ou mantenedor) de algum espaço da org; consulta limitada."""
    espacos = (
        await db.execute(
            select(Community).where(Community.org_id == org_id).order_by(Community.id).limit(_ESPACOS_CHECADOS)
        )
    ).scalars().all()
    for espaco in espacos:
        if await eh_lider_do_espaco(db, user_id, espaco):
            return True
    return False


def _escopos_oferecidos(lider: bool) -> List[str]:
    return [e for e in ESCOPOS if lider or e != ESCOPO_AVISOS]


async def _pedido_valido(db: AsyncSession, request_uuid: str) -> McpAuthRequest:
    pedido = (
        await db.exec(select(McpAuthRequest).where(McpAuthRequest.request_uuid == request_uuid))
    ).first()
    if pedido is None or pedido.used_at is not None or pedido.expires_at <= _agora() or not redirect_uri_permitido(
        (pedido.params or {}).get("redirect_uri", "")
    ):
        raise HTTPException(status_code=404, detail="Pedido não encontrado ou vencido. Volte ao assistente e tente de novo.")
    return pedido


async def _nome_do_cliente(db: AsyncSession, client_id: str) -> str:
    cliente = (await db.exec(select(McpClient).where(McpClient.client_id == client_id))).first()
    info = (cliente.client_info if cliente else None) or {}
    nome = info.get("client_name") if isinstance(info, dict) else None
    # Nome informado pelo cliente: devolvido como veio (a web escapa), só limitado.
    return (str(nome).strip() if nome else "Assistente")[:NOME_MAX] or "Assistente"


def _host(redirect_uri: str) -> str:
    return (urlparse(redirect_uri).hostname or "")[:255]


def _redirecionar(redirect_uri: str, extras: dict, state: Optional[str]) -> str:
    if not redirect_uri_permitido(redirect_uri):
        raise HTTPException(status_code=400, detail="Endereço de retorno não permitido.")
    partes = urlparse(redirect_uri)
    consulta = parse_qsl(partes.query, keep_blank_values=True) + list(extras.items())
    if state:
        consulta.append(("state", state))
    return urlunparse(partes._replace(query=urlencode(consulta)))


async def ler_pedido(db: AsyncSession, current_user, request_uuid: str, org_id: int) -> PedidoRead:
    uid = _pessoa(current_user)
    pedido = await _pedido_valido(db, request_uuid)
    elegivel = await pessoa_elegivel(db, org_id, uid)
    lider = elegivel and await lider_de_algum_espaco(db, org_id, uid)
    return PedidoRead(
        client_name=await _nome_do_cliente(db, pedido.client_id),
        redirect_host=_host((pedido.params or {}).get("redirect_uri", "")),
        elegivel=elegivel,
        lider=lider,
        escopos_oferecidos=_escopos_oferecidos(lider),
        texto_e_rascunho=TEXTO_CONECTAR_E_RASCUNHO,
    )


async def aprovar(db: AsyncSession, current_user, request_uuid: str, body: AprovarBody) -> RedirectRead:
    uid = _pessoa(current_user)
    pedido = await _pedido_valido(db, request_uuid)
    if not await pessoa_elegivel(db, body.org_id, uid):
        raise HTTPException(
            status_code=403,
            detail="Para conectar um assistente é preciso ser adulto, ter aceitado o termo da comunidade e ser membro.",
        )
    lider = await lider_de_algum_espaco(db, body.org_id, uid)
    oferecidos = _escopos_oferecidos(lider)
    escopos = list(dict.fromkeys(body.escopos))
    if not escopos or any(e not in oferecidos for e in escopos):
        raise HTTPException(status_code=422, detail="Escolha ao menos uma permissão da lista oferecida.")

    # Uso único: só uma aprovação concorrente ganha o pedido.
    res = await db.execute(
        update(McpAuthRequest)
        .where(McpAuthRequest.id == pedido.id, McpAuthRequest.used_at.is_(None))
        .values(used_at=_agora())
    )
    if (res.rowcount or 0) != 1:
        await db.rollback()
        raise HTTPException(status_code=404, detail="Pedido não encontrado ou vencido. Volte ao assistente e tente de novo.")

    params = pedido.params or {}
    conexao = McpConnection(
        connection_uuid=f"mcpconn_{secrets.token_urlsafe(16)}",
        user_id=uid,
        org_id=body.org_id,
        client_id=pedido.client_id,
        client_name=await _nome_do_cliente(db, pedido.client_id),
        redirect_host=_host(params.get("redirect_uri", "")),
        scopes=escopos,
        created_at=_agora(),
    )
    db.add(conexao)
    await db.flush()
    codigo = await emitir_codigo(db, conexao, pedido)  # confirma tudo junto
    return RedirectRead(redirect_url=_redirecionar(params["redirect_uri"], {"code": codigo}, params.get("state")))


async def recusar(db: AsyncSession, current_user, request_uuid: str) -> RedirectRead:
    _pessoa(current_user)
    pedido = await _pedido_valido(db, request_uuid)
    res = await db.execute(
        update(McpAuthRequest)
        .where(McpAuthRequest.id == pedido.id, McpAuthRequest.used_at.is_(None))
        .values(used_at=_agora())
    )
    await db.commit()
    if (res.rowcount or 0) != 1:
        raise HTTPException(status_code=404, detail="Pedido não encontrado ou vencido. Volte ao assistente e tente de novo.")
    params = pedido.params or {}
    return RedirectRead(
        redirect_url=_redirecionar(params["redirect_uri"], {"error": "access_denied"}, params.get("state"))
    )


def _ler(c: McpConnection) -> ConexaoRead:
    return ConexaoRead(
        connection_uuid=c.connection_uuid,
        client_name=c.client_name,
        escopos=list(c.scopes or []),
        created_at=c.created_at,
        last_used_at=c.last_used_at,
        ativa=c.revoked_at is None,
        revoked_reason=c.revoked_reason,
    )


async def listar(db: AsyncSession, current_user, org_id: int) -> List[ConexaoRead]:
    uid = _pessoa(current_user)
    linhas = (
        await db.exec(
            select(McpConnection)
            .where(McpConnection.user_id == uid, McpConnection.org_id == org_id)
            .order_by(McpConnection.id.desc())
            .limit(100)
        )
    ).all()
    return [_ler(c) for c in linhas]


async def desconectar(db: AsyncSession, current_user, connection_uuid: str) -> ConexaoRead:
    uid = _pessoa(current_user)
    conexao = (
        await db.exec(
            select(McpConnection).where(McpConnection.connection_uuid == connection_uuid, McpConnection.user_id == uid)
        )
    ).first()
    if conexao is None:
        raise HTTPException(status_code=404, detail="Conexão não encontrada.")
    await _revogar_conexao(db, conexao.id, REVOGADO_USUARIO)
    await db.refresh(conexao)
    return _ler(conexao)
