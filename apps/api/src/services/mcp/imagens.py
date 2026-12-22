"""Imagens enviadas por assistentes (N58, parte 2, Task 7).

Usa o armazenamento de anexos de discussão que já existe
(``services/notes/attachments.py``): mesmos limites de tipo, limpeza de metadados
(EXIF/GPS) e a mesma pasta privada servida só pela regra de leitura do post.

- :func:`validar_imagem` decodifica o base64 e confere tamanho e assinatura;
- :func:`guardar_imagem_de_programado` guarda a imagem de um post ainda agendado
  (``scheduled_post_image``); o publicador a vira anexo do post na hora de sair;
- :func:`anexar_imagem_ao_post` anexa a um post já publicado e devolve o conteúdo
  com o nó de imagem ao fim.

Nunca se registra em log o conteúdo da imagem, nem o base64.
"""

import base64
import binascii
import json
from datetime import datetime, timezone
from typing import Optional, Tuple
from uuid import uuid4

from fastapi import HTTPException
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.discussions import Discussion
from src.db.communities.programados import ScheduledPost
from src.db.mcp import ScheduledPostImage
from src.db.notes import ATTACHMENT_SCOPE_DISCUSSION, NoteAttachment
from src.services.mcp.config import IMAGEM_MAX_BYTES
from src.services.notes import attachments as anexos

MSG_TIPO = "Tipo de imagem inválido: use png, jpeg ou webp."
MSG_GRANDE = "Imagem grande demais: o máximo é 5 MB."
MSG_BASE64 = "Imagem inválida: o conteúdo não é base64."
MSG_ASSINATURA = "A imagem não é do tipo informado."
MSG_INVALIDA = "Imagem inválida ou em formato não aceito."

_TIPOS = {"png": "PNG", "jpeg": "JPEG", "jpg": "JPEG", "webp": "WEBP"}


def _normalizar_tipo(tipo: str) -> str:
    t = (tipo or "").strip().lower()
    if t.startswith("image/"):
        t = t[len("image/"):]
    if t not in _TIPOS:
        raise ValueError(MSG_TIPO)
    return _TIPOS[t]


