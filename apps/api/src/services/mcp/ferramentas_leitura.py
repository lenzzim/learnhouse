"""Ferramentas MCP de leitura: Caderno, meus posts e meus posts programados (N58, parte 2, Task 5).

Só leem, e só dados da própria pessoa que conectou o assistente, na org em que
a conexão foi autorizada (``ctx.org_id``). Nenhuma devolve comentários, reações
com nomes ou dados de outros autores. Nota ou post de outra pessoa, de outra
org, ou nota na lixeira dão a mesma resposta de um uuid que não existe.

Cada ferramenta abre uma sessão, chama :func:`contexto` com a sua área e só
então toca nos dados. Falhas de serviços do site (``HTTPException`` em inglês)
nunca chegam ao cliente: viram :class:`RecusaMcp` com mensagem em português.

Formato das respostas (relatório do conector, 23/12/2026): texto em Markdown
pelo :data:`FORMATO_MARKDOWN`; datas e horas no horário de Brasília, em ISO com
o fuso (``2026-12-23T06:02:51-03:00``); post com ``url``; nota sem título com
um título provisório e ``sem_titulo: true``.
"""

import re
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any, Iterator, Optional
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlmodel import select

from src.db.communities.communities import Community
from src.db.communities.discussions import DISCUSSION_VISIBILITY_PUBLIC, Discussion
from src.db.communities.programados import FUSO
from src.services.biblia.versoes import VERSOES_LICENCIADAS
from src.services.communities.discussions import edicoes_restantes
from src.services.communities.programados import listar_meus_programados
from src.services.mcp.config import ESCOPO_AVISOS, ESCOPO_CADERNO, ESCOPO_POSTS_MEUS, ESCOPO_PUBLICAR, url_publica
from src.services.mcp.servidor import RecusaMcp, contexto, exigir_alguma, ferramenta, sessao
from src.services.notes import notes as servico_notas
from src.services.notes.parsing import parse_doc, tiptap_to_markdown

MSG_NOTA = "Nota não encontrada"
MSG_POST = "Post não encontrado"
MSG_DATA = "Data inválida: use o formato AAAA-MM-DD, por exemplo 2026-12-21."
MSG_FALHA = "Não foi possível concluir agora. Tente de novo em instantes."

LIMITE_BUSCA_PADRAO, LIMITE_BUSCA_MAX = 10, 25
LIMITE_POSTS_PADRAO, LIMITE_POSTS_MAX = 20, 50


@contextmanager
def _recusando(mensagem_404: str) -> Iterator[None]:
    """Converte ``HTTPException`` de serviço do site em recusa em português."""
    try:
        yield
    except HTTPException as exc:
        raise RecusaMcp(mensagem_404 if exc.status_code == 404 else MSG_FALHA) from None


def _dia(data: str) -> str:
    try:
        return date.fromisoformat((data or "").strip()).isoformat()
    except ValueError:
        raise RecusaMcp(MSG_DATA) from None


def _limite(valor: Optional[int], padrao: int, maximo: int) -> int:
    if valor is None:
        return padrao
    return max(1, min(int(valor), maximo))


# -- formato das respostas ----------------------------------------------------

# Vai nas descrições das ferramentas que leem ou recebem texto.
FORMATO_MARKDOWN = (
    "Markdown: # a ### títulos, **negrito**, *itálico*, listas - e 1., citações >, links [texto](https://...), "
    'marca-texto <mark data-cor="amarelo|laranja|verde|azul|rosa|grafite">texto</mark> (==texto== também vale, em verde) e '
    'cor do texto <span data-cor="amarelo|laranja|verde|azul|rosa|grafite">texto</span>. '
    "Citação bíblica é uma citação cuja última linha é '> — Livro 1:2 (SIGLA)'. Nas versões licenciadas "
    "(NVI, ARA, ARC, NTLH, NIV...) o Discipulei guarda só essa linha e o app mostra o texto ao vivo, por "
    "direitos autorais: o texto do versículo não vem aqui (veja citacoes_ao_vivo) e, ao reenviar, "
    "mantenha a linha como está para a citação continuar aparecendo."
)

