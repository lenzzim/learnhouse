# Originais em português e espanhol (N56) — Plano de implementação

> **Para agentes:** SUB-SKILL OBRIGATÓRIA: usar superpowers:subagent-driven-development (recomendado) ou superpowers:executing-plans para executar tarefa por tarefa. Passos com caixa (`- [ ]`).

**Objetivo:** glosas das palavras do original e verbetes do léxico (glosa + definição) em português e espanhol, traduzidos uma vez por IA a partir do STEPBible, com a tela mostrando a língua da pessoa e caindo no inglês quando faltar.

**Arquitetura:** uma memória de tradução versionada (`apps/web/scripts/originais-traducao/*.json`) é a fonte da verdade. Um gerador sem rede (`originais_gerar.py`) produz arquivos públicos `original-<lang>/` e `lexico-<lang>/` ao lado dos atuais. Um tradutor (`originais_traduzir.py`) preenche a memória via Message Batches da Anthropic (Sonnet 5.5), com validação automática e retomada. Na web, `dados.ts` carrega o original e as glosas da língua juntos; os componentes mostram a tradução e o inglês como apoio.

**Tecnologia:** Python 3 stdlib (`unittest`, `json`, `re`, `random`) + SDK `anthropic` só no tradutor (import tardio; testes com cliente falso); Next.js + react-i18next; testes web com `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-11-originais-em-portugues-design.md`

## Restrições globais

- Branch `caderno-offline` no worktree `C:\dev\learnhouse-offline`. Commits sem push.
- **Nenhuma chamada real à API** neste plano. Piloto e lote inteiro ficam em "Depois do plano", com ok do dono.
- **Não instalar `anthropic`** sem ok do dono (dependência nova). O código importa o SDK só dentro de `criar_cliente()`; testes nunca o importam.
- Chave só em `ANTHROPIC_API_KEY` (variável de ambiente do Windows) na hora de rodar. O script só confere se existe; nunca lê para imprimir, gravar ou logar.
- Modelo: `claude-sonnet-5-5`; `thinking={"type": "between_tools"}`; `output_config={"effort": "medium", "format": {"type": "json_schema", "schema": ...}}`. Sem `fallbacks`/`stream`/`speed` (lote não aceita). `stop_reason` `"refusal"` ou `"max_tokens"` = falha do pedido inteiro.
- Quem usa inglês (e qualquer língua fora pt/es) vê exatamente o que vê hoje: `locales/en.json` e `locales/ar.json` só ganham chaves novas, nenhuma muda.
- Arquivos em `public/biblia-dados/original-*` e `lexico-*` são gerados; nunca editar à mão.
- Língua: `pt*` → `pt`, `es*` → `es`, resto → `en`.
- Pontuação final tirada antes de traduzir e devolvida depois: caracteres `.,;:!?` e espaço no fim da glosa.
- Crédito: "Dados do STEPBible.org (Tyndale House, Cambridge), CC BY 4.0. Glosas e definições traduzidas do inglês por IA pelo Discipulei." — a segunda frase só quando há texto traduzido na tela.
- Aviso: "Tradução automática do inglês" até a revisão; "Tradução automática do inglês, revisada por amostragem" depois (constante `REVISADA_POR_AMOSTRAGEM`).
- Licença da tradução: CC BY 4.0, aviso de mudança "traduzido do inglês por IA pelo Discipulei".

## Foco da revisão

1. **Glosa só de pontuação ou vazia** (`""`, `","`): nada quebra; não vira item a traduzir; sai `""` no arquivo gerado. Teste na Tarefa 1.
2. **Arquivo de glosas desalinhado com o original** (capítulo regenerado depois, versículo com mais palavras que a lista traduzida, ou arquivo ausente): a palavra sem par mostra o inglês, sem erro. Teste na Tarefa 4.
3. **Troca pt → es de abreviação sem encadear** ("Jo 3:16" de João vira "Jn 3:16"; "Jn 1:1" de Jonas vira "Jon 1:1", e não "Jn" → "Jon" depois de "Jo" → "Jn"). Teste na Tarefa 2.
4. **Definição com entidades escapadas** (`&lt;b&gt;`, `&amp;`): não contam como tags na validação e precisam voltar iguais. Teste na Tarefa 1.
5. **Resposta do modelo com ids faltando, sobrando ou repetidos**: os que faltam voltam a pendentes (contam tentativa), os que sobram são ignorados, nada entra na memória sem validar. Teste na Tarefa 3.

