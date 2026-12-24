"""Lista da passagem do dia: carga, validação e item por data."""

import json
from datetime import date

import pytest

from src.services.biblia.referencias import ler_codigo, livro_por_id
from src.services.passagem.lista import (
    ItemPassagem,
    ListaInvalida,
    carregar_lista,
    item_do_dia,
    ler_lista,
)


def _dados(**campos):
    dados = {
        "versao": 1,
        "inicio": "2027-01-01",
        "itens": [
            {"ref": "MRK.1.1-8", "pergunta": "P1"},
            {"ref": "MRK.1.9-11", "pergunta": "P2"},
        ],
    }
    dados.update(campos)
    return dados


def _um_item(ref="MRK.1.1-8", pergunta="P"):
    return _dados(itens=[{"ref": ref, "pergunta": pergunta}])


def test_ler_lista_valida():
    lista = ler_lista(_dados(status="PROPOSTA"))
    assert lista.versao == 1
    assert lista.inicio == date(2027, 1, 1)
    assert len(lista.itens) == 2
    assert lista.itens[0] == ItemPassagem(ref="MRK.1.1-8", pergunta="P1")


def test_intervalo_de_um_versiculo_e_pergunta_no_limite():
    item = ler_lista(_um_item("MRK.1.1-1", f"  {'a' * 300}  ")).itens[0]
    assert item == ItemPassagem(ref="MRK.1.1-1", pergunta="a" * 300)


@pytest.mark.parametrize(
    "ref",
    [
        "MRK.17.1-3",
        "MRK.1.1-99",
        "XXX.1.1-2",
        "MRK.1",
        "MRK.1.8-1",
        "MRK.1.1",
        "MRK.1.99-99",
        "",
        None,
    ],
)
def test_ref_invalida_ou_sem_intervalo(ref):
    with pytest.raises(ListaInvalida):
        ler_lista(_um_item(ref=ref))


@pytest.mark.parametrize("pergunta", ["", "   ", "a" * 301, None])
def test_pergunta_vazia_ou_longa(pergunta):
    with pytest.raises(ListaInvalida):
        ler_lista(_um_item(pergunta=pergunta))


@pytest.mark.parametrize(
    "dados",
    [
        [],
        {},
        _dados(versao="1"),
        _dados(inicio="01/01/2027"),
        _dados(inicio="20270101"),
        _dados(inicio="2027-02-30"),
        _dados(inicio=20270101),
        _dados(itens=None),
        _dados(itens=["MRK.1.1-8"]),
    ],
)
def test_formato_invalido(dados):
    with pytest.raises(ListaInvalida):
        ler_lista(dados)


def test_inicio_ausente_nao_vira_nulo_em_silencio():
    dados = _dados()
    del dados["inicio"]
    with pytest.raises(ListaInvalida):
        ler_lista(dados)


def test_item_do_dia_limites():
    lista = ler_lista(_dados())
    assert item_do_dia(lista, date(2026, 12, 31)) is None
    assert item_do_dia(lista, date(2027, 1, 1)) == lista.itens[0]
    assert item_do_dia(lista, date(2027, 1, 2)) == lista.itens[1]
    assert item_do_dia(lista, date(2027, 1, 3)) is None
    sem_inicio = ler_lista(_dados(inicio=None))
    assert item_do_dia(sem_inicio, date(2027, 1, 1)) is None


def test_arquivo_do_repositorio_carrega():
    carregar_lista()


def test_carregar_de_um_caminho(tmp_path):
    caminho = tmp_path / "lista.json"
    caminho.write_text(json.dumps(_dados()), encoding="utf-8")
    assert carregar_lista(caminho) == ler_lista(_dados())


def test_arquivo_que_nao_e_json(tmp_path):
    caminho = tmp_path / "lista.json"
    caminho.write_text("{", encoding="utf-8")
    with pytest.raises(ListaInvalida):
        carregar_lista(caminho)


def test_lista_de_marcos_cobre_o_livro_em_ordem():
    lista = carregar_lista()
    # Termina em 16:20 (final longo). Se o dono encerrar em 16:8, ver o arquivo
    # de revisão em docs/superpowers/plans.
    versos = livro_por_id("MRK").versos
    assert lista.inicio == date(2026, 12, 24)  # aprovada pelo dono: Mc 1:1-8 nesse dia
    assert len(lista.itens) >= 80
    cobertos = []
    for item in lista.itens:
        ref = ler_codigo(item.ref)
        assert ref.livro == "MRK", item.ref
        fim = ref.verso_fim or ref.verso_ini
        assert 3 <= fim - ref.verso_ini + 1 <= 20, item.ref
        cobertos += [(ref.capitulo, v) for v in range(ref.verso_ini, fim + 1)]
        assert item.pergunta and len(item.pergunta) <= 160, item.ref
        assert item.pergunta.endswith("?"), item.ref
    assert cobertos == [
        (cap, v) for cap, total in enumerate(versos, 1) for v in range(1, total + 1)
    ]