_TZ = ZoneInfo(FUSO)
_LINHA_CITACAO = re.compile(r"^\s*[—–-]\s*([^()\n]+?)\s*\(([A-Za-z0-9]{2,8})\)\s*$")
_SIGLAS_LICENCIADAS = frozenset(v.sigla for v in VERSOES_LICENCIADAS)


def markdown(conteudo: Optional[str]) -> str:
    """Conteúdo do editor em Markdown, com o marca-texto num formato só (``<mark data-cor>``)."""
    return tiptap_to_markdown(conteudo or "", marca_html=True)


def _texto_do_no(no: dict) -> str:
    """Texto do nó como o ``textContent`` do editor (sem separadores)."""
    if no.get("type") == "text":
        return no.get("text") or ""
    return "".join(_texto_do_no(c) for c in no.get("content") or [] if isinstance(c, dict))


def citacoes_ao_vivo(conteudo: Optional[str]) -> list[str]:
    """Citações de versão licenciada ("João 3:16 (NVI)"): o conteúdo só tem a referência.

    Como o widget da citação viva (apps/web/components/Biblia/citacaoViva.ts):
    um blockquote cujo texto inteiro é "— Livro c:v (SIGLA)". Citação dentro de
    citação conta separada, como no Markdown (:func:`markdown`).
    """
    doc = parse_doc(conteudo or "")
    achadas: list[str] = []

    def conferir(trecho: list[dict]) -> None:
        m = _LINHA_CITACAO.match("".join(_texto_do_no(c) for c in trecho))
        if m and m.group(2).upper() in _SIGLAS_LICENCIADAS:
            achadas.append(f"{m.group(1)} ({m.group(2).upper()})")

    def visitar(no: dict) -> None:
        filhos = [c for c in no.get("content") or [] if isinstance(c, dict)]
        if no.get("type") != "blockquote":
            for c in filhos:
                visitar(c)
            return
        trecho: list[dict] = []
        for c in filhos:
            if c.get("type") == "blockquote":
                if trecho:
                    conferir(trecho)
                trecho = []
                visitar(c)
            else:
                trecho.append(c)
        if trecho:
            conferir(trecho)

    if doc is not None:
        visitar(doc)
    return achadas


def _com_texto(saida: dict[str, Any], conteudo: Optional[str]) -> dict[str, Any]:
    saida["texto"] = markdown(conteudo)
    ao_vivo = citacoes_ao_vivo(conteudo)
    if ao_vivo:
        saida["citacoes_ao_vivo"] = ao_vivo
    return saida


def titulo_da_nota(titulo: Optional[str], dia: Optional[str]) -> dict[str, Any]:
    """``titulo`` (provisório se vazio: "Sem título (22/12/2026)") e ``sem_titulo`` quando provisório."""
    if (titulo or "").strip():
        return {"titulo": titulo}
    try:
        quando = f" ({date.fromisoformat(dia or '').strftime('%d/%m/%Y')})"
    except ValueError:
        quando = ""
    return {"titulo": f"Sem título{quando}", "sem_titulo": True}


def data_hora_brasilia(valor: Optional[str]) -> Optional[str]:
    """Data e hora da API (texto; sem fuso = UTC, como o site lê) em ISO no horário de Brasília."""
    if not valor:
        return valor
    try:
        momento = datetime.fromisoformat(valor.strip())
    except ValueError:
        return valor
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(_TZ).isoformat(timespec="seconds")


def url_do_post(community_uuid: str, discussion_uuid: str) -> Optional[str]:
    """Endereço do post no site (``/community/<id>/discussion/<id>``, sem os prefixos dos uuids)."""
    base = url_publica()
    if not base:
        return None
    espaco = community_uuid.removeprefix("community_")
    post = discussion_uuid.removeprefix("discussion_")
    return f"{base}/community/{espaco}/discussion/{post}"


# -- Caderno ------------------------------------------------------------------


