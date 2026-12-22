"""Agendador de posts programados e avisos (N58, parte 1).

Laço ``asyncio`` dentro da API, no mesmo molde de ``batepapos_scheduler.py``:
sem fila, sem cron. Desligado por padrão; liga com
``DISCIPULEI_POSTS_PROGRAMADOS=1``.

A cada tique: (1) programado preso em ``publicando`` há mais de 10 minutos
volta a ``pendente`` (a API caiu no meio da publicação); (2) pega os
``pendente`` vencidos, do mais antigo ao mais novo (lote de até 50); (3) para
cada um, um ``UPDATE ... WHERE status='pendente'`` decide quem publica: só
segue quem viu ``rowcount == 1``, então várias réplicas acordando juntas
publicam uma vez só. Cada publicação usa uma sessão própria.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import update
from sqlmodel import select

logger = logging.getLogger(__name__)

TICK_SECONDS = 30
STARTUP_DELAY_SECONDS = 45
LOTE = 50
PRESO_MINUTOS = 10

_FMT_UTC = "%Y-%m-%dT%H:%M:%SZ"

_task: Optional[asyncio.Task] = None


def posts_programados_ligado() -> bool:
    return os.environ.get("DISCIPULEI_POSTS_PROGRAMADOS", "") == "1"


def _texto_agora() -> str:
    # Mesma convenção de ``programados.py`` e ``publicador.py``.
    return str(datetime.now())


async def _destravar_presos(db, agora: datetime) -> int:
    from src.db.communities.programados import STATUS_PENDENTE, STATUS_PUBLICANDO, ScheduledPost

    # ``updated_at`` é ``str(datetime.now())`` (hora local do servidor, sem fuso).
    limite = str(agora.astimezone().replace(tzinfo=None) - timedelta(minutes=PRESO_MINUTOS))
    result = await db.execute(
        update(ScheduledPost)
        .where(ScheduledPost.status == STATUS_PUBLICANDO, ScheduledPost.updated_at < limite)
        .values(status=STATUS_PENDENTE, updated_at=_texto_agora())
    )
    await db.commit()
    return result.rowcount or 0


async def _publicar_um(session_factory, sp_id: int) -> bool:
    """Reivindica e publica um programado. ``True`` se este tique o publicou."""
    from src.db.communities.programados import (
        STATUS_PENDENTE,
        STATUS_PUBLICADO,
        STATUS_PUBLICANDO,
        ScheduledPost,
    )
    from src.services.communities.publicador import publicar_programado

    async with session_factory() as db:
        claim = await db.execute(
            update(ScheduledPost)
            .where(ScheduledPost.id == sp_id, ScheduledPost.status == STATUS_PENDENTE)
            .values(status=STATUS_PUBLICANDO, updated_at=_texto_agora())
        )
        await db.commit()
        if claim.rowcount != 1:
            return False  # outro tique (ou o autor, cancelando) chegou primeiro
        sp = (await db.execute(select(ScheduledPost).where(ScheduledPost.id == sp_id))).scalars().first()
        if sp is None:  # pragma: no cover - acabou de ser reivindicado
            return False
        await publicar_programado(db, sp)
        # ``sp`` pode voltar expirado (rollback): relê o status com select novo.
        try:
            await db.rollback()
            status = (await db.execute(
                select(ScheduledPost.status).where(ScheduledPost.id == sp_id)
            )).scalar()
        except Exception:
            logger.exception("Não consegui reler o status do programado %s", sp_id)
            return False
        return status == STATUS_PUBLICADO


async def run_tick(agora: Optional[datetime] = None, session_factory=None) -> int:
    """Publica os programados vencidos. Devolve quantos publicou."""
    from src.db.communities.programados import STATUS_PENDENTE, ScheduledPost

    if session_factory is None:
        from src.core.events.database import _async_session_factory as session_factory
    agora = agora or datetime.now(timezone.utc)

    async with session_factory() as db:
        soltos = await _destravar_presos(db, agora)
        if soltos:
            logger.warning("%s programado(s) preso(s) em 'publicando' voltaram a 'pendente'", soltos)
        ids = list((await db.execute(
            select(ScheduledPost.id)
            .where(
                ScheduledPost.status == STATUS_PENDENTE,
                ScheduledPost.publish_at <= agora.astimezone(timezone.utc).strftime(_FMT_UTC),
            )
            .order_by(ScheduledPost.publish_at, ScheduledPost.id)
            .limit(LOTE)
        )).scalars().all())

    publicados = 0
    for sp_id in ids:
        try:
            if await _publicar_um(session_factory, sp_id):
                publicados += 1
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # pragma: no cover - publicar_programado não levanta
            logger.exception("Programado %s não foi processado neste tique: %s", sp_id, exc)
    return publicados


async def _loop() -> None:
    await asyncio.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            await run_tick()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Posts programados falharam, tento de novo: %s", exc)
        await asyncio.sleep(TICK_SECONDS)


def start_scheduler() -> None:
    """Liga o laço só com ``DISCIPULEI_POSTS_PROGRAMADOS=1``. Nunca levanta."""
    global _task
    try:
        if not posts_programados_ligado():
            return
        if _task is None or _task.done():
            _task = asyncio.get_event_loop().create_task(_loop())
            logger.info("Agendador de posts programados ligado")
    except Exception as exc:  # pragma: no cover
        logger.warning("Agendador de posts programados não iniciou: %s", exc)


async def stop_scheduler() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except (asyncio.CancelledError, Exception):
            pass
        _task = None
