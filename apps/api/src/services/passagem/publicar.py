"""Publica o post da passagem do dia de uma organização.

O "dia" é o de Brasília e o post sai a partir das 00:01. Antes de publicar, o
dia é reivindicado com uma linha em ``daily_passage_post`` (única por org e
dia): com várias réplicas, só quem inseriu publica. A tentativa é uma só por
dia; a falha fica registrada em ``motivo``. O post não leva texto bíblico.
"""

from __future__ import annotations

import json
import logging
from datetime import date, datetime, time, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussions import DISCUSSION_VISIBILITY_PUBLIC, Discussion
from src.db.communities.membros import CommunityOrgSettings
from src.db.passagem import STATUS_FALHOU, STATUS_PUBLICADO, DailyPassagePost
from src.services.biblia.referencias import ler_codigo
from src.services.communities.discussions import create_discussion
from src.services.communities.publicador import (
    FALHA_MODERACAO,
    FALHA_SEM_PERMISSAO,
    _Falha,
    autor_para_publicar,
    request_de_sistema,
)
from src.services.passagem.lista import ItemPassagem, ListaPassagem, carregar_lista, item_do_dia

logger = logging.getLogger(__name__)

FUSO = ZoneInfo("America/Sao_Paulo")
HORA_DE_SAIR = time(0, 1)
MOTIVO_PUBLICANDO = "publicando"
FALHA_INESPERADA = "erro inesperado ao publicar"


def _em_brasilia(agora_utc: datetime) -> datetime:
    if agora_utc.tzinfo is None:
        agora_utc = agora_utc.replace(tzinfo=timezone.utc)
    return agora_utc.astimezone(FUSO)


def dia_brasilia_de(agora_utc: datetime) -> date:
    return _em_brasilia(agora_utc).date()


def ja_e_hora(agora_utc: datetime) -> bool:
    return _em_brasilia(agora_utc).time() >= HORA_DE_SAIR


def _conteudo(item: ItemPassagem) -> str:
    # JSON do editor montado direto: o Markdown do MCP só aceita link http(s)
    # e mailto, e o link do leitor é relativo.
    link = {"type": "link", "attrs": {"href": f"/biblia?ref={item.ref}"}}
    return json.dumps({"type": "doc", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": item.pergunta}]},
        {"type": "paragraph", "content": [{"type": "text", "text": "Ler a passagem", "marks": [link]}]},
    ]}, ensure_ascii=False)


async def _ja_tem_linha(db: AsyncSession, org_id: int, dia: date) -> bool:
    return (await db.execute(
        select(DailyPassagePost.id).where(DailyPassagePost.org_id == org_id, DailyPassagePost.dia == dia)
    )).first() is not None


async def _criar_post(
    db: AsyncSession, community_id: int, author_id: int, item: ItemPassagem, criados: List[int]
) -> None:
    """Cria o post com as mesmas checagens dos posts programados.

    ``criados`` recebe o id assim que a sessão grava o post: se algo falhar
    depois do commit (menções, por exemplo), o post já está no ar.
    """
    community = (await db.execute(select(Community).where(Community.id == community_id))).scalars().first()
    autor = await autor_para_publicar(db, author_id, community)

    def _anotar(session, _contexto):
        criados.extend(o.id for o in session.new if isinstance(o, Discussion))

    event.listen(db.sync_session, "after_flush", _anotar)
    try:
        await create_discussion(
            request_de_sistema(), community.community_uuid, ler_codigo(item.ref).formatar(),
            _conteudo(item), "general", autor, db, visibility=DISCUSSION_VISIBILITY_PUBLIC,
        )
    finally:
        event.remove(db.sync_session, "after_flush", _anotar)


def _motivo(exc: Exception) -> str:
    if isinstance(exc, _Falha):
        return exc.motivo
    if isinstance(exc, HTTPException):
        return FALHA_MODERACAO if exc.status_code == 400 else FALHA_SEM_PERMISSAO
    return FALHA_INESPERADA


async def publicar_passagem_do_dia(
    db: AsyncSession, org_id: int, agora_utc: datetime, *, lista: Optional[ListaPassagem] = None
) -> Optional[DailyPassagePost]:
    """Devolve a linha do dia criada agora (``publicado`` ou ``falhou``).

    ``None``: ainda não é hora, a org não está configurada, não há item para o
    dia ou o dia já tem registro (inclusive de outra réplica).
    """
    if not ja_e_hora(agora_utc):
        return None
    config = (await db.execute(
        select(CommunityOrgSettings.passagem_community_id, CommunityOrgSettings.passagem_author_id)
        .where(CommunityOrgSettings.org_id == org_id)
    )).first()
    if not config or config[0] is None or config[1] is None:
        return None
    community_id, author_id = config
    dia = dia_brasilia_de(agora_utc)
    item = item_do_dia(lista or carregar_lista(), dia)
    if item is None or await _ja_tem_linha(db, org_id, dia):
        return None

    linha = DailyPassagePost(
        org_id=org_id, dia=dia, ref=item.ref, pergunta=item.pergunta, status=STATUS_FALHOU,
        motivo=MOTIVO_PUBLICANDO, created_at=str(datetime.now()),
    )
    db.add(linha)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return None
    linha_id = linha.id

    criados: List[int] = []
    motivo = None
    try:
        await _criar_post(db, community_id, author_id, item, criados)
    except Exception as exc:
        motivo = _motivo(exc)
        if motivo == FALHA_INESPERADA:
            logger.exception("Passagem do dia: erro ao publicar (org %s, %s)", org_id, dia)
        await db.rollback()

    post_id = None
    if criados:
        post_id = (await db.execute(select(Discussion.id).where(Discussion.id == criados[0]))).scalar()
    linha = (await db.execute(
        select(DailyPassagePost).where(DailyPassagePost.id == linha_id)
        .execution_options(populate_existing=True)
    )).scalars().one()
    if post_id is not None:
        linha.status, linha.discussion_id, linha.motivo = STATUS_PUBLICADO, post_id, None
    else:
        linha.motivo = motivo or FALHA_INESPERADA
        logger.warning("Passagem do dia não saiu (org %s, %s): %s", org_id, dia, linha.motivo)
    db.add(linha)
    await db.commit()
    await db.refresh(linha)
    return linha
