import json
import tempfile
import unittest
from pathlib import Path

import originais_blocos as b
import originais_gerar as g
from test_originais_gerar import dados_falsos


class Blocos(unittest.TestCase):
    def preparar(self, d):
        raiz, mem, blocos = Path(d) / "dados", Path(d) / "mem", Path(d) / "blocos"
        dados_falsos(raiz)
        mem.mkdir()
        for tipo in ("glosas", "lexico"):
            g.gravar_memoria(mem, tipo, "pt", {})
        return raiz, mem, blocos

    def entradas(self, blocos):
        return sorted(blocos.glob("*.entrada.json"))

    def test_exportar_cria_entrada_e_mapa_sem_chaves_na_entrada(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem, blocos = self.preparar(d)
            n = b.exportar(raiz, mem, "pt", blocos, piloto=False)
            self.assertEqual(n, 2)  # um bloco de glosas, um de léxico
            ent = json.loads((blocos / "pt-g-0001.entrada.json").read_text(encoding="utf-8"))
            self.assertIn("instrucoes", ent)
            self.assertIn("saida", ent)
            self.assertEqual({i["id"] for i in ent["itens"]}, {"0", "1", "2"})
            self.assertNotIn("H1961|and it came to pass", json.dumps(ent))  # chaves só no mapa
            mapa = json.loads((blocos / "pt-g-0001.mapa.json").read_text(encoding="utf-8"))
            self.assertEqual(mapa["tipo"], "g")
            self.assertEqual(len(mapa["chaves"]), 3)
            self.assertTrue((blocos / "pt-l-0001.entrada.json").exists())

    def test_exportar_de_novo_nao_repete_o_que_esta_em_andamento(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem, blocos = self.preparar(d)
            b.exportar(raiz, mem, "pt", blocos, piloto=False)
            self.assertEqual(b.exportar(raiz, mem, "pt", blocos, piloto=False), 0)
            self.assertEqual(len(self.entradas(blocos)), 2)

    def test_exportar_filtra_tipo_e_limita_blocos(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem, blocos = self.preparar(d)
            self.assertEqual(b.exportar(raiz, mem, "pt", blocos, piloto=False, tipo="l", max_blocos=1), 1)
            self.assertEqual([p.name for p in self.entradas(blocos)], ["pt-l-0001.entrada.json"])

    def test_importar_valida_grava_e_arquiva(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem, blocos = self.preparar(d)
            b.exportar(raiz, mem, "pt", blocos, piloto=False, tipo="g")
            mapa = json.loads((blocos / "pt-g-0001.mapa.json").read_text(encoding="utf-8"))
            ids = {c: str(i) for i, c in enumerate(mapa["chaves"])}
            saida = {"itens": [
                {"id": ids["H1961|and it came to pass"], "t": "e aconteceu"},
                {"id": ids["H3117G|in/ days"], "t": "em dias"},  # perdeu "/": falha
            ]}
            (blocos / "pt-g-0001.saida.json").write_text(json.dumps(saida), encoding="utf-8")
            r = b.importar(raiz, mem, "pt", blocos)
            self.assertEqual(r, {"blocos": 1, "ok": 1, "falhas": 2})
            self.assertEqual(g.ler_memoria(mem, "glosas", "pt"), {"H1961|and it came to pass": "e aconteceu"})
            self.assertEqual(self.entradas(blocos), [])
            self.assertTrue((blocos / "feitos" / "pt-g-0001.saida.json").exists())
            estado = json.loads((mem / ".estado-pt.json").read_text(encoding="utf-8"))
            self.assertEqual(estado["tentativas"]["H3117G|in/ days"], 1)
            # a falha volta a ser exportada num bloco novo, com numeração seguinte
            self.assertEqual(b.exportar(raiz, mem, "pt", blocos, piloto=False, tipo="g"), 1)
            mapa2 = json.loads((blocos / "pt-g-0002.mapa.json").read_text(encoding="utf-8"))
            self.assertIn("H3117G|in/ days", mapa2["chaves"])
            self.assertNotIn("H1961|and it came to pass", mapa2["chaves"])

    def test_importar_ignora_bloco_sem_saida_e_falha_com_json_invalido(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem, blocos = self.preparar(d)
            b.exportar(raiz, mem, "pt", blocos, piloto=False)
            (blocos / "pt-l-0001.saida.json").write_text("isto não é json", encoding="utf-8")
            r = b.importar(raiz, mem, "pt", blocos)
            self.assertEqual(r["blocos"], 1)
            self.assertEqual(r["ok"], 0)
            self.assertTrue((blocos / "pt-g-0001.entrada.json").exists())  # sem saída: fica
            self.assertFalse((blocos / "pt-l-0001.entrada.json").exists())

    def test_importar_nao_mistura_linguas(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem, blocos = self.preparar(d)
            b.exportar(raiz, mem, "pt", blocos, piloto=False, tipo="g")
            (blocos / "pt-g-0001.saida.json").write_text('{"itens": []}', encoding="utf-8")
            for tipo in ("glosas", "lexico"):
                g.gravar_memoria(mem, tipo, "es", {})
            self.assertEqual(b.importar(raiz, mem, "es", blocos)["blocos"], 0)
            self.assertTrue((blocos / "pt-g-0001.entrada.json").exists())


if __name__ == "__main__":
    unittest.main()
