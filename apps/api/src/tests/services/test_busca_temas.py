"""Busca por tema (docs/superpowers/specs/2026-12-24-busca-por-tema-design.md).

Detecção e consultas por tema; no SQLite a regra roda em Python, o SQL do
PostgreSQL é testado pela forma.
"""

import json

import pytest

from src.services.biblia.busca import buscar_biblia, indexar_versao
from src.services.biblia.busca_ampla import buscar_ampla, consultas_por_idioma, sql_ampla
from src.services.biblia.temas import TEMAS, consultas_do_tema, detectar_tema


def _livro(pasta, versao, usfm, capitulos):
    d = pasta / versao
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{usfm}.json").write_text(json.dumps({"id": usfm, "capitulos": capitulos}, ensure_ascii=False), encoding="utf-8")


def _isa41(v10):
    return [[""] for _ in range(40)] + [[""] * 9 + [v10]]


@pytest.fixture
async def biblias(db, tmp_path):
    _livro(tmp_path, "blivre", "ISA", _isa41(
        "Não temas, porque eu sou contigo; não te assombres, porque eu sou teu Deus; eu te fortaleço."
    ))
    _livro(tmp_path, "kjv", "ISA", _isa41("Fear thou not; for I am with thee: be not dismayed; for I am thy God."))
    _livro(tmp_path, "blivre", "GEN", [["No princípio criou Deus os céus e a terra."]])
    for v in ("blivre", "kjv"):
        await indexar_versao(db, str(tmp_path), v)


class TestDetectar:
    def test_pergunta_com_medo(self):
        d = detectar_tema("quando estou com medo")
        assert d.ids == ["medo"]
        assert d.extras == []

    def test_o_que_a_biblia_diz(self):
        assert detectar_tema("o que a Bíblia diz sobre ansiedade").ids == ["ansiedade"]

    def test_dois_temas_na_ordem(self):
        assert detectar_tema("ansiedade no trabalho").ids == ["ansiedade", "trabalho"]

    def test_outros_idiomas(self):
        assert detectar_tema("I am afraid").ids == ["medo"]
        assert detectar_tema("tengo miedo").ids == ["medo"]

    def test_extras(self):
        assert detectar_tema("medo de altura").extras == ["altura"]

    def test_operadores_desligam(self):
        assert detectar_tema('"não temas"') is None
        assert detectar_tema("medo -leão") is None
        assert detectar_tema("med*") is None

    def test_sem_tema(self):
        assert detectar_tema("pai nosso") is None
        assert detectar_tema("no princípio criou") is None

    def test_gatilho_curto_exato(self):
        assert detectar_tema("fé").ids == ["fe"]
        assert detectar_tema("festa") is None

    def test_vinte_e_quatro_temas(self):
        assert len(TEMAS) == 24


class TestConsultas:
    def test_tres_idiomas_minimo_um(self):
        cs = consultas_do_tema(detectar_tema("medo"))
        assert set(cs) == {"pt", "en", "es"}
        assert all(c.minimo == 1 for c in cs.values())
        primeiro = cs["pt"].termos[0]
        assert primeiro.palavra == "medo"
        assert primeiro.variacoes == ["temor", "temer", "temas"]

    def test_sql_usa_minimo(self):
        q = sql_ampla(consultas_do_tema(detectar_tema("medo")), None, None, "relevancia", 1, 20)
        assert "AS minimo" in q.pagina
        assert "t.palavras >= t.minimo" in q.pagina
        comum = sql_ampla(consultas_por_idioma("amor de Deus"), None, None, "relevancia", 1, 20)
        assert "t.palavras >= t.minimo" in comum.pagina


class TestBusca:
    async def test_acha_pelo_tema(self, db, biblias):
        res = await buscar_ampla(db, "quando estou com medo", "blivre")
        codigos = [v.codigo for v in res.versiculos]
        assert res.total >= 1
        assert "ISA.41.10" in codigos
        assert res.tema == ["medo"]
        assert res.por_tema is True
        v = res.versiculos[codigos.index("ISA.41.10")]
        assert v.palavras is None and v.total_palavras is None
        assert v.destaques

    async def test_exato_desliga(self, db, biblias):
        res = await buscar_ampla(db, "quando estou com medo", "blivre", exato=True)
        assert res.por_tema is False
        assert res.tema == ["medo"]
        assert "ISA.41.10" not in [v.codigo for v in res.versiculos]

    async def test_uma_versao_sem_tema(self, db, biblias):
        res = await buscar_biblia(db, "medo", "blivre", escopo="versao")
        assert res.tema == []
        assert res.por_tema is False