---

### Tarefa 1: Núcleo puro (chaves, coleta, validação)

**Arquivos:**
- Criar: `apps/web/scripts/originais_gerar.py` (só as funções desta tarefa; o CLI vem na Tarefa 2)
- Criar: `apps/web/scripts/test_originais_gerar.py`
- Criar: `apps/web/scripts/originais-traducao/glosas.pt.json`, `glosas.es.json`, `lexico.pt.json`, `lexico.es.json` (conteúdo `{}`)
- Criar: `apps/web/scripts/originais-traducao/.gitignore` com `.estado-*.json`

**Interfaces:**
- Produz (usadas pelas Tarefas 2 e 3):
  - `separar_pontuacao(glosa: str) -> tuple[str, str]` → `(nucleo, sufixo)`; `"Word, " → ("Word", ", ")`, `"," → ("", ",")`.
  - `chave_glosa(strong: str, glosa_en: str) -> str | None` → `f"{strong}|{nucleo}"`; `None` se o núcleo for vazio.
  - `ler_capitulos(pasta_dados: Path, livros: set[str] | None = None) -> Iterator[tuple[str, int, list]]` → `(livro, cap, versos)` de `original/<LIVRO>/<cap>.json`, livros em ordem alfabética, capítulos em ordem numérica.
  - `ler_lexico_json(pasta_dados: Path) -> dict[str, dict]` → todos os verbetes de `lexico/H` e `lexico/G` (`{strong: {lema, translit, morf, glosa, def}}`).
  - `coletar_glosas(pasta_dados: Path, lang: str, livros: set[str] | None = None) -> dict[str, dict]` → `{chave: {"strong", "en", "lexico"}}` (`en` = núcleo; `lexico` = glosa do léxico daquele strong ou `""`). Para `lang == "es"`, só palavras do AT (NT já tem espanhol).
  - `ler_memoria(pasta_memoria: Path, tipo: str, lang: str) -> dict` / `gravar_memoria(pasta_memoria, tipo, lang, dados) -> None` — `tipo` ∈ `"glosas"`, `"lexico"`; grava JSON com `ensure_ascii=False`, `indent=0`, chaves ordenadas, `\n` no fim (diff legível).
  - `validar_glosa(en: str, trad: str) -> list[str]` → lista de problemas (vazia = ok).
  - `validar_def(en: str, trad: str) -> list[str]`.
  - `REF_PT: re.Pattern` — referência no formato do texto gerado ("Gn 1:1", "1Sm 2:3", "Êx 3:14"), montada a partir de `ABREV_PT` de `stepbible_para_json.py`.
- O módulo importa `ABREV_PT` com `sys.path.insert(0, str(Path(__file__).resolve().parent))` antes do import (roda também com `python -I`).

Regras de validação (do spec):
- `validar_glosa`: problema se `trad.strip()` vazio; se a contagem de `/`, `<`, `>`, `[`, `]` difere do inglês; se `trad == en` e o inglês tem duas ou mais palavras com letras (nome próprio de uma palavra pode ficar igual).
- `validar_def`: problema se vazia; se a sequência de tags `re.findall(r"<br>|</?[bi]>", s)` difere; se o multiconjunto de `REF_PT.findall` difere; se o multiconjunto de trechos em grego/hebraico (`[\u0370-\u03FF\u1F00-\u1FFF]+` e `[\u0590-\u05FF]+`) difere; se o multiconjunto de siglas `\b[A-Z]{2,}\b` difere; se o multiconjunto de entidades `&(amp|lt|gt|quot|#39);` difere.

- [ ] **Passo 1: Escrever os testes**

```python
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

    def test_def_entidades_escapadas_nao_sao_tags(self):
        en = "use of &lt;b&gt; &amp; more"
        self.assertEqual(g.validar_def(en, "uso de &lt;b&gt; &amp; mais"), [])
        self.assertTrue(g.validar_def(en, "uso de <b> & mais"))

if __name__ == "__main__":
    unittest.main()
```

- [ ] **Passo 2: Rodar e ver falhar**

Rodar (em `apps/web`): `python -m unittest discover -s scripts -p "test_originais_gerar.py" -v`
Esperado: ERRO `ModuleNotFoundError: No module named 'originais_gerar'`.

- [ ] **Passo 3: Implementar as funções da lista "Produz" em `originais_gerar.py`**, com docstring do módulo explicando memória → arquivos gerados e a licença. Criar os quatro JSON `{}` e o `.gitignore`.

