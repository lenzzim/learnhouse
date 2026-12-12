"""Traduz por IA (Message Batches da Anthropic) as glosas e o léxico do original
que ainda faltam na memória de tradução (scripts/originais-traducao/).

Retomável: cada rodada pede só o que falta. Cada resposta é validada antes de
entrar na memória (originais_gerar.validar_glosa / validar_def); o que falha
volta a ser pedido uma vez e, se falhar de novo, vai para falhas.<lang>.json
(a tela mostra o inglês). Depois de coletar, rode originais_gerar.py gerar.

A chave fica só na variável de ambiente ANTHROPIC_API_KEY, na hora de rodar.
Este script só confere se ela existe; nunca a lê para mostrar ou gravar.
O SDK `anthropic` só é importado ao falar com a API (não em --simular).

Uso (a partir de apps/web):
  python -I scripts/originais_traduzir.py enviar <pasta_dados> <pasta_memoria> pt|es [--piloto] [--simular]
  python -I scripts/originais_traduzir.py coletar <pasta_dados> <pasta_memoria> pt|es
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import originais_gerar as g  # noqa: E402

MODELO = "claude-sonnet-5-5"
GLOSAS_POR_PEDIDO = 150
VERBETES_POR_PEDIDO = 20
PRECO_LOTE = {"entrada": 1.0, "saida": 5.0}  # US$ por milhão de tokens (lote = metade do preço)
LIVROS_PILOTO = {"RUT", "PHP"}
VERBETES_PILOTO = 200  # por letra (H e G)
MAX_TENTATIVAS = 2

LINGUA = {"pt": "português do Brasil", "es": "espanhol latino-americano"}


def _schema(campos):
    return {
        "type": "object",
        "properties": {"itens": {"type": "array", "items": {
            "type": "object",
            "properties": {c: {"type": "string"} for c in campos},
            "required": list(campos),
            "additionalProperties": False,
        }}},
        "required": ["itens"],
        "additionalProperties": False,
    }


SCHEMA_GLOSAS = _schema(("id", "t"))
SCHEMA_LEXICO = _schema(("id", "glosa", "def"))


def instrucoes(tipo, lang):
    alvo = LINGUA[lang]
    comum = (
        f"Você traduz dados de estudo bíblico (STEPBible, Tyndale House) do inglês para o {alvo}. "
        "Responda só com o JSON pedido, um item por id recebido, sem comentários. "
    )
    if tipo == "g":
        return comum + (
            "Cada item é a glosa curta de uma palavra hebraica, aramaica ou grega num versículo, "
            "com o número Strong e a glosa do léxico para dar contexto. Traduza só o campo \"en\" "
            "para o campo \"t\": glosa curta, no mesmo número, pessoa e tempo do inglês. Mantenha "
            "os separadores \"/\" e os trechos entre <…> e […] com o mesmo papel e na mesma quantidade."
        )
    return comum + (
        "Cada item é um verbete de léxico: \"glosa\" (sentido curto) e \"def\" (definição). Traduza os dois. "
        "Na definição, mantenha exatamente: as tags <br>, <b>, <i> na mesma ordem; as entidades &amp; &lt; &gt; "
        "&quot; &#39;; as referências bíblicas como estão (ex.: \"Gn 1:1\" — não traduza a abreviação); as "
        "palavras em grego ou hebraico; as siglas de obras e edições (ex.: LXX, MM, VGT, AS)."
    )


def _chave_tentativa(tipo, chave):
    return chave if tipo == "g" else f"L|{chave}"


def caminho_estado(pasta_memoria, lang):
    return Path(pasta_memoria) / f".estado-{lang}.json"


def ler_estado(pasta_memoria, lang):
    arq = caminho_estado(pasta_memoria, lang)
    estado = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    estado.setdefault("lotes", [])
    estado.setdefault("tentativas", {})
    estado.setdefault("custo", {"entrada": 0, "saida": 0})
    return estado


def gravar_estado(pasta_memoria, lang, estado):
    caminho_estado(pasta_memoria, lang).write_text(json.dumps(estado, ensure_ascii=False), encoding="utf-8")


def pendentes(pasta_dados, pasta_memoria, lang, piloto, estado):
    """(glosas, verbetes) que faltam na memória e ainda têm tentativa."""
    tent = estado.get("tentativas", {})
    livros = LIVROS_PILOTO if piloto else None
    mem_g = g.ler_memoria(pasta_memoria, "glosas", lang)
    glosas = {k: v for k, v in g.coletar_glosas(pasta_dados, lang, livros).items()
              if k not in mem_g and tent.get(k, 0) < MAX_TENTATIVAS}
    lex = g.ler_lexico_json(pasta_dados)
    if piloto:
        usados = {p[2] for _, _, versos in g.ler_capitulos(pasta_dados, LIVROS_PILOTO)
                  for verso in versos for p in verso if p[2] in lex}
        escolhidos = [s for letra in ("H", "G")
                      for s in sorted(s for s in usados if s[0] == letra)[:VERBETES_PILOTO]]
    else:
        escolhidos = sorted(lex)
    mem_l = g.ler_memoria(pasta_memoria, "lexico", lang)
    verbetes = {s: lex[s] for s in escolhidos
                if s not in mem_l and tent.get(_chave_tentativa("l", s), 0) < MAX_TENTATIVAS}
    return glosas, verbetes


def _params(tipo, lang, itens):
    return {
        "model": MODELO,
        "max_tokens": 8000 if tipo == "g" else 16000,
        "thinking": {"type": "between_tools"},
        "output_config": {"effort": "medium", "format": {
            "type": "json_schema", "schema": SCHEMA_GLOSAS if tipo == "g" else SCHEMA_LEXICO}},
        "system": instrucoes(tipo, lang),
        "messages": [{"role": "user", "content": json.dumps(itens, ensure_ascii=False)}],
    }


def montar_pedidos(glosas, verbetes, lang):
    requests, mapa = [], {}
    for tipo, dados, tamanho in (("g", glosas, GLOSAS_POR_PEDIDO), ("l", verbetes, VERBETES_POR_PEDIDO)):
        chaves = sorted(dados)
        for n, ini in enumerate(range(0, len(chaves), tamanho)):
            parte = chaves[ini:ini + tamanho]
            if tipo == "g":
                itens = [{"id": str(i), "strong": dados[c]["strong"], "en": dados[c]["en"],
                          "lexico": dados[c]["lexico"]} for i, c in enumerate(parte)]
            else:
                itens = [{"id": str(i), "glosa": dados[c]["glosa"], "def": dados[c]["def"]}
                         for i, c in enumerate(parte)]
            custom_id = f"{tipo}-{n}"
            requests.append({"custom_id": custom_id, "params": _params(tipo, lang, itens)})
            mapa[custom_id] = {"tipo": tipo, "chaves": parte}
    return requests, mapa


def _texto(message):
    return next((b.text for b in message.content if getattr(b, "type", None) == "text"), "")


def _validar(tipo, chave, item, glosas_en, verbetes_en):
    """Devolve o valor a gravar na memória ou None se não passou."""
    if tipo == "g":
        en = glosas_en.get(chave)
        if en is None or not isinstance(item.get("t"), str):
            return None
        return None if g.validar_glosa(en["en"], item["t"]) else item["t"].strip()
    en = verbetes_en.get(chave)
    glosa, definicao = item.get("glosa"), item.get("def")
    if en is None or not isinstance(glosa, str) or not isinstance(definicao, str):
        return None
    if en.get("glosa") and not glosa.strip():  # "/" aqui é só "ou": a regra das glosas de palavra não vale
        return None
    if g.validar_def(en["def"], definicao):
        return None
    return {"glosa": glosa.strip(), "def": definicao.strip()}


def aplicar_resultados(resultados, mapa, glosas_en, verbetes_en, pasta_memoria, lang, estado):
    mem = {"g": g.ler_memoria(pasta_memoria, "glosas", lang), "l": g.ler_memoria(pasta_memoria, "lexico", lang)}
    tent = estado.setdefault("tentativas", {})
    custo = estado.setdefault("custo", {"entrada": 0, "saida": 0})
    vistos, ok, falhas = set(), 0, 0
    for r in resultados:
        info = mapa.get(r.custom_id)
        if info is None or r.custom_id in vistos:
            continue
        vistos.add(r.custom_id)
        tipo, chaves, aceitos = info["tipo"], info["chaves"], set()
        res = r.result
        if res.type == "succeeded":
            msg = res.message
            uso = getattr(msg, "usage", None)
            custo["entrada"] += getattr(uso, "input_tokens", 0) or 0
            custo["saida"] += getattr(uso, "output_tokens", 0) or 0
            if msg.stop_reason not in ("refusal", "max_tokens"):
                try:
                    itens = json.loads(_texto(msg)).get("itens", [])
                except (ValueError, AttributeError):
                    itens = []
                for item in itens if isinstance(itens, list) else []:
                    i = item.get("id") if isinstance(item, dict) else None
                    if not isinstance(i, str) or not i.isdigit() or int(i) >= len(chaves) or i in aceitos:
                        continue
                    valor = _validar(tipo, chaves[int(i)], item, glosas_en, verbetes_en)
                    if valor is not None:
                        mem[tipo][chaves[int(i)]] = valor
                        aceitos.add(i)
        for i, chave in enumerate(chaves):
            if str(i) in aceitos:
                ok += 1
            else:
                falhas += 1
                k = _chave_tentativa(tipo, chave)
                tent[k] = tent.get(k, 0) + 1
    for custom_id, info in mapa.items():
        if custom_id not in vistos:
            for chave in info["chaves"]:
                falhas += 1
                k = _chave_tentativa(info["tipo"], chave)
                tent[k] = tent.get(k, 0) + 1
    g.gravar_memoria(pasta_memoria, "glosas", lang, mem["g"])
    g.gravar_memoria(pasta_memoria, "lexico", lang, mem["l"])
    return {"ok": ok, "falhas": falhas}


def custo_usd(estado):
    c = estado.get("custo", {})
    return (c.get("entrada", 0) * PRECO_LOTE["entrada"] + c.get("saida", 0) * PRECO_LOTE["saida"]) / 1e6


def relatorio_falhas(estado, pasta_memoria, lang):
    falhas = sorted(k for k, n in estado.get("tentativas", {}).items() if n >= MAX_TENTATIVAS)
    (Path(pasta_memoria) / f"falhas.{lang}.json").write_text(
        json.dumps(falhas, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")


def criar_cliente():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("defina ANTHROPIC_API_KEY antes de rodar")
    import anthropic  # só aqui: dependência apenas de quem roda a tradução

    return anthropic.Anthropic()


def enviar(pasta_dados, pasta_memoria, lang, piloto, simular, cliente):
    estado = ler_estado(pasta_memoria, lang)
    if any(not lote["coletado"] for lote in estado["lotes"]):
        sys.exit("há lote não coletado: rode coletar antes")
    glosas, verbetes = pendentes(pasta_dados, pasta_memoria, lang, piloto, estado)
    requests, mapa = montar_pedidos(glosas, verbetes, lang)
    chars_in = sum(len(r["params"]["system"]) + len(r["params"]["messages"][0]["content"]) for r in requests)
    chars_out = sum(len(r["params"]["messages"][0]["content"]) for r in requests)
    estimado = custo_usd({"custo": {"entrada": chars_in / 3.5, "saida": chars_out / 3.5}})
    print(f"{lang}{' (piloto)' if piloto else ''}: pedidos {len(requests)}  glosas {len(glosas)}  "
          f"verbetes {len(verbetes)}  caracteres {chars_in}  custo estimado US$ {estimado:.2f}")
    if simular or not requests:
        return
    lote = cliente.messages.batches.create(requests=requests)
    estado["lotes"].append({"id": lote.id, "mapa": mapa, "coletado": False})
    gravar_estado(pasta_memoria, lang, estado)
    print(f"lote criado: {lote.id}")


def coletar(pasta_dados, pasta_memoria, lang, cliente):
    estado = ler_estado(pasta_memoria, lang)
    glosas_en = verbetes_en = None
    for lote in estado["lotes"]:
        if lote["coletado"]:
            continue
        info = cliente.messages.batches.retrieve(lote["id"])
        if info.processing_status != "ended":
            print(f"lote {lote['id']}: {info.processing_status}")
            return
        if glosas_en is None:
            glosas_en = g.coletar_glosas(pasta_dados, lang)
            verbetes_en = g.ler_lexico_json(pasta_dados)
        r = aplicar_resultados(cliente.messages.batches.results(lote["id"]), lote["mapa"],
                               glosas_en, verbetes_en, pasta_memoria, lang, estado)
        lote["coletado"] = True
        gravar_estado(pasta_memoria, lang, estado)
        print(f"lote {lote['id']}: ok {r['ok']}  falhas {r['falhas']}")
    relatorio_falhas(estado, pasta_memoria, lang)
    print(f"custo acumulado: US$ {custo_usd(estado):.2f}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=("enviar", "coletar"))
    ap.add_argument("pasta_dados")
    ap.add_argument("pasta_memoria")
    ap.add_argument("lang", choices=("pt", "es"))
    ap.add_argument("--piloto", action="store_true")
    ap.add_argument("--simular", action="store_true")
    a = ap.parse_args()
    if a.comando == "enviar":
        cliente = None if a.simular else criar_cliente()
        enviar(a.pasta_dados, a.pasta_memoria, a.lang, a.piloto, a.simular, cliente)
    else:
        coletar(a.pasta_dados, a.pasta_memoria, a.lang, criar_cliente())


if __name__ == "__main__":
    main()
