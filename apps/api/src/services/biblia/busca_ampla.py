"""Busca ampla na Bíblia: todas as versões abertas de uma vez.

Regra (docs/superpowers/specs/2026-12-24-busca-ampla-design.md):

- a consulta é interpretada em cada idioma das versões abertas, sem as
  palavras vazias; ``n`` = palavras que contam naquela versão;
- entra o versículo que bate pelo menos ``minimo_palavras(n)`` palavras e
  todas as frases, na mesma versão;
- ``-exclusão`` vale por versículo: se qualquer versão aberta dele tem a
  palavra, ele sai;
- um resultado por versículo: mais palavras, depois relevância, depois a
  ordem de ``VERSOES_ABERTAS``.

No PostgreSQL a regra roda num SQL só (``sql_ampla``); no SQLite dos testes,
em Python, com palavras inteiras (sem stemming).
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

from sqlalchemy import and_, text
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.busca_biblica import BibleVerse
from src.services.biblia.busca import (
    ABERTA_DO_IDIOMA,
    DICIONARIOS,
    MAX_POR_PAGINA,
    POR_ID,
    VERSOES_ABERTAS,
    BuscaBibliaResultado,
    Consulta,
    VersiculoEncontrado,
    _referencia,
    buscar_aberta,
    destacar,
    interpretar,
    normalizar,
    textos_abertos,
)

logger = logging.getLogger(__name__)

_ORDEM_VERSAO = {v: i for i, v in enumerate(VERSOES_ABERTAS)}
_PALAVRA = re.compile(r"\w+", re.UNICODE)


def minimo_palavras(total: int) -> int:
    """Todas até 2 palavras; acima disso, 60% (para cima)."""
    return total if total <= 2 else math.ceil(0.6 * total)


@dataclass
class Achado:
    livro: str
    capitulo: int
    verso: int
    versao: str
    texto: str
    ordem_livro: int
    palavras: int
    total_palavras: int
    rank: float = 0.0


def consultas_por_idioma(consulta: str) -> Dict[str, Consulta]:
    """A consulta interpretada em cada idioma das versões abertas (sem as vazias)."""
    out: Dict[str, Consulta] = {}
    for idioma in DICIONARIOS:
        c = interpretar(consulta, idioma, sem_vazias=True)
        if c.termos or c.frases:
            out[idioma] = c
    return out


def escolher_por_versiculo(achados: Iterable[Achado]) -> List[Achado]:
    melhor: Dict[tuple, Achado] = {}
    for a in achados:
        k = (a.livro, a.capitulo, a.verso)
        atual = melhor.get(k)
        if atual is None or _chave_melhor(a) < _chave_melhor(atual):
            melhor[k] = a
    return list(melhor.values())


def _chave_melhor(a: Achado) -> tuple:
    # todas as palavras primeiro (o total varia por versão), depois a maioria
    return (a.palavras != a.total_palavras, -a.palavras, -a.rank, _ORDEM_VERSAO.get(a.versao, len(_ORDEM_VERSAO)))


def ordenar(achados: List[Achado], ordem: str) -> List[Achado]:
    if ordem == "canonica":
        return sorted(achados, key=lambda a: (a.ordem_livro, a.capitulo, a.verso))
    return sorted(
        achados,
        key=lambda a: (a.palavras != a.total_palavras, -a.palavras, -a.rank, a.ordem_livro, a.capitulo, a.verso),
    )


# ---------------------------------------------------------------------------
# Caminho dos testes (SQLite): a regra em Python
# ---------------------------------------------------------------------------


def _palavras(texto: str) -> List[str]:
    return _PALAVRA.findall(normalizar(texto))


def _bate(termo, palavras: List[str]) -> bool:
    if termo.prefixo:
        return any(p.startswith(termo.palavra) for p in palavras)
    formas = [termo.palavra, *(normalizar(v) for v in termo.variacoes)]
    conjunto = set(palavras)
    # forma com espaço ("vida eterna", faceta de tema): todas as palavras no versículo
    return any(all(x in conjunto for x in f.split()) for f in formas)


def _tem_frase(frase: str, palavras: List[str]) -> bool:
    alvo = " " + " ".join(_palavras(frase)) + " "
    return alvo.strip() != "" and alvo in " " + " ".join(palavras) + " "


async def _ampla_like(
    db: AsyncSession, consultas: Dict[str, Consulta], testamento: Optional[str], livro: Optional[str]
) -> List[Achado]:
    """Recuo portátil (SQLite dos testes): lê as versões abertas e aplica a regra em Python.

    Carrega todos os versículos que passam nos filtros: só serve para bancos de
    teste pequenos (produção usa ``_ampla_postgres``).
    """
    if not consultas:
        return []
    cond = [BibleVerse.version.in_(list(VERSOES_ABERTAS))]  # type: ignore[attr-defined]
    if livro and livro.upper() in POR_ID:
        cond.append(BibleVerse.book == livro.upper())
    elif testamento == "AT":
        cond.append(BibleVerse.book_order < 39)
    elif testamento == "NT":
        cond.append(BibleVerse.book_order >= 39)
    linhas = (await db.execute(select(BibleVerse).where(and_(*cond)))).scalars().all()

    excluir = {e for c in consultas.values() for e in c.excluir}
    fora = set()
    achados: List[Achado] = []
    for r in linhas:
        palavras = _palavras(r.text)
        ref = (r.book, r.chapter, r.verse)
        if excluir and excluir.intersection(palavras):
            fora.add(ref)
            continue
        c = consultas.get(VERSOES_ABERTAS[r.version])
        if c is None or not all(_tem_frase(f, palavras) for f in c.frases):
            continue
        total = len(c.termos)
        n = sum(1 for t in c.termos if _bate(t, palavras))
        minimo = c.minimo if c.minimo is not None else minimo_palavras(total)
        if total and n < minimo:
            continue
        if c.essenciais and not any(_bate(t, palavras) for t in c.termos[: c.essenciais]):
            continue
        achados.append(Achado(r.book, r.chapter, r.verse, r.version, r.text, r.book_order, n, total))
    return escolher_por_versiculo(a for a in achados if (a.livro, a.capitulo, a.verso) not in fora)


# ---------------------------------------------------------------------------
# PostgreSQL: a regra num SQL só
# ---------------------------------------------------------------------------


@dataclass
class SqlAmpla:
    pagina: str
    contagem: str
    params: Dict[str, object]


def sql_ampla(
    consultas: Dict[str, Consulta],
    testamento: Optional[str],
    livro: Optional[str],
    ordem: str,
    page: int,
    limit: int,
) -> Optional[SqlAmpla]:
    """SQL da busca ampla (texto + parâmetros). ``None`` se não há o que buscar.

    A consulta do usuário só entra nos parâmetros; no texto, só dicionários de
    ``DICIONARIOS`` e ids de ``VERSOES_ABERTAS``.
    """
    params: Dict[str, object] = {"limit": limit, "offset": (page - 1) * limit}

    def par(valor: object) -> str:
        k = f"p{len(params)}"
        params[k] = valor
        return f":{k}"

    def versoes_do(idioma: str) -> str:
        return ", ".join(par(v) for v, l in VERSOES_ABERTAS.items() if l == idioma)

    if livro and livro.upper() in POR_ID:
        filtro = f" AND v.book = {par(livro.upper())}"
    elif testamento == "AT":
        filtro = " AND v.book_order < 39"
    elif testamento == "NT":
        filtro = " AND v.book_order >= 39"
    else:
        filtro = ""

    # Cada tsquery é calculada uma vez, numa CTE de uma linha por idioma (como
    # o `WITH q` de `_buscar_postgres`): nada de recalcular por linha num plano
    # genérico de statement preparado.
    ctes: List[str] = []
    blocos: List[str] = []
    for idioma, c in consultas.items():
        dic = DICIONARIOS[idioma]  # lista fechada
        cols: List[str] = []
        termos: List[str] = []
        essenciais: List[str] = []  # facetas do tema: pelo menos uma precisa bater
        for i, t in enumerate(c.termos):
            if t.prefixo:
                raiz = re.sub(r"[^a-z0-9]", "", t.palavra)
                if not raiz:
                    continue
                expr = f"to_tsquery('{dic}', {par(raiz)} || ':*')"
            else:
                expr = " || ".join(
                    f"plainto_tsquery('{dic}', discipulei_unaccent({par(x)}))" for x in [t.palavra, *t.variacoes]
                )
            nome = f"t{len(termos)}"
            cols.append(f"{expr} AS {nome}")
            termos.append(f"q.{nome}")
            if c.essenciais and i < c.essenciais:
                essenciais.append(f"q.{nome}")
        frases: List[str] = []
        for f in c.frases:
            nome = f"f{len(frases)}"
            cols.append(f"phraseto_tsquery('{dic}', discipulei_unaccent({par(f)})) AS {nome}")
            frases.append(f"q.{nome}")
        if not cols:
            continue
        cte = f"q_{idioma}"
        if termos:
            # `alguma` = OR dos termos; alias da mesma SELECT não vale, daí o `s`
            alguma = " || ".join(f"s.{n[2:]}" for n in termos)
            ctes.append(f"{cte} AS (SELECT s.*, {alguma} AS alguma FROM (SELECT {', '.join(cols)}) s)")
        else:
            ctes.append(f"{cte} AS (SELECT {', '.join(cols)})")
        where = [f"v.version IN ({versoes_do(idioma)})"] + [f"v.tsv @@ {f}" for f in frases]
        if termos:
            # termos que o dicionário reduz a nada (palavras vazias) não contam
            where.append("(v.tsv @@ q.alguma" + (" OR numnode(q.alguma) = 0" if frases else "") + ")")
            palavras = " + ".join(f"(CASE WHEN numnode({q}) > 0 AND v.tsv @@ {q} THEN 1 ELSE 0 END)" for q in termos)
            total = " + ".join(f"(CASE WHEN numnode({q}) > 0 THEN 1 ELSE 0 END)" for q in termos)
            rank = "ts_rank_cd(v.tsv, q.alguma)"
        else:
            palavras = total = "0"
            rank = f"ts_rank_cd(v.tsv, {' && '.join(frases)})"
        # quantos termos bastam: o da consulta (tema: 1) ou todos até 2, depois 60%
        if c.minimo is not None:
            minimo = f"CAST({par(int(c.minimo))} AS integer)"
        else:
            minimo = f"CAST(CASE WHEN ({total}) <= 2 THEN ({total}) ELSE ceil(0.6 * ({total})) END AS integer)"
        if essenciais:
            ess = " + ".join(f"(CASE WHEN numnode({q}) > 0 AND v.tsv @@ {q} THEN 1 ELSE 0 END)" for q in essenciais)
        else:
            ess = "1"
        blocos.append(
            "SELECT v.book, v.chapter, v.verse, v.version, v.text, v.book_order, "
            f"{palavras} AS palavras, {total} AS total_palavras, {minimo} AS minimo, {ess} AS essenciais, {rank} AS rank "
            f"FROM bible_verse v, {cte} q WHERE {' AND '.join(where)}{filtro}"
        )
    if not blocos:
        return None

    # -exclusão por versículo: qualquer versão aberta, no dicionário do idioma dela
    excluir = list(dict.fromkeys(e for c in consultas.values() for e in c.excluir))
    corte = ""
    if excluir:
        cols_fora = []
        por_idioma = []
        for idioma, dic in DICIONARIOS.items():
            palavras_fora = " || ".join(f"plainto_tsquery('{dic}', discipulei_unaccent({par(e)}))" for e in excluir)
            cols_fora.append(f"{palavras_fora} AS {idioma}")
            por_idioma.append(f"(x.version IN ({versoes_do(idioma)}) AND x.tsv @@ fora.{idioma})")
        ctes.append(f"fora AS (SELECT {', '.join(cols_fora)})")
        corte = (
            " AND NOT EXISTS (SELECT 1 FROM bible_verse x, fora WHERE x.book = t.book AND x.chapter = t.chapter "
            f"AND x.verse = t.verse AND ({' OR '.join(por_idioma)}))"
        )

    ordem_versao = " ".join(f"WHEN '{v}' THEN {i}" for v, i in _ORDEM_VERSAO.items())
    base = (
        f"WITH {', '.join(ctes)}, todos AS ({' UNION ALL '.join(blocos)}), "
        "validos AS (SELECT * FROM todos t WHERE (t.total_palavras = 0 OR t.palavras >= t.minimo) AND t.essenciais >= 1"
        f"{corte}), "
        "melhor AS (SELECT DISTINCT ON (w.book, w.chapter, w.verse) w.* FROM validos w "
        f"ORDER BY w.book, w.chapter, w.verse, (w.palavras = w.total_palavras) DESC, w.palavras DESC, w.rank DESC, "
        f"CASE w.version {ordem_versao} END) "
    )
    ordem_sql = (
        "m.book_order, m.chapter, m.verse" if ordem == "canonica"
        else "(m.palavras = m.total_palavras) DESC, m.palavras DESC, m.rank DESC, m.book_order, m.chapter, m.verse"
    )
    pagina = (
        base + "SELECT m.book, m.chapter, m.verse, m.version, m.text, m.book_order, m.palavras, "
        f"m.total_palavras, m.rank, count(*) OVER () AS total FROM melhor m ORDER BY {ordem_sql} "
        "LIMIT :limit OFFSET :offset"
    )
    return SqlAmpla(pagina=pagina, contagem=base + "SELECT count(*) FROM melhor", params=params)


async def _ampla_postgres(
    db: AsyncSession,
    consultas: Dict[str, Consulta],
    testamento: Optional[str],
    livro: Optional[str],
    ordem: str,
    page: int,
    limit: int,
) -> Tuple[int, List[Achado]]:
    q = sql_ampla(consultas, testamento, livro, ordem, page, limit)
    if q is None:
        return 0, []
    rows = (await db.execute(text(q.pagina), q.params)).all()
    total = int(rows[0].total) if rows else 0
    if not rows and page > 1:
        # página além do fim: ainda dá o total para a paginação
        total = int((await db.execute(text(q.contagem), q.params)).scalar_one())
    return total, [
        Achado(r.book, r.chapter, r.verse, r.version, r.text, r.book_order,
               int(r.palavras), int(r.total_palavras), float(r.rank))
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Entrada (buscar_biblia com escopo="todas")
# ---------------------------------------------------------------------------


def _exibicao(versao: str) -> Tuple[str, Optional[str]]:
    """(versão pedida, versão aberta cujo texto se mostra; None = a achada)."""
    from src.services.biblia.versoes import versao_por_id

    if versao in VERSOES_ABERTAS:
        return versao, versao
    lic = versao_por_id(versao)
    if lic is None:
        return "blivre", "blivre"
    return versao, ABERTA_DO_IDIOMA.get(lic.idioma)


def _montar(a: Achado, textos: Dict[tuple, str], exib: Optional[str], versao_texto: str,
            consultas: Dict[str, Consulta], consulta: str) -> VersiculoEncontrado:
    def c(versao: str) -> Consulta:
        idioma = VERSOES_ABERTAS[versao]
        return consultas.get(idioma) or interpretar(consulta, idioma, sem_vazias=True)

    v = VersiculoEncontrado(
        livro=a.livro, capitulo=a.capitulo, verso=a.verso, codigo=f"{a.livro}.{a.capitulo}.{a.verso}",
        referencia=_referencia(a.livro, a.capitulo, a.verso), texto=a.texto,
        palavras=a.palavras, total_palavras=a.total_palavras,
    )
    texto_exib = textos.get((a.livro, a.capitulo, a.verso)) if exib else None
    if texto_exib:
        v.texto = texto_exib
        v.destaques = destacar(texto_exib, c(exib))
        if a.versao != exib:
            v.achado_em = a.versao
            v.trecho_achado = a.texto
            v.destaques_achado = destacar(a.texto, c(a.versao))
    else:
        v.destaques = destacar(a.texto, c(a.versao))
        if a.versao != versao_texto:
            v.versao_texto = a.versao
    return v


async def buscar_ampla(
    db: AsyncSession,
    consulta: str,
    versao: str,
    testamento: Optional[str] = None,
    livro: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    ordem: str = "relevancia",
    exato: bool = False,
) -> BuscaBibliaResultado:
    """Busca em todas as versões abertas; texto na versão do leitor quando dá.

    Consulta com tema (``temas.detectar_tema``) procura as facetas do tema,
    salvo ``exato``; a resposta diz o tema detectado e se foi aplicado.

    Nunca chama API.Bible nem YouVersion. Erro do banco: aviso (sem a
    consulta) e a busca de uma versão aberta, a de exibição.
    """
    versao, exib = _exibicao((versao or "blivre").lower())
    page = max(1, page)
    limit = max(1, min(limit, MAX_POR_PAGINA))
    res = BuscaBibliaResultado(consulta=consulta, versao=versao, versao_texto=exib or versao, page=page, limit=limit)
    from src.services.biblia.temas import consultas_do_tema, detectar_tema

    tema = detectar_tema(consulta)
    res.tema = tema.ids if tema else []
    if tema and not exato:
        consultas = consultas_do_tema(tema)
        res.por_tema = True
    else:
        consultas = consultas_por_idioma(consulta)
    if not consultas:
        return res
    try:
        if db.bind.dialect.name == "postgresql":  # type: ignore[union-attr]
            total, pagina = await _ampla_postgres(db, consultas, testamento, livro, ordem, page, limit)
        else:
            todos = ordenar(await _ampla_like(db, consultas, testamento, livro), ordem)
            total, pagina = len(todos), todos[(page - 1) * limit: page * limit]
        textos = await textos_abertos(db, exib, [(a.livro, a.capitulo, a.verso) for a in pagina]) if exib else {}
    except SQLAlchemyError as e:
        await db.rollback()
        # só a classe e o SQLSTATE: str(e) traz o SQL e os parâmetros (a consulta)
        orig = getattr(e, "orig", None) or e
        logger.warning(
            "busca ampla indisponível (%s, sqlstate=%s); usando a busca de uma versão",
            type(orig).__name__, getattr(orig, "sqlstate", None),
        )
        recuo = await buscar_aberta(db, consulta, exib or "blivre", testamento, livro, page, limit, ordem)
        if recuo.versao != versao:
            recuo.versao = versao  # o clique abre na versão pedida
            recuo.recuo = True
        return recuo
    res.total = total
    res.versiculos = [_montar(a, textos, exib, res.versao_texto, consultas, consulta) for a in pagina]
    if res.por_tema:
        # "n de total palavras" não faz sentido com facetas de tema
        for v in res.versiculos:
            v.palavras = v.total_palavras = None
    return res
