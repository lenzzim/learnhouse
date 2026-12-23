"""Situação legal e aceite de termos — /api/v1/legal.

    GET  /legal/status    situação da própria conta (ok | pending | blocked_age)
    POST /legal/accept    registra o aceite dos termos e da privacidade

Só sessão: tokens de API e visitantes são recusados.
"""

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.legal import LegalStatusRead, TermsAccept
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.legal import aceite

router = APIRouter()


@router.get("/status", response_model=LegalStatusRead, summary="My legal status")
async def api_legal_status(
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await aceite.get_legal_status(db, current_user.id)


@router.post("/accept", response_model=LegalStatusRead, summary="Accept terms and privacy policy")
async def api_legal_accept(
    data: TermsAccept,
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await aceite.accept_terms(db, current_user.id, data)
