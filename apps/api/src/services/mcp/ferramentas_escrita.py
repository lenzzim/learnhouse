"""Ferramentas MCP de escrita: publicar, agendar, editar, avisos e imagens (N58, parte 2, Task 7).

Toda escrita passa pelos mesmos serviços da tela (``agendar_post``,
``editar_programado``, ``cancelar_programado``, ``update_discussion``), com o
``Request`` de sistema do publicador, e como a própria pessoa que conectou o
assistente. Cada ferramenta abre uma sessão, chama :func:`contexto` com as áreas
exigidas, confere o limite diário (dia de Brasília no momento da chamada) e, ao
concluir, chama :func:`registrar_acao`.

``HTTPException`` de serviço (em inglês, ou com ``detail`` em dicionário) nunca
chega ao cliente: vira :class:`RecusaMcp` com mensagem em português. O texto chega
em Markdown e vira o JSON do editor (:func:`markdown_para_tiptap`). Imagem chega em
base64 ou por link https (``imagem_url``, baixado com proteção contra SSRF em
:mod:`~src.services.mcp.imagem_por_link`), png, jpeg ou webp, até 5 MB, e nunca
é registrada em log. O limite diário de imagens é conferido antes do download.
"""

import logging
import secrets
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Iterator, Optional

from fastapi import HTTPException
from sqlalchemy import func
from sqlmodel import select

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussion_reactions import DiscussionReaction
from src.db.communities.discussions import (
    DISCUSSION_VISIBILITY_PRIVATE,
    DISCUSSION_VISIBILITY_PUBLIC,
    Discussion,
    DiscussionUpdate,
)
from src.db.communities.programados import (
    FUSO,
    STATUS_PENDENTE,
    SOURCE_NOTA,
    ScheduledPost,
    ScheduledPostCreate,
    ScheduledPostRead,
    ScheduledPostUpdate,
    VIA_MCP,
)
from src.db.mcp import McpAction
from src.db.notes import Note, NoteAttachment
from src.security.rbac import AccessAction, check_resource_access
from src.services.communities import programados as servico_programados
from src.services.communities.discussions import edicoes_restantes, update_discussion
from src.services.communities.moderacao import screen_discussion
from src.services.communities.moderation import validate_discussion_content
from src.services.communities.publicacao import eh_lider_do_espaco, ensure_can_post
from src.services.communities.publicador import request_de_sistema
from src.services.communities.visibility import set_discussion_visibility
from src.services.legal.portao import check_legal_access
from src.services.mcp import imagem_por_link, imagens
from src.services.mcp.config import (
    ESCOPO_AVISOS,
    ESCOPO_CADERNO,
    ESCOPO_POSTS_MEUS,
    ESCOPO_PUBLICAR,
    LIMITE_IMAGENS_DIA,
    LIMITE_PUBLICACOES_DIA,
)
from src.services.mcp.ferramentas_leitura import (
    FORMATO_MARKDOWN,
    MSG_FALHA,
    MSG_NOTA,
    MSG_POST,
    data_hora_brasilia,
    url_do_post,
)
from src.services.mcp.markdown_tiptap import imagens_descartadas, imagens_do_conteudo, markdown_para_tiptap
from src.services.search.passagens import indexar_discussao_seguro
from src.services.mcp.servidor import (
    ContextoMcp,
    RecusaMcp,
    acoes_no_dia,
    contexto,
    exigir_alguma,
    ferramenta,
    registrar_acao,
    sessao,
)

from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

MSG_LIMITE_DIA = "Limite diário do assistente atingido; tente amanhã ou use o app"
MSG_ESPACO = "Espaço não encontrado"
MSG_PROGRAMADO = "Agendamento não encontrado"
MSG_SO_LIDER = "Só líderes deste espaço publicam avisos"
MSG_LIMITE_EDICOES = "Limite de edições deste post atingido"
MSG_AVISO_NOTA = "Este programado deixou de acompanhar a nota e vai sair com o texto revisado."
MSG_NADA_A_EDITAR = "Informe o que mudar: título, texto ou imagem."
MSG_SO_PENDENTE_IMAGEM = "Só dá para anexar imagem a um agendamento pendente"
MSG_IMAGEM_DUPLA = "Envie a imagem em imagem_base64 ou em imagem_url, não nos dois."
MSG_SEM_IMAGEM = "Envie a imagem em imagem_base64 (com o tipo) ou em imagem_url."
MSG_IMAGEM_NAO_SAIU = "O post saiu, mas a imagem não pôde ser anexada. Tente de novo com editar_post."
MSG_IMAGEM_NAO_GUARDADA = "O agendamento foi criado, mas a imagem não pôde ser guardada. Tente de novo com anexar_imagem."
MSG_ALT_AGENDADO = "O texto alternativo (alt) não fica guardado em post agendado; a imagem sai sem ele."
MSG_IMAGEM_NO_TEXTO = (
    "A imagem escrita no texto (![...](...)) não entra no post: ficou como texto. Mande a imagem em "
    "imagem_url (link https direto para o arquivo) ou em imagem_base64, com editar_post."
)