- [ ] **Passo 4: Rodar e ver passar**

Mesmo comando. Esperado: todos `ok`.

- [ ] **Passo 5: Commit**

```bash
git add apps/web/scripts/originais_gerar.py apps/web/scripts/test_originais_gerar.py apps/web/scripts/originais-traducao
git commit -m "feat(biblia): núcleo da memória de tradução dos originais (chaves, coleta, validação)"
```

---

### Tarefa 2: Gerador dos arquivos públicos, amostra de revisão e README

**Arquivos:**
- Modificar: `apps/web/scripts/originais_gerar.py` (funções `gerar`, `trocar_refs_es`, `amostra`, `main`)
- Modificar: `apps/web/scripts/test_originais_gerar.py`
- Modificar: `apps/web/public/biblia-dados/original/README.md`

**Interfaces:**
- Consome: Tarefa 1.
- Produz:
  - `ABREV_ES: dict[str, str]` (USFM → abreviação em espanhol), na ordem de `ABREV_PT`:
    `Gén Éx Lv Nm Dt Jos Jue Rt 1S 2S 1R 2R 1Cr 2Cr Esd Neh Est Job Sal Pr Ec Cnt Is Jer Lm Ez Dn Os Jl Am Abd Jon Mi Nah Hab Sof Hag Zac Mal Mt Mr Lc Jn Hch Ro 1Co 2Co Gá Ef Fil Col 1Ts 2Ts 1Ti 2Ti Tit Flm He Stg 1P 2P 1Jn 2Jn 3Jn Jud Ap`
  - `trocar_refs_es(texto: str) -> str` — uma passada só de `REF_PT.sub`, trocando a abreviação pt pela es do mesmo livro.
  - `gerar(pasta_dados: Path, pasta_memoria: Path, lang: str) -> dict` → escreve e devolve contagens `{"capitulos", "palavras", "traduzidas", "verbetes"}`:
    - `original-<lang>/<LIVRO>/<cap>.json`: mesma forma do capítulo; cada palavra vira uma `str`: NT em `es` → `palavra[5]`; senão `memoria[chave] + sufixo` ou `""` se não houver. Capítulo sem nenhuma glosa não vazia **não é escrito** (a tela cai no inglês pelo 404).
    - `lexico-<lang>/<H|G>/<bloco>.json`: `{strong: {"glosa", "def"}}` só dos strongs presentes na memória, ordenado, mesmos blocos de `lexico/` (reusar `bloco()` de `stepbible_para_json`). Em `es`, `def` passa por `trocar_refs_es`.
    - JSON compacto (reusar `dump()` de `stepbible_para_json`).
  - `amostra(pasta_dados: Path, pasta_memoria: Path, lang: str, n_glosas: int = 100, n_verbetes: int = 50, semente: int = 56) -> str` → Markdown com duas tabelas (`| Strong | Inglês | Tradução | Correção |`), sorteio com `random.Random(semente)` entre os itens traduzidos (AT e NT misturados), `|` escapado como `\|`.
  - CLI: `python -I originais_gerar.py gerar <pasta_dados> <pasta_memoria> pt|es` e `python -I originais_gerar.py amostra <pasta_dados> <pasta_memoria> pt|es <arquivo.md>`.

- [ ] **Passo 1: Escrever os testes** (acrescentar a `test_originais_gerar.py`, reusando `dados_falsos`)

```python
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
```

- [ ] **Passo 2: Rodar e ver falhar** — mesmo comando da Tarefa 1. Esperado: `AttributeError: module 'originais_gerar' has no attribute 'trocar_refs_es'` (e afins).

- [ ] **Passo 3: Implementar** `ABREV_ES`, `trocar_refs_es`, `gerar`, `amostra`, `main` (`sys.stdout.reconfigure(encoding="utf-8")` como no script irmão; uso errado → `sys.exit(__doc__)`).

- [ ] **Passo 4: Rodar e ver passar** — mesmo comando. Esperado: todos `ok`.

- [ ] **Passo 5: Rodar o gerador nos dados reais com memória vazia**

Rodar (em `apps/web`): `python -I scripts/originais_gerar.py gerar public/biblia-dados scripts/originais-traducao pt`
Esperado: contagens impressas com `traduzidas: 0`, `verbetes: 0`, e `git status --short public/biblia-dados` sem arquivos novos.

