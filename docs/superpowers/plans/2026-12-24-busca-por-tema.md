# Busca por tema — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Perguntas em linguagem natural ("quando estou com medo") acham as passagens do tema, nas versões abertas, mesmo sem as palavras digitadas.

**Architecture:** Um módulo de dados e detecção (`temas.py`) transforma a consulta em uma `Consulta` por idioma com as facetas do tema e `minimo=1`; a busca ampla passa a respeitar `Consulta.minimo` (no SQL e no caminho Python). A resposta informa `tema` e `por_tema`; a página de resultados mostra a linha do tema com o escape "Buscar só as palavras" (`x=1` → `exato=true`).

**Tech Stack:** FastAPI + SQLModel (PostgreSQL FTS; SQLite nos testes), Next.js 16 / React 19, i18next.

**Spec:** `docs/superpowers/specs/2026-12-24-busca-por-tema-design.md`

## Global Constraints

- Só na busca ampla (`escopo=todas`); `escopo=versao` sem detecção (`tema=[]`, `por_tema=false`).
- Consulta com `"`, `-palavra` ou `*` nunca vira tema.
- Gatilho com ≥ 4 letras: início de palavra; mais curto: palavra exata. Sem acento, minúsculas.
- Até 2 temas; até 2 palavras extras (≥ 3 letras, fora de VAZIAS de qualquer idioma e de `PERGUNTA`).
- Tema aplicado: `minimo=1`; `palavras` e `total_palavras` nulos na resposta.
- Texto do usuário só em parâmetros do SQL; ids de tema e números do código podem ir no texto.
- Dados dos temas, `PERGUNTA` e textos de tela: exatamente os da spec.
- Sem dependência nova. Sem migração.
- Textos novos nos 4 idiomas (pt, en, es, ar).

## Review Focus

1. **Falso positivo:** palavra comum vira tema sem a pessoa querer ("pais" do país, "casa", "obra"); o escape "Buscar só as palavras" precisa estar sempre visível com tema aplicado.
2. **Tema + filtros:** testamento, livro e `ordem=canonica` continuam valendo com tema.
3. **Volume:** OU de ~16 raízes em 7 versões — o SQL deve continuar num plano só (CTE de uma linha por idioma), sem recalcular tsquery por linha.
4. **Destaque:** marca as palavras das facetas (incluindo variações) no texto exibido, também quando o texto vem de outra versão.
5. **Árabe:** nomes de tema e a linha do tema em RTL, alinhados pelo início.

---

### Task 1: Temas na API

**Files:**
- Create: `apps/api/src/services/biblia/temas.py`
- Modify: `apps/api/src/services/biblia/busca.py` (`Consulta.minimo`, `BuscaBibliaResultado.tema/por_tema`, `buscar_biblia(exato)`)
- Modify: `apps/api/src/services/biblia/busca_ampla.py` (`minimo` no SQL e no Python, faceta com duas palavras no Python, `buscar_ampla(exato)`)
- Modify: `apps/api/src/routers/search.py` (`exato: bool = Query(False)`)
- Test: `apps/api/src/tests/services/test_busca_temas.py`

**Interfaces:**
- Produces: `TEMAS: Dict[str, Tema]`; `@dataclass TemaDetectado(ids: List[str], extras: List[str])`; `detectar_tema(consulta: str) -> Optional[TemaDetectado]`; `consultas_do_tema(d: TemaDetectado) -> Dict[str, Consulta]`; `Consulta.minimo: Optional[int] = None`; `BuscaBibliaResultado.tema: List[str] = []`, `por_tema: bool = False`; `buscar_ampla(..., exato: bool = False)`; `buscar_biblia(..., exato: bool = False)`; query param `exato`.