_DESCRICAO_IMAGEM = (
    "Imagem: png, jpeg ou webp, até 5 MB, em imagem_base64 (com tipo) ou em imagem_url (link https público, "
    "baixado pelo Discipulei; endereços internos são recusados), nunca os dois; entra no fim do texto. "
    "Limite de 10 imagens por dia. Imagem colada na conversa ou escrita no texto como ![...](...) não "
    "chega ao post: só esses dois campos."
)

ACOES_PUBLICACAO = ("publicar", "agendar", "aviso")
ACOES_IMAGEM = ("imagem",)

_TZ = ZoneInfo(FUSO)

# Mensagens dos serviços do site (inglês) e códigos de recusa, em português.
_TRADUCAO_TEXTO = {
    "Community not found": MSG_ESPACO,
    "Note not found": MSG_NOTA,
    "Scheduled post not found": MSG_PROGRAMADO,
    "Discussion not found": MSG_POST,
    "Only members of this organization can post here": "Só membros da organização publicam neste espaço",
}
_TRADUCAO_CODIGO = {
    "EDIT_LIMIT_REACHED": MSG_LIMITE_EDICOES,
    "COMMUNITY_POST_RESTRICTED": "Só os autores deste espaço publicam aqui",
    "MODERATION_EMAIL_UNVERIFIED": "Confirme seu e-mail antes de publicar neste espaço",
    "MODERATION_ACCOUNT_TOO_NEW": "Sua conta é nova demais para publicar neste espaço",
    "MODERATION_SLOW_MODE": "O modo lento está ligado neste espaço: espere um pouco e tente de novo",
    "MODERATION_DAILY_LIMIT": "Limite diário de posts deste espaço atingido",
    "MODERATION_TOO_SHORT": "O texto é curto demais para este espaço",
    "MODERATION_TOO_LONG": "O texto é longo demais para este espaço",
    "MODERATION_LINKS_BLOCKED": "Links não são permitidos neste espaço",
    "MODERATION_BLOCKED": "O texto tem conteúdo que este espaço não permite",
}
# Mensagens em português do próprio código do Discipulei sem acento.
_PREFIXOS_PT = ("Agende", "Informe", "Limite", "Horario", "Apenas")


def _parece_portugues(texto: str) -> bool:
    return any(ord(c) > 127 for c in texto) or texto.startswith(_PREFIXOS_PT)


def _mensagem(exc: HTTPException, nao_encontrado: str) -> str:
    detalhe = exc.detail
    if isinstance(detalhe, dict):
        codigo = detalhe.get("code")
        if codigo in _TRADUCAO_CODIGO:
            return _TRADUCAO_CODIGO[codigo]
        detalhe = detalhe.get("message")
    if isinstance(detalhe, str) and detalhe:
        if detalhe in _TRADUCAO_TEXTO:
            return _TRADUCAO_TEXTO[detalhe]
        if _parece_portugues(detalhe):
            return detalhe[0].upper() + detalhe[1:]
    if exc.status_code == 404:
        return nao_encontrado
    if exc.status_code == 400:
        return "Conteúdo recusado pela moderação"
    if exc.status_code in (401, 403):
        return "Você não tem permissão para fazer isso agora"
    return MSG_FALHA


@contextmanager
def _recusando(nao_encontrado: str) -> Iterator[None]:
    """Converte ``HTTPException`` de serviço do site em recusa em português."""
    try:
        yield
    except HTTPException as exc:
        raise RecusaMcp(_mensagem(exc, nao_encontrado)) from None


def _tiptap(texto: str, imagens_permitidas: frozenset = frozenset()) -> str:
    try:
        return markdown_para_tiptap(texto or "", imagens_permitidas)
    except ValueError as exc:
        raise RecusaMcp(str(exc)) from None


def _avisar_imagem_no_texto(
    saida: dict[str, Any], texto: Optional[str], permitidas: frozenset = frozenset()
) -> dict[str, Any]:
    """Avisa (sem recusar) quando o texto traz imagem em Markdown que não vira imagem."""
    if texto and imagens_descartadas(texto, permitidas):
        saida["aviso"] = f"{saida['aviso']} {MSG_IMAGEM_NO_TEXTO}" if saida.get("aviso") else MSG_IMAGEM_NO_TEXTO
    return saida


def _dados_da_imagem(imagem_base64: str, tipo: Optional[str]) -> bytes:
    try:
        return imagens.validar_imagem(imagem_base64, tipo or "")
    except ValueError as exc:
        raise RecusaMcp(str(exc)) from None


def _so_uma_imagem(imagem_base64: Optional[str], imagem_url: Optional[str]) -> None:
    if imagem_base64 is not None and imagem_url is not None:
        raise RecusaMcp(MSG_IMAGEM_DUPLA)


