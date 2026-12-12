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
import unicodedata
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
# Rótulos em inglês que podem virar SIN, AT, SENHOR…; as siglas de obras (AS, LXX, MM, VGT…) não.
SIGLAS_TRADUZIVEIS = {"SYN", "OT", "NT", "LORD", "JESUS", "PERSON", "DANGER", "MSS"}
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
    # NFC: o modelo pode devolver o mesmo grego/hebraico em outra forma Unicode
    return Counter(regex.findall(unicodedata.normalize("NFC", s)))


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
        a, b = _contagem(regex, en), _contagem(regex, trad)
        if nome == "siglas":
            # nenhuma sigla de obra do inglês pode faltar; rótulo traduzido (SYN -> SIN) pode sobrar
            a = Counter({k: v for k, v in a.items() if k not in SIGLAS_TRADUZIVEIS})
            mudou = bool(a - b)
        else:
            mudou = a != b
        if mudou:
            problemas.append(f"{nome} mudaram")
    return problemas


ABREV_ES = dict(zip(
    ABREV_PT.keys(),
    "Gén Éx Lv Nm Dt Jos Jue Rt 1S 2S 1R 2R 1Cr 2Cr Esd Neh Est Job Sal Pr Ec Cnt Is Jer Lm Ez Dn Os Jl Am "
    "Abd Jon Mi Nah Hab Sof Hag Zac Mal Mt Mr Lc Jn Hch Ro 1Co 2Co Gá Ef Fil Col 1Ts 2Ts 1Ti 2Ti Tit Flm He "
    "Stg 1P 2P 1Jn 2Jn 3Jn Jud Ap".split(),
))
_PT_PARA_ES = {ABREV_PT[livro]: ABREV_ES[livro] for livro in ABREV_PT}


def trocar_refs_es(texto):
    """Troca as abreviações pt das referências pelas es, numa passada só."""
    return REF_PT.sub(lambda m: f"{_PT_PARA_ES[m.group(1)]} {m.group(2)}:{m.group(3)}", texto)


def gerar(pasta_dados, pasta_memoria, lang):
    pasta_dados = Path(pasta_dados)
    glosas = ler_memoria(pasta_memoria, "glosas", lang)
    lexico = ler_memoria(pasta_memoria, "lexico", lang)
    cont = {"capitulos": 0, "palavras": 0, "traduzidas": 0, "verbetes": 0}
    for livro, cap, versos in ler_capitulos(pasta_dados):
        saida = []
        for verso in versos:
            linha = []
            for p in verso:
                cont["palavras"] += 1
                if lang == "es" and len(p) >= 7:
                    linha.append(p[5])
                    continue
                trad = glosas.get(chave_glosa(p[2], p[4]) or "", "")
                if trad:
                    cont["traduzidas"] += 1
                    trad += separar_pontuacao(p[4])[1]
                linha.append(trad)
            saida.append(linha)
        if any(g for verso in saida for g in verso):
            destino = pasta_dados / f"original-{lang}" / livro / f"{cap}.json"
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_text(dump(saida), encoding="utf-8")
            cont["capitulos"] += 1
    blocos = {}
    for strong, v in lexico.items():
        definicao = trocar_refs_es(v["def"]) if lang == "es" else v["def"]
        blocos.setdefault((strong[0], bloco(strong)), {})[strong] = {"glosa": v["glosa"], "def": definicao}
    for (letra, b), conteudo in blocos.items():
        destino = pasta_dados / f"lexico-{lang}" / letra / f"{b}.json"
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(dump(dict(sorted(conteudo.items()))), encoding="utf-8")
        cont["verbetes"] += len(conteudo)
    return cont


def _celula(s):
    return s.replace("|", "\\|").replace("\n", " ")


def amostra(pasta_dados, pasta_memoria, lang, n_glosas=100, n_verbetes=50, semente=56):
    """Tabela Markdown sorteada para a revisão humana."""
    sorteio = random.Random(semente)
    glosas = ler_memoria(pasta_memoria, "glosas", lang)
    lexico = ler_memoria(pasta_memoria, "lexico", lang)
    en_lex = ler_lexico_json(pasta_dados) if lexico else {}
    cab = ["| Strong | Inglês | Tradução | Correção |", "|---|---|---|---|"]
    linhas = [f"# Amostra para revisão — {lang}", "", f"## Glosas ({min(n_glosas, len(glosas))})", "", *cab]
    for chave in sorteio.sample(sorted(glosas), min(n_glosas, len(glosas))):
        strong, en = chave.split("|", 1)
        linhas.append(f"| {strong} | {_celula(en)} | {_celula(glosas[chave])} |  |")
    linhas += ["", f"## Verbetes ({min(n_verbetes, len(lexico))})", "", *cab]
    for strong in sorteio.sample(sorted(lexico), min(n_verbetes, len(lexico))):
        en = en_lex.get(strong, {})
        linhas.append(
            f"| {strong} | {_celula(en.get('glosa', ''))}: {_celula(en.get('def', ''))} "
            f"| {_celula(lexico[strong]['glosa'])}: {_celula(lexico[strong]['def'])} |  |"
        )
    return "\n".join(linhas) + "\n"


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "gerar" and args[3] in ("pt", "es"):
        r = gerar(args[1], args[2], args[3])
        print("  ".join(f"{k}: {v}" for k, v in r.items()))
        return
    if len(args) == 5 and args[0] == "amostra" and args[3] in ("pt", "es"):
        Path(args[4]).write_text(amostra(args[1], args[2], args[3]), encoding="utf-8")
        print(f"amostra gravada em {args[4]}")
        return
    sys.exit(__doc__)


if __name__ == "__main__":
    main()
