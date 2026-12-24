"""Lista versionada da passagem do dia: carga, validação e item por data.

Módulo puro (sem banco). O item de um dia é o de índice ``dia - inicio``; a
lista não se repete e, com ``inicio`` nulo, nenhum dia tem item.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Optional

from src.services.biblia.referencias import ler_codigo

_ARQUIVO = Path(__file__).with_name("lista.json")
_DATA_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")
_PERGUNTA_MAX = 300


@dataclass(frozen=True)
class ItemPassagem:
    ref: str  # código do leitor com intervalo, ex.: 'MRK.1.1-8'
    pergunta: str


@dataclass(frozen=True)
class ListaPassagem:
    versao: int
    inicio: Optional[date]
    itens: tuple[ItemPassagem, ...]


class ListaInvalida(ValueError):
    pass


def _ler_ref(valor: object) -> str:
    texto = valor.strip().upper() if isinstance(valor, str) else ""
    ref = ler_codigo(texto)
    # ``ler_codigo`` não recusa versículo fora do capítulo nem fim inválido: ele
    # os descarta. Só passa o que sobrou com intervalo, ou um "N-N" explícito
    # (que ele também reduz a um versículo só).
    if ref and ref.verso_ini is not None:
        if ref.verso_fim is not None or texto.endswith(f".{ref.verso_ini}-{ref.verso_ini}"):
            return texto
    raise ListaInvalida(f"referência sem intervalo válido: {valor!r}")


def _ler_item(dados: object) -> ItemPassagem:
    if not isinstance(dados, dict):
        raise ListaInvalida("cada item precisa ser um objeto")
    ref = _ler_ref(dados.get("ref"))
    pergunta = dados.get("pergunta")
    pergunta = pergunta.strip() if isinstance(pergunta, str) else ""
    if not 1 <= len(pergunta) <= _PERGUNTA_MAX:
        raise ListaInvalida(f"{ref}: a pergunta precisa ter de 1 a {_PERGUNTA_MAX} caracteres")
    return ItemPassagem(ref, pergunta)


def _ler_inicio(valor: object) -> Optional[date]:
    if valor is None:
        return None
    if isinstance(valor, str) and _DATA_ISO.fullmatch(valor):
        try:
            return date.fromisoformat(valor)
        except ValueError:
            pass
    raise ListaInvalida(f"inicio precisa ser AAAA-MM-DD ou null: {valor!r}")


def ler_lista(dados: dict) -> ListaPassagem:
    """Valida o conteúdo do JSON; campos desconhecidos no topo são ignorados."""
    if not isinstance(dados, dict) or not {"versao", "inicio", "itens"} <= dados.keys():
        raise ListaInvalida("a lista precisa de versao, inicio e itens")
    if not isinstance(dados["versao"], int) or not isinstance(dados["itens"], list):
        raise ListaInvalida("versao precisa ser inteiro e itens, uma lista")
    return ListaPassagem(
        versao=dados["versao"],
        inicio=_ler_inicio(dados["inicio"]),
        itens=tuple(_ler_item(item) for item in dados["itens"]),
    )


@lru_cache(maxsize=None)
def carregar_lista(caminho: Optional[Path] = None) -> ListaPassagem:
    """Lê ``lista.json`` (ou ``caminho``) uma vez por processo."""
    try:
        dados = json.loads((caminho or _ARQUIVO).read_text(encoding="utf-8"))
    except ValueError as erro:
        raise ListaInvalida(f"lista ilegível: {erro}") from erro
    return ler_lista(dados)


def item_do_dia(lista: ListaPassagem, dia: date) -> Optional[ItemPassagem]:
    if lista.inicio is None:
        return None
    indice = (dia - lista.inicio).days
    return lista.itens[indice] if 0 <= indice < len(lista.itens) else None