async def _baixar(imagem_url: str, tipo: Optional[str]) -> tuple[bytes, str]:
    try:
        return await imagem_por_link.baixar_imagem(imagem_url, tipo)
    except ValueError as exc:  # LinkRecusado e tipo inválido: mensagem em português
        raise RecusaMcp(str(exc)) from None


def _limpa(dados: bytes, tipo: str) -> imagens.ImagemLimpa:
    try:
        return imagens.limpar_imagem(dados, tipo)
    except ValueError as exc:
        raise RecusaMcp(str(exc)) from None


async def _conferir_limite(db, ctx: ContextoMcp, acoes: tuple[str, ...], maximo: int) -> None:
    hoje = datetime.now(_TZ).date()
    if await acoes_no_dia(db, ctx.user_id, acoes, hoje) >= maximo:
        raise RecusaMcp(MSG_LIMITE_DIA)


async def _espaco(db, ctx: ContextoMcp, espaco: str) -> Community:
    comunidade = (
        await db.execute(
            select(Community).where(Community.community_uuid == espaco, Community.org_id == ctx.org_id)
        )
    ).scalars().first()
    if comunidade is None:
        raise RecusaMcp(MSG_ESPACO)
    return comunidade


async def _exigir_aceite(db, ctx: ContextoMcp) -> None:
    """N60: escrever na comunidade exige o aceite vigente dos termos (a mesma
    trava das rotas do site). A recusa vem em português do próprio portão."""
    with _recusando(MSG_FALHA):
        await check_legal_access(db, ctx.user_id, scope="write")


async def _contexto_de_programados(db) -> ContextoMcp:
    """Gerir agendamentos: área Publicar (posts) ou Avisos (avisos); cada linha confere a sua."""
    ctx = await contexto(db)
    exigir_alguma(ctx, ESCOPO_PUBLICAR, ESCOPO_AVISOS)
    await _exigir_aceite(db, ctx)
    return ctx


def _escopo_do_programado(is_aviso: bool) -> str:
    """Área que gere um agendamento: aviso (fixado, notifica) só com Avisos."""
    return ESCOPO_AVISOS if is_aviso else ESCOPO_PUBLICAR


async def _meu_programado(db, ctx: ContextoMcp, programado: str) -> ScheduledPost:
    linha = (
        await db.execute(
            select(ScheduledPost).where(
                ScheduledPost.scheduled_uuid == programado,
                ScheduledPost.author_id == ctx.user_id,
                ScheduledPost.org_id == ctx.org_id,
            )
        )
    ).scalars().first()
    # Sem a área que gere esta linha, a resposta é a mesma de um agendamento que não existe.
    if linha is None or _escopo_do_programado(bool(linha.is_aviso)) not in ctx.escopos:
        raise RecusaMcp(MSG_PROGRAMADO)
    return linha


async def _arquivo_em_uso(db, chave: str) -> bool:
    """Se algum anexo gravado aponta para o arquivo ``chave`` (na dúvida, sim: melhor órfão que post quebrado)."""
    try:
        return (
            await db.execute(select(NoteAttachment.id).where(NoteAttachment.storage_key == chave))
        ).first() is not None
    except Exception:
        return True


def _resposta(sp: ScheduledPostRead, espaco: str) -> dict[str, Any]:
    saida: dict[str, Any] = {"programado": sp.scheduled_uuid, "status": sp.status}
    if sp.discussion_uuid:
        saida["post"] = sp.discussion_uuid
        saida["url"] = url_do_post(espaco, sp.discussion_uuid)
    else:
        saida["quando_local"] = sp.publish_at_local
    return saida


async def _agendar(
    db,
    ctx: ContextoMcp,
    espaco: str,
    dados: ScheduledPostCreate,
    quando: Optional[str],
    acao_agora: str,
    *,
    note_uuid: Optional[str] = None,
) -> dict[str, Any]:
    # Só espaços da org desta conexão: de outra org é igual a um que não existe.
    await _espaco(db, ctx, espaco)
    imediato = quando is None
    dados.publish_at_local = quando
    with _recusando(MSG_ESPACO):
        lido = await servico_programados.agendar_post(
            request_de_sistema(),
            db,
            ctx.user,
            espaco,
            dados,
            created_via=VIA_MCP,
            connection_id=ctx.connection_id,
            note_uuid=note_uuid,
            imediato=imediato,
        )
    acao = acao_agora if imediato else ("aviso" if dados.is_aviso else "agendar")
    await registrar_acao(db, ctx, acao, lido.scheduled_uuid)
    return _resposta(lido, espaco)


# -- espaços ------------------------------------------------------------------