- [ ] **Step 1: Testes que falham** (`test_busca_temas.py`, mesmo estilo e fixture de `test_busca_ampla.py`):
  - `detectar_tema("quando estou com medo").ids == ["medo"]` e `.extras == []`
  - `detectar_tema("o que a Bíblia diz sobre ansiedade").ids == ["ansiedade"]`
  - `detectar_tema("ansiedade no trabalho").ids == ["ansiedade", "trabalho"]`
  - `detectar_tema("I am afraid").ids == ["medo"]`; `detectar_tema("tengo miedo").ids == ["medo"]`
  - `detectar_tema("medo de altura").extras == ["altura"]`
  - `detectar_tema('"não temas"') is None`; `detectar_tema("medo -leão") is None`; `detectar_tema("med*") is None`
  - `detectar_tema("pai nosso") is None`; `detectar_tema("no princípio criou") is None`
  - `detectar_tema("fé")` → `["fe"]` (gatilho curto exato) e `detectar_tema("festa") is None`
  - `consultas_do_tema(detectar_tema("medo"))`: chaves `{"pt","en","es"}`, todas com `minimo == 1` e o primeiro termo pt `"medo"` com variações `["temor","temer","temas"]`
  - `sql_ampla(consultas_do_tema(...), None, None, "relevancia", 1, 20).pagina` contém `AS minimo` e `t.palavras >= t.minimo`; e o SQL da consulta comum (`consultas_por_idioma("amor de Deus")`) também usa `t.minimo` (a regra de 60% virou a coluna)
  - Integração SQLite (fixture com BLIVRE `ISA 41:10` = "Não temas, porque eu sou contigo; não te assombres, porque eu sou teu Deus; eu te fortaleço..." e KJV `ISA 41:10` = "Fear thou not; for I am with thee: be not dismayed..."): `buscar_ampla(db, "quando estou com medo", "blivre")` → `total >= 1`, inclui `ISA.41.10`, `tema == ["medo"]`, `por_tema is True`, `palavras is None`, destaques não vazios
  - Mesma consulta com `exato=True` → `por_tema is False`, `tema == ["medo"]`, sem `ISA.41.10`
  - `buscar_biblia(db, "medo", "blivre", escopo="versao")` → `tema == []`, `por_tema is False`
  - Busca comum sem tema (`"amor de Deus"` → já coberta em `test_busca_ampla.py`) continua passando

- [ ] **Step 2: Rodar e ver falhar**

Run: `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest src/tests/services/test_busca_temas.py -q -p no:cacheprovider` (de `apps/api`)
Expected: FAIL (ModuleNotFoundError `src.services.biblia.temas`)

- [ ] **Step 3: Implementar**
  - `temas.py`: `Tema(id, gatilhos: Dict[idioma, tuple], facetas: Dict[idioma, tuple[tuple[str,...],...]])` com os 24 temas da spec, na ordem da tabela; `PERGUNTA` da spec (união dos três idiomas). Detecção sobre `normalizar()` das palavras (`\w+`), recusando consulta com `"`, `*` ou palavra iniciada por `-`.
  - `consultas_do_tema`: por idioma, `Termo(faceta[0], variacoes=list(faceta[1:]), original=faceta[0])` + extras como `Termo(extra, original=extra)`; `minimo=1`.
  - `busca_ampla._ampla_like`: mínimo = `c.minimo if c.minimo is not None else minimo_palavras(total)`; `_bate` aceita forma com espaço (todas as palavras presentes).
  - `sql_ampla`: cada bloco seleciona `{expr} AS minimo` — `par(c.minimo)` quando definido, senão `CASE WHEN total<=2 THEN total ELSE ceil(0.6*total) END` sobre a mesma soma de `total`; `validos` filtra `t.total_palavras = 0 OR t.palavras >= t.minimo`.
  - `buscar_ampla(exato)`: `d = detectar_tema(consulta)`; se `d` e não `exato` → `consultas = consultas_do_tema(d)`, `res.por_tema = True`; `res.tema = d.ids if d else []`; com `por_tema`, zerar `palavras/total_palavras` (None) nos versículos.
  - `buscar_biblia(exato)` repassa; rota recebe `exato: bool = Query(default=False)` e repassa; descrição da rota cita o tema.

- [ ] **Step 4: Rodar e ver passar**