@ferramenta(
    description=(
        "Lê o Tempo com Deus (a nota devocional) de um dia, em Markdown. Só lê: não cria a nota. "
        "Data no formato AAAA-MM-DD. Se o dia não tem Tempo com Deus, devolve encontrado=false "
        "(uma nota comum que usou o modelo de TCD não conta: veja caderno_notas_do_dia). "
        + FORMATO_MARKDOWN
    )
)
async def caderno_tempo_com_deus(data: str) -> dict[str, Any]:
    dia = _dia(data)
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_CADERNO)
        try:
            nota = await servico_notas.get_tcd(db, ctx.user, ctx.org_id, dia)
        except HTTPException as exc:
            if exc.status_code == 404:
                return {"encontrado": False}
            raise RecusaMcp(MSG_FALHA) from None
        saida = {"encontrado": True, "nota": nota.note_uuid, **titulo_da_nota(nota.title, nota.tcd_date or dia)}
        _com_texto(saida, nota.content_json)
        saida["data"] = nota.tcd_date or dia
        return saida


@ferramenta(
    description=(
        "Lista as notas do Caderno de um dia (inclui o Tempo com Deus, se existir). "
        "Data no formato AAAA-MM-DD. Devolve o código, o título e o tipo de cada nota "
        "(tcd = Tempo com Deus, note = nota comum). Nota sem título vem com um título provisório e sem_titulo=true."
    )
)
async def caderno_notas_do_dia(data: str) -> list[dict[str, Any]]:
    dia = _dia(data)
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_CADERNO)
        with _recusando(MSG_NOTA):
            do_dia = await servico_notas.notes_of_day(db, ctx.user, ctx.org_id, dia)
        resumos = ([do_dia.tcd] if do_dia.tcd is not None else []) + list(do_dia.notes)
        return [
            {"nota": r.note_uuid, **titulo_da_nota(r.title, r.tcd_date or r.day), "tipo": r.kind}
            for r in resumos
        ]


@ferramenta(
    description=(
        "Busca no Caderno por palavras do título ou do texto. Não olha a lixeira. "
        "Devolve até 25 notas (padrão 10) com o código, o título e um trecho."
    )
)
async def caderno_buscar(texto: str, limite: int = LIMITE_BUSCA_PADRAO) -> list[dict[str, Any]]:
    if not (texto or "").strip():
        raise RecusaMcp("Informe o que buscar no Caderno.")
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_CADERNO)
        with _recusando(MSG_NOTA):
            achadas = await servico_notas.list_notes(
                db, ctx.user, ctx.org_id, q=texto, page=1, limit=_limite(limite, LIMITE_BUSCA_PADRAO, LIMITE_BUSCA_MAX)
            )
        return [
            {"nota": r.note_uuid, **titulo_da_nota(r.title, r.tcd_date or r.day), "trecho": r.excerpt}
            for r in achadas.items
        ]


@ferramenta(
    description=(
        "Lê uma nota do Caderno pelo código (veja caderno_buscar ou caderno_notas_do_dia), em Markdown. "
        + FORMATO_MARKDOWN
    )
)
async def caderno_ler_nota(nota: str) -> dict[str, Any]:
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_CADERNO)
        with _recusando(MSG_NOTA):
            lida = await servico_notas.get_note(db, ctx.user, nota)
        if lida.deleted_at or lida.org_id != ctx.org_id:
            raise RecusaMcp(MSG_NOTA)
        saida = {"nota": lida.note_uuid, **titulo_da_nota(lida.title, lida.tcd_date or lida.day)}
        _com_texto(saida, lida.content_json)
        saida["data"] = lida.tcd_date or lida.day
        return saida


# -- Posts --------------------------------------------------------------------


