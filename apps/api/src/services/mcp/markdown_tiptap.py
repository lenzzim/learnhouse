"""Markdown (subconjunto) -> JSON do editor Tiptap.

Subconjunto: parágrafos, títulos #-###, **negrito**, *itálico*, listas
``-``/``1.``, citações ``>``, links http(s)/mailto, marca-texto
(``<mark data-cor="tom">``, ``<mark>`` ou ``==texto==``) e cor do texto
(``<span data-cor="tom">``), só nos tons da paleta do Caderno. Tudo o mais
(outro HTML, imagens, links de outros esquemas) vira texto literal, nunca nó ou
marca. Exceção: uma linha só com ``![alt](alvo)`` vira imagem quando ``alvo``
está em ``imagens_permitidas`` (as imagens que o post já tem: a ida e volta
ler_post -> editar_post não as perde, e ninguém aponta para anexo alheio).
"""

import json
import re
from bisect import bisect_right
from typing import AbstractSet, List, Optional

from src.services.notes.parsing import COR_MARCA_PADRAO, CORES_CADERNO

LIMITE_CARACTERES = 50_000

_TITULO = re.compile(r"^(#{1,3})\s+(.*\S)\s*$")
_ITEM_LISTA = re.compile(r"^[-*]\s+(.*)$")
_ITEM_NUMERADO = re.compile(r"^\d+[.)]\s+(.*)$")
_CITACAO = re.compile(r"^>\s?(.*)$")
_IMAGEM = re.compile(r"^\s*!\[([^\[\]\n]{0,300})\]\(([^()\s]{1,2000})\)\s*$")
_IMAGEM_NO_TEXTO = re.compile(r"!\[[^\[\]\n]{0,300}\]\(([^()\s]{1,2000})\)")
_TONS = "|".join(CORES_CADERNO)
_ETIQUETA = re.compile(r'<(/?)(mark|span)(?: data-cor="(' + _TONS + r')")?>')

def _texto(texto: str, marcas: List[dict]) -> dict:
    no = {"type": "text", "text": texto}
    if marcas:
        no["marks"] = marcas
    return no


_MAX_TEXTO_LINK = 500
_MAX_URL_LINK = 2000
_MAX_ANINHAMENTO_CITACAO = 3


def _href_seguro(href: str) -> bool:
    return href.lower().startswith(("http://", "https://", "mailto:"))


def _achar_links(s: str):
    """Links ``[t](url)`` (sem ``!`` antes), com buscas limitadas: tempo linear.

    Devolve (links seguros, intervalos literais). Link com esquema inseguro
    fica como texto literal e não é interpretado por dentro.
    """
    links = []  # (inicio, fim_texto, fim_total, href)
    literais = []  # (inicio, fim)
    n = len(s)
    i = 0
    while i < n:
        i = s.find("[", i)
        if i < 0:
            break
        if i > 0 and s[i - 1] == "!":
            i += 1
            continue
        j = s.find("]", i + 1, i + 2 + _MAX_TEXTO_LINK)
        if j < 0 or j == i + 1 or s[j + 1:j + 2] != "(" or "[" in s[i + 1:j]:
            i += 1
            continue
        k = s.find(")", j + 2, j + 3 + _MAX_URL_LINK)
        url = s[j + 2:k] if k > 0 else ""
        if k < 0 or not url or "(" in url or any(c.isspace() for c in url):
            i += 1
            continue
        if _href_seguro(url):
            links.append((i, j, k + 1, url))
        else:
            literais.append((i, k + 1))
        i = k + 1
    return links, literais


def _delimitadores(s: str, ignorar: List[tuple]) -> List[tuple]:
    """Pares de ``**``/``*`` em uma passada (pilha por tipo): (inicio, tamanho, tipo)."""
    n = len(s)
    pilhas = {"bold": [], "italic": []}
    pares = []
    ign = iter(ignorar)
    atual = next(ign, None)
    i = 0
    while i < n:
        if atual and i >= atual[0]:
            i = max(i, atual[1])
            atual = next(ign, None)
            continue
        if s[i] != "*":
            i += 1
            continue
        fim = i
        while fim < n and s[fim] == "*":
            fim += 1
        abre = fim < n and not s[fim].isspace()
        fecha = i > 0 and not s[i - 1].isspace()
        pos = i
        while pos < fim:
            tam = 2 if fim - pos >= 2 else 1
            tipo = "bold" if tam == 2 else "italic"
            if fecha and pilhas[tipo]:
                pares.append((pilhas[tipo].pop(), tam, tipo))
                pares.append((pos, tam, tipo))
            elif abre:
                pilhas[tipo].append(pos)
            pos += tam
        i = fim
    return pares