Run: `... -m pytest src/tests/services/test_busca_temas.py src/tests/services/test_busca_ampla.py -q -p no:cacheprovider`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/services/biblia/temas.py apps/api/src/services/biblia/busca.py apps/api/src/services/biblia/busca_ampla.py apps/api/src/routers/search.py apps/api/src/tests/services/test_busca_temas.py
git commit -m "feat(api): busca por tema na Bíblia"
```

### Task 2: Tema na página de resultados

**Files:**
- Modify: `apps/web/services/search/search.ts` (`exato?: boolean` → `q.set('exato','true')`)
- Modify: `apps/web/components/Busca/ResultadosBiblicos.tsx` (`BibliaResultadoApi.tema?: string[]`, `por_tema?: boolean`)
- Modify: `apps/web/components/Busca/BuscaBiblia.tsx` (`exato = params.get('x') === '1'`, repassa; linha do tema)
- Modify: `apps/web/locales/{pt,en,es,ar}.json`
- Test: `apps/web/tests/buscaPorTema.test.mjs`

**Interfaces:**
- Consumes: `tema: string[]`, `por_tema: boolean` da Task 1; parâmetro `exato`.

- [ ] **Step 1: Testes que falham** (leitura de fonte, normalizando `\r\n`):
  - `search.ts` contém `if (params.exato) q.set('exato', 'true')`
  - `BuscaBiblia.tsx`: `params.get('x') === '1'`; passa `exato` para `searchBible`; tem `t('busca.por_tema'`, `t('busca.so_as_palavras')`, `t('busca.buscar_por_tema'`; `atualizar({ x: '1', page: null })` e `atualizar({ x: null, page: null })`; nomes por `t(\`busca.temas.${`
  - `ResultadosBiblicos.tsx`: `tema?: string[]` e `por_tema?: boolean`
  - Locales pt/en/es/ar: `busca.por_tema`, `busca.so_as_palavras`, `busca.buscar_por_tema` e `busca.temas.<id>` para os 24 ids da spec; `por_tema` e `buscar_por_tema` com `{{temas}}`

- [ ] **Step 2: Rodar e ver falhar**

Run: `C:/Users/thele/.bun/bin/bun.exe test tests/buscaPorTema.test.mjs` (de `apps/web`)
Expected: FAIL

- [ ] **Step 3: Implementar**
  - Linha do tema acima da contagem, com `res.tema?.length`: texto `t(res.por_tema ? 'busca.por_tema' : 'busca.buscar_por_tema', { temas })` (nomes unidos por " · ") e botão `type="button"` `min-h-11` — com `por_tema`: "Buscar só as palavras" (`x: '1'`); sem: o próprio texto é o botão (`x: null`). Mesmo estilo da caixa de recuo (`rounded-lg border ... text-xs`), `<bdi>` nos nomes.
  - Textos (spec): pt `Buscando pelo tema: {{temas}}` / `Buscar só as palavras` / `Buscar pelo tema: {{temas}}`; en `Searching by topic: {{temas}}` / `Search the exact words` / `Search by topic: {{temas}}`; es `Buscando por tema: {{temas}}` / `Buscar solo las palabras` / `Buscar por tema: {{temas}}`; ar `البحث حسب الموضوع: {{temas}}` / `البحث عن الكلمات فقط` / `ابحث حسب الموضوع: {{temas}}`; `busca.temas.*` com os nomes da tabela da spec.

- [ ] **Step 4: Rodar teste, suíte e tsc**

Run: `bun test tests/buscaPorTema.test.mjs`, `bun test tests`, `node node_modules/typescript/bin/tsc --noEmit -p .`
Expected: teste PASS; suíte só com as falhas de base; tsc 20 erros, mesmos arquivos da base.

- [ ] **Step 5: Commit**

```bash
git add apps/web/services/search/search.ts apps/web/components/Busca/BuscaBiblia.tsx apps/web/components/Busca/ResultadosBiblicos.tsx apps/web/locales/pt.json apps/web/locales/en.json apps/web/locales/es.json apps/web/locales/ar.json apps/web/tests/buscaPorTema.test.mjs
git commit -m "feat(web): linha do tema na busca da Bíblia"
```
