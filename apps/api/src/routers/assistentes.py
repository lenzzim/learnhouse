"""Assistentes conectados (N58, parte 2): consentimento e lista da pessoa.

``estado_router`` (``GET /assistentes/estado``) fica sempre montado e só diz se a
função está ligada; ``router`` (o resto) só é montado quando :func:`mcp_ligado`.
"""

from typing import List

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.users import PublicUser
from src.security.auth import get_current_user
from src.services.mcp import conexoes
from src.services.mcp.conexoes import AprovarBody, ConexaoRead, PedidoRead, RedirectRead
from src.services.mcp.config import mcp_ligado

router = APIRouter()
estado_router = APIRouter()


@estado_router.get("/estado", summary="Whether connected assistants are enabled")
async def api_estado() -> dict[str, bool]:
    return {"ligado": mcp_ligado()}


@router.get("/pedidos/{request_uuid}", response_model=PedidoRead, summary="Read a pending assistant request")
async def api_ler_pedido(
    request_uuid: str,
    org_id: int,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> PedidoRead:
    return await conexoes.ler_pedido(db_session, current_user, request_uuid, org_id)


@router.post("/pedidos/{request_uuid}/aprovar", response_model=RedirectRead, summary="Approve an assistant request")
async def api_aprovar(
    request_uuid: str,
    data: AprovarBody,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> RedirectRead:
    return await conexoes.aprovar(db_session, current_user, request_uuid, data)


@router.post("/pedidos/{request_uuid}/recusar", response_model=RedirectRead, summary="Decline an assistant request")
async def api_recusar(
    request_uuid: str,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> RedirectRead:
    return await conexoes.recusar(db_session, current_user, request_uuid)


@router.get("", response_model=List[ConexaoRead], summary="List my connected assistants")
async def api_listar(
    org_id: int,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> List[ConexaoRead]:
    return await conexoes.listar(db_session, current_user, org_id)


@router.post("/{connection_uuid}/desconectar", response_model=ConexaoRead, summary="Disconnect an assistant")
async def api_desconectar(
    connection_uuid: str,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> ConexaoRead:
    return await conexoes.desconectar(db_session, current_user, connection_uuid)