- [ ] **Passo 6: README** — acrescentar a `public/biblia-dados/original/README.md` uma seção "Traduções (português e espanhol)": `original-<lang>/` (glosas alinhadas por posição, `""` = sem tradução), `lexico-<lang>/` (`{strong: {glosa, def}}`), geradas por `scripts/originais_gerar.py` a partir de `scripts/originais-traducao/`; glosa espanhola do NT vem do próprio STEPBible; licença CC BY 4.0 com o aviso "Glosas e definições traduzidas do inglês por IA pelo Discipulei"; referências do espanhol com abreviações em espanhol.

- [ ] **Passo 7: Commit**

```bash
git add apps/web/scripts/originais_gerar.py apps/web/scripts/test_originais_gerar.py apps/web/public/biblia-dados/original/README.md
git commit -m "feat(biblia): gerador das glosas e do léxico traduzidos + amostra de revisão"
```

---

### Tarefa 3: Tradutor em lote (Message Batches), retomável

**Arquivos:**
- Criar: `apps/web/scripts/originais_traduzir.py`
- Criar: `apps/web/scripts/test_originais_traduzir.py`

**Interfaces:**
- Consome: `coletar_glosas`, `ler_lexico_json`, `ler_memoria`, `gravar_memoria`, `validar_glosa`, `validar_def` (Tarefa 1).
- Produz:
  - `MODELO = "claude-sonnet-5-5"`, `GLOSAS_POR_PEDIDO = 150`, `VERBETES_POR_PEDIDO = 20`, `PRECO_LOTE = {"entrada": 1.0, "saida": 5.0}` (US$ por milhão de tokens), `LIVROS_PILOTO = {"RUT", "PHP"}`, `VERBETES_PILOTO = 200` (por letra H/G).
  - `pendentes(pasta_dados, pasta_memoria, lang, piloto: bool, estado: dict) -> tuple[dict, dict]` → `(glosas, verbetes)` que faltam na memória e têm `estado["tentativas"].get(chave, 0) < 2`. Chave de tentativa do léxico: `"L|<strong>"`. Piloto: glosas só de `LIVROS_PILOTO`; verbetes = strongs usados nesses livros, os `VERBETES_PILOTO` primeiros de cada letra em ordem.
  - `montar_pedidos(glosas: dict, verbetes: dict, lang: str) -> tuple[list[dict], dict]` → `(requests, mapa)`; `requests` são dicts `{"custom_id": "g-<n>"|"l-<n>", "params": {...}}`; `mapa[custom_id] = {"tipo": "g"|"l", "chaves": [chave por id local]}`. No conteúdo do usuário, cada item vai como JSON com id local `"0".."N-1"`: glosa `{"id","strong","en","lexico"}`, verbete `{"id","glosa","def"}`.
  - `params` de cada pedido: `model=MODELO`, `max_tokens` 8000 (glosas) / 16000 (léxico), `thinking={"type": "between_tools"}`, `output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}}`, `system` = instruções fixas (abaixo), `messages=[{"role": "user", "content": <JSON dos itens>}]`.
    - Schema glosas: `{"type":"object","properties":{"itens":{"type":"array","items":{"type":"object","properties":{"id":{"type":"string"},"t":{"type":"string"}},"required":["id","t"],"additionalProperties":false}}},"required":["itens"],"additionalProperties":false}`; léxico igual com `{"id","glosa","def"}`.
    - Instruções (texto fixo por língua, alvo "português do Brasil" ou "espanhol latino-americano"): traduzir cada item do inglês; glosa curta, mesmo número e pessoa; manter `/`, `<…>` e `[…]` com o mesmo papel e na mesma quantidade; na definição, manter exatamente as tags `<br>`, `<b>`, `<i>`, as entidades `&amp;` `&lt;` `&gt;`, as referências bíblicas como estão (ex.: "Gn 1:1", não traduzir a abreviação), as palavras em grego ou hebraico e as siglas de obras (ex.: LXX, MM, VGT, AS); responder só com o JSON pedido, um item por id.
  - `aplicar_resultados(resultados: Iterable, mapa: dict, glosas_en: dict, verbetes_en: dict, pasta_memoria, lang, estado) -> dict` (`glosas_en` = saída de `coletar_glosas`; `verbetes_en` = saída de `ler_lexico_json`) → valida cada item (`validar_glosa` / `validar_def` + `validar_glosa` na glosa do verbete), grava os bons na memória, soma `+1` em `estado["tentativas"]` para cada chave do pedido que não entrou (resultado `errored`/`canceled`/`expired`, `stop_reason` `refusal`/`max_tokens`, JSON inválido, id faltando, validação falhou), soma `usage` em `estado["custo"]`; devolve `{"ok": n, "falhas": n}`. Id fora do mapa ou repetido: ignorado.
  - `custo_usd(estado) -> float` com `PRECO_LOTE`.
  - `relatorio_falhas(estado, pasta_memoria, lang) -> None` → grava `falhas.<lang>.json` (versionado) com as chaves que chegaram a 2 tentativas.
  - `criar_cliente()` → `import anthropic; return anthropic.Anthropic()` — só ali. Antes, `if not os.environ.get("ANTHROPIC_API_KEY"): sys.exit("defina ANTHROPIC_API_KEY")` (sem imprimir valor).
  - Estado em `<pasta_memoria>/.estado-<lang>.json`: `{"lotes": [{"id", "mapa", "coletado"}], "tentativas": {}, "custo": {"entrada": 0, "saida": 0}}`.
  - CLI (`python -I originais_traduzir.py ...`):
    - `enviar <pasta_dados> <pasta_memoria> pt|es [--piloto] [--simular]` → calcula pendentes; se há lote não coletado, recusa ("rode coletar antes"); `--simular` só imprime nº de pedidos, itens, caracteres e custo estimado (caracteres ÷ 3,5 como tokens de entrada; saída ≈ entrada) e sai sem rede; senão cria o lote, grava estado, imprime id.
    - `coletar <pasta_dados> <pasta_memoria> pt|es` → para cada lote não coletado: `retrieve`; se `processing_status != "ended"`, imprime status e para; se terminou, `results` → `aplicar_resultados`, marca coletado, imprime ok/falhas e custo acumulado, chama `relatorio_falhas`. Não roda o gerador (o operador roda `originais_gerar.py gerar` depois).
  - Funções que usam rede recebem o cliente por parâmetro para teste com cliente falso: `enviar(pasta_dados, pasta_memoria, lang, piloto: bool, simular: bool, cliente) -> None` e `coletar(pasta_dados, pasta_memoria, lang, cliente) -> None`; o `main` passa `criar_cliente()` (nunca chamado com `--simular`). Pedido do lote sem resultado na resposta conta como falha dos seus itens.

