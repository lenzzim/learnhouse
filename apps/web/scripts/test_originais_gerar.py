# apps/web/scripts/test_originais_gerar.py
import json, tempfile, unittest
from pathlib import Path
import originais_gerar as g

def dados_falsos(raiz: Path):
    (raiz / "original/RUT").mkdir(parents=True)
    (raiz / "original/PHP").mkdir(parents=True)
    (raiz / "lexico/H").mkdir(parents=True)
    (raiz / "lexico/G").mkdir(parents=True)
    rut = [[], [["וַיְהִי", "vay.Hi", "H1961", "HVqw3ms", "and it came to pass,"],
                 ["בִּ/ימֵי", "bi/y.Mei", "H3117G", "HR/Ncmpc", "in/ days"],
                 ["", "", "H9001", "", ","]]]
    php = [[], [["Παῦλος", "Paulos", "G3972", "N-NSM", "Paul,", "Pablo,", ""]]]
    (raiz / "original/RUT/1.json").write_text(json.dumps(rut), encoding="utf-8")
    (raiz / "original/PHP/1.json").write_text(json.dumps(php), encoding="utf-8")
    (raiz / "lexico/H/19.json").write_text(json.dumps({"H1961": {"lema": "הָיָה", "translit": "hayah", "morf": "V", "glosa": "to be", "def": "<b>to be</b>, see Gn 1:2<br>LXX γίνομαι"}}), encoding="utf-8")
    (raiz / "lexico/H/31.json").write_text(json.dumps({"H3117G": {"lema": "יוֹם", "translit": "yom", "morf": "N", "glosa": "day", "def": "day"}}), encoding="utf-8")
    (raiz / "lexico/G/39.json").write_text(json.dumps({"G3972": {"lema": "Παῦλος", "translit": "Paulos", "morf": "N", "glosa": "Paul", "def": "Paul &amp; Silas"}}), encoding="utf-8")

class Nucleo(unittest.TestCase):
    def test_separar_pontuacao(self):
        self.assertEqual(g.separar_pontuacao("Word, "), ("Word", ", "))
        self.assertEqual(g.separar_pontuacao("in/ days"), ("in/ days", ""))
        self.assertEqual(g.separar_pontuacao(","), ("", ","))
        self.assertEqual(g.separar_pontuacao(""), ("", ""))

    def test_chave_glosa_ignora_pontuacao_e_vazio(self):
        self.assertEqual(g.chave_glosa("H1961", "and it came to pass,"), "H1961|and it came to pass")
        self.assertIsNone(g.chave_glosa("H9001", ","))
        self.assertIsNone(g.chave_glosa("H9001", ""))

    def test_coletar_glosas_pt_inclui_at_e_nt_com_contexto(self):
        with tempfile.TemporaryDirectory() as d:
            dados_falsos(Path(d))
            itens = g.coletar_glosas(Path(d), "pt")
        self.assertEqual(set(itens), {"H1961|and it came to pass", "H3117G|in/ days", "G3972|Paul"})
        self.assertEqual(itens["H1961|and it came to pass"], {"strong": "H1961", "en": "and it came to pass", "lexico": "to be"})

    def test_coletar_glosas_es_so_at(self):
        with tempfile.TemporaryDirectory() as d:
            dados_falsos(Path(d))
            itens = g.coletar_glosas(Path(d), "es")
        self.assertNotIn("G3972|Paul", itens)

    def test_coletar_glosas_filtra_livros(self):
        with tempfile.TemporaryDirectory() as d:
            dados_falsos(Path(d))
            itens = g.coletar_glosas(Path(d), "pt", livros={"PHP"})
        self.assertEqual(set(itens), {"G3972|Paul"})

    def test_memoria_ida_e_volta(self):
        with tempfile.TemporaryDirectory() as d:
            g.gravar_memoria(Path(d), "glosas", "pt", {"b|x": "y", "a|x": "ç"})
            self.assertEqual(g.ler_memoria(Path(d), "glosas", "pt"), {"a|x": "ç", "b|x": "y"})
            self.assertTrue((Path(d) / "glosas.pt.json").read_text(encoding="utf-8").endswith("\n"))

