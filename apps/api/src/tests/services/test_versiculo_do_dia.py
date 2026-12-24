"""Versículo do dia: YouVersion primeiro, lista própria como reserva, cache por dia.

A YouVersion é sempre simulada com httpx.MockTransport (nenhuma chamada real).
"""

import asyncio
import logging
from datetime import date, datetime, timedelta, timezone

import httpx
import pytest

from src.services.biblia import apibible, versiculo_do_dia, youversion
from src.services.biblia.versiculo_do_dia import (
    VersiculoDoDia,
    _limpar_cache,
    carregar_lista_versiculos,
    dia_brasilia,
    item_da_lista,
    normalizar_passage_id,
    obter_versiculo_do_dia,
)
from src.tests.routers.test_biblia_router import RedisFalso

CHAVE = "yv-chave-secreta-de-teste-0123456789"
AGORA = datetime(2026, 12, 24, 15, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def ambiente(monkeypatch):
    redis = RedisFalso()
    monkeypatch.setattr(apibible, "get_redis_client", lambda: redis)
    apibible.limpar_cache_memoria()
    monkeypatch.setenv("YOUVERSION_API_KEY", CHAVE)
    for nome in ("YOUVERSION_API_URL", "YOUVERSION_DAILY_LIMIT"):
        monkeypatch.delenv(nome, raising=False)
    _limpar_cache()
    yield
    _limpar_cache()


def _youversion(monkeypatch, *respostas):
    """Cada chamada consome uma resposta (a última se repete); devolve os pedidos."""
    pedidos: list[httpx.Request] = []
    fila = list(respostas)

    def handler(request: httpx.Request) -> httpx.Response:
        pedidos.append(request)
        resposta = fila.pop(0) if len(fila) > 1 else fila[0]
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    monkeypatch.setattr(youversion, "TRANSPORTE", httpx.MockTransport(handler))
    return pedidos


def _passagem(passage_id, dia=358):
    return httpx.Response(200, json={"day": dia, "passage_id": passage_id, "image_id": None})


def _da_lista(dia=date(2026, 12, 24)):
    return item_da_lista(carregar_lista_versiculos(), dia)


async def test_usa_o_versiculo_da_youversion(monkeypatch):
    pedidos = _youversion(monkeypatch, _passagem("LUK.2.11"))
    res = await obter_versiculo_do_dia(AGORA)
    assert res.model_dump() == {"dia": "2026-12-24", "ref": "LUK.2.11", "fonte": "youversion"}
    assert len(pedidos) == 1
    assert pedidos[0].url.path == "/v1/verse-of-the-days/358"
    assert not pedidos[0].url.query
    assert pedidos[0].headers["X-YVP-App-Key"] == CHAVE


async def test_aceita_envelope_data(monkeypatch):
    _youversion(monkeypatch, httpx.Response(200, json={"data": {"passage_id": "JHN.3.16-JHN.3.17"}}))
    res = await obter_versiculo_do_dia(AGORA)
    assert (res.ref, res.fonte) == ("JHN.3.16-17", "youversion")


@pytest.mark.parametrize(
    "passage_id", ["JHN.3.16-4.2", "JHN.3.16+JHN.3.18", "JHN.3", "XXX.1.1", "JHN.3.99", None, 42]
)
async def test_passage_id_inutilizavel_cai_na_lista(monkeypatch, passage_id):
    _youversion(monkeypatch, _passagem(passage_id))
    res = await obter_versiculo_do_dia(AGORA)
    assert res.fonte == "lista"
    assert res.ref == _da_lista()


@pytest.mark.parametrize(
    "valor, esperado",
    [
        ("JHN.3.16", "JHN.3.16"),
        (" JHN.3.16 ", "JHN.3.16"),
        ("JHN.3.16-17", "JHN.3.16-17"),
        ("JHN.3.16-18", "JHN.3.16-18"),
        ("JHN.3.16-JHN.3.17", "JHN.3.16-17"),
        ("JHN.3.16-16", "JHN.3.16"),
        ("JHN.3.16-JHN.3.16", "JHN.3.16"),
        ("1CO.13.4-7", None),  # mais de 3 versículos
        ("JHN.3.16-19", None),
        ("JHN.3.17-16", None),
        ("JHN.3.36-37", None),  # fim fora do capítulo
        ("JHN.3.16-JHN.4.17", None),
        ("JHN.3.16-LUK.3.17", None),
        ("JHN.3.16-4.2", None),
        ("JHN.3.16+JHN.3.18", None),
        ("JHN.3", None),
        ("JHN", None),
        ("XXX.1.1", None),
        ("JHN.3.99", None),
        ("jhn.3.16", None),  # só o id canônico (maiúsculo)
        ("", None),
        (None, None),
        (42, None),
        (["JHN.3.16"], None),
    ],
)
def test_normalizar_passage_id(valor, esperado):
    assert normalizar_passage_id(valor) == esperado


@pytest.mark.parametrize(
    "agora, dia",
    [
        (datetime(2026, 12, 25, 2, 59, tzinfo=timezone.utc), date(2026, 12, 24)),
        (datetime(2026, 12, 25, 3, 0, tzinfo=timezone.utc), date(2026, 12, 25)),
    ],
)
def test_dia_brasilia(agora, dia):
    assert dia_brasilia(agora) == dia


async def test_sem_chave_nao_chama_a_rede(monkeypatch):
    monkeypatch.delenv("YOUVERSION_API_KEY")
    pedidos = _youversion(monkeypatch, AssertionError("não podia chamar a rede"))
    res = await obter_versiculo_do_dia(AGORA)
    assert (res.ref, res.fonte) == (_da_lista(), "lista")
    assert pedidos == []
    # sem chave, a lista vale o dia inteiro (mesmo que a chave apareça depois)
    monkeypatch.setenv("YOUVERSION_API_KEY", CHAVE)
    res = await obter_versiculo_do_dia(AGORA + timedelta(hours=2))
    assert res.fonte == "lista"
    assert pedidos == []


@pytest.mark.parametrize(
    "falha, rastro",
    [
        (httpx.Response(500, json={"message": CHAVE}), "502"),
        (httpx.ConnectError("sem rede"), "502"),
        (RuntimeError(f"quebrou com {CHAVE}"), "RuntimeError"),
    ],
)
async def test_falha_da_youversion_usa_lista_e_tenta_de_novo(monkeypatch, caplog, falha, rastro):
    caplog.set_level(logging.DEBUG)
    pedidos = _youversion(monkeypatch, falha, _passagem("LUK.2.11"))

    res = await obter_versiculo_do_dia(AGORA)
    assert (res.ref, res.fonte) == (_da_lista(), "lista")
    res = await obter_versiculo_do_dia(AGORA + timedelta(minutes=10))
    assert res.fonte == "lista"
    assert len(pedidos) == 1

    res = await obter_versiculo_do_dia(AGORA + timedelta(minutes=31))
    assert (res.ref, res.fonte) == ("LUK.2.11", "youversion")
    assert len(pedidos) == 2

    avisos = [r.getMessage() for r in caplog.records if r.name.endswith("versiculo_do_dia")]
    assert len(avisos) == 1 and rastro in avisos[0]
    assert CHAVE not in caplog.text


async def test_resultado_da_youversion_fica_no_dia(monkeypatch):
    pedidos = _youversion(monkeypatch, _passagem("LUK.2.11"))
    primeiro = await obter_versiculo_do_dia(AGORA)
    segundo = await obter_versiculo_do_dia(AGORA + timedelta(hours=8))
    assert primeiro == segundo
    assert len(pedidos) == 1


async def test_virada_do_dia_troca_o_versiculo(monkeypatch):
    pedidos = _youversion(monkeypatch, _passagem("LUK.2.11"), _passagem("MAT.1.21", 359))
    antes = await obter_versiculo_do_dia(datetime(2026, 12, 25, 2, 59, tzinfo=timezone.utc))
    depois = await obter_versiculo_do_dia(datetime(2026, 12, 25, 3, 0, tzinfo=timezone.utc))
    assert [p.url.path for p in pedidos] == ["/v1/verse-of-the-days/358", "/v1/verse-of-the-days/359"]
    assert (antes.ref, antes.dia) == ("LUK.2.11", "2026-12-24")
    assert (depois.ref, depois.dia) == ("MAT.1.21", "2026-12-25")


async def test_passage_id_inutilizavel_vale_o_dia_inteiro(monkeypatch, caplog):
    pedidos = _youversion(monkeypatch, _passagem("JHN.3"), _passagem("LUK.2.11"))
    for espera in (timedelta(), timedelta(minutes=31), timedelta(hours=8)):
        res = await obter_versiculo_do_dia(AGORA + espera)
        assert (res.ref, res.fonte) == (_da_lista(), "lista")
    assert len(pedidos) == 1
    avisos = [r for r in caplog.records if r.name.endswith("versiculo_do_dia")]
    assert len(avisos) == 1 and avisos[0].levelno == logging.WARNING
    assert "'JHN.3'" in avisos[0].getMessage()


@pytest.mark.parametrize(
    "passage_id, forma",
    [(None, "ausente"), (42, "tipo int"), (CHAVE, f"texto de {len(CHAVE)} caracteres")],
)
async def test_aviso_descreve_a_forma_sem_copiar_texto_estranho(monkeypatch, caplog, passage_id, forma):
    _youversion(monkeypatch, _passagem(passage_id))
    await obter_versiculo_do_dia(AGORA)
    assert forma in caplog.text
    assert CHAVE not in caplog.text


def _youversion_lenta(monkeypatch, *status):
    """Como _youversion, mas cada resposta demora (chamadas se sobrepõem)."""
    pedidos: list[httpx.Request] = []
    fila = list(status)

    async def handler(request: httpx.Request) -> httpx.Response:
        pedidos.append(request)
        atual = fila.pop(0) if len(fila) > 1 else fila[0]
        await asyncio.sleep(0.05)
        if atual != 200:
            return httpx.Response(atual)
        return _passagem("LUK.2.11")

    monkeypatch.setattr(youversion, "TRANSPORTE", httpx.MockTransport(handler))
    return pedidos


async def _vinte(agora):
    return await asyncio.gather(*(obter_versiculo_do_dia(agora) for _ in range(20)))


@pytest.mark.parametrize("status, fonte", [(200, "youversion"), (500, "lista")])
async def test_chamadas_simultaneas_fazem_um_so_pedido(monkeypatch, status, fonte):
    pedidos = _youversion_lenta(monkeypatch, status)
    resultados = await _vinte(AGORA)
    assert len(pedidos) == 1
    assert {(r.ref, r.fonte) for r in resultados} == {(resultados[0].ref, fonte)}


async def test_entrada_vencida_tem_uma_so_nova_tentativa(monkeypatch):
    pedidos = _youversion_lenta(monkeypatch, 500, 200)
    await obter_versiculo_do_dia(AGORA)
    resultados = await _vinte(AGORA + timedelta(minutes=31))
    assert len(pedidos) == 2
    assert {(r.ref, r.fonte) for r in resultados} == {("LUK.2.11", "youversion")}


async def test_cancelar_quem_espera_nao_cancela_o_pedido_dos_outros(monkeypatch):
    pedidos = _youversion_lenta(monkeypatch, 200)
    primeiro = asyncio.create_task(obter_versiculo_do_dia(AGORA))
    segundo = asyncio.create_task(obter_versiculo_do_dia(AGORA))
    await asyncio.sleep(0.01)
    primeiro.cancel()
    assert (await segundo).fonte == "youversion"
    assert len(pedidos) == 1


def test_lista_nunca_substitui_youversion_no_mesmo_dia():
    dia = date(2026, 12, 24)
    boa = VersiculoDoDia(dia=dia.isoformat(), ref="LUK.2.11", fonte="youversion")
    reserva = VersiculoDoDia(dia=dia.isoformat(), ref=_da_lista(), fonte="lista")
    versiculo_do_dia._guardar(dia, boa, None)
    assert versiculo_do_dia._guardar(dia, reserva, AGORA) == boa
    assert versiculo_do_dia._CACHE[dia] == (boa, None)


async def test_resposta_atrasada_de_ontem_nao_apaga_o_cache_de_hoje(monkeypatch):
    pedidos: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        pedidos.append(request.url.path)
        if request.url.path.endswith("/358"):
            await asyncio.sleep(0.05)
            return httpx.Response(500)
        return _passagem("MAT.1.21", 359)

    monkeypatch.setattr(youversion, "TRANSPORTE", httpx.MockTransport(handler))
    amanha = AGORA + timedelta(days=1)
    ontem = asyncio.create_task(obter_versiculo_do_dia(AGORA))
    await asyncio.sleep(0.01)
    await obter_versiculo_do_dia(amanha)
    assert (await ontem).dia == "2026-12-24"
    assert (await obter_versiculo_do_dia(amanha)).fonte == "youversion"
    assert len(pedidos) == 2


@pytest.mark.parametrize(
    "falha",
    [
        httpx.Response(401),
        httpx.Response(403),
        httpx.Response(429, headers={"retry-after": "42"}, text="Rate limit exceeded"),
        httpx.ReadTimeout("demorou"),
        httpx.Response(200, text="<html>não é json</html>"),
    ],
    ids=["401", "403", "429", "timeout", "json-invalido"],
)
async def test_cada_tipo_de_falha_cai_na_lista_e_tenta_depois(monkeypatch, falha):
    pedidos = _youversion(monkeypatch, falha, _passagem("LUK.2.11"))
    res = await obter_versiculo_do_dia(AGORA)
    assert (res.ref, res.fonte) == (_da_lista(), "lista")
    assert (await obter_versiculo_do_dia(AGORA + timedelta(minutes=31))).fonte == "youversion"
    assert len(pedidos) == 2


async def test_cota_local_esgotada_cai_na_lista(monkeypatch):
    monkeypatch.setattr(youversion, "_consumir_cota", lambda *a: False)
    pedidos = _youversion(monkeypatch, _passagem("LUK.2.11"))
    res = await obter_versiculo_do_dia(AGORA)
    assert (res.ref, res.fonte) == (_da_lista(), "lista")
    assert pedidos == []
