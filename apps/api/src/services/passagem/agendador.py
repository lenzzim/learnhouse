"""Agendador da passagem do dia.

Laço ``asyncio`` dentro da API, no molde de ``programados_scheduler.py``.
Desligado por padrão; liga com ``DISCIPULEI_PASSAGEM_DIA=1``. A cada tique,
cada org configurada tenta publicar o item de hoje (dias passados não são
recuperados). Quem garante um post por org e dia é a tabela, não o laço.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timezone
from typing import Optional

from sqlmodel import select

from src.services.passagem.lista import ListaInvalida, ListaPassagem, carregar_lista

logger = logging.getLogger(__name__)

TICK_SECONDS = 300
STARTUP_DELAY_SECONDS = 60

_task: Optional[asyncio.Task] = None


def passagem_dia_ligada() -> bool:
    return os.environ.get("DISCIPULEI_PASSAGEM_DIA", "") == "1"


async def run_tick(
    agora: Optional[datetime] = None, session_factory=None, lista: Optional[ListaPassagem] = None
) -> int:
    """Publica a passagem de hoje nas orgs configuradas. Devolve quantos posts criou."""
    from src.db.communities.membros import CommunityOrgSettings
    from src.db.passagem import STATUS_PUBLICADO
    from src.services.communities.publicador import _esquecer_caches_da_sessao
    from src.services.passagem import publicar

    if session_factory is None:
        from src.core.events.database import _async_session_factory as session_factory
    agora = agora or datetime.now(timezone.utc)
    if not publicar.ja_e_hora(agora):
        return 0
    try:
        lista = lista or carregar_lista()
    except (ListaInvalida, OSError) as exc:
        logger.error("Passagem do dia: lista inválida, nada é publicado: %s", exc)
        return 0

    async with session_factory() as db:
        orgs = list((await db.execute(
            select(CommunityOrgSettings.org_id)
            .where(
                CommunityOrgSettings.passagem_community_id.is_not(None),  # type: ignore[union-attr]
                CommunityOrgSettings.passagem_author_id.is_not(None),  # type: ignore[union-attr]
            )
            .order_by(CommunityOrgSettings.org_id)
        )).scalars().all())

    publicados = 0
    for org_id in orgs:
        try:
            async with session_factory() as db:
                _esquecer_caches_da_sessao(db)
                linha = await publicar.publicar_passagem_do_dia(db, org_id, agora, lista=lista)
                if linha is not None and linha.status == STATUS_PUBLICADO:
                    publicados += 1
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Passagem do dia: org %s não foi processada neste tique", org_id)
    return publicados


async def _loop() -> None:
    await asyncio.sleep(STARTUP_DELAY_SECONDS)
    while True:
        try:
            await run_tick()
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Passagem do dia falhou, tento de novo: %s", exc)
        await asyncio.sleep(TICK_SECONDS)


def start_scheduler() -> None:
    """Liga o laço só com ``DISCIPULEI_PASSAGEM_DIA=1``. Nunca levanta."""
    global _task
    try:
        if not passagem_dia_ligada():
            return
        if _task is None or _task.done():
            _task = asyncio.get_event_loop().create_task(_loop())
            logger.info("Agendador da passagem do dia ligado")
    except Exception as exc:  # pragma: no cover
        logger.warning("Agendador da passagem do dia não iniciou: %s", exc)


async def stop_scheduler() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except (asyncio.CancelledError, Exception):
            pass
        _task = None