def validar_imagem(b64: str, tipo: str) -> bytes:
    """Decodifica o base64 e confere tamanho (≤ 5 MB) e assinatura contra ``tipo``."""
    formato = _normalizar_tipo(tipo)
    texto = "".join((b64 or "").split())
    if not texto:
        raise ValueError(MSG_BASE64)
    # Antes de decodificar: 4 caracteres de base64 viram até 3 bytes.
    if len(texto) > (IMAGEM_MAX_BYTES * 4) // 3 + 8:
        raise ValueError(MSG_GRANDE)
    try:
        dados = base64.b64decode(texto, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError(MSG_BASE64) from None
    if not dados:
        raise ValueError(MSG_BASE64)
    if len(dados) > IMAGEM_MAX_BYTES:
        raise ValueError(MSG_GRANDE)
    if anexos._sniff(dados) != formato:
        raise ValueError(MSG_ASSINATURA)
    return dados


def _limpar(dados: bytes) -> Tuple[bytes, str, str, int, int]:
    """Regrava sem metadados (mesma rotina das imagens do Caderno)."""
    try:
        return anexos.process_image(dados)
    except HTTPException:
        raise ValueError(MSG_INVALIDA) from None


def _agora() -> str:
    return datetime.now(timezone.utc).isoformat()


async def guardar_imagem_de_programado(db: AsyncSession, sp: ScheduledPost, dados: bytes, tipo: str) -> None:
    """Guarda a imagem de um agendamento (sai junto com o post, no fim do conteúdo)."""
    _normalizar_tipo(tipo)
    limpos, mime, ext, _l, _a = _limpar(dados)
    chave = anexos._new_storage_key(sp.org_id, sp.author_id, ext)
    await anexos.store_bytes(chave, limpos)
    db.add(ScheduledPostImage(
        scheduled_post_id=sp.id, storage_key=chave, mime=mime, size=len(limpos), created_at=_agora(),
    ))
    await db.commit()


def _documento(conteudo: str) -> dict:
    try:
        doc = json.loads(conteudo or "")
    except (ValueError, TypeError):
        doc = None
    if isinstance(doc, dict) and doc.get("type") == "doc":
        doc.setdefault("content", [])
        return doc
    texto = (conteudo or "").strip()
    paragrafos = [{"type": "paragraph", "content": [{"type": "text", "text": texto}]}] if texto else []
    return {"type": "doc", "content": paragrafos}


def acrescentar_imagens(conteudo: Optional[str], uuids: list[str]) -> str:
    """Conteúdo Tiptap com um nó de imagem por anexo, ao fim."""
    doc = _documento(conteudo)
    for u in uuids:
        doc["content"].append({"type": "image", "attrs": {"anexo": u}})
    return json.dumps(doc, ensure_ascii=False)


async def anexar_imagem_com_arquivo(
    db: AsyncSession, discussion: Discussion, dados: bytes, tipo: str, conteudo_base: Optional[str] = None
) -> Tuple[str, str]:
    """Como :func:`anexar_imagem_ao_post`, devolvendo também a chave do arquivo gravado.

    Quem chama apaga o arquivo com :func:`apagar_arquivo` se a edição não for adiante.
    """
    _normalizar_tipo(tipo)
    limpos, mime, ext, largura, altura = _limpar(dados)
    chave = anexos._new_storage_key(discussion.org_id, discussion.author_id, ext)
    await anexos.store_bytes(chave, limpos)
    uuid = f"noteatt_{uuid4()}"
    db.add(NoteAttachment(
        attachment_uuid=uuid, user_id=discussion.author_id, org_id=discussion.org_id,
        scope=ATTACHMENT_SCOPE_DISCUSSION, note_id=None, discussion_id=discussion.id,
        storage_key=chave, mime=mime, size=len(limpos), width=largura, height=altura, created_at=_agora(),
    ))
    await db.flush()
    return acrescentar_imagens(discussion.content if conteudo_base is None else conteudo_base, [uuid]), chave


async def anexar_imagem_ao_post(
    db: AsyncSession, discussion: Discussion, dados: bytes, tipo: str, conteudo_base: Optional[str] = None
) -> str:
    """Cria o anexo da discussão (sem commit) e devolve o conteúdo com a imagem ao fim.

    ``conteudo_base`` (padrão: o conteúdo atual do post) é o texto que ganha a imagem ao fim.
    Quem chama grava o conteúdo no post e faz o commit.
    """
    return (await anexar_imagem_com_arquivo(db, discussion, dados, tipo, conteudo_base))[0]


async def apagar_arquivo(chave: str) -> None:
    await anexos.remove_bytes(chave)


async def materializar_imagens_do_programado(db: AsyncSession, sp: ScheduledPost, discussion: Discussion) -> int:
    """Na publicação: cada imagem do agendamento vira anexo do post e entra no fim do conteúdo.

    Copia o arquivo (o do agendamento é apagado) e grava o conteúdo novo do post.
    Devolve quantas imagens entraram.
    """
    from sqlmodel import select

    linhas = list((await db.execute(
        select(ScheduledPostImage).where(ScheduledPostImage.scheduled_post_id == sp.id).order_by(ScheduledPostImage.id)
    )).scalars().all())
    if not linhas:
        return 0
    novos: list[str] = []
    for linha in linhas:
        try:
            dados = await anexos.load_bytes(linha.storage_key)
        except HTTPException:
            continue
        ext = linha.storage_key.rsplit(".", 1)[-1]
        chave = anexos._new_storage_key(discussion.org_id, discussion.author_id, ext)
        await anexos.store_bytes(chave, dados)
        uuid = f"noteatt_{uuid4()}"
        db.add(NoteAttachment(
            attachment_uuid=uuid, user_id=discussion.author_id, org_id=discussion.org_id,
            scope=ATTACHMENT_SCOPE_DISCUSSION, note_id=None, discussion_id=discussion.id,
            storage_key=chave, mime=linha.mime, size=linha.size, created_at=_agora(),
        ))
        novos.append(uuid)
    if novos:
        discussion.content = acrescentar_imagens(discussion.content or "", novos)
        db.add(discussion)
    await db.commit()
    await descartar_imagens_do_programado(db, sp)
    return len(novos)


async def descartar_imagens_do_programado(db: AsyncSession, sp: ScheduledPost) -> None:
    """Apaga as linhas e os arquivos das imagens de um agendamento (cancelado ou já publicado)."""
    from sqlmodel import select

    linhas = list((await db.execute(
        select(ScheduledPostImage).where(ScheduledPostImage.scheduled_post_id == sp.id)
    )).scalars().all())
    for linha in linhas:
        await anexos.remove_bytes(linha.storage_key)
        await db.delete(linha)
    if linhas:
        await db.commit()