@ferramenta(
    description=(
        "Lista os espaços onde a pessoa pode publicar, com o código e o nome de cada um e se pode "
        "publicar avisos (só líderes). Com só a área Avisos, lista só os espaços onde ela publica avisos."
    )
)
async def espacos_onde_posso_publicar() -> list[dict[str, Any]]:
    async with sessao() as db:
        ctx = await contexto(db)
        exigir_alguma(ctx, ESCOPO_PUBLICAR, ESCOPO_AVISOS)
        so_avisos = ESCOPO_PUBLICAR not in ctx.escopos
        comunidades = (
            await db.execute(select(Community).where(Community.org_id == ctx.org_id).order_by(Community.name))
        ).scalars().all()
        saida = []
        for c in comunidades:
            try:
                await check_resource_access(request_de_sistema(), db, ctx.user, c.community_uuid, AccessAction.READ)
                await ensure_can_post(db, ctx.user_id, c)
            except HTTPException:
                continue
            posso_aviso = bool(await eh_lider_do_espaco(db, ctx.user_id, c))
            if so_avisos and not posso_aviso:
                continue
            saida.append({"espaco": c.community_uuid, "nome": c.name, "posso_aviso": posso_aviso})
        return saida


# -- publicar e agendar -------------------------------------------------------


@ferramenta(
    description=(
        "Publica um post num espaço (código de espacos_onde_posso_publicar). Sem 'quando', publica agora "
        "e devolve o código e o endereço (url) do post; com 'quando' (AAAA-MM-DDTHH:MM, horário de "
        "Brasília, de 5 minutos a 90 dias à frente) agenda. Limite de 20 publicações por dia. "
        "Pode levar uma imagem na mesma chamada (alt: texto alternativo, opcional; só no post que sai na "
        "hora). " + _DESCRICAO_IMAGEM + " Texto em " + FORMATO_MARKDOWN
    )
)
async def publicar_post(
    espaco: str,
    titulo: str,
    texto: str,
    quando: Optional[str] = None,
    imagem_base64: Optional[str] = None,
    imagem_url: Optional[str] = None,
    tipo: Optional[str] = None,
    alt: Optional[str] = None,
) -> dict[str, Any]:
    conteudo = _tiptap(texto)
    _so_uma_imagem(imagem_base64, imagem_url)
    dados_imagem = _dados_da_imagem(imagem_base64, tipo) if imagem_base64 is not None else None
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_PUBLICAR)
        await _exigir_aceite(db, ctx)
        await _conferir_limite(db, ctx, ACOES_PUBLICACAO, LIMITE_PUBLICACOES_DIA)
        limpa = None
        if dados_imagem is not None or imagem_url is not None:
            # Tudo da imagem antes de publicar: recusa não deixa post nem agendamento.
            await _conferir_limite(db, ctx, ACOES_IMAGEM, LIMITE_IMAGENS_DIA)
            if imagem_url is not None:
                dados_imagem, tipo = await _baixar(imagem_url, tipo)
            limpa = _limpa(dados_imagem, tipo or "")
        dados = ScheduledPostCreate(title=titulo, content=conteudo, label="general")
        resposta = await _agendar(db, ctx, espaco, dados, quando, "publicar")
        if limpa is not None:
            resposta.update(await _imagem_no_que_saiu(db, ctx, resposta, limpa, tipo or "", alt))
        return _avisar_imagem_no_texto(resposta, texto)


async def _imagem_no_que_saiu(
    db, ctx: ContextoMcp, resposta: dict[str, Any], limpa: imagens.ImagemLimpa, tipo: str, alt: Optional[str]
) -> dict[str, Any]:
    """Imagem de ``publicar_post``: no post que saiu agora (com o alt) ou no agendamento.

    O post (ou o agendamento) já existe: falha aqui só custa a imagem, e a resposta avisa.
    Não conta como edição do post.
    """
    chave: Optional[str] = None
    try:
        if "post" in resposta:
            discussion = (
                await db.execute(select(Discussion).where(Discussion.discussion_uuid == resposta["post"]))
            ).scalars().one()
            conteudo, chave = await imagens.anexar_imagem_com_arquivo(db, discussion, limpa, tipo, None, alt=alt)
            discussion.content = conteudo
            db.add(discussion)
            await db.commit()
            alvo, extra = resposta["post"], {}
        else:
            linha = (
                await db.execute(select(ScheduledPost).where(ScheduledPost.scheduled_uuid == resposta["programado"]))
            ).scalars().one()
            await imagens.guardar_imagem_de_programado(db, linha, limpa, tipo)
            alvo, extra = resposta["programado"], ({"aviso": MSG_ALT_AGENDADO} if imagens.texto_alternativo(alt) else {})
    except Exception:
        logger.exception("Imagem de publicar_post não entrou (%s)", resposta.get("programado"))
        await db.rollback()
        if chave is not None and not await _arquivo_em_uso(db, chave):
            await imagens.apagar_arquivo(chave)
        return {"imagem_anexada": False, "aviso": MSG_IMAGEM_NAO_SAIU if "post" in resposta else MSG_IMAGEM_NAO_GUARDADA}
    await registrar_acao(db, ctx, "imagem", alvo)
    return {"imagem_anexada": True, **extra}


