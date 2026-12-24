"""Busca ampla: todas as versões abertas, parte das palavras, um resultado por versículo.

No SQLite dos testes a regra roda em Python (palavras inteiras, sem stemming);
o SQL do PostgreSQL é testado pela forma (sem banco local).
"""

import json

import pytest

from src.services.biblia import busca_ampla
from src.services.biblia.busca import indexar_versao, interpretar
from src.services.biblia.busca_ampla import (
    Achado,
    _ampla_like,
    consultas_por_idioma,
    escolher_por_versiculo,
    minimo_palavras,
    ordenar,
)


def _livro(pasta, versao, usfm, capitulos):
    d = pasta / versao
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{usfm}.json").write_text(json.dumps({"id": usfm, "capitulos": capitulos}, ensure_ascii=False), encoding="utf-8")


def _cap3(v16, v17=""):
    return [[""], [""], [""] * 15 + [v16] + ([v17] if v17 else [])]


@pytest.fixture
async def biblias(db, tmp_path):
    _livro(tmp_path, "blivre", "GEN", [["No princípio criou Deus os céus e a terra."]])
    _livro(tmp_path, "blivre", "JHN", _cap3(
        "Porque Deus amou o mundo de tal maneira que deu seu Filho.",
        "Deus enviou o Filho.",
    ))
    _livro(tmp_path, "kjv", "JHN", _cap3("For God so loved the world, that he gave his only begotten Son."))
    _livro(tmp_path, "rv1909", "JHN", _cap3("Porque de tal manera amó Dios al mundo, que ha dado á su Hijo unigénito."))
    for v in ("blivre", "kjv", "rv1909"):
        await indexar_versao(db, str(tmp_path), v)


def _a(livro, cap, verso, versao, palavras, total=3, rank=0.0, ordem=0):
    return Achado(livro, cap, verso, versao, "x", ordem, palavras, total, rank)


def _refs(achados):
    return sorted((a.livro, a.capitulo, a.verso, a.versao) for a in achados)


class TestRegra:
    def test_minimo_palavras(self):
        assert [minimo_palavras(n) for n in range(1, 9)] == [1, 2, 2, 3, 3, 4, 5, 5]

    def test_vazias_saem_antes_do_limite(self):
        consulta = "o a de do da " + " ".join(f"p{i}" for i in range(8))
        c = interpretar(consulta, "pt", sem_vazias=True)
        assert [t.palavra for t in c.termos] == [f"p{i}" for i in range(8)]
        hoje = interpretar(consulta, "pt")
        assert [t.palavra for t in hoje.termos][:5] == ["o", "a", "de", "do", "da"]
        assert len(hoje.termos) == 8

    def test_vazias_por_idioma(self):
        assert [t.palavra for t in interpretar("the prodigal son", "en", sem_vazias=True).termos] == ["prodigal", "son"]
        assert [t.palavra for t in interpretar("son hijos", "es", sem_vazias=True).termos] == ["hijos"]

    def test_escolher_por_versiculo(self):
        mais = escolher_por_versiculo([_a("JHN", 3, 16, "blivre", 2), _a("JHN", 3, 16, "rv1909", 3)])
        assert _refs(mais) == [("JHN", 3, 16, "rv1909")]
        empate = escolher_por_versiculo([_a("JHN", 3, 16, "kjv", 3), _a("JHN", 3, 16, "blivre", 3)])
        assert _refs(empate) == [("JHN", 3, 16, "blivre")]
        rank = escolher_por_versiculo([_a("JHN", 3, 16, "blivre", 3, rank=0.1), _a("JHN", 3, 16, "kjv", 3, rank=0.5)])
        assert _refs(rank) == [("JHN", 3, 16, "kjv")]

    def test_ordenar(self):
        a = _a("GEN", 1, 1, "blivre", 2, ordem=0)
        b = _a("JHN", 3, 16, "blivre", 3, ordem=42)
        c = _a("JHN", 3, 17, "blivre", 3, rank=0.9, ordem=42)
        assert ordenar([a, b, c], "relevancia") == [c, b, a]
        assert ordenar([c, b, a], "canonica") == [a, b, c]

    def test_so_palavras_vazias(self):
        assert "pt" not in consultas_por_idioma("o que é")


class TestCaminhoDosTestes:
    async def test_espanhol_acha_versiculo_lido_em_portugues(self, db, biblias):
        achados = await _ampla_like(db, consultas_por_idioma("amó Dios al mundo"), None, None)
        assert _refs(achados) == [("JHN", 3, 16, "rv1909")]
        assert (achados[0].palavras, achados[0].total_palavras) == (3, 3)

    async def test_parte_das_palavras(self, db, biblias):
        tres = await _ampla_like(db, consultas_por_idioma("princípio criou Deus mar vento"), None, None)
        assert [(a.livro, a.palavras, a.total_palavras) for a in tres if a.versao == "blivre"] == [("GEN", 3, 5)]
        dois = await _ampla_like(db, consultas_por_idioma("princípio criou mar vento sol"), None, None)
        assert [a for a in dois if a.livro == "GEN"] == []

    async def test_exclusao_por_versiculo(self, db, biblias):
        assert _refs(await _ampla_like(db, consultas_por_idioma("God"), None, None)) == [("JHN", 3, 16, "kjv")]
        assert await _ampla_like(db, consultas_por_idioma("God -mundo"), None, None) == []

    async def test_frase_obrigatoria_na_mesma_versao(self, db, biblias):
        assert _refs(await _ampla_like(db, consultas_por_idioma('"tal manera"'), None, None)) == [("JHN", 3, 16, "rv1909")]
        assert await _ampla_like(db, consultas_por_idioma('"tal maneira" Dios'), None, None) == []

    async def test_filtro_de_testamento(self, db, biblias):
        achados = await _ampla_like(db, consultas_por_idioma("Deus"), "AT", None)
        assert {a.livro for a in achados} == {"GEN"}

    async def test_so_palavras_vazias_nao_acha_nada(self, db, biblias):
        assert await _ampla_like(db, consultas_por_idioma("o de the of el"), None, None) == []
