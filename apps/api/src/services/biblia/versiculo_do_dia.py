"""Versículo do dia: a referência de hoje, da YouVersion ou da lista de reserva.

Sem banco e sem texto bíblico: só a referência. A lista versionada tem uma para
cada dia do ano (1 a 366) e é usada quando a da YouVersion não vem. O "dia" é a
data de Brasília; o resultado fica em cache no processo.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from src.services.biblia import youversion
from src.services.biblia.apibible import ErroBiblia
from src.services.biblia.referencias import ler_codigo

logger = logging.getLogger(__name__)

_ARQUIVO = Path(__file__).with_name("versiculos_do_dia.json")
_TOTAL = 366
_VERSOS_MAX = 3
_FUSO = ZoneInfo("America/Sao_Paulo")
RETENTAR_EM = 1800  # segundos com a lista, após uma falha, até tentar a YouVersion de novo
# LIVRO.C.V, LIVRO.C.V-W ou LIVRO.C.V-LIVRO.C.W (mesmo livro e capítulo)
_PASSAGEM = re.compile(r"([1-3]?[A-Z]{2,3})\.([0-9]{1,3})\.([0-9]{1,3})(?:-(?:\1\.\2\.)?([0-9]{1,3}))?")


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


def normalizar_passage_id(valor: object) -> Optional[str]:
    """O ``passage_id`` da YouVersion no código canônico, ou None se não servir."""
    m = _PASSAGEM.fullmatch(valor.strip()) if isinstance(valor, str) else None
    if m is None:
        return None
    livro, capitulo, ini, fim = m.groups()
    codigo = f"{livro}.{capitulo}.{ini}"
    if fim is not None and fim != ini:
        codigo += f"-{fim}"
    return codigo if ref_valida(codigo) else None


def dia_brasilia(agora: datetime) -> date:
    return agora.astimezone(_FUSO).date()


class VersiculoDoDia(BaseModel):
    dia: str
    ref: str
    fonte: Literal["youversion", "lista"]


# dia -> (resultado, validade); validade None = até o dia mudar
_CACHE: dict[date, tuple[VersiculoDoDia, Optional[datetime]]] = {}


def _limpar_cache() -> None:
    _CACHE.clear()


async def _ref_da_youversion(dia: date) -> Optional[str]:
    """A referência da YouVersion para o dia; None em qualquer falha."""
    try:
        resposta = await youversion._get_api(f"/v1/verse-of-the-days/{dia.timetuple().tm_yday}")
        ref = normalizar_passage_id(youversion._corpo(resposta).get("passage_id"))
    except ErroBiblia as e:
        logger.warning("biblia: versículo do dia pela lista (YouVersion: %s %s)", e.status, e.codigo)
        return None
    except Exception as e:
        # só o tipo: a mensagem pode trazer a requisição
        logger.warning("biblia: versículo do dia pela lista (%s)", type(e).__name__)
        return None
    if ref is None:
        logger.warning("biblia: versículo do dia pela lista (passage_id inutilizável)")
    return ref


async def obter_versiculo_do_dia(agora: Optional[datetime] = None) -> VersiculoDoDia:
    agora = agora or datetime.now(timezone.utc)
    dia = dia_brasilia(agora)
    em_cache = _CACHE.get(dia)
    if em_cache and (em_cache[1] is None or agora < em_cache[1]):
        return em_cache[0]

    ref, validade = None, None
    if youversion.chave_configurada():
        ref = await _ref_da_youversion(dia)
        if ref is None:
            validade = agora + timedelta(seconds=RETENTAR_EM)
    res = VersiculoDoDia(
        dia=dia.isoformat(),
        ref=ref or item_da_lista(carregar_lista_versiculos(), dia),
        fonte="youversion" if ref else "lista",
    )
    _CACHE.clear()  # só o dia corrente interessa
    _CACHE[dia] = (res, validade)
    return res