def _etiquetas(s: str, ignorar: List[tuple]) -> List[tuple]:
    """Pares de ``<mark>``/``<span data-cor>`` (pilha por tipo) e de ``==``: (ini, fim, acao, valor)."""
    inicios = [a for a, _ in ignorar]

    def ignorado(i: int) -> bool:
        k = bisect_right(inicios, i) - 1
        return k >= 0 and i < ignorar[k][1]

    cortes = []
    pilhas = {"mark": [], "span": []}
    for m in _ETIQUETA.finditer(s):
        if ignorado(m.start()):
            continue
        fecha, nome, cor = m.group(1), m.group(2), m.group(3)
        if not fecha:
            if nome == "span" and not cor:
                continue  # span sem tom: texto literal
            pilhas[nome].append((m.start(), m.end(), cor or COR_MARCA_PADRAO))
        elif pilhas[nome]:
            ini, fim, cor_aberta = pilhas[nome].pop()
            marca = "highlight" if nome == "mark" else "corTexto"
            cortes.append((ini, fim, ("liga", (marca, cor_aberta))))
            cortes.append((m.start(), m.end(), ("desliga", marca)))
    # ``==texto==`` (marca-texto verde, como no editor): abre antes de não-espaço, fecha depois.
    aberto = None
    i = s.find("==")
    while i >= 0:
        fim = i
        while fim < len(s) and s[fim] == "=":
            fim += 1
        if fim - i == 2 and not ignorado(i):
            if aberto is None and fim < len(s) and not s[fim].isspace():
                aberto = i
            elif aberto is not None and not s[i - 1].isspace():
                cortes.append((aberto, aberto + 2, ("liga", ("highlight", COR_MARCA_PADRAO))))
                cortes.append((i, fim, ("desliga", "highlight")))
                aberto = None
        i = s.find("==", fim)
    return cortes


def _inline(texto: str) -> List[dict]:
    """Texto inline -> nós; uma passada, sem recursão."""
    if not texto:
        return []
    links, literais = _achar_links(texto)
    # delimitadores de link e intervalos que o ``*`` deve pular (links já tratados)
    cortes = []  # (inicio, fim, acao)
    for ini, fim_t, fim, href in links:
        cortes.append((ini, ini + 1, ("abre_link", href)))
        cortes.append((fim_t, fim, ("fecha_link", None)))
    ignorar = sorted(
        [(a, b) for a, b in literais]
        + [(ini, ini + 1) for ini, _, _, _ in links]
        + [(fim_t, fim) for _, fim_t, fim, _ in links]
    )
    for ini, tam, tipo in _delimitadores(texto, ignorar):
        cortes.append((ini, ini + tam, ("alterna", tipo)))
    cortes += _etiquetas(texto, ignorar)
    cortes.sort(key=lambda c: c[0])

    nos: List[dict] = []
    ativo = {"bold": False, "italic": False}
    cores = {"highlight": None, "corTexto": None}
    href_atual = None

    def emitir(trecho: str):
        if not trecho:
            return
        marcas = []
        if ativo["bold"]:
            marcas.append({"type": "bold"})
        if ativo["italic"]:
            marcas.append({"type": "italic"})
        for marca, cor in cores.items():
            if cor:
                marcas.append({"type": marca, "attrs": {"cor": cor}})
        if href_atual:
            marcas.append({"type": "link", "attrs": {"href": href_atual}})
        nos.append(_texto(trecho, marcas))

    pos = 0
    for ini, fim, (acao, valor) in cortes:
        emitir(texto[pos:ini])
        pos = fim
        if acao == "alterna":
            ativo[valor] = not ativo[valor]
        elif acao == "liga":
            cores[valor[0]] = valor[1]
        elif acao == "desliga":
            cores[valor] = None
        elif acao == "abre_link":
            href_atual = valor
        else:
            href_atual = None
    emitir(texto[pos:])
    return nos


def _paragrafo(linhas: List[str]) -> dict:
    nos: List[dict] = []
    for i, linha in enumerate(linhas):
        if i:
            nos.append({"type": "hardBreak"})
        nos += _inline(linha.strip())
    return {"type": "paragraph", "content": nos} if nos else {"type": "paragraph"}