@ferramenta(
    description=(
        "Publica uma nota do Caderno (código de caderno_buscar ou caderno_notas_do_dia) como post num "
        "espaço, com o texto atual da nota. Sem 'quando', publica agora; com 'quando' "
        "(AAAA-MM-DDTHH:MM, horário de Brasília) agenda. Precisa das áreas Publicar e Ler o Caderno."
    )
)
async def publicar_nota_do_caderno(nota: str, espaco: str, quando: Optional[str] = None) -> dict[str, Any]:
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_PUBLICAR, ESCOPO_CADERNO)
        await _exigir_aceite(db, ctx)
        await _conferir_limite(db, ctx, ACOES_PUBLICACAO, LIMITE_PUBLICACOES_DIA)
        existe = (
            await db.execute(
                select(Note.id).where(
                    Note.note_uuid == nota,
                    Note.user_id == ctx.user_id,
                    Note.org_id == ctx.org_id,
                    Note.deleted_at.is_(None),  # type: ignore[union-attr]
                )
            )
        ).first()
        if existe is None:
            raise RecusaMcp(MSG_NOTA)
        # Título, texto e rótulo vêm da nota na hora de sair (rótulo vazio: o padrão da nota).
        dados = ScheduledPostCreate(title="", content="", label="")
        return await _agendar(db, ctx, espaco, dados, quando, "publicar", note_uuid=nota)


@ferramenta(
    description=(
        "Publica um aviso fixado num espaço (só líderes do espaço) e notifica os membros. Sem 'quando', "
        "publica agora; com 'quando' (AAAA-MM-DDTHH:MM, horário de Brasília) agenda. "
        "No máximo 3 avisos por dia em cada espaço. Texto em " + FORMATO_MARKDOWN
    )
)
async def publicar_aviso(espaco: str, titulo: str, texto: str, quando: Optional[str] = None) -> dict[str, Any]:
    conteudo = _tiptap(texto)
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_AVISOS)
        await _exigir_aceite(db, ctx)
        await _conferir_limite(db, ctx, ACOES_PUBLICACAO, LIMITE_PUBLICACOES_DIA)
        comunidade = await _espaco(db, ctx, espaco)
        if not await eh_lider_do_espaco(db, ctx.user_id, comunidade):
            raise RecusaMcp(MSG_SO_LIDER)
        dados = ScheduledPostCreate(title=titulo, content=conteudo, label="general", is_aviso=True)
        return _avisar_imagem_no_texto(await _agendar(db, ctx, espaco, dados, quando, "aviso"), texto)


# -- programados --------------------------------------------------------------


@ferramenta(
    description=(
        "Edita um post ou aviso agendado que ainda não saiu (código de meus_programados; aviso precisa "
        "da área Avisos): título, texto "
        "(Markdown) e/ou horário (AAAA-MM-DDTHH:MM, Brasília). Se o agendamento vinha de uma nota e "
        "o texto for trocado, ele deixa de acompanhar a nota. Texto em " + FORMATO_MARKDOWN
    )
)
async def editar_programado(
    programado: str, titulo: Optional[str] = None, texto: Optional[str] = None, quando: Optional[str] = None
) -> dict[str, Any]:
    if titulo is None and texto is None and quando is None:
        raise RecusaMcp(MSG_NADA_A_EDITAR)
    conteudo = _tiptap(texto) if texto is not None else None
    async with sessao() as db:
        ctx = await _contexto_de_programados(db)
        linha = await _meu_programado(db, ctx, programado)
        era_nota = linha.source == SOURCE_NOTA
        with _recusando(MSG_PROGRAMADO):
            lido = await servico_programados.editar_programado(
                db, ctx.user, programado,
                ScheduledPostUpdate(title=titulo, content=conteudo, publish_at_local=quando),
            )
        await registrar_acao(db, ctx, "editar_programado", lido.scheduled_uuid)
        saida: dict[str, Any] = {
            "programado": lido.scheduled_uuid,
            "titulo": lido.title,
            "quando_local": lido.publish_at_local,
            "status": lido.status,
        }
        if era_nota and conteudo is not None:
            saida["aviso"] = MSG_AVISO_NOTA
        return _avisar_imagem_no_texto(saida, texto)


@ferramenta(
    description=(
        "Cancela um post ou aviso agendado que ainda não saiu (código de meus_programados; aviso precisa "
        "da área Avisos)."
    )
)
async def cancelar_programado(programado: str) -> dict[str, Any]:
    async with sessao() as db:
        ctx = await _contexto_de_programados(db)
        linha = await _meu_programado(db, ctx, programado)
        with _recusando(MSG_PROGRAMADO):
            lido = await servico_programados.cancelar_programado(db, ctx.user, programado)
        await imagens.descartar_imagens_do_programado(db, linha)
        await registrar_acao(db, ctx, "cancelar_programado", lido.scheduled_uuid)
        return {"programado": lido.scheduled_uuid, "status": lido.status}


