"""Situação legal e aceite de termos — /api/v1/legal.

    GET  /legal/status    situação da própria conta (ok | pending | blocked_age)
    PUT  /legal/me/birth-day   grava o dia de nascimento de quem já tem mês e ano
    POST /legal/accept    registra o aceite dos termos e da privacidade
    GET|POST|DELETE /legal/deletion-request   pedido de exclusão da própria conta
    GET  /legal/admin/deletion-requests       fila de pedidos (admin da organização)
    POST /legal/admin/deletion-requests/{request_uuid}/conclude   exclusão completa (irreversível)

Só sessão: tokens de API e visitantes são recusados.
"""

from typing import Literal, Optional

from fastapi import APIRouter, Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.legal import (
    AdminDeletionRequestRead,
    BirthDayUpdate,
    ConcludeDeletion,
    DeletionRequestRead,
    LegalStatusRead,
    TermsAccept,
)
from src.security.api_token_utils import get_authenticated_non_api_token_user
from src.services.legal import aceite, exclusao, pedidos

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


@router.put("/me/birth-day", response_model=LegalStatusRead, summary="Set my birth day")
async def api_set_birth_day(
    data: BirthDayUpdate,
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await aceite.set_birth_day(db, current_user.id, data.birth_day)


@router.get("/deletion-request", response_model=Optional[DeletionRequestRead], summary="My latest deletion request")
async def api_get_deletion_request(
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await pedidos.get_my_deletion_request(db, current_user.id)


@router.post("/deletion-request", response_model=DeletionRequestRead, summary="Request account deletion")
async def api_request_deletion(
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await pedidos.request_deletion(db, current_user.id)


@router.delete("/deletion-request", response_model=DeletionRequestRead, summary="Cancel pending deletion request")
async def api_cancel_deletion(
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await pedidos.cancel_deletion(db, current_user.id)


@router.get(
    "/admin/deletion-requests",
    response_model=list[AdminDeletionRequestRead],
    summary="Deletion requests of an organization (admin)",
)
async def api_list_deletion_requests(
    org_id: int,
    status: Literal["pending", "done", "canceled"] = "pending",
    page: int = 1,
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await pedidos.list_deletion_requests(db, current_user.id, org_id, status, page)


@router.post(
    "/admin/deletion-requests/{request_uuid}/conclude",
    response_model=DeletionRequestRead,
    summary="Conclude a deletion request: full, irreversible account deletion (admin)",
)
async def api_conclude_deletion(
    request_uuid: str,
    data: ConcludeDeletion,
    current_user=Depends(get_authenticated_non_api_token_user),
    db: AsyncSession = Depends(get_db_session),
):
    return await exclusao.conclude_deletion(db, current_user.id, request_uuid, data.confirmation)
