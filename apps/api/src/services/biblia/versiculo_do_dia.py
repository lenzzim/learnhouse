"""Versículo do dia: lista de reserva versionada (carga, validação e item por data).

Módulo puro (sem banco). A lista tem uma referência para cada dia do ano, de 1 a
366, sem texto bíblico; é usada quando a referência da YouVersion não vem.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Optional

from src.services.biblia.referencias import ler_codigo

_ARQUIVO = Path(__file__).with_name("versiculos_do_dia.json")
_TOTAL = 366
_VERSOS_MAX = 3


class ListaInvalida(Exception):
    pass


def ref_valida(codigo: str) -> bool:
    """1 a 3 versículos existentes de um só capítulo, no código canônico."""
    ref = ler_codigo(codigo) if isinstance(codigo, str) else None
    # ``ler_codigo`` descarta versículo fora do capítulo e fim inválido; a
    # comparação com o código canônico recusa o que foi descartado.
    if ref is None or ref.verso_ini is None or ref.codigo() != codigo:
        return False
    return (ref.verso_fim or ref.verso_ini) - ref.verso_ini < _VERSOS_MAX


def _ler_itens(dados: object) -> tuple[str, ...]:
    itens = dados.get("itens") if isinstance(dados, dict) else None
    if not isinstance(itens, list) or len(itens) != _TOTAL:
        raise ListaInvalida(f"itens precisa ser uma lista de {_TOTAL} referências")
    for item in itens:
        if not ref_valida(item):
            raise ListaInvalida(f"referência inválida: {item!r}")
    if len(set(itens)) != _TOTAL:
        raise ListaInvalida("há referência repetida na lista")
    return tuple(itens)


@lru_cache(maxsize=None)
def carregar_lista_versiculos(caminho: Optional[Path] = None) -> tuple[str, ...]:
    """Lê ``versiculos_do_dia.json`` (ou ``caminho``) uma vez por processo."""
    try:
        dados = json.loads((caminho or _ARQUIVO).read_text(encoding="utf-8"))
    except ValueError as erro:
        raise ListaInvalida(f"lista ilegível: {erro}") from erro
    return _ler_itens(dados)


def item_da_lista(itens: Sequence[str], dia: date) -> str:
    """O item do dia do ano (1 a 366) de ``dia``."""
    return itens[dia.timetuple().tm_yday - 1]