@ferramenta(
    description=(
        "Anexa uma imagem a um post ou aviso agendado que ainda não saiu (aviso precisa da área Avisos); "
        "ela entra no fim do texto quando o post for publicado. " + _DESCRICAO_IMAGEM
    )
)
async def anexar_imagem(
    programado: str, imagem_base64: Optional[str] = None, tipo: Optional[str] = None, imagem_url: Optional[str] = None
) -> dict[str, Any]:
    _so_uma_imagem(imagem_base64, imagem_url)
    if imagem_base64 is None and imagem_url is None:
        raise RecusaMcp(MSG_SEM_IMAGEM)
    dados = _dados_da_imagem(imagem_base64, tipo) if imagem_base64 is not None else None
    async with sessao() as db:
        ctx = await _contexto_de_programados(db)
        linha = await _meu_programado(db, ctx, programado)
        if linha.status != STATUS_PENDENTE:
            raise RecusaMcp(MSG_SO_PENDENTE_IMAGEM)
        await _conferir_limite(db, ctx, ACOES_IMAGEM, LIMITE_IMAGENS_DIA)
        if imagem_url is not None:
            dados, tipo = await _baixar(imagem_url, tipo)
        try:
            await imagens.guardar_imagem_de_programado(db, linha, dados, tipo or "")
        except ValueError as exc:
            raise RecusaMcp(str(exc)) from None
        await registrar_acao(db, ctx, "imagem", linha.scheduled_uuid)
        return {"programado": linha.scheduled_uuid, "anexada": True}


# -- meus posts ---------------------------------------------------------------


@ferramenta(
    description=(
        "Edita um post publicado da própria pessoa (código de meus_posts): título, texto (Markdown) e/ou uma "
        "imagem (alt: texto alternativo, opcional). " + _DESCRICAO_IMAGEM + " Tudo numa só "
        "edição; cada post aceita um número limitado de edições (veja meus_posts). O texto novo substitui "
        "o post inteiro: para mudar só uma parte, parta do texto de ler_post (as imagens que o post já tem, "
        "linhas ![...](caderno:anexo/...), voltam como imagem). Texto em " + FORMATO_MARKDOWN
    )
)
async def editar_post(
    post: str,
    titulo: Optional[str] = None,
    texto: Optional[str] = None,
    imagem_base64: Optional[str] = None,
    tipo: Optional[str] = None,
    imagem_url: Optional[str] = None,
    alt: Optional[str] = None,
) -> dict[str, Any]:
    if titulo is None and texto is None and imagem_base64 is None and imagem_url is None:
        raise RecusaMcp(MSG_NADA_A_EDITAR)
    _so_uma_imagem(imagem_base64, imagem_url)
    if texto is not None:
        _tiptap(texto)  # texto longo demais: recusa antes de abrir a sessão
    dados = _dados_da_imagem(imagem_base64, tipo) if imagem_base64 is not None else None
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_POSTS_MEUS)
        await _exigir_aceite(db, ctx)
        discussion = (
            await db.execute(
                select(Discussion).where(
                    Discussion.discussion_uuid == post,
                    Discussion.author_id == ctx.user_id,
                    Discussion.org_id == ctx.org_id,
                    # Post privado é o Caderno (N30): nunca é editado por aqui.
                    Discussion.visibility == DISCUSSION_VISIBILITY_PUBLIC,
                )
            )
        ).scalars().first()
        if discussion is None:
            raise RecusaMcp(MSG_POST)
        # As imagens que o post já tem voltam como imagem (ida e volta com ler_post).
        permitidas = imagens_do_conteudo(discussion.content)
        conteudo = _tiptap(texto, permitidas) if texto is not None else None
        if dados is not None or imagem_url is not None:
            await _conferir_limite(db, ctx, ACOES_IMAGEM, LIMITE_IMAGENS_DIA)
        # Antes de gravar (ou baixar) qualquer arquivo: a edição precisa poder acontecer.
        if edicoes_restantes(discussion, ctx.user_id) == 0:
            raise RecusaMcp(MSG_LIMITE_EDICOES)
        if imagem_url is not None:
            dados, tipo = await _baixar(imagem_url, tipo)
        arquivo: Optional[str] = None
        try:
            with _recusando(MSG_POST):
                await validate_discussion_content(
                    titulo if titulo is not None else discussion.title,
                    conteudo if conteudo is not None else (discussion.content or ""),
                    discussion.community_id,
                    db,
                )
            if dados is not None:
                conteudo, arquivo = await imagens.anexar_imagem_com_arquivo(
                    db, discussion, dados, tipo or "", conteudo, alt=alt
                )
            with _recusando(MSG_POST):
                # Uma única chamada: título, texto e imagem contam como uma edição.
                await update_discussion(
                    request_de_sistema(), post, DiscussionUpdate(title=titulo, content=conteudo), ctx.user, db
                )
        except BaseException as exc:
            await db.rollback()
            # Se a edição já foi gravada (falha depois do commit), o anexo existe e o arquivo fica.
            if arquivo is not None and not await _arquivo_em_uso(db, arquivo):
                await imagens.apagar_arquivo(arquivo)
            if isinstance(exc, ValueError):
                raise RecusaMcp(str(exc)) from None
            raise
        await registrar_acao(db, ctx, "editar_post", post)
        if dados is not None:
            await registrar_acao(db, ctx, "imagem", post)
        await db.refresh(discussion)
        espaco_uuid = (
            await db.execute(select(Community.community_uuid).where(Community.id == discussion.community_id))
        ).scalar_one()
        return _avisar_imagem_no_texto({
            "post": post,
            "titulo": discussion.title,
            "edicoes_restantes": edicoes_restantes(discussion, ctx.user_id),
            "url": url_do_post(espaco_uuid, post),
        }, texto, permitidas)


