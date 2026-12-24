"""Lista de reserva do versículo do dia: carga, validação e item por data."""

import json
from datetime import date

import pytest

from src.services.biblia.versiculo_do_dia import (
    ListaInvalida,
    carregar_lista_versiculos,
    item_da_lista,
    ref_valida,
)

_ARQUIVO_REAL = "versiculos_do_dia.json"


def _refs(total):
    """``total`` referências válidas e distintas (Salmo 119 e Salmo 1 em diante)."""
    refs = [f"PSA.119.{v}" for v in range(1, 177)]
    refs += [f"MAT.5.{v}" for v in range(1, 49)]
    refs += [f"LUK.1.{v}" for v in range(1, 81)]
    refs += [f"LUK.2.{v}" for v in range(1, 53)]
    refs += [f"JHN.6.{v}" for v in range(1, 72)]
    return refs[:total]


def _gravar(tmp_path, dados):
    caminho = tmp_path / _ARQUIVO_REAL
    texto = dados if isinstance(dados, str) else json.dumps(dados)
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def test_lista_real_tem_366_itens_validos_sem_repeticao():
    itens = carregar_lista_versiculos()
    assert len(itens) == 366
    assert len(set(itens)) == 366
    assert all(ref_valida(i) for i in itens)


def test_lista_real_e_proposta():
    from src.services.biblia import versiculo_do_dia

    caminho = versiculo_do_dia.Path(versiculo_do_dia.__file__).with_name(_ARQUIVO_REAL)
    assert json.loads(caminho.read_text(encoding="utf-8"))["status"].startswith("PROPOSTA")


def test_livros_seguidos_nao_se_repetem():
    livros = [i.split(".")[0] for i in carregar_lista_versiculos()]
    assert [n for n, (a, b) in enumerate(zip(livros, livros[1:]), 1) if a == b] == []


def test_dia_366_tem_item():
    itens = carregar_lista_versiculos()
    assert item_da_lista(itens, date(2028, 12, 31)) == itens[365]
    assert item_da_lista(itens, date(2027, 1, 1)) == itens[0]


@pytest.mark.parametrize("codigo", ["JHN.3.16", "PHP.4.6-7", "PSA.23.1-3"])
def test_ref_valida(codigo):
    assert ref_valida(codigo)


@pytest.mark.parametrize(
    "codigo",
    ["JHN.3.37", "JHN.3.16-20", "JHN.3", "XXX.1.1", "", "JHN.3.16-16", "jhn.3.16", None],
)
def test_ref_invalida(codigo):
    assert not ref_valida(codigo)


def test_arquivo_valido_de_um_caminho(tmp_path):
    caminho = _gravar(tmp_path, {"versao": 1, "itens": _refs(366)})
    assert carregar_lista_versiculos(caminho) == tuple(_refs(366))


@pytest.mark.parametrize(
    "dados",
    [
        {"versao": 1, "itens": _refs(365)},
        {"versao": 1, "itens": _refs(365) + _refs(1)},
        {"versao": 1, "itens": _refs(365) + ["JHN.3.37"]},
        {"versao": 1},
        "{",
        [],
    ],
    ids=["365-itens", "duplicata", "ref-invalida", "sem-itens", "nao-json", "nao-objeto"],
)
def test_arquivo_invalido(tmp_path, dados):
    with pytest.raises(ListaInvalida):
        carregar_lista_versiculos(_gravar(tmp_path, dados))