- [ ] **Passo 1: Escrever os testes** com cliente falso (sem `anthropic`)

```python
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
```

- [ ] **Passo 2: Rodar e ver falhar**

Rodar (em `apps/web`): `python -m unittest discover -s scripts -p "test_originais_*.py" -v`
Esperado: ERRO `No module named 'originais_traduzir'`; testes da Tarefa 1–2 continuam `ok`.

- [ ] **Passo 3: Implementar** `originais_traduzir.py` conforme "Produz". O texto da resposta é o primeiro bloco `type == "text"`; `json.loads` falhando = falha do pedido inteiro.

- [ ] **Passo 4: Rodar e ver passar** — mesmo comando. Esperado: todos `ok`.

- [ ] **Passo 5: Simulação nos dados reais (sem rede, sem chave)**

Rodar (em `apps/web`): `python -I scripts/originais_traduzir.py enviar public/biblia-dados scripts/originais-traducao pt --piloto --simular` e o mesmo sem `--piloto`, e os dois para `es`.
Esperado: nº de pedidos, itens e custo estimado impressos; piloto bem menor que o total; total pt+es na faixa do spec (US$ 25–35) ou explicação da diferença anotada no ledger. Nenhum `.estado-*.json` criado.

- [ ] **Passo 6: Commit**

```bash
git add apps/web/scripts/originais_traduzir.py apps/web/scripts/test_originais_traduzir.py
git commit -m "feat(biblia): tradutor em lote das glosas e do léxico (Message Batches, retomável)"
```

---

### Tarefa 4: Web — língua, caminhos e carregamento

**Arquivos:**
- Modificar: `apps/web/lib/biblia/original.ts`
- Modificar: `apps/web/lib/biblia/dados.ts`
- Criar: `apps/web/lib/biblia/originais-lingua.test.mjs`