# -- despublicar e republicar -------------------------------------------------
#
# Despublicar usa o mesmo caminho do site (``set_discussion_visibility`` para
# ``private``, decisão N30): o post sai do feed, do espaço, da busca, do link e
# das notificações de todo mundo e fica só para o autor, no Caderno; comentários
# e reações ficam guardados. É em duas chamadas: a primeira só mostra o resumo e
# devolve um código de confirmação (preso à pessoa, à conexão e ao post, vale
# uma vez, por :data:`CONFIRMACAO_TTL` segundos); só a segunda, com
# ``confirmar=true`` e o código, tira do ar. Os códigos ficam em memória, como o
# limite por minuto (produção roda um processo só): reiniciar a API invalida os
# pendentes, e basta pedir o resumo de novo.
#
# Republicar desfaz só o que o assistente despublicou (há um ``mcp_action`` de
# despublicar desse post pela pessoa): um post privado que nunca saiu por aqui
# é do Caderno e fica onde está. Volta como era (mesma data de criação, fixado
# se estava), sem anunciar nem notificar de novo, sem contar como publicação do
# dia nem como edição; passa de novo pelos filtros do espaço.

MSG_CONFIRMACAO = (
    "Confirmação inválida, já usada ou vencida: chame despublicar_post sem confirmar para ver o resumo "
    "e receber um código novo."
)
CONFIRMACAO_TTL = 600
_MAX_CONFIRMACOES = 1000
ACOES_DESPUBLICAR = ("despublicar_post", "despublicar_post_fixado")

_confirmacoes: dict[str, tuple[int, int, str, float]] = {}


def _agora_monotonico() -> float:
    return time.monotonic()


def limpar_confirmacoes() -> None:
    _confirmacoes.clear()


def _nova_confirmacao(ctx: ContextoMcp, post: str) -> str:
    agora = _agora_monotonico()
    for codigo, (*_resto, expira) in list(_confirmacoes.items()):
        if expira <= agora:
            del _confirmacoes[codigo]
    while len(_confirmacoes) >= _MAX_CONFIRMACOES:
        del _confirmacoes[next(iter(_confirmacoes))]
    codigo = secrets.token_urlsafe(16)
    _confirmacoes[codigo] = (ctx.user_id, ctx.connection_id, post, agora + CONFIRMACAO_TTL)
    return codigo


def _usar_confirmacao(ctx: ContextoMcp, post: str, codigo: Optional[str]) -> bool:
    """Consome o código se for desta pessoa, desta conexão e deste post (e não venceu)."""
    guardado = _confirmacoes.get(codigo or "")
    if guardado is None or guardado[:3] != (ctx.user_id, ctx.connection_id, post):
        return False
    del _confirmacoes[codigo]
    return guardado[3] > _agora_monotonico()


async def _meu_post_publico(db, ctx: ContextoMcp, post: str) -> Discussion:
    discussion = (
        await db.execute(
            select(Discussion).where(
                Discussion.discussion_uuid == post,
                Discussion.author_id == ctx.user_id,
                Discussion.org_id == ctx.org_id,
                Discussion.visibility == DISCUSSION_VISIBILITY_PUBLIC,
            )
        )
    ).scalars().first()
    if discussion is None:
        raise RecusaMcp(MSG_POST)
    return discussion


async def _contar(db, modelo, discussion_id: int) -> int:
    return int((await db.execute(
        select(func.count()).select_from(modelo).where(modelo.discussion_id == discussion_id)
    )).scalar_one())