def _imagem(linha: str, permitidas: AbstractSet[str]) -> Optional[dict]:
    m = _IMAGEM.match(linha) if permitidas else None
    if not m or m.group(2) not in permitidas:
        return None
    alvo = m.group(2)
    if alvo.startswith("caderno:anexo/"):
        attrs = {"anexo": alvo[len("caderno:anexo/"):], "alt": m.group(1)}
    else:
        attrs = {"src": alvo, "alt": m.group(1)}
    return {"type": "image", "attrs": attrs}


def _blocos(linhas: List[str], nivel: int = 0, permitidas: AbstractSet[str] = frozenset()) -> List[dict]:
    blocos: List[dict] = []
    i = 0
    n = len(linhas)
    while i < n:
        linha = linhas[i]
        if not linha.strip():
            i += 1
            continue
        imagem = _imagem(linha, permitidas)
        if imagem:
            blocos.append(imagem)
            i += 1
            continue
        titulo = _TITULO.match(linha)
        if titulo:
            blocos.append({
                "type": "heading",
                "attrs": {"level": len(titulo.group(1))},
                "content": _inline(titulo.group(2)),
            })
            i += 1
            continue
        if nivel < _MAX_ANINHAMENTO_CITACAO and _CITACAO.match(linha):
            internas = []
            while i < n and _CITACAO.match(linhas[i]):
                internas.append(_CITACAO.match(linhas[i]).group(1))
                i += 1
            blocos.append({
                "type": "blockquote",
                "content": _blocos(internas, nivel + 1, permitidas) or [{"type": "paragraph"}],
            })
            continue
        for regex, tipo in ((_ITEM_LISTA, "bulletList"), (_ITEM_NUMERADO, "orderedList")):
            if regex.match(linha):
                itens = []
                while i < n and regex.match(linhas[i]):
                    itens.append({"type": "listItem", "content": [_paragrafo([regex.match(linhas[i]).group(1)])]})
                    i += 1
                blocos.append({"type": tipo, "content": itens})
                break
        else:
            para = []
            while i < n and linhas[i].strip() and not (
                _TITULO.match(linhas[i])
                or (nivel < _MAX_ANINHAMENTO_CITACAO and _CITACAO.match(linhas[i]))
                or _ITEM_LISTA.match(linhas[i]) or _ITEM_NUMERADO.match(linhas[i])
                or _imagem(linhas[i], permitidas)
            ):
                para.append(linhas[i])
                i += 1
            blocos.append(_paragrafo(para))
    return blocos


def markdown_para_tiptap(md: str, imagens_permitidas: AbstractSet[str] = frozenset()) -> str:
    """Converte Markdown no JSON (string) que as discussões guardam.

    ``imagens_permitidas``: alvos (``caderno:anexo/<uuid>`` ou ``https://...``) que
    podem voltar a ser imagem; veja :func:`imagens_do_conteudo`.
    """
    md = md or ""
    if len(md) > LIMITE_CARACTERES:
        raise ValueError("Texto longo demais")
    linhas = md.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocos = _blocos(linhas, 0, imagens_permitidas) or [{"type": "paragraph"}]
    return json.dumps({"type": "doc", "content": blocos}, ensure_ascii=False)


def imagens_descartadas(md: Optional[str], imagens_permitidas: AbstractSet[str] = frozenset()) -> int:
    """Quantas imagens em Markdown (``![alt](alvo)``) do texto não viram imagem.

    Só volta como imagem a linha que tem apenas uma imagem já do post (``imagens_permitidas``);
    o resto fica como texto literal. Serve para avisar quem escreveu a imagem no texto.
    """
    total = 0
    for linha in (md or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if _imagem(linha, imagens_permitidas):
            continue
        total += len(_IMAGEM_NO_TEXTO.findall(linha))
    return total


def imagens_do_conteudo(conteudo: Optional[str]) -> frozenset:
    """Alvos das imagens que um conteúdo (JSON do editor) já tem, como o Markdown os escreve."""
    try:
        doc = json.loads(conteudo or "")
    except (ValueError, TypeError):
        return frozenset()
    alvos = set()
    pilha = [doc]
    while pilha:
        no = pilha.pop()
        if not isinstance(no, dict):
            continue
        if no.get("type") == "image":
            attrs = no.get("attrs") or {}
            if attrs.get("anexo"):
                alvos.add(f"caderno:anexo/{attrs['anexo']}")
            elif str(attrs.get("src") or "").startswith("https://"):
                alvos.add(str(attrs["src"]))
        pilha.extend(c for c in no.get("content") or [] if isinstance(c, dict))
    return frozenset(alvos)
