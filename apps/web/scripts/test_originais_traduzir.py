# apps/web/scripts/test_originais_traduzir.py
import json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as NS
import originais_gerar as g
import originais_traduzir as tr
from test_originais_gerar import dados_falsos

def msg(texto, stop="end_turn"):
    return NS(type="succeeded", message=NS(stop_reason=stop, content=[NS(type="text", text=texto)],
                                           usage=NS(input_tokens=1000, output_tokens=200)))

class LoteFalso:
    def __init__(self, resultados): self.resultados, self.criados = resultados, []
    def create(self, requests): self.criados.append(requests); return NS(id="lote-1", processing_status="in_progress")
    def retrieve(self, id): return NS(id=id, processing_status="ended")
    def results(self, id): return iter(self.resultados)

def cliente(resultados): return NS(messages=NS(batches=LoteFalso(resultados)))

class Tradutor(unittest.TestCase):
    def preparar(self, d):
        raiz, mem = Path(d) / "dados", Path(d) / "mem"
        dados_falsos(raiz); mem.mkdir()
        for tipo in ("glosas", "lexico"): g.gravar_memoria(mem, tipo, "pt", {})
        return raiz, mem

    def test_montar_pedidos_params_e_mapa(self):
        reqs, mapa = tr.montar_pedidos({"H1961|x": {"strong": "H1961", "en": "x", "lexico": "to be"}}, {}, "pt")
        p = reqs[0]["params"]
        self.assertEqual(p["model"], "claude-sonnet-5-5")
        self.assertEqual(p["thinking"], {"type": "between_tools"})
        self.assertEqual(p["output_config"]["effort"], "medium")
        self.assertEqual(p["output_config"]["format"]["type"], "json_schema")
        self.assertNotIn("fallbacks", p)
        self.assertEqual(mapa[reqs[0]["custom_id"]], {"tipo": "g", "chaves": ["H1961|x"]})

    def test_glosas_em_pedidos_de_150(self):
        itens = {f"H1|w{i}": {"strong": "H1", "en": f"w{i}", "lexico": ""} for i in range(151)}
        reqs, _ = tr.montar_pedidos(itens, {}, "pt")
        self.assertEqual(len(reqs), 2)

    def test_piloto_so_rute_e_filipenses(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = self.preparar(d)
            gl, vb = tr.pendentes(raiz, mem, "pt", piloto=True, estado={"tentativas": {}})
        self.assertIn("G3972|Paul", gl)
        self.assertLessEqual(set(vb), {"H1961", "H3117G", "G3972"})

    def test_ciclo_enviar_coletar_valida_e_retoma(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = self.preparar(d)
            c = cliente([])
            tr.enviar(raiz, mem, "pt", piloto=False, simular=False, cliente=c)
            estado = json.loads((mem / ".estado-pt.json").read_text(encoding="utf-8"))
            mapa = estado["lotes"][0]["mapa"]
            gid = next(k for k, v in mapa.items() if v["tipo"] == "g")
            ids = {ch: str(i) for i, ch in enumerate(mapa[gid]["chaves"])}
            resposta = {"itens": [
                {"id": ids["H1961|and it came to pass"], "t": "e aconteceu"},
                {"id": ids["H3117G|in/ days"], "t": "em dias"},          # perdeu "/": falha
                {"id": "999", "t": "sobrando"},                          # id fora do mapa: ignorado
            ]}                                                           # G3972 faltando: falha
            c.messages.batches.resultados = [NS(custom_id=gid, result=msg(json.dumps(resposta)))]
            tr.coletar(raiz, mem, "pt", cliente=c)
            self.assertEqual(g.ler_memoria(mem, "glosas", "pt"), {"H1961|and it came to pass": "e aconteceu"})
            estado = json.loads((mem / ".estado-pt.json").read_text(encoding="utf-8"))
            self.assertEqual(estado["tentativas"]["H3117G|in/ days"], 1)
            self.assertEqual(estado["tentativas"]["G3972|Paul"], 1)
            self.assertGreater(tr.custo_usd(estado), 0)
            gl, _ = tr.pendentes(raiz, mem, "pt", piloto=False, estado=estado)
            self.assertNotIn("H1961|and it came to pass", gl)
            self.assertIn("H3117G|in/ days", gl)

    def test_recusa_e_max_tokens_contam_como_falha(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = self.preparar(d)
            for stop in ("refusal", "max_tokens"):
                estado = {"tentativas": {}, "custo": {"entrada": 0, "saida": 0}}
                mapa = {"g-0": {"tipo": "g", "chaves": ["H1961|and it came to pass"]}}
                r = tr.aplicar_resultados([NS(custom_id="g-0", result=msg('{"itens":[{"id":"0","t":"e aconteceu"}]}', stop))],
                                          mapa, g.coletar_glosas(raiz, "pt"), {}, mem, "pt", estado)
                self.assertEqual(r["ok"], 0)
                self.assertEqual(estado["tentativas"]["H1961|and it came to pass"], 1)

    def test_glosa_do_verbete_aceita_barra_de_alternativa(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = self.preparar(d)
            estado = {"tentativas": {}, "custo": {"entrada": 0, "saida": 0}}
            verbetes = {"H3117G": {"glosa": "day/time", "def": "<b>day</b>"}}
            mapa = {"l-0": {"tipo": "l", "chaves": ["H3117G"]}}
            texto = json.dumps({"itens": [{"id": "0", "glosa": "dia", "def": "<b>dia</b>"}]})
            r = tr.aplicar_resultados([NS(custom_id="l-0", result=msg(texto))], mapa, {}, verbetes, mem, "pt", estado)
            self.assertEqual(r["ok"], 1)
            self.assertEqual(g.ler_memoria(mem, "lexico", "pt")["H3117G"]["glosa"], "dia")

    def test_segunda_falha_sai_dos_pendentes_e_vai_ao_relatorio(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = self.preparar(d)
            estado = {"tentativas": {"G3972|Paul": 2}, "custo": {"entrada": 0, "saida": 0}, "lotes": []}
            gl, _ = tr.pendentes(raiz, mem, "pt", piloto=False, estado=estado)
            self.assertNotIn("G3972|Paul", gl)
            tr.relatorio_falhas(estado, mem, "pt")
            self.assertIn("G3972|Paul", json.loads((mem / "falhas.pt.json").read_text(encoding="utf-8")))

    def test_simular_nao_cria_lote(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = self.preparar(d)
            c = cliente([])
            tr.enviar(raiz, mem, "pt", piloto=True, simular=True, cliente=c)
            self.assertEqual(c.messages.batches.criados, [])
            self.assertFalse((mem / ".estado-pt.json").exists())

    def test_modulo_nao_importa_anthropic(self):
        import sys
        self.assertNotIn("anthropic", sys.modules)


if __name__ == "__main__":
    unittest.main()