@ferramenta(
    description=(
        "Lista os posts publicados que a própria pessoa escreveu, do mais novo ao mais antigo "
        "(posts privados são do Caderno e não aparecem aqui). "
        "Pode filtrar por espaço (código) e limitar a quantidade (padrão 20, máximo 50). "
        "Mostra quantas edições ainda restam em cada post, a data de criação (ISO, horário de Brasília) "
        "e o endereço (url)."
    )
)
async def meus_posts(espaco: Optional[str] = None, limite: int = LIMITE_POSTS_PADRAO) -> list[dict[str, Any]]:
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_POSTS_MEUS)
        consulta = (
            select(Discussion, Community.name, Community.community_uuid)
            .join(Community, Community.id == Discussion.community_id)
            .where(
                Discussion.author_id == ctx.user_id,
                Discussion.org_id == ctx.org_id,
                Discussion.visibility == DISCUSSION_VISIBILITY_PUBLIC,
            )
        )
        if espaco:
            consulta = consulta.where(Community.community_uuid == espaco)
        consulta = consulta.order_by(Discussion.creation_date.desc(), Discussion.id.desc()).limit(  # type: ignore[attr-defined]
            _limite(limite, LIMITE_POSTS_PADRAO, LIMITE_POSTS_MAX)
        )
        linhas = (await db.execute(consulta)).all()
        return [
            {
                "post": d.discussion_uuid,
                "titulo": d.title,
                "espaco": nome,
                "criado_em": data_hora_brasilia(d.creation_date),
                "edicoes_restantes": edicoes_restantes(d, ctx.user_id),
                "url": url_do_post(espaco_uuid, d.discussion_uuid),
            }
            for d, nome, espaco_uuid in linhas
        ]


@ferramenta(
    description=(
        "Lê um post publicado da própria pessoa pelo código (veja meus_posts), com o texto em Markdown "
        "e o endereço (url). " + FORMATO_MARKDOWN
    )
)
async def ler_post(post: str) -> dict[str, Any]:
    async with sessao() as db:
        ctx = await contexto(db, ESCOPO_POSTS_MEUS)
        linha = (
            await db.execute(
                select(Discussion, Community.name, Community.community_uuid)
                .join(Community, Community.id == Discussion.community_id)
                .where(
                    Discussion.discussion_uuid == post,
                    Discussion.author_id == ctx.user_id,
                    Discussion.org_id == ctx.org_id,
                    Discussion.visibility == DISCUSSION_VISIBILITY_PUBLIC,
                )
            )
        ).first()
        if linha is None:
            raise RecusaMcp(MSG_POST)
        d, nome, espaco_uuid = linha
        saida = _com_texto({"post": d.discussion_uuid, "titulo": d.title}, d.content)
        saida.update(
            espaco=nome,
            edicoes_restantes=edicoes_restantes(d, ctx.user_id),
            fixado=bool(d.is_pinned),
            url=url_do_post(espaco_uuid, d.discussion_uuid),
        )
        return saida


@ferramenta(
    description=(
        "Lista os posts e avisos agendados da própria pessoa que ainda não saíram (sem o texto): "
        "título, espaço, horário de Brasília, situação, se é aviso e de onde veio. "
        "Avisos só aparecem com a área Avisos."
    )
)
async def meus_programados() -> list[dict[str, Any]]:
    async with sessao() as db:
        ctx = await contexto(db)
        exigir_alguma(ctx, ESCOPO_POSTS_MEUS, ESCOPO_PUBLICAR, ESCOPO_AVISOS)
        with _recusando("Agendamento não encontrado"):
            agendados = await listar_meus_programados(db, ctx.user, ctx.org_id, False)
        # Só as linhas que esta conexão pode gerir: aviso (fixado, notifica) só com a área Avisos.
        if ESCOPO_AVISOS in ctx.escopos:
            visiveis = agendados if ctx.escopos & {ESCOPO_POSTS_MEUS, ESCOPO_PUBLICAR} else [
                p for p in agendados if p.is_aviso
            ]
        else:
            visiveis = [p for p in agendados if not p.is_aviso]
        return [
            {
                "programado": p.scheduled_uuid,
                "titulo": p.title,
                "espaco": p.community_name,
                "quando_local": p.publish_at_local,
                "status": p.status,
                "aviso": p.is_aviso,
                "origem": p.source,
            }
            for p in visiveis
        ]