**Interfaces:**
- Produz em `original.ts` (puro, sem imports):
  - `export type IdiomaOriginal = 'pt' | 'es' | 'en'`
  - `export type GlosasCapitulo = string[][]`
  - `export interface VerbeteTraduzido { glosa: string; def: string }`
  - `export const REVISADA_POR_AMOSTRAGEM = false`
  - `export function idiomaOriginal(lang: string | undefined | null): IdiomaOriginal`
  - `export function glosaNaLingua(glosaEn: string, traduzida: string | undefined): string` → `traduzida` se tiver texto (após `trim`), senão `glosaEn`.
  - `export function caminhoGlosas(livroId: string, capitulo: number, idioma: IdiomaOriginal): string | null` → `/biblia-dados/original-<idioma>/<LIVRO>/<cap>.json`; `null` para `en`.
  - `export function caminhoLexicoTraduzido(strong: string, idioma: IdiomaOriginal): string | null` → como `caminhoLexico`, em `lexico-<idioma>`; `null` para `en` ou strong inválido.
  - `export function chaveAvisoTraducao(): 'biblia.aviso_traducao_ia' | 'biblia.aviso_traducao_ia_revisada'` (pela constante).
- Produz em `dados.ts`:
  - `export interface OriginalNaLingua { capitulo: CapituloOriginal; glosas: GlosasCapitulo | null }`
  - `export async function carregarOriginalNaLingua(livroId: string, capitulo: number, idioma: IdiomaOriginal): Promise<OriginalNaLingua>` — original e glosas em paralelo; falha do original rejeita; falha/404 das glosas vira `null`.
  - `export interface VerbeteNaLingua { verbete: Verbete | null; traducao: VerbeteTraduzido | null }`
  - `export async function carregarVerbeteNaLingua(strong: string, idioma: IdiomaOriginal): Promise<VerbeteNaLingua>` — mesma regra (tradução nunca derruba).
  - `carregarOriginal` e `carregarVerbete` continuam exportados e iguais.

- [ ] **Passo 1: Escrever os testes**

```js
// apps/web/lib/biblia/originais-lingua.test.mjs
// Rodar (a partir de apps/web): node --test lib/biblia/originais-lingua.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { idiomaOriginal, glosaNaLingua, caminhoGlosas, caminhoLexicoTraduzido, chaveAvisoTraducao } from './original.ts'

test('idiomaOriginal normaliza a língua da interface', () => {
  assert.equal(idiomaOriginal('pt-BR'), 'pt')
  assert.equal(idiomaOriginal('pt'), 'pt')
  assert.equal(idiomaOriginal('es-419'), 'es')
  assert.equal(idiomaOriginal('en'), 'en')
  assert.equal(idiomaOriginal('ar'), 'en')
  assert.equal(idiomaOriginal(undefined), 'en')
})

test('glosaNaLingua cai no inglês quando falta ou está desalinhada', () => {
  assert.equal(glosaNaLingua('in/ days', 'em/ dias'), 'em/ dias')
  assert.equal(glosaNaLingua('in/ days', ''), 'in/ days')
  assert.equal(glosaNaLingua('in/ days', '  '), 'in/ days')
  const glosasDoVerso = ['e aconteceu,']           // lista mais curta que o versículo
  assert.equal(glosaNaLingua('in/ days', glosasDoVerso[1]), 'in/ days')
})

test('caminhos das traduções', () => {
  assert.equal(caminhoGlosas('RUT', 1, 'pt'), '/biblia-dados/original-pt/RUT/1.json')
  assert.equal(caminhoGlosas('RUT', 1, 'en'), null)
  assert.equal(caminhoLexicoTraduzido('H7225G', 'es'), '/biblia-dados/lexico-es/H/72.json')
  assert.equal(caminhoLexicoTraduzido('G21501', 'pt'), '/biblia-dados/lexico-pt/G/215.json')
  assert.equal(caminhoLexicoTraduzido('H7225G', 'en'), null)
  assert.equal(caminhoLexicoTraduzido('xyz', 'pt'), null)
})

test('aviso antes da revisão', () => {
  assert.equal(chaveAvisoTraducao(), 'biblia.aviso_traducao_ia')
})
```

- [ ] **Passo 2: Rodar e ver falhar**

Rodar (em `apps/web`): `node --test lib/biblia/originais-lingua.test.mjs`
Esperado: FAIL — `does not provide an export named 'idiomaOriginal'`.

- [ ] **Passo 3: Implementar** as funções de `original.ts` (reusar a regex de `caminhoLexico`) e as duas de `dados.ts` (reusar `buscarJson`; glosas/tradução com `.catch(() => null)`).

- [ ] **Passo 4: Rodar e ver passar**

