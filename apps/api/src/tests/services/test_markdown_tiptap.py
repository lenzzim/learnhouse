import json

import pytest

from src.services.mcp.markdown_tiptap import markdown_para_tiptap
from src.services.notes.parsing import tiptap_to_markdown


def _doc(md):
    return json.loads(markdown_para_tiptap(md))


def _blocos(md):
    return _doc(md)["content"]


def _texto(node):
    return "".join(n.get("text", "") for n in node.get("content", []))


def test_paragrafos_separados_por_linha_em_branco():
    doc = _doc("Primeiro\n\nSegundo")
    assert doc["type"] == "doc"
    assert [b["type"] for b in doc["content"]] == ["paragraph", "paragraph"]
    assert _texto(doc["content"][1]) == "Segundo"


def test_titulos_um_a_tres():
    blocos = _blocos("# A\n\n## B\n\n### C")
    assert [(b["type"], b["attrs"]["level"], _texto(b)) for b in blocos] == [
        ("heading", 1, "A"), ("heading", 2, "B"), ("heading", 3, "C"),
    ]


def test_negrito_e_italico():
    p = _blocos("um **forte** e *suave*")[0]
    assert p["content"][1] == {"type": "text", "text": "forte", "marks": [{"type": "bold"}]}
    assert p["content"][3] == {"type": "text", "text": "suave", "marks": [{"type": "italic"}]}


def test_lista_com_marcadores():
    lista = _blocos("- um\n- dois")[0]
    assert lista["type"] == "bulletList"
    assert [_texto(i["content"][0]) for i in lista["content"]] == ["um", "dois"]
    assert lista["content"][0]["type"] == "listItem"


def test_lista_numerada():
    lista = _blocos("1. um\n2. dois")[0]
    assert lista["type"] == "orderedList"
    assert len(lista["content"]) == 2


def test_citacao():
    q = _blocos("> Palavra\n> de Deus")[0]
    assert q["type"] == "blockquote"
    assert q["content"][0]["type"] == "paragraph"
    assert "Palavra" in _texto(q["content"][0])


def test_link_https_e_mailto_viram_marca():
    p = _blocos("[site](https://exemplo.test/a) e [e-mail](mailto:oi@exemplo.test)")[0]
    marcas = [n["marks"][0] for n in p["content"] if n.get("marks")]
    assert marcas == [
        {"type": "link", "attrs": {"href": "https://exemplo.test/a"}},
        {"type": "link", "attrs": {"href": "mailto:oi@exemplo.test"}},
    ]


@pytest.mark.parametrize("href", ["javascript:alert(1)", "data:text/html,x", "ftp://exemplo.test/a", "/relativo"])
def test_link_perigoso_vira_texto(href):
    raw = markdown_para_tiptap(f"[clique]({href})")
    assert '"link"' not in raw
    assert "clique" in raw


def test_imagem_vira_texto_nunca_no_image():
    raw = markdown_para_tiptap("![alt](https://exemplo.test/x.png)")
    assert '"image"' not in raw
    assert '"link"' not in raw
    assert "https://exemplo.test/x.png" in raw


def test_html_cru_e_javascript_viram_texto():
    md = "<script>alert(1)</script>\n\n<img src=x onerror=alert(1)>\n\n[x](javascript:alert(1))"
    doc = _doc(md)
    tipos = {b["type"] for b in doc["content"]}
    assert tipos == {"paragraph"}
    assert _texto(doc["content"][0]) == "<script>alert(1)</script>"
    assert "link" not in markdown_para_tiptap(md)


def test_texto_longo_demais():
    with pytest.raises(ValueError, match="Texto longo demais"):
        markdown_para_tiptap("a" * 50_001)
    markdown_para_tiptap("a" * 50_000)


def test_vazio_gera_documento_valido():
    assert _doc("")["type"] == "doc"
    assert _doc("   \n\n")["content"] == [{"type": "paragraph"}]


def test_ida_e_volta_preserva_texto():
    md = (
        "# Devocional de hoje\n\n"
        "Leia **Jo 3:16** com calma: *Deus amou o mundo*.\n\n"
        "> Porque Deus amou o mundo de tal maneira (Jo 3:16)\n\n"
        "- Agradeça\n- Ore por alguém\n\n"
        "1. Leia\n2. Medite\n\n"
        "Veja [o estudo](https://exemplo.test/estudo).\n"
    )
    volta = tiptap_to_markdown(markdown_para_tiptap(md))
    assert volta.strip() == md.strip()


# --- entradas patologicas: sem RecursionError e em tempo linear ---

import time

_PATOLOGICAS = {
    "negritos_repetidos": "**a** " * 8000,
    "italicos_repetidos": "*a* " * 12000,
    "asterisco_final": "a*" * 25000,
    "asterisco_aberto": "*a " * 16000,
    "colchetes": "[" * 49000,
    "links_repetidos": "[a](https://exemplo.test) " * 1900,
    "citacoes_aninhadas": "> " * 24000 + "x",
    "citacoes_em_linhas": "\n".join("> " * i + "x" for i in range(1, 220)),
    "listas_longas": "- a\n" * 12000,
}


@pytest.mark.parametrize("nome", list(_PATOLOGICAS))
def test_entrada_patologica_nao_quebra_nem_demora(nome):
    md = _PATOLOGICAS[nome]
    assert len(md) <= 50_000
    inicio = time.perf_counter()
    doc = json.loads(markdown_para_tiptap(md))
    assert time.perf_counter() - inicio < 1.0
    assert doc["type"] == "doc" and doc["content"]


def test_citacao_muito_aninhada_vira_texto():
    raw = markdown_para_tiptap("> > > > > > x")
    assert raw.count('"blockquote"') <= 3
    assert "x" in raw


def test_emphasis_mista_e_nao_fechada():
    p = _blocos("a **b *c* d** e *solto")[0]
    assert _texto(p) == "a b c d e *solto"
    c = next(n for n in p["content"] if n["text"] == "c")
    assert {m["type"] for m in c["marks"]} == {"bold", "italic"}