@ferramenta(
    description=(
        "Despublica um post da própria pessoa (código de meus_posts): ele sai do ar para todo mundo (feed, "
        "espaço, busca, link e notificações) e fica só para ela, no Caderno; comentários e reações ficam "
        "guardados. Reversível com republicar_post. Em duas chamadas: sem confirmar (ou confirmar=false), "
        "não muda nada e devolve um resumo (título, espaço, data, comentários, reações, o que acontece, como "
        "desfazer) e um código de confirmação; mostre o resumo à pessoa e, só com o sim dela, chame de novo "
        "com confirmar=true e confirmacao=<código> (vale uma vez, para este post, por 10 minutos)."
    )
)
async def despublicar_post(post: str, confirmar: bool = False, confirmacao: Optional[str] = None) -> dict[str, Any]:
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_POSTS_MEUS)
        await _exigir_aceite(db, ctx)
        discussion = await _meu_post_publico(db, ctx, post)
        comunidade = (
            await db.execute(select(Community).where(Community.id == discussion.community_id))
        ).scalars().one()
        if not confirmar:
            codigo = _nova_confirmacao(ctx, post)
            expira = datetime.now(_TZ) + timedelta(seconds=CONFIRMACAO_TTL)
            return {
                "confirmado": False,
                "post": post,
                "titulo": discussion.title,
                "espaco": comunidade.name,
                "criado_em": data_hora_brasilia(discussion.creation_date),
                "comentarios": await _contar(db, DiscussionComment, discussion.id),
                "reacoes": await _contar(db, DiscussionReaction, discussion.id),
                "fixado": bool(discussion.is_pinned),
                "o_que_acontece": (
                    "O post sai do ar para todo mundo: some do feed, do espaço, da busca, do link e das "
                    "notificações, e fica só para você, no seu Caderno. Comentários e reações ficam guardados "
                    "(escondidos enquanto ele estiver fora do ar)."
                    + (" Ele deixa de ficar fixado até ser republicado." if discussion.is_pinned else "")
                ),
                "como_desfazer": (
                    f"republicar_post com post={post}: volta como estava (mesma data, comentários e reações), "
                    "sem notificar ninguém de novo e sem contar como publicação nem como edição."
                ),
                "confirmacao": codigo,
                "expira_em": expira.isoformat(timespec="seconds"),
                "para_confirmar": "Chame despublicar_post de novo com confirmar=true e este código em confirmacao.",
            }
        if not _usar_confirmacao(ctx, post, confirmacao):
            raise RecusaMcp(MSG_CONFIRMACAO)
        fixado = bool(discussion.is_pinned)
        with _recusando(MSG_POST):
            await set_discussion_visibility(request_de_sistema(), post, DISCUSSION_VISIBILITY_PRIVATE, ctx.user, db)
        await registrar_acao(db, ctx, ACOES_DESPUBLICAR[1] if fixado else ACOES_DESPUBLICAR[0], post)
        return {
            "confirmado": True,
            "post": post,
            "status": "despublicado",
            "como_desfazer": f"republicar_post com post={post}",
        }


@ferramenta(
    description=(
        "Republica um post que o assistente despublicou (despublicar_post): ele volta ao ar como estava "
        "(mesma data, fixado se estava, comentários e reações), sem notificar ninguém de novo e sem contar "
        "como publicação do dia nem como edição. Só posts da própria pessoa."
    )
)
async def republicar_post(post: str) -> dict[str, Any]:
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_POSTS_MEUS)
        await _exigir_aceite(db, ctx)
        discussion = (
            await db.execute(
                select(Discussion).where(
                    Discussion.discussion_uuid == post,
                    Discussion.author_id == ctx.user_id,
                    Discussion.org_id == ctx.org_id,
                    Discussion.visibility == DISCUSSION_VISIBILITY_PRIVATE,
                )
            )
        ).scalars().first()
        ultima = None
        if discussion is not None:
            ultima = (
                await db.execute(
                    select(McpAction.action)
                    .where(
                        McpAction.user_id == ctx.user_id,
                        McpAction.target_uuid == post,
                        McpAction.action.in_(list(ACOES_DESPUBLICAR)),  # type: ignore[attr-defined]
                    )
                    .order_by(McpAction.id.desc())  # type: ignore[union-attr]
                    .limit(1)
                )
            ).scalars().first()
        # Privado que não saiu por aqui é do Caderno: a mesma resposta de um post que não existe.
        if discussion is None or ultima is None:
            raise RecusaMcp(MSG_POST)
        comunidade = (
            await db.execute(select(Community).where(Community.id == discussion.community_id))
        ).scalars().one()
        with _recusando(MSG_POST):
            # As mesmas regras de publicar no espaço, mas sem anunciar nem notificar de novo.
            await check_resource_access(
                request_de_sistema(), db, ctx.user, comunidade.community_uuid, AccessAction.READ
            )
            await validate_discussion_content(discussion.title, discussion.content or "", comunidade.id, db)
            await ensure_can_post(db, ctx.user_id, comunidade)
        discussion.visibility = DISCUSSION_VISIBILITY_PUBLIC
        discussion.update_date = str(datetime.now())
        if ultima == ACOES_DESPUBLICAR[1]:
            discussion.is_pinned = True
        db.add(discussion)
        await screen_discussion(db, discussion)
        await db.commit()
        await db.refresh(discussion)
        await indexar_discussao_seguro(db, discussion)
        await registrar_acao(db, ctx, "republicar_post", post)
        saida: dict[str, Any] = {
            "post": post,
            "status": "publicado",
            "url": url_do_post(comunidade.community_uuid, post),
        }
        if discussion.moderation_state is not None:
            saida["aviso"] = "O post voltou, mas o filtro do espaço o mandou para revisão da equipe."
        return saida
