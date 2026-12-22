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

# link ([t](url), sem "!" antes), negrito e itálico; vale o que começa antes
_LINK = re.compile(r"(?<!!)\[([^\[\]]+)\]\(([^()\s]+)\)")
_NEGRITO = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*")
_ITALICO = re.compile(r"(?<!\*)\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?!\*)")


def _href_seguro(href: str) -> bool:
    return href.lower().startswith(("http://", "https://", "mailto:"))


def _texto(texto: str, marcas: List[dict]) -> dict:
    no = {"type": "text", "text": texto}
    if marcas:
        no["marks"] = [dict(m) for m in marcas]
    return no


def _inline(texto: str, marcas: Optional[List[dict]] = None) -> List[dict]:
    marcas = marcas or []
    achados = []
    for tipo, regex in (("link", _LINK), ("bold", _NEGRITO), ("italic", _ITALICO)):
        m = regex.search(texto)
        if m:
            achados.append((m.start(), tipo, m))
    if not achados:
        return [_texto(texto, marcas)] if texto else []
    # o mais cedo; em empate, o mais longo (negrito antes de itálico)
    achados.sort(key=lambda a: (a[0], -(a[2].end() - a[0])))
    inicio, tipo, m = achados[0]
    nos = _inline(texto[:inicio], marcas)
    if tipo == "link":
        if _href_seguro(m.group(2)):
            marca = {"type": "link", "attrs": {"href": m.group(2)}}
            nos += _inline(m.group(1), marcas + [marca])
        else:
            nos.append(_texto(m.group(0), marcas))
    else:
        nos += _inline(m.group(1), marcas + [{"type": tipo}])
    return nos + _inline(texto[m.end():], marcas)


def _paragrafo(linhas: List[str]) -> dict:
    nos: List[dict] = []
    for i, linha in enumerate(linhas):
        if i:
            nos.append({"type": "hardBreak"})
        nos += _inline(linha.strip())
    return {"type": "paragraph", "content": nos} if nos else {"type": "paragraph"}


def _blocos(linhas: List[str]) -> List[dict]:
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
        if _CITACAO.match(linha):
            internas = []
            while i < n and _CITACAO.match(linhas[i]):
                internas.append(_CITACAO.match(linhas[i]).group(1))
                i += 1
            blocos.append({"type": "blockquote", "content": _blocos(internas) or [{"type": "paragraph"}]})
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
                _TITULO.match(linhas[i]) or _CITACAO.match(linhas[i])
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
