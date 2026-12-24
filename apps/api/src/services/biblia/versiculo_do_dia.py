"""Versículo do dia: a referência de hoje, da YouVersion ou da lista de reserva.

Sem banco e sem texto bíblico: só a referência. A lista versionada tem uma para
cada dia do ano (1 a 366) e é usada quando a da YouVersion não vem. O "dia" é a
data de Brasília; o resultado fica em cache no processo.
"""

from __future__ import annotations

import asyncio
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
# pedaços curtos de USFM: o que pode ir para o log sem risco de levar um segredo
_FORMA_LOGAVEL = re.compile(r"[A-Z0-9]{1,4}(?:[.+,_-][A-Z0-9]{1,4})*")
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
# dia -> busca em andamento: quem chega junto espera a mesma, para gastar a cota uma vez
_EM_VOO: dict[date, asyncio.Task[VersiculoDoDia]] = {}


def _limpar_cache() -> None:
    _CACHE.clear()
    _EM_VOO.clear()


def _forma(valor: object) -> str:
    """O que veio em ``passage_id``, sem copiar para o log um texto estranho."""
    if valor is None:
        return "ausente"
    if not isinstance(valor, str):
        return f"tipo {type(valor).__name__}"
    if len(valor) <= 40 and _FORMA_LOGAVEL.fullmatch(valor):
        return repr(valor)
    return f"texto de {len(valor)} caracteres"


async def _ref_da_youversion(dia: date) -> tuple[Optional[str], bool]:
    """(referência ou None, vale tentar de novo hoje?)."""
    try:
        resposta = await youversion._get_api(f"/v1/verse-of-the-days/{dia.timetuple().tm_yday}")
        valor = youversion._corpo(resposta).get("passage_id")
        ref = normalizar_passage_id(valor)
    except ErroBiblia as e:
        logger.warning("biblia: versículo do dia pela lista (YouVersion: %s %s)", e.status, e.codigo)
        return None, True
    except Exception as e:
        # só o tipo: a mensagem pode trazer a requisição
        logger.warning("biblia: versículo do dia pela lista (%s)", type(e).__name__)
        return None, True
    if ref is None:
        # a resposta do dia não muda: repetir só gastaria a cota
        logger.warning("biblia: versículo do dia pela lista (passage_id inutilizável: %s)", _forma(valor))
    return ref, False


def _resultado(dia: date, ref: Optional[str]) -> VersiculoDoDia:
    return VersiculoDoDia(
        dia=dia.isoformat(),
        ref=ref or item_da_lista(carregar_lista_versiculos(), dia),
        fonte="youversion" if ref else "lista",
    )


def _guardar(dia: date, res: VersiculoDoDia, validade: Optional[datetime]) -> VersiculoDoDia:
    """Grava no cache e devolve o que vale para o dia."""
    atual = _CACHE.get(dia)
    if atual and atual[0].fonte == "youversion" and res.fonte == "lista":
        return atual[0]
    if any(outro > dia for outro in _CACHE):
        return res  # resposta atrasada de um dia que já passou
    _CACHE.clear()  # só o dia corrente interessa
    _CACHE[dia] = (res, validade)
    return res


async def _buscar(dia: date, agora: datetime) -> VersiculoDoDia:
    ref, tentar_de_novo = await _ref_da_youversion(dia)
    validade = agora + timedelta(seconds=RETENTAR_EM) if tentar_de_novo else None
    return _guardar(dia, _resultado(dia, ref), validade)


async def obter_versiculo_do_dia(agora: Optional[datetime] = None) -> VersiculoDoDia:
    agora = agora or datetime.now(timezone.utc)
    dia = dia_brasilia(agora)
    em_cache = _CACHE.get(dia)
    if em_cache and (em_cache[1] is None or agora < em_cache[1]):
        return em_cache[0]
    if not youversion.chave_configurada():
        return _guardar(dia, _resultado(dia, None), None)

    busca = _EM_VOO.get(dia)
    if busca is None:
        busca = _EM_VOO[dia] = asyncio.create_task(_buscar(dia, agora))
        busca.add_done_callback(lambda _: _EM_VOO.pop(dia, None))
    # shield: um pedido HTTP cancelado não derruba a busca que os outros esperam
    return await asyncio.shield(busca)