Rodar: `node --test lib/biblia/originais-lingua.test.mjs lib/biblia/stepbible.test.mjs`
Esperado: todos `ok`, nenhum `fail`.

- [ ] **Passo 5: Commit**

```bash
git add apps/web/lib/biblia/original.ts apps/web/lib/biblia/dados.ts apps/web/lib/biblia/originais-lingua.test.mjs
git commit -m "feat(biblia): carregar glosas e verbetes na língua de quem lê"
```

---

### Tarefa 5: Telas (leitor, verbete, Caderno) e textos

**Arquivos:**
- Modificar: `apps/web/components/Biblia/OriginalVerso.tsx`
- Modificar: `apps/web/components/Biblia/PainelVerbete.tsx`
- Modificar: `apps/web/components/Biblia/LeitorBiblia.tsx` (~224–235, 254, 376–384, 795 e a linha de crédito)
- Modificar: `apps/web/components/Caderno/PainelDireito.tsx` (`VerbeteInline` ~317–360, carregamento ~385–392, uso ~440, crédito ~446)
- Modificar: `apps/web/locales/pt.json`, `es.json`, `en.json`, `ar.json` (bloco `biblia`)

**Interfaces:**
- Consome: Tarefa 4 (`idiomaOriginal`, `glosaNaLingua`, `chaveAvisoTraducao`, `carregarOriginalNaLingua`, `carregarVerbeteNaLingua`).
- Produz:
  - `OriginalVerso` ganha `glosas?: string[]` e `glosasTitulo?: string[]` (alinhadas com `palavras`/`titulo`); mostra `glosaNaLingua(p[4], glosas?.[i])` embaixo da palavra e no `title`; `onPalavra: (p: PalavraOriginal, glosaTraduzida: string) => void` (`''` quando não há).
  - `PainelVerbete` ganha `glosaTraduzida?: string`; `VerbeteInline` idem.
  - Idioma nos componentes: `const { t, i18n } = useTranslation(); const idioma = idiomaOriginal(i18n.language)`; os carregamentos dependem de `idioma`.

Textos novos (chaves em `biblia.*`; `en.json` e `ar.json` recebem as chaves com o texto em inglês, sem mudar as existentes):

| chave | pt | es | en / ar |
|---|---|---|---|
| `glosa_traduzida` (rótulo quando a glosa mostrada é a traduzida; senão continua `glosa`) | Glosa | Glosa | Gloss |
| `em_ingles` | em inglês: {{texto}} | en inglés: {{texto}} | in English: {{texto}} |
| `definicao` | Definição | Definición | Definition |
| `ver_em_ingles` | Ver em inglês | Ver en inglés | Show English |
| `ver_traducao` | Ver tradução | Ver traducción | Show translation |
| `aviso_traducao_ia` | Tradução automática do inglês | Traducción automática del inglés | Machine translation from English |
| `aviso_traducao_ia_revisada` | Tradução automática do inglês, revisada por amostragem | Traducción automática del inglés, revisada por muestreo | Machine translation from English, sample-reviewed |
| `credito_traducao_ia` | Glosas e definições traduzidas do inglês por IA pelo Discipulei. | Glosas y definiciones traducidas del inglés por IA por Discipulei. | Glosses and definitions translated from English by AI by Discipulei. |

Comportamento:
- **Leitor:** `useCarregar<OriginalNaLingua>` com chave `${livro}/${cap}/${idioma}` e `() => carregarOriginalNaLingua(livro, cap, idioma)`; `blocoOriginal(n)` passa `glosas={dados.glosas?.[n]}` e `glosasTitulo={n === 1 ? dados.glosas?.[0] : undefined}`; estado da palavra aberta guarda `{ palavra, glosaTraduzida }`. Crédito: acrescenta `t('biblia.credito_traducao_ia')` só quando `glosas !== null`.
- **PainelVerbete / VerbeteInline:** `carregarVerbeteNaLingua(strong, idioma)`. Com tradução (`idioma !== 'en'`):
  - Glosa: `glosaNaLingua(palavra[4], glosaTraduzida)`, e a glosa do léxico `traducao?.glosa || verbete.glosa` quando diferente; se a glosa mostrada não é a inglesa, linha pequena `t('biblia.em_ingles', { texto: palavra[4] })`.
  - Linha "glosa em espanhol" do NT: some quando `idioma === 'es'`.
  - Definição: rótulo `t('biblia.definicao')` + aviso `t(chaveAvisoTraducao())` quando há `traducao`; senão o rótulo atual `biblia.definicao_ingles`. Botão de texto "Ver em inglês"/"Ver tradução" alterna; `lang` do parágrafo segue o texto mostrado (`pt`/`es`/`en`); `partesDefinicao` serve aos dois.
  - Crédito: `credito_stepbible` + espaço + `credito_traducao_ia` quando há texto traduzido no painel.
