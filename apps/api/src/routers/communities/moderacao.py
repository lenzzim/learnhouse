"""Rotas de denunciar, bloquear e moderar (requisito das lojas para conteúdo
gerado por usuário). Montadas em ``/social``, como o resto do social.

Toda rota exige sessão de pessoa e checa org, leitura e papel no service
(``src/services/communities/moderacao.py`` e ``bloqueios.py``), menos
``/moderacao/contato``: o contato publicado da moderação é público.
Nenhuma resposta traz e-mail de membro nem quem denunciou.
"""

from typing import List

from fastapi import APIRouter, Depends, Query, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.communities.moderacao import (
    CASE_OPEN,
    BlockedPersonRead,
    BlockState,
    ModerationActionCreate,
    ModerationCaseList,
    ModerationCaseRead,
    ModerationContactRead,
    ModerationSettingsRead,
    ModerationSettingsUpdate,
    PersonActionCreate,
    ReportCreate,
    ReportReceived,
)
from src.db.users import PublicUser
from src.security.auth import get_current_user
from src.services.communities import bloqueios, moderacao

router = APIRouter()


@router.post("/denuncias", response_model=ReportReceived, summary="Denunciar post, comentário ou perfil")
async def api_report(
    request: Request,
    data: ReportCreate,
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await moderacao.create_report(request, db_session, current_user, org_id, data)


@router.get("/bloqueios", response_model=List[BlockedPersonRead], summary="Pessoas que eu bloqueei")
async def api_list_blocked(
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await bloqueios.list_blocked(db_session, current_user, org_id)


@router.post("/bloqueios/{user_uuid}", response_model=BlockState, summary="Bloquear uma pessoa (silencioso)")
async def api_block(
    user_uuid: str,
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await bloqueios.block_person(db_session, current_user, org_id, user_uuid)


@router.delete("/bloqueios/{user_uuid}", response_model=BlockState, summary="Desbloquear uma pessoa")
async def api_unblock(
    user_uuid: str,
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await bloqueios.unblock_person(db_session, current_user, org_id, user_uuid)


@router.get("/moderacao/fila", response_model=ModerationCaseList, summary="Fila de moderação (admins e Equipe)")
async def api_queue(
    request: Request,
    org_id: int = Query(...),
    status: str = Query(default=CASE_OPEN, max_length=12),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await moderacao.list_cases(request, db_session, current_user, org_id, status, page, limit)


@router.get("/moderacao/pendentes", summary="Quantos casos abertos na fila (admins e Equipe)")
async def api_queue_count(
    request: Request,
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> dict:
    return {"count": await moderacao.open_count(request, db_session, current_user, org_id)}


@router.post(
    "/moderacao/casos/{case_uuid}", response_model=ModerationCaseRead,
    summary="Ocultar, descartar ou reexibir (admins e moderadores)",
)
async def api_case_action(
    request: Request,
    case_uuid: str,
    data: ModerationActionCreate,
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await moderacao.act_on_case(request, db_session, current_user, org_id, case_uuid, data.action)


@router.post(
    "/moderacao/casos/{case_uuid}/pessoa", response_model=ModerationCaseRead,
    summary="Avisar a pessoa ou removê-la da comunidade (admins e moderadores)",
)
async def api_person_action(
    request: Request,
    case_uuid: str,
    data: PersonActionCreate,
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await moderacao.act_on_person(request, db_session, current_user, org_id, case_uuid, data.action)


@router.get("/moderacao/config", response_model=ModerationSettingsRead, summary="Configuração da moderação (admin)")
async def api_get_moderation_settings(
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await moderacao.get_settings(db_session, current_user, org_id)


@router.put("/moderacao/config", response_model=ModerationSettingsRead, summary="Salvar e-mail, limite e termos (admin)")
async def api_update_moderation_settings(
    data: ModerationSettingsUpdate,
    org_id: int = Query(...),
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
):
    return await moderacao.update_settings(db_session, current_user, org_id, data)


@router.get(
    "/moderacao/contato", response_model=ModerationContactRead,
    summary="Contato publicado da moderação (público, sem login)",
)
async def api_moderation_contact(
    request: Request,
    org_id: int = Query(...),
    db_session: AsyncSession = Depends(get_db_session),
):
    from src.services.communities.social import _throttle_or_429

    ip = request.client.host if request.client else "anon"
    _throttle_or_429(f"moderation_contact:{ip}", 120, 60)
    return await moderacao.get_contact(db_session, org_id)
