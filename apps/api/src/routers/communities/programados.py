from typing import List

from fastapi import APIRouter, Depends, Request
from sqlmodel.ext.asyncio.session import AsyncSession

from src.core.events.database import get_db_session
from src.db.communities.programados import ScheduledPostCreate, ScheduledPostRead, ScheduledPostUpdate
from src.db.users import PublicUser
from src.security.auth import get_current_user
from src.services.communities import programados

router = APIRouter()


# As rotas ``/scheduled/...`` ficam antes das que começam por
# ``/{community_uuid}`` para nunca serem capturadas por elas.
@router.get(
    "/scheduled/mine",
    response_model=List[ScheduledPostRead],
    summary="List my scheduled posts",
)
async def api_list_my_scheduled(
    org_id: int,
    incluir_encerrados: bool = False,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> List[ScheduledPostRead]:
    return await programados.listar_meus_programados(db_session, current_user, org_id, incluir_encerrados)


@router.put(
    "/scheduled/{scheduled_uuid}",
    response_model=ScheduledPostRead,
    summary="Edit a pending scheduled post",
)
async def api_edit_scheduled(
    scheduled_uuid: str,
    data: ScheduledPostUpdate,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> ScheduledPostRead:
    return await programados.editar_programado(db_session, current_user, scheduled_uuid, data)


@router.post(
    "/scheduled/{scheduled_uuid}/cancel",
    response_model=ScheduledPostRead,
    summary="Cancel a pending scheduled post",
)
async def api_cancel_scheduled(
    scheduled_uuid: str,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> ScheduledPostRead:
    return await programados.cancelar_programado(db_session, current_user, scheduled_uuid)


@router.post(
    "/{community_uuid}/scheduled",
    response_model=ScheduledPostRead,
    summary="Schedule a post or announcement in a space",
    description="Without publish_at_local the post is published right away.",
)
async def api_schedule_post(
    request: Request,
    community_uuid: str,
    data: ScheduledPostCreate,
    current_user: PublicUser = Depends(get_current_user),
    db_session: AsyncSession = Depends(get_db_session),
) -> ScheduledPostRead:
    return await programados.agendar_post(
        request, db_session, current_user, community_uuid, data,
        imediato=not data.publish_at_local,
    )