- **Caderno:** mesmo carregamento do leitor (`carregarOriginalNaLingua(base.livroId, base.capitulo, idioma)` → `setPalavras(cap.capitulo[verso] ?? [])` e guardar `cap.glosas?.[verso]`), `OriginalVerso` com `glosas`, `VerbeteInline` com `glosaTraduzida`.
- Em `en`: nada de chamada extra (`caminhoGlosas` = `null` → `glosas: null`), telas iguais às de hoje.

- [ ] **Passo 1: Locales** — acrescentar/alterar as chaves da tabela nos quatro arquivos.

- [ ] **Passo 2: Componentes** — implementar o comportamento acima.

- [ ] **Passo 3: Checagem de tipos**

Rodar (em `apps/web`): `npx tsc --noEmit -p . 2>&1 | grep -E "Biblia/|Caderno/PainelDireito|lib/biblia/" ; echo fim`
Esperado: só `fim` (nenhum erro nos arquivos tocados).

- [ ] **Passo 4: Testes web**

Rodar: `node --test lib/biblia/*.test.mjs`
Esperado: todos `ok`.

- [ ] **Passo 5: Fumaça no navegador com memória de teste**

1. Gravar memória de teste temporária: em `scripts/originais-traducao/glosas.pt.json` a glosa da primeira palavra de Rute 1:1 (chave conferida em `public/biblia-dados/original/RUT/1.json`) e em `lexico.pt.json` o verbete desse strong com uma definição curta que passe em `validar_def`.
2. `python -I scripts/originais_gerar.py gerar public/biblia-dados scripts/originais-traducao pt`.
3. Subir o app local (comando de dev do projeto) e abrir o leitor em Rute 1 com interface em português, original ligado: a primeira palavra mostra a glosa em português, as demais em inglês; tocar a palavra: glosa pt + "em inglês: …", definição pt com aviso, "Ver em inglês" troca o texto; crédito com a frase da IA. Trocar a interface para inglês: tudo como antes, sem a frase da IA. Abrir o mesmo versículo no Caderno: mesma glosa e verbete.
4. Desfazer: `git checkout -- apps/web/scripts/originais-traducao` e apagar as pastas geradas `public/biblia-dados/original-pt` e `public/biblia-dados/lexico-pt` (criadas no passo 2, não versionadas). Conferir `git status --short` limpo fora dos arquivos da tarefa.

Esperado: os quatro comportamentos do item 3 vistos; anotar no ledger o que foi visto.

- [ ] **Passo 6: Commit**

```bash
git add apps/web/components/Biblia apps/web/components/Caderno/PainelDireito.tsx apps/web/locales
git commit -m "feat(biblia): glosas e verbetes do original em português e espanhol na tela"
```

---

## Depois do plano (com o dono, fora da execução)

1. **Dono:** cria a conta na Console da Anthropic e a chave; autoriza instalar o SDK `anthropic` só na máquina de quem roda (ex.: `pip install anthropic` num venv próprio do script). Chave em `ANTHROPIC_API_KEY` na hora de rodar.
2. **Piloto:** `enviar ... pt --piloto`, `enviar ... es --piloto`; depois `coletar` até terminar; `originais_gerar.py gerar` pt e es; mostrar ao dono o custo real (`custo_usd`), o relatório de falhas e 20 amostras de cada tipo.
3. **Ok do dono → lote inteiro:** `enviar` sem `--piloto` (pt e es), `coletar`, rodar `enviar` de novo uma vez para repetir as falhas, `coletar`, `gerar`. Commit da memória e dos arquivos gerados.
4. **Revisão por amostragem:** `originais_gerar.py amostra` (pt e es) em `docs/superpowers/plans/2026-12-11-originais-revisao-<lang>.md`; revisor indicado pelo dono preenche "Correção"; aplicar as correções na memória à mão, `gerar` de novo, trocar `REVISADA_POR_AMOSTRAGEM` para `true`, commit.
5. Publicar segue a regra de sempre: decisão do dono.
