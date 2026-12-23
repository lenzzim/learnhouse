"""Markdown (subconjunto) -> JSON do editor Tiptap.

Subconjunto: parágrafos, títulos #-###, **negrito**, *itálico*, listas
``-``/``1.``, citações ``>`` e links http(s)/mailto. Tudo o mais (HTML cru,
imagens, links de outros esquemas) vira texto literal, nunca nó ou marca.
"""

import json
import re
from typing import List, Optional

LIMITE_CARACTERES = 50_000

_TITULO = re.compile(r"^(#{1,3})\s+(.*\S)\s*$")
_ITEM_LISTA = re.compile(r"^[-*]\s+(.*)$")
_ITEM_NUMERADO = re.compile(r"^\d+[.)]\s+(.*)$")
_CITACAO = re.compile(r"^>\s?(.*)$")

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
    cortes.sort(key=lambda c: c[0])

    nos: List[dict] = []
    ativo = {"bold": False, "italic": False}
    href_atual = None

    def emitir(trecho: str):
        if not trecho:
            return
        marcas = []
        if ativo["bold"]:
            marcas.append({"type": "bold"})
        if ativo["italic"]:
            marcas.append({"type": "italic"})
        if href_atual:
            marcas.append({"type": "link", "attrs": {"href": href_atual}})
        nos.append(_texto(trecho, marcas))

    pos = 0
    for ini, fim, (acao, valor) in cortes:
        emitir(texto[pos:ini])
        pos = fim
        if acao == "alterna":
            ativo[valor] = not ativo[valor]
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


def _blocos(linhas: List[str], nivel: int = 0) -> List[dict]:
    blocos: List[dict] = []
    i = 0
    n = len(linhas)
    while i < n:
        linha = linhas[i]
        if not linha.strip():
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
            blocos.append({"type": "blockquote", "content": _blocos(internas, nivel + 1) or [{"type": "paragraph"}]})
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
            ):
                para.append(linhas[i])
                i += 1
            blocos.append(_paragrafo(para))
    return blocos


def markdown_para_tiptap(md: str) -> str:
    """Converte Markdown no JSON (string) que as discussões guardam."""
    md = md or ""
    if len(md) > LIMITE_CARACTERES:
        raise ValueError("Texto longo demais")
    linhas = md.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocos = _blocos(linhas) or [{"type": "paragraph"}]
    return json.dumps({"type": "doc", "content": blocos}, ensure_ascii=False)
