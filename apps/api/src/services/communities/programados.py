"""Agendar, listar, editar e cancelar posts e avisos (N58, parte 1).

Aqui vive o agendamento: fuso (Brasília), janela de antecedência, limite de
avisos por espaço/dia e a regra de que só o autor mexe no seu agendamento. Quem
publica de fato é ``services/communities/publicador.py`` (na hora marcada, pelo
agendador; ou na hora, com ``imediato=True``).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussions import Discussion
from src.db.communities.programados import (
    AVISOS_POR_ESPACO_DIA,
    FUSO,
    MAX_ANTECEDENCIA,
    MIN_ANTECEDENCIA,
    SOURCE_NOTA,
    SOURCE_TEXTO,
    STATUS_CANCELADO,
    STATUS_FALHOU,
    STATUS_PENDENTE,
    STATUS_PUBLICADO,
    STATUS_PUBLICANDO,
    VIA_APP,
    ScheduledPost,
    ScheduledPostCreate,
    ScheduledPostRead,
    ScheduledPostUpdate,
)
from src.db.notes import Note
from src.security.rbac import AccessAction, authorization_verify_if_user_is_anon, check_resource_access
from src.security.org_auth import is_org_member
from src.services.communities.publicacao import eh_lider_do_espaco, ensure_can_post  # noqa: F401
from src.services.communities.discussions import validate_label
from src.services.communities.moderation import validate_discussion_content
from src.services.communities.publicador import FALHA_MODERACAO, FALHA_SEM_PERMISSAO, publicar_programado

_TZ = ZoneInfo(FUSO)
_FMT_LOCAL = "%Y-%m-%dT%H:%M"
_FMT_UTC = "%Y-%m-%dT%H:%M:%SZ"
_STATUS_CONTAM_AVISO = (STATUS_PENDENTE, STATUS_PUBLICANDO, STATUS_PUBLICADO)
_STATUS_ABERTOS = (STATUS_PENDENTE, STATUS_PUBLICANDO, STATUS_FALHOU)


def _agora(agora: Optional[datetime]) -> datetime:
    return agora if agora is not None else datetime.now(timezone.utc)


def _texto_agora() -> str:
    return str(datetime.now())


def local_para_utc(publish_at_local: str) -> datetime:
    """``AAAA-MM-DDTHH:MM`` em Brasília -> datetime em UTC."""
    try:
        naive = datetime.strptime((publish_at_local or "").strip(), _FMT_LOCAL)
    except ValueError:
        raise HTTPException(status_code=422, detail="Horário inválido: use AAAA-MM-DDTHH:MM")
    return naive.replace(tzinfo=_TZ).astimezone(timezone.utc)


def _parse_utc(publish_at_utc: str) -> datetime:
    try:
        moment = datetime.fromisoformat(publish_at_utc.strip().replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        raise HTTPException(status_code=422, detail="Horário inválido")
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def utc_para_local(publish_at_utc: str) -> str:
    return _parse_utc(publish_at_utc).astimezone(_TZ).strftime(_FMT_LOCAL)


def dia_brasilia(publish_at_utc: str) -> date:
    return _parse_utc(publish_at_utc).astimezone(_TZ).date()


def _validar_janela(moment: datetime, agora: datetime) -> None:
    delta = moment - agora
    if delta < MIN_ANTECEDENCIA:
        raise HTTPException(status_code=422, detail="Agende com pelo menos 5 minutos de antecedência")
    if delta > MAX_ANTECEDENCIA:
        raise HTTPException(status_code=422, detail="Agende com no máximo 90 dias de antecedência")


async def avisos_no_dia(db: AsyncSession, community_id: int, dia: date, excluir_id: Optional[int] = None) -> int:
    rows = (await db.execute(
        select(ScheduledPost).where(
            ScheduledPost.community_id == community_id,
            ScheduledPost.is_aviso == True,  # noqa: E712
            ScheduledPost.status.in_(_STATUS_CONTAM_AVISO),  # type: ignore[attr-defined]
        )
    )).scalars().all()
    return sum(
        1 for r in rows
        if r.id != excluir_id and dia_brasilia(r.publish_at) == dia
    )


async def _garantir_limite_de_avisos(
    db: AsyncSession, community_id: int, publish_at: str, excluir_id: Optional[int] = None
) -> None:
    if await avisos_no_dia(db, community_id, dia_brasilia(publish_at), excluir_id) >= AVISOS_POR_ESPACO_DIA:
        raise HTTPException(status_code=429, detail="Limite de 3 avisos por dia neste espaço")


async def _para_leitura(db: AsyncSession, row: ScheduledPost) -> ScheduledPostRead:
    community = (await db.execute(select(Community).where(Community.id == row.community_id))).scalars().first()
    discussion_uuid = None
    if row.discussion_id:
        discussion_uuid = (await db.execute(
            select(Discussion.discussion_uuid).where(Discussion.id == row.discussion_id)
        )).scalars().first()
    return ScheduledPostRead(
        scheduled_uuid=row.scheduled_uuid,
        community_uuid=community.community_uuid if community else "",
        community_name=community.name if community else "",
        title=row.title,
        content=row.content,
        label=row.label,
        publish_at=row.publish_at,
        publish_at_local=utc_para_local(row.publish_at),
        status=row.status,
        is_aviso=row.is_aviso,
        source=row.source,
        discussion_uuid=discussion_uuid,
        failure_reason=row.failure_reason,
        created_via=row.created_via,
    )


async def _meu_programado(db: AsyncSession, current_user, scheduled_uuid: str) -> ScheduledPost:
    row = (await db.execute(
        select(ScheduledPost).where(
            ScheduledPost.scheduled_uuid == scheduled_uuid,
            ScheduledPost.author_id == current_user.id,
        )
    )).scalars().first()
    if not row:
        raise HTTPException(status_code=404, detail="Scheduled post not found")
    return row


async def agendar_post(
    request: Request,
    db: AsyncSession,
    current_user,
    community_uuid: str,
    data: ScheduledPostCreate,
    *,
    created_via: str = VIA_APP,
    connection_id: Optional[int] = None,
    note_uuid: Optional[str] = None,
    imediato: bool = False,
    agora: Optional[datetime] = None,
) -> ScheduledPostRead:
    await authorization_verify_if_user_is_anon(current_user.id)
    # Só o título é obrigatório (como no composer normal); texto vazio vale.
    if not note_uuid and not (data.title or "").strip():
        raise HTTPException(status_code=422, detail="O título é obrigatório")
    await check_resource_access(request, db, current_user, community_uuid, AccessAction.READ)

    community = (await db.execute(
        select(Community).where(Community.community_uuid == community_uuid)
    )).scalars().first()
    if not community:
        raise HTTPException(status_code=404, detail="Community not found")
    # Membro da org, como o publicador vai exigir na hora de sair.
    if not await is_org_member(current_user.id, community.org_id, db):
        raise HTTPException(status_code=403, detail="Only members of this organization can post here")

    await ensure_can_post(db, current_user.id, community)

    if data.is_aviso and not await eh_lider_do_espaco(db, current_user.id, community):
        raise HTTPException(status_code=403, detail="Só admins e mantenedores publicam avisos")

    now = _agora(agora)
    if imediato:
        publish_at_dt = now
    else:
        if not data.publish_at_local:
            raise HTTPException(status_code=422, detail="Informe o horário de publicação")
        publish_at_dt = local_para_utc(data.publish_at_local)
        _validar_janela(publish_at_dt, now)
    publish_at = publish_at_dt.strftime(_FMT_UTC)

    if data.is_aviso:
        await _garantir_limite_de_avisos(db, community.id, publish_at)

    source = SOURCE_TEXTO
    note_id = None
    if note_uuid:
        note = (await db.execute(
            select(Note).where(
                Note.note_uuid == note_uuid,
                Note.user_id == current_user.id,
                Note.deleted_at.is_(None),  # type: ignore[union-attr]
            )
        )).scalars().first()
        if not note:
            raise HTTPException(status_code=404, detail="Note not found")
        source, note_id = SOURCE_NOTA, note.id
    else:
        # Mesmas regras do composer normal (palavras, links, tamanho), já agora:
        # o que ele recusaria na hora não pode virar "falhou" horas depois.
        await validate_discussion_content(data.title, data.content, community.id, db)

    stamp = _texto_agora()
    row = ScheduledPost(
        scheduled_uuid=f"scheduled_{uuid4()}",
        org_id=community.org_id,
        author_id=current_user.id,
        community_id=community.id,
        publish_at=publish_at,
        title=data.title or "",
        content=data.content or "",
        # Post de texto: só rótulos válidos. Nota: guarda como veio (vazio fica
        # vazio) e ``publish_note`` escolhe o padrão ("devocional" no Tempo com Deus).
        label=validate_label(data.label or "") if source == SOURCE_TEXTO else (data.label or ""),
        emoji=data.emoji or None,
        source=source,
        note_id=note_id,
        is_aviso=bool(data.is_aviso),
        # Imediato já nasce "publicando": o agendador nunca o pega.
        status=STATUS_PUBLICANDO if imediato else STATUS_PENDENTE,
        created_via=created_via,
        connection_id=connection_id,
        created_at=stamp,
        updated_at=stamp,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    if imediato:
        # Na mesma requisição, sem notificação de falha: quem pediu vê o erro.
        row = await publicar_programado(db, row, request=request, notificar_falha=False)
        if row.status == STATUS_FALHOU:
            # Nunca foi agendado: não deixa um "falhou" na lista do autor.
            motivo = row.failure_reason or FALHA_SEM_PERMISSAO
            await db.delete(row)
            await db.commit()
            raise HTTPException(
                status_code=400 if motivo == FALHA_MODERACAO else 403, detail=motivo
            )
    return await _para_leitura(db, row)


async def listar_meus_programados(
    db: AsyncSession, current_user, org_id: int, incluir_encerrados: bool = False
) -> List[ScheduledPostRead]:
    stmt = select(ScheduledPost).where(
        ScheduledPost.author_id == current_user.id,
        ScheduledPost.org_id == org_id,
    )
    if not incluir_encerrados:
        stmt = stmt.where(ScheduledPost.status.in_(_STATUS_ABERTOS))  # type: ignore[attr-defined]
    rows = (await db.execute(stmt.order_by(ScheduledPost.publish_at))).scalars().all()
    return [await _para_leitura(db, r) for r in rows]


async def editar_programado(
    db: AsyncSession,
    current_user,
    scheduled_uuid: str,
    data: ScheduledPostUpdate,
    *,
    agora: Optional[datetime] = None,
) -> ScheduledPostRead:
    row = await _meu_programado(db, current_user, scheduled_uuid)
    if row.status != STATUS_PENDENTE:
        raise HTTPException(status_code=409, detail="Só dá para editar um agendamento pendente")

    # Valida tudo antes de mexer na linha (erro não deixa edição pela metade).
    vira_texto = row.source == SOURCE_NOTA and data.content is not None
    texto = row.source == SOURCE_TEXTO or vira_texto
    novo_titulo = row.title if data.title is None else data.title
    novo_conteudo = row.content if data.content is None else data.content
    if texto and data.title is not None and not data.title.strip():
        raise HTTPException(status_code=422, detail="O título é obrigatório")
    if texto and (data.title is not None or data.content is not None):
        await validate_discussion_content(novo_titulo, novo_conteudo, row.community_id, db)
    novo_horario = None
    if data.publish_at_local is not None:
        moment = local_para_utc(data.publish_at_local)
        _validar_janela(moment, _agora(agora))
        novo_horario = moment.strftime(_FMT_UTC)
        if row.is_aviso:
            await _garantir_limite_de_avisos(db, row.community_id, novo_horario, excluir_id=row.id)

    if novo_horario is not None:
        row.publish_at = novo_horario
    row.title = novo_titulo
    if data.label is not None:
        row.label = validate_label(data.label) if texto else data.label
    if data.content is not None:
        row.content = data.content
        if vira_texto:
            row.source = SOURCE_TEXTO
            row.note_id = None
    row.updated_at = _texto_agora()
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return await _para_leitura(db, row)


async def cancelar_programado(db: AsyncSession, current_user, scheduled_uuid: str) -> ScheduledPostRead:
    row = await _meu_programado(db, current_user, scheduled_uuid)
    if row.status != STATUS_PENDENTE:
        raise HTTPException(status_code=409, detail="Só dá para cancelar um agendamento pendente")
    row.status = STATUS_CANCELADO
    row.updated_at = _texto_agora()
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return await _para_leitura(db, row)
