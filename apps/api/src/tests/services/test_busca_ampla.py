"""Busca ampla: todas as versões abertas, parte das palavras, um resultado por versículo.

No SQLite dos testes a regra roda em Python (palavras inteiras, sem stemming);
o SQL do PostgreSQL é testado pela forma (sem banco local).
"""

import json
import logging
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.exc import OperationalError

from src.services.biblia import busca_ampla
from src.services.biblia.busca import buscar_aberta, buscar_biblia, indexar_versao, interpretar
from src.services.biblia.busca_ampla import (
    Achado,
    _ampla_like,
    buscar_ampla,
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
    _livro(tmp_path, "kjv", "ACT", [["The former treatise have I made, O Theophilus."]])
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


class _Resultado:
    def __init__(self, linhas=None, escalar=None):
        self._linhas, self._escalar = linhas or [], escalar

    def all(self):
        return self._linhas

    def scalar_one(self):
        return self._escalar


class _BancoFalso:
    """Registra o SQL executado; devolve página vazia e uma contagem."""

    def __init__(self):
        self.sqls = []

    async def execute(self, sql, params=None):
        self.sqls.append(str(sql))
        return _Resultado(escalar=7) if "count(*) FROM melhor" in str(sql) else _Resultado()


class TestSqlAmpla:
    def _sql(self, consulta="amor Deus", **kw):
        args = dict(testamento=None, livro=None, ordem="relevancia", page=1, limit=20)
        args.update(kw)
        return busca_ampla.sql_ampla(consultas_por_idioma(consulta), **args)

    def test_consulta_so_em_parametros(self):
        q = self._sql("zzqx'; drop table x")
        assert "zzqx" not in q.pagina and "drop" not in q.pagina
        assert "zzqx" not in q.contagem and "drop" not in q.contagem
        assert any("zzqx" in str(v) for v in q.params.values())

    def test_dicionarios_da_lista_fechada(self):
        import re as _re
        q = busca_ampla.sql_ampla({"pt": interpretar("amor", "pt", sem_vazias=True)}, None, None, "relevancia", 1, 20)
        assert set(_re.findall(r"'(portuguese|english|spanish|\w+)'", q.pagina)) <= {"portuguese", *busca_ampla.VERSOES_ABERTAS}
        assert "'english'" not in q.pagina and "'spanish'" not in q.pagina

    def test_forma(self):
        q = self._sql("amor Deus -mundo", page=2)
        for pedaco in ("numnode(", "DISTINCT ON (", "count(*) OVER ()", "ts_rank_cd(", "LIMIT :limit OFFSET :offset", "NOT EXISTS"):
            assert pedaco in q.pagina, pedaco
        assert q.params["limit"] == 20 and q.params["offset"] == 20
        assert "NOT EXISTS" not in self._sql("amor Deus").pagina

    def test_ordem_canonica(self):
        final = self._sql(ordem="canonica").pagina.rsplit("ORDER BY", 1)[1]
        assert final.strip().startswith("m.book_order")
        rel = self._sql().pagina.rsplit("ORDER BY", 1)[1]
        assert rel.strip().startswith("(m.palavras = m.total_palavras) DESC, m.palavras DESC")

    def test_versoes_por_parametro(self):
        q = self._sql()
        assert set(busca_ampla.VERSOES_ABERTAS) <= set(q.params.values())

    def test_sem_termos_nem_frases(self):
        assert busca_ampla.sql_ampla({}, None, None, "relevancia", 1, 20) is None

    async def test_pagina_alem_do_fim_usa_contagem(self):
        banco = _BancoFalso()
        total, achados = await busca_ampla._ampla_postgres(banco, consultas_por_idioma("amor"), None, None, "relevancia", 3, 20)
        assert (total, achados) == (7, [])
        assert len(banco.sqls) == 2 and "count(*) FROM melhor" in banco.sqls[1]


class TestResultado:
    async def test_leitor_em_portugues_ve_texto_em_portugues(self, db, biblias):
        res = await buscar_ampla(db, "amó Dios al mundo", "blivre")
        assert (res.versao, res.versao_texto, res.provedor, res.recuo) == ("blivre", "blivre", None, False)
        v = res.versiculos[0]
        assert v.codigo == "JHN.3.16" and v.texto.startswith("Porque Deus amou")
        assert v.achado_em == "rv1909" and "Dios" in v.trecho_achado
        assert [v.trecho_achado[x:y] for x, y in v.destaques_achado] == ["amó", "Dios", "mundo"]
        assert (v.palavras, v.total_palavras) == (3, 3)
        assert v.versao_texto is None

    async def test_licenciada_mostra_aberta_do_idioma(self, db, biblias):
        with patch("src.services.biblia.apibible.buscar", new_callable=AsyncMock) as ab, \
             patch("src.services.biblia.youversion.buscar_referencias", new_callable=AsyncMock) as yv:
            res = await buscar_biblia(db, "amó Dios al mundo", "nvi", escopo="todas")
        ab.assert_not_awaited()
        yv.assert_not_awaited()
        assert (res.versao, res.versao_texto, res.recuo, res.provedor) == ("nvi", "blivre", False, None)
        assert res.versiculos[0].texto.startswith("Porque Deus amou")

    async def test_versiculo_que_falta_na_exibicao(self, db, biblias):
        res = await buscar_ampla(db, "former treatise", "blivre")
        v = res.versiculos[0]
        assert v.codigo == "ACT.1.1" and v.texto.startswith("The former treatise")
        assert v.versao_texto == "kjv" and v.achado_em is None

    async def test_falha_do_banco_recua_sem_logar_a_consulta(self, db, biblias, monkeypatch, caplog):
        async def quebra(*a, **k):
            raise OperationalError("SELECT", {}, ValueError("caiu"))

        monkeypatch.setattr(busca_ampla, "_ampla_like", quebra)
        with caplog.at_level(logging.WARNING):
            res = await buscar_ampla(db, "Deus filho", "blivre")
        esperado = await buscar_aberta(db, "Deus filho", "blivre")
        assert [v.codigo for v in res.versiculos] == [v.codigo for v in esperado.versiculos] == ["JHN.3.16", "JHN.3.17"]
        assert caplog.records and all("Deus filho" not in r.getMessage() for r in caplog.records)
        assert any("ValueError" in r.getMessage() for r in caplog.records)  # a causa vai para o log

    async def test_referencia_continua_direta(self, db, biblias):
        assert (await buscar_biblia(db, "Jo 3:16", "blivre", escopo="todas")).referencia == "JHN.3.16"

    async def test_pagina_alem_do_fim_mantem_o_total(self, db, biblias):
        res = await buscar_ampla(db, "Deus", "blivre", page=9, limit=1)
        assert res.total == 3 and res.versiculos == []


class TestCorrecoesDaRevisao:
    def test_exato_antes_do_aproximado(self):
        exato = _a("JHN", 6, 63, "blivre", 2, total=2, ordem=42)
        parcial = _a("JHN", 6, 64, "rv1909", 3, total=5, rank=0.9, ordem=42)
        assert ordenar([parcial, exato], "relevancia") == [exato, parcial]

    def test_por_versiculo_prefere_a_versao_que_bateu_tudo(self):
        escolhido = escolher_por_versiculo([_a("JHN", 3, 16, "rv1909", 3, total=5), _a("JHN", 3, 16, "blivre", 2, total=2)])
        assert _refs(escolhido) == [("JHN", 3, 16, "blivre")]

    def test_sql_poe_o_exato_primeiro(self):
        q = busca_ampla.sql_ampla(consultas_por_idioma("Deus da vida"), None, None, "relevancia", 1, 20)
        assert "DISTINCT ON (w.book, w.chapter, w.verse) w.* FROM validos w ORDER BY w.book, w.chapter, w.verse, (w.palavras = w.total_palavras) DESC" in q.pagina

    def test_cada_tsquery_calculada_uma_vez(self):
        import re as _re
        q = busca_ampla.sql_ampla(consultas_por_idioma('amor Deus perd* "tal maneira" -mundo'), None, None, "relevancia", 1, 20)
        usos = _re.findall(r":(p\d+)\b", q.pagina)
        repetidos = {k for k in usos if usos.count(k) > 1}
        assert repetidos == set(), repetidos

    async def test_falha_mantem_a_versao_pedida(self, db, biblias, monkeypatch):
        async def quebra(*a, **k):
            raise OperationalError("SELECT", {}, ValueError("caiu"))

        monkeypatch.setattr(busca_ampla, "_ampla_like", quebra)
        res = await buscar_ampla(db, "Deus filho", "nvi")
        assert (res.versao, res.versao_texto, res.recuo) == ("nvi", "blivre", True)