class Validacao(unittest.TestCase):
    def test_glosa_ok(self):
        self.assertEqual(g.validar_glosa("in/ days", "em/ dias"), [])
        self.assertEqual(g.validar_glosa("Paul", "Paul"), [])  # nome próprio de uma palavra

    def test_glosa_problemas(self):
        self.assertTrue(g.validar_glosa("in/ days", ""))
        self.assertTrue(g.validar_glosa("in/ days", "em dias"))          # perdeu "/"
        self.assertTrue(g.validar_glosa("<the> man", "o homem"))         # perdeu <>
        self.assertTrue(g.validar_glosa("and it came to pass", "and it came to pass"))

    def test_def_ok(self):
        en = "<b>to be</b>, see Gn 1:2 and Êx 3:14<br>LXX γίνομαι; MM"
        pt = "<b>ser</b>, ver Gn 1:2 e Êx 3:14<br>LXX γίνομαι; MM"
        self.assertEqual(g.validar_def(en, pt), [])

    def test_def_problemas(self):
        en = "<b>to be</b>, see Gn 1:2<br>LXX γίνομαι"
        self.assertTrue(g.validar_def(en, ""))
        self.assertTrue(g.validar_def(en, "ser, ver Gn 1:2<br>LXX γίνομαι"))        # perdeu <b>
        self.assertTrue(g.validar_def(en, "<b>ser</b>, ver Gn 1:3<br>LXX γίνομαι"))  # referência mudou
        self.assertTrue(g.validar_def(en, "<b>ser</b>, ver Gn 1:2<br>LXX ginomai"))  # perdeu o grego
        self.assertTrue(g.validar_def(en, "<b>ser</b>, ver Gn 1:2<br>Septuaginta γίνομαι"))  # perdeu sigla

    def test_def_forma_unicode_nao_conta_como_mudanca(self):
        # grego decomposto (alfa + espírito + acento combinantes) x composto; ";" grego (U+037E) x ";" comum
        decomposto = "\u03b1\u0313\u0301\u03b3\u03b1\u0301\u03c0\u03b7\u0304"
        composto = "\u1f04\u03b3\u03ac\u03c0\u03b7\u0304"
        en = "see " + decomposto + "\u037e and \u0391"
        pt = "ver " + composto + ";  e \u0391"
        self.assertEqual(g.validar_def(en, pt), [])
        self.assertTrue(g.validar_def(en, "ver " + composto + " e \u0392"))  # outro trecho grego: ainda falha

    def test_def_rotulos_em_ingles_podem_ser_traduzidos_mas_siglas_de_obras_nao(self):
        en = "SYN: x; AS 12; LXX"
        self.assertEqual(g.validar_def(en, "SIN: x; AS 12; LXX"), [])
        self.assertEqual(g.validar_def("OT and LORD", "AT e SENHOR"), [])
        self.assertTrue(g.validar_def(en, "SIN: x; AT 12; LXX"))  # AS (obra) não pode virar AT
        self.assertTrue(g.validar_def(en, "SIN: x; AS 12"))  # LXX sumiu

    def test_def_entidades_escapadas_nao_sao_tags(self):
        en = "use of &lt;b&gt; &amp; more"
        self.assertEqual(g.validar_def(en, "uso de &lt;b&gt; &amp; mais"), [])
        self.assertTrue(g.validar_def(en, "uso de <b> & mais"))

class Gerar(unittest.TestCase):
    def test_trocar_refs_es_sem_encadear(self):
        self.assertEqual(g.trocar_refs_es("ver Jo 3:16 e Jn 1:1; Gn 1:1"), "ver Jn 3:16 e Jon 1:1; Gén 1:1")

    def test_gerar_pt_alinha_e_devolve_pontuacao(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = Path(d) / "dados", Path(d) / "mem"
            dados_falsos(raiz); mem.mkdir()
            g.gravar_memoria(mem, "glosas", "pt", {"H1961|and it came to pass": "e aconteceu"})
            g.gravar_memoria(mem, "lexico", "pt", {"H1961": {"glosa": "ser", "def": "<b>ser</b>, ver Gn 1:2"}})
            r = g.gerar(raiz, mem, "pt")
            cap = json.loads((raiz / "original-pt/RUT/1.json").read_text(encoding="utf-8"))
            self.assertEqual(cap, [[], ["e aconteceu,", "", ""]])
            self.assertFalse((raiz / "original-pt/PHP/1.json").exists())  # nada traduzido
            lex = json.loads((raiz / "lexico-pt/H/19.json").read_text(encoding="utf-8"))
            self.assertEqual(lex, {"H1961": {"glosa": "ser", "def": "<b>ser</b>, ver Gn 1:2"}})
            self.assertEqual(r["traduzidas"], 1)

    def test_gerar_es_usa_espanhol_do_nt_e_troca_refs(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = Path(d) / "dados", Path(d) / "mem"
            dados_falsos(raiz); mem.mkdir()
            g.gravar_memoria(mem, "lexico", "es", {"H1961": {"glosa": "ser", "def": "ver Gn 1:2"}})
            g.gerar(raiz, mem, "es")
            self.assertEqual(json.loads((raiz / "original-es/PHP/1.json").read_text(encoding="utf-8")), [[], ["Pablo,"]])
            self.assertEqual(json.loads((raiz / "lexico-es/H/19.json").read_text(encoding="utf-8"))["H1961"]["def"], "ver Gén 1:2")

    def test_amostra_tem_tabelas_e_escapa_barra_vertical(self):
        with tempfile.TemporaryDirectory() as d:
            raiz, mem = Path(d) / "dados", Path(d) / "mem"
            dados_falsos(raiz); mem.mkdir()
            g.gravar_memoria(mem, "glosas", "pt", {"H1961|and it came to pass": "e | aconteceu"})
            md = g.amostra(raiz, mem, "pt", n_glosas=5, n_verbetes=5)
        self.assertIn("| Strong | Inglês | Tradução | Correção |", md)
        self.assertIn("e \\| aconteceu", md)

if __name__ == "__main__":
    unittest.main()
