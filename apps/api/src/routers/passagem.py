"""Passagem do dia — /api/v1/passagem.

    GET /passagem/hoje?org_id=   post de hoje da org (204 quando não há)
"""

from fastapi import APIRouter, Depends, Query, Response
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.security.auth import get_current_user
from src.services.passagem import hoje as svc

router = APIRouter()


@router.get(
    "/hoje",
    response_model=svc.PassagemHojeRead,
    summary="Today's passage post",
    responses={204: {"description": "No passage card today"}},
)
async def api_passagem_hoje(
    org_id: int = Query(...),
    current_user=Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    passagem = await svc.obter_passagem_hoje(db, current_user, org_id)
    return passagem if passagem else Response(status_code=204)
