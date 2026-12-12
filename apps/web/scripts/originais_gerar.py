"""Glosas e léxico do original (STEPBible) em português e espanhol.

Fonte da verdade: a memória de tradução em scripts/originais-traducao/
  glosas.<lang>.json  {"<strong>|<glosa em inglês sem pontuação final>": "<glosa traduzida>"}
  lexico.<lang>.json  {"<strong>": {"glosa": "...", "def": "..."}}
Os arquivos públicos (public/biblia-dados/original-<lang>/ e lexico-<lang>/) são
gerados a partir dela e dos dados atuais, sem rede, e nunca editados à mão.
A memória é preenchida por originais_traduzir.py (tradução por IA) e corrigida à
mão na revisão por amostragem.

Licença: os dados do STEPBible (Tyndale House, Cambridge) são CC BY 4.0; as
traduções saem na mesma licença, com o aviso de mudança "Glosas e definições
traduzidas do inglês por IA pelo Discipulei".

Uso:
  python -I originais_gerar.py gerar <pasta_biblia_dados> <pasta_memoria> pt|es
  python -I originais_gerar.py amostra <pasta_biblia_dados> <pasta_memoria> pt|es <arquivo.md>
"""
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stepbible_para_json import ABREV_PT, bloco, dump  # noqa: E402

PONTUACAO_FINAL = re.compile(r"^(.*?)([\s.,;:!?]*)$", re.S)


def _alternativa(abrevs):
    return "|".join(re.escape(a) for a in sorted(abrevs, key=len, reverse=True))


REF_PT = re.compile(r"(?<!\w)(" + _alternativa(ABREV_PT.values()) + r") (\d+):(\d+)")
TAGS = re.compile(r"<br>|</?[bi]>")
GREGO = re.compile(r"[Ͱ-Ͽἀ-῿]+")
HEBRAICO = re.compile(r"[֐-׿]+")
SIGLAS = re.compile(r"\b[A-Z]{2,}\b")
ENTIDADES = re.compile(r"&(?:amp|lt|gt|quot|#39);")


def separar_pontuacao(glosa):
    """'Word, ' -> ('Word', ', '). Só a pontuação final sai."""
    m = PONTUACAO_FINAL.match(glosa)
    return m.group(1), m.group(2)


def chave_glosa(strong, glosa_en):
    nucleo, _ = separar_pontuacao(glosa_en)
    return f"{strong}|{nucleo}" if nucleo else None


def ler_capitulos(pasta_dados, livros=None):
    """(livro, cap, versos) de original/<LIVRO>/<cap>.json, em ordem."""
    raiz = Path(pasta_dados) / "original"
    for pasta in sorted(p for p in raiz.iterdir() if p.is_dir()):
        if livros is not None and pasta.name not in livros:
            continue
        for arq in sorted(pasta.glob("*.json"), key=lambda a: int(a.stem)):
            yield pasta.name, int(arq.stem), json.loads(arq.read_text(encoding="utf-8"))


def ler_lexico_json(pasta_dados):
    lex = {}
    for letra in ("H", "G"):
        for arq in sorted((Path(pasta_dados) / "lexico" / letra).glob("*.json")):
            lex.update(json.loads(arq.read_text(encoding="utf-8")))
    return lex


def coletar_glosas(pasta_dados, lang, livros=None):
    """{chave: {strong, en, lexico}} das glosas a traduzir (es: só AT)."""
    lex = ler_lexico_json(pasta_dados)
    itens = {}
    for _, _, versos in ler_capitulos(pasta_dados, livros):
        for verso in versos:
            for p in verso:
                if lang == "es" and len(p) >= 7:
                    continue
                chave = chave_glosa(p[2], p[4])
                if chave and chave not in itens:
                    itens[chave] = {
                        "strong": p[2],
                        "en": separar_pontuacao(p[4])[0],
                        "lexico": lex.get(p[2], {}).get("glosa", ""),
                    }
    return itens


def _arquivo_memoria(pasta_memoria, tipo, lang):
    return Path(pasta_memoria) / f"{tipo}.{lang}.json"


def ler_memoria(pasta_memoria, tipo, lang):
    arq = _arquivo_memoria(pasta_memoria, tipo, lang)
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def gravar_memoria(pasta_memoria, tipo, lang, dados):
    texto = json.dumps(dados, ensure_ascii=False, indent=0, sort_keys=True) + "\n"
    _arquivo_memoria(pasta_memoria, tipo, lang).write_text(texto, encoding="utf-8")


def _contagem(regex, s):
    return Counter(regex.findall(s))


def validar_glosa(en, trad):
    problemas = []
    if not trad.strip():
        return ["vazia"]
    for c in "/<>[]":
        if en.count(c) != trad.count(c):
            problemas.append(f"quantidade de '{c}' mudou")
    if trad.strip() == en.strip() and len(re.findall(r"[^\W\d_]+", en)) >= 2:
        problemas.append("igual ao inglês")
    return problemas


def validar_def(en, trad):
    if not trad.strip():
        return ["vazia"]
    problemas = []
    if TAGS.findall(en) != TAGS.findall(trad):
        problemas.append("tags mudaram")
    for nome, regex in (("referências", REF_PT), ("grego", GREGO), ("hebraico", HEBRAICO),
                        ("siglas", SIGLAS), ("entidades", ENTIDADES)):
        if _contagem(regex, en) != _contagem(regex, trad):
            problemas.append(f"{nome} mudaram")
    return problemas
