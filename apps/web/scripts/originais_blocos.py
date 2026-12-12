"""Tradução das glosas e do léxico em blocos de arquivo, feita por agentes do
Claude Code (plano Max) em vez da API em lote.

  exportar: monta os itens que faltam na memória (mesma regra do
            originais_traduzir: piloto, tentativas) em blocos
            <lang>-<g|l>-NNNN.entrada.json (instruções + itens, sem as chaves)
            e <...>.mapa.json (chaves por id; o agente não lê).
  (agente)  lê a entrada e grava <...>.saida.json = {"itens": [...]}.
  importar: valida cada saída (mesma validação do lote), grava o que passou na
            memória, conta tentativa para o resto e arquiva o bloco em feitos/.
            O que falhou volta no próximo exportar (até 2 tentativas; depois vai
            para falhas.<lang>.json).

Depois de importar, rode originais_gerar.py gerar.

Uso (a partir de apps/web):
  python -I scripts/originais_blocos.py exportar <pasta_dados> <pasta_memoria> pt|es <pasta_blocos> [--piloto] [--tipo g|l] [--max-blocos N]
  python -I scripts/originais_blocos.py importar <pasta_dados> <pasta_memoria> pt|es <pasta_blocos>
"""
import argparse
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import originais_gerar as g  # noqa: E402
import originais_traduzir as tr  # noqa: E402


def _nome(lang, tipo, n):
    return f"{lang}-{tipo}-{n:04d}"


def _proximo_numero(pasta_blocos, lang, tipo):
    padrao = re.compile(rf"^{lang}-{tipo}-(\d{{4}})\.")
    nums = [int(m.group(1)) for p in [*pasta_blocos.glob("*.json"), *(pasta_blocos / "feitos").glob("*.json")]
            if (m := padrao.match(p.name))]
    return max(nums, default=0) + 1


def _em_andamento(pasta_blocos, lang):
    chaves = set()
    for arq in pasta_blocos.glob(f"{lang}-*.mapa.json"):
        mapa = json.loads(arq.read_text(encoding="utf-8"))
        chaves.update(tr._chave_tentativa(mapa["tipo"], c) for c in mapa["chaves"])
    return chaves


def exportar(pasta_dados, pasta_memoria, lang, pasta_blocos, piloto, tipo=None, max_blocos=None):
    """Grava os blocos novos e devolve quantos foram criados."""
    pasta_blocos = Path(pasta_blocos)
    pasta_blocos.mkdir(parents=True, exist_ok=True)
    estado = tr.ler_estado(pasta_memoria, lang)
    glosas, verbetes = tr.pendentes(pasta_dados, pasta_memoria, lang, piloto, estado)
    andamento = _em_andamento(pasta_blocos, lang)
    glosas = {} if tipo == "l" else {k: v for k, v in glosas.items() if k not in andamento}
    verbetes = {} if tipo == "g" else {k: v for k, v in verbetes.items()
                                       if tr._chave_tentativa("l", k) not in andamento}
    requests, mapa = tr.montar_pedidos(glosas, verbetes, lang)
    criados = 0
    for req in requests:
        if max_blocos is not None and criados >= max_blocos:
            break
        info = mapa[req["custom_id"]]
        nome = _nome(lang, info["tipo"], _proximo_numero(pasta_blocos, lang, info["tipo"]))
        saida = (pasta_blocos / f"{nome}.saida.json").resolve()
        entrada = {
            "instrucoes": req["params"]["system"],
            "formato_da_resposta": {"itens": [{"id": "...", "t": "..."}] if info["tipo"] == "g"
                                    else [{"id": "...", "glosa": "...", "def": "..."}]},
            "saida": str(saida),
            "itens": json.loads(req["params"]["messages"][0]["content"]),
        }
        (pasta_blocos / f"{nome}.mapa.json").write_text(
            json.dumps({"lang": lang, "tipo": info["tipo"], "chaves": info["chaves"]}, ensure_ascii=False),
            encoding="utf-8")
        (pasta_blocos / f"{nome}.entrada.json").write_text(json.dumps(entrada, ensure_ascii=False), encoding="utf-8")
        criados += 1
    return criados


def importar(pasta_dados, pasta_memoria, lang, pasta_blocos):
    pasta_blocos = Path(pasta_blocos)
    feitos = pasta_blocos / "feitos"
    estado = tr.ler_estado(pasta_memoria, lang)
    total = {"blocos": 0, "ok": 0, "falhas": 0}
    glosas_en = verbetes_en = None
    for arq_mapa in sorted(pasta_blocos.glob(f"{lang}-*.mapa.json")):
        nome = arq_mapa.name[: -len(".mapa.json")]
        arq_saida = pasta_blocos / f"{nome}.saida.json"
        if not arq_saida.exists():
            continue
        if glosas_en is None:
            glosas_en = g.coletar_glosas(pasta_dados, lang)
            verbetes_en = g.ler_lexico_json(pasta_dados)
        mapa = json.loads(arq_mapa.read_text(encoding="utf-8"))
        texto = arq_saida.read_text(encoding="utf-8")
        resultado = NS(custom_id=nome, result=NS(type="succeeded", message=NS(
            stop_reason="end_turn", content=[NS(type="text", text=texto)], usage=None)))
        r = tr.aplicar_resultados([resultado], {nome: {"tipo": mapa["tipo"], "chaves": mapa["chaves"]}},
                                  glosas_en, verbetes_en, pasta_memoria, lang, estado)
        feitos.mkdir(exist_ok=True)
        for sufixo in ("entrada", "mapa", "saida"):
            arq = pasta_blocos / f"{nome}.{sufixo}.json"
            if arq.exists():
                arq.replace(feitos / arq.name)
        total["blocos"] += 1
        total["ok"] += r["ok"]
        total["falhas"] += r["falhas"]
    if total["blocos"]:
        tr.gravar_estado(pasta_memoria, lang, estado)
        tr.relatorio_falhas(estado, pasta_memoria, lang)
    return total


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("comando", choices=("exportar", "importar"))
    ap.add_argument("pasta_dados")
    ap.add_argument("pasta_memoria")
    ap.add_argument("lang", choices=("pt", "es"))
    ap.add_argument("pasta_blocos")
    ap.add_argument("--piloto", action="store_true")
    ap.add_argument("--tipo", choices=("g", "l"))
    ap.add_argument("--max-blocos", type=int)
    a = ap.parse_args()
    if a.comando == "exportar":
        n = exportar(a.pasta_dados, a.pasta_memoria, a.lang, a.pasta_blocos, a.piloto, a.tipo, a.max_blocos)
        print(f"blocos criados: {n}")
    else:
        r = importar(a.pasta_dados, a.pasta_memoria, a.lang, a.pasta_blocos)
        print(f"blocos importados: {r['blocos']}  ok: {r['ok']}  falhas: {r['falhas']}")


if __name__ == "__main__":
    main()
