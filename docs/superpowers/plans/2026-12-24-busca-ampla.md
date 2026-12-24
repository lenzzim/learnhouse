# Busca ampla na Bíblia Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A busca da Bíblia procura nas 7 versões abertas (pt, en, es) ao mesmo tempo, aceita parte das palavras e mostra o texto na versão do leitor.

**Architecture:** A regra nova mora num módulo próprio, `src/services/biblia/busca_ampla.py`: funções puras (mínimo de palavras, escolha por versículo, ordem, SQL amplo como texto + parâmetros) e dois caminhos de banco (PostgreSQL com o SQL amplo; SQLite dos testes reproduzindo a regra em Python). `buscar_biblia` ganha `escopo` e delega ao modo amplo; a rota expõe `escopo` (padrão `todas`); o front ganha a caixa "Só na {VERSÃO}" e as linhas "Achado na…" / "{n} de {total} palavras".

**Tech Stack:** FastAPI + SQLModel/SQLAlchemy async, PostgreSQL FTS (`tsvector`, `numnode`, `ts_rank_cd`, `DISTINCT ON`), pytest; Next.js 16 + React 19, i18next, bun test.

**Spec:** `docs/superpowers/specs/2026-12-24-busca-ampla-design.md`

## Global Constraints

- Sem dependência nova; sem migração; sem chave nova.
- SQL só com parâmetros; dicionários só de `DICIONARIOS` (`portuguese`, `english`, `spanish`); ids de versão só de `VERSOES_ABERTAS`.
- A consulta do usuário nunca vai para log (nem no aviso de falha).
- Mínimo de palavras: `n` se `n ≤ 2`; senão `ceil(0,6 × n)`. `n` é por versão (termos que o dicionário da versão não reduz a nada).
- Palavras vazias saem antes de `MAX_TERMOS` = 8; lista curta por idioma (pt, en, es).
- Frases obrigatórias na mesma versão que dá a contagem; `-exclusão` por versículo (qualquer versão aberta com a palavra tira o versículo); total e páginas depois do corte.
- Um versículo por (livro, capítulo, verso): mais palavras, depois `ts_rank_cd`, depois a ordem de `VERSOES_ABERTAS`.
- Ordem `relevancia`: palavras desc, rank desc, canônica. `canonica`: Gênesis→Apocalipse.
- Modo amplo: `provedor = None`, `recuo = False`; nunca chama API.Bible nem YouVersion.
- Falha do banco no modo amplo: `rollback`, aviso sem a consulta, e resultado de `buscar_aberta` na versão de exibição (ou `blivre`). **Desvio do spec, registrado:** o spec diz "resultado de `buscar_biblia`"; com uma licenciada isso chamaria o provedor sem a checagem de sessão da rota e gastaria cota. `buscar_aberta` dá o mesmo texto que o modo amplo mostraria.
- i18n nos 4 idiomas (pt, en, es, ar); texto de outra língua dentro de `<bdi>`.
- Comandos: API (de `apps/api`): `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <alvo> -q -p no:cacheprovider`. Web (de `apps/web`, com a junção do `node_modules`): `C:/Users/thele/.bun/bin/bun.exe test tests`; tsc: `node node_modules/typescript/bin/tsc --noEmit -p .` (base: 20 erros, lista idêntica).
- Arquivos do worktree em CRLF: editar lendo bytes → LF → editar → CRLF.

## Review Focus

1. **O SQL amplo nunca roda aqui** (sem Postgres local). Erro de sintaxe ou de semântica só aparece em produção, e lá vira aviso + recuo silencioso. Ler o SQL à mão: `numnode` sobre o OR de variações, `DISTINCT ON` com o `ORDER BY` começando pelas mesmas colunas, expansão dos parâmetros de versão, o `NOT EXISTS` da exclusão por idioma.
2. **Consulta só de palavras vazias** ("o que é", "the of"): resultado vazio, nunca 500, nunca "todos os versículos". Teste na Task 1.
3. **Versão de exibição sem o versículo** (numeração diferente): texto da versão achada, rotulado com ela. Teste na Task 3.
4. **Página além do fim** no modo amplo ainda devolve o `total`. Teste na Task 1 (SQLite) e forma do SQL de contagem na Task 2.
5. **Visitante pedindo licenciada no modo amplo**: nenhum provedor chamado, texto da aberta do idioma, `recuo = False`. Teste na Task 3.

---

### Task 1: Regra ampla + caminho SQLite

**Files:**
- Modify: `apps/api/src/services/biblia/busca.py` (`VAZIAS`; `interpretar(..., sem_vazias=False)`)
- Create: `apps/api/src/services/biblia/busca_ampla.py`
- Test: `apps/api/src/tests/services/test_busca_ampla.py`

**Interfaces:**
- Produces:
  - `busca.VAZIAS: Dict[str, frozenset[str]]` — chaves `pt`, `en`, `es`; palavras normalizadas (sem acento, minúsculas).
  - `busca.interpretar(consulta: str, idioma: str = "pt", sem_vazias: bool = False) -> Consulta` — com `sem_vazias`, termo simples (sem `*`) cuja palavra está em `VAZIAS[idioma]` sai **antes** do corte em `MAX_TERMOS`. Frases e exclusões não mudam. Padrão = comportamento de hoje.
  - `busca_ampla.minimo_palavras(total: int) -> int`
  - `@dataclass busca_ampla.Achado(livro: str, capitulo: int, verso: int, versao: str, texto: str, ordem_livro: int, palavras: int, total_palavras: int, rank: float = 0.0)`
  - `busca_ampla.consultas_por_idioma(consulta: str) -> Dict[str, Consulta]` — `interpretar(consulta, idioma, sem_vazias=True)` para `pt`, `en`, `es`; omite o idioma cuja consulta não tem termos nem frases.
  - `busca_ampla.escolher_por_versiculo(achados: Iterable[Achado]) -> List[Achado]`
  - `busca_ampla.ordenar(achados: List[Achado], ordem: str) -> List[Achado]`
  - `async busca_ampla._ampla_like(db, consultas: Dict[str, Consulta], testamento: Optional[str], livro: Optional[str]) -> List[Achado]` — já filtrado (mínimo, frases, exclusão por versículo) e um por versículo; sem ordem.

- [ ] **Step 1: Write the failing tests** (`test_busca_ampla.py`; fixture própria com `indexar_versao` de `blivre`, `kjv`, `rv1909`, mesmo helper `_livro` de `test_busca_biblia.py`)
  - `test_minimo_palavras`: `[minimo_palavras(n) for n in range(1, 9)] == [1, 2, 2, 3, 3, 4, 5, 5]`.
  - `test_vazias_saem_antes_do_limite`: `interpretar("o a de do da " + " ".join(f"p{i}" for i in range(8)), "pt", sem_vazias=True)` tem os 8 termos `p0..p7`; sem `sem_vazias`, o de hoje (as vazias ocupam lugares).
  - `test_vazias_por_idioma`: `"son"` fica em `en`, sai em `es`.
  - `test_escolher_por_versiculo`: dois `Achado` do mesmo verso → fica o de mais palavras; empate de palavras e rank → `blivre` antes de `kjv`.
  - `test_ordenar`: `relevancia` = palavras desc, rank desc, canônica; `canonica` = `(ordem_livro, capitulo, verso)`.
  - `test_espanhol_acha_versiculo_lido_em_portugues`: fixture com `rv1909` JHN 3:16 "Porque de tal manera amó Dios al mundo…" e `blivre` JHN 3:16; `_ampla_like` com `"amó Dios al mundo"` devolve JHN 3:16 achado em `rv1909`.
  - `test_parte_das_palavras`: 5 palavras com 3 no texto → entra (`palavras == 3`, `total_palavras == 5`); com 2 → não entra.
  - `test_exclusao_por_versiculo`: com `kjv` JHN 3:16 "For God so loved the world…" na fixture, `"God -mundo"` não devolve JHN 3:16: a `kjv` bate e não tem "mundo", mas a `blivre` do mesmo verso tem.
  - `test_frase_obrigatoria_na_mesma_versao`.
  - `test_so_palavras_vazias`: `consultas_por_idioma("o que é")` vazio para `pt` (e `_ampla_like` devolve `[]`).

- [ ] **Step 2: Run to verify they fail**
Run: `… -m pytest src/tests/services/test_busca_ampla.py -q -p no:cacheprovider`
Expected: FAIL (`ModuleNotFoundError: src.services.biblia.busca_ampla`).

- [ ] **Step 3: Implement**
  - `VAZIAS` em `busca.py`, perto de `MAX_TERMOS`:
    - pt: `a o as os um uma uns umas de do da dos das em no na nos nas num numa por pelo pela pelos pelas para pra com e ou que se ao aos`
    - en: `a an the of to in on at by for with and or that as from it is be`
    - es: `el la los las un una unos unas de del al a en por para con y o que se lo le`
  - `_ampla_like`: para cada idioma de `consultas`, linhas das versões daquele idioma (filtros de testamento/livro como `_filtros`) que batem em pelo menos um termo ou têm todas as frases; conta `palavras` no Python com a mesma forma de comparação do `_buscar_like` (minúsculas, substring, `{palavra, original, *variacoes}`); `total_palavras = len(c.termos)`; descarta abaixo de `minimo_palavras`; exclusão: uma consulta de refs (todas as versões abertas) cujo texto contém alguma exclusão, e os versículos dessas refs saem; por fim `escolher_por_versiculo`.

- [ ] **Step 4: Run to verify they pass** — mesmo comando. Expected: PASS. Depois `src/tests/services/test_busca_biblia.py`: PASS (padrão de `interpretar` intacto).

- [ ] **Step 5: Commit**
```bash
git add apps/api/src/services/biblia/busca.py apps/api/src/services/biblia/busca_ampla.py apps/api/src/tests/services/test_busca_ampla.py
git commit -m "feat(api): regra da busca ampla na Bíblia (caminho dos testes)"
```

---

### Task 2: SQL amplo do PostgreSQL (função pura)

**Files:**
- Modify: `apps/api/src/services/biblia/busca_ampla.py`
- Test: `apps/api/src/tests/services/test_busca_ampla.py`

**Interfaces:**
- Consumes: `Consulta`, `DICIONARIOS`, `VERSOES_ABERTAS`, `minimo_palavras` (Task 1).
- Produces:
  - `@dataclass SqlAmpla(pagina: str, contagem: str, params: Dict[str, object])`
  - `busca_ampla.sql_ampla(consultas: Dict[str, Consulta], testamento: Optional[str], livro: Optional[str], ordem: str, page: int, limit: int) -> Optional[SqlAmpla]` — `None` quando nenhum idioma tem termo nem frase.
  - `async busca_ampla._ampla_postgres(db, consultas, testamento, livro, ordem, page, limit) -> Tuple[int, List[Achado]]` — roda `pagina`; sem linhas e `page > 1`, roda `contagem` para o total.

Forma do SQL (o resto é de quem constrói):
- Um bloco por idioma: versões do idioma por parâmetros, `v.tsv @@ (q1 || q2 …)` (ou só as frases quando não há termos), frases com `phraseto_tsquery`; `palavras = Σ (numnode(qi) > 0 AND v.tsv @@ qi)`, `total_palavras = Σ (numnode(qi) > 0)`; `rank = ts_rank_cd(v.tsv, q1 || q2 …)`. `qi` = OR de `plainto_tsquery(dic, discipulei_unaccent(:p))` da palavra e das variações, ou `to_tsquery(dic, :p || ':*')` no prefixo (mesmo saneamento do `_buscar_postgres`).
- `UNION ALL` dos blocos → filtro `palavras >= CASE WHEN total_palavras <= 2 THEN total_palavras ELSE ceil(0.6 * total_palavras) END` (e `total_palavras > 0` ou frases) → `NOT EXISTS` da exclusão (por idioma da versão de `x`) → `DISTINCT ON (book, chapter, verse)` com `palavras DESC, rank DESC, CASE version … END` → ordem final + `count(*) OVER ()` + `LIMIT :limit OFFSET :offset`.

- [ ] **Step 1: Write the failing tests** (`class TestSqlAmpla`)
  - `test_consulta_so_em_parametros`: consulta `"zzqx'; drop table x"` → nenhum pedaço dela no `pagina` nem no `contagem`; está em `params`.
  - `test_dicionarios_da_lista_fechada`: os únicos `'portuguese'|'english'|'spanish'` no SQL; idioma ausente de `consultas` não aparece.
  - `test_forma`: `pagina` contém `numnode(`, `DISTINCT ON (`, `count(*) OVER ()`, `ts_rank_cd(`, `LIMIT :limit OFFSET :offset`; com exclusão, `NOT EXISTS`; `params["limit"] == 20`, `params["offset"] == 20` para `page=2`.
  - `test_ordem_canonica`: o `ORDER BY` final começa por `book_order`.
  - `test_versoes_por_parametro`: os 7 ids de `VERSOES_ABERTAS` estão em `params.values()`.
  - `test_sem_termos_nem_frases`: `sql_ampla({}, …) is None`.

- [ ] **Step 2: Run to verify they fail** — `… -m pytest src/tests/services/test_busca_ampla.py -q -p no:cacheprovider -k SqlAmpla`. Expected: FAIL (`ImportError: sql_ampla`).

- [ ] **Step 3: Implement `sql_ampla` e `_ampla_postgres`** na forma acima.

- [ ] **Step 4: Run to verify they pass** — o arquivo inteiro. Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git commit -am "feat(api): SQL da busca ampla no PostgreSQL"
```

---

### Task 3: Montagem do resultado, `escopo` e rota

**Files:**
- Modify: `apps/api/src/services/biblia/busca.py` (`VersiculoEncontrado`; `buscar_biblia(..., escopo="versao")`)
- Modify: `apps/api/src/services/biblia/busca_ampla.py` (`buscar_ampla`)
- Modify: `apps/api/src/routers/search.py` (`api_search_bible`)
- Test: `apps/api/src/tests/services/test_busca_ampla.py`, `apps/api/src/tests/routers/test_search_busca_biblica_router.py`

**Interfaces:**
- Consumes: Tasks 1–2; `textos_abertos`, `destacar`, `buscar_aberta`, `versao_por_id`.
- Produces:
  - `VersiculoEncontrado` ganha, opcionais e `None` por padrão: `versao_texto: Optional[str]`, `achado_em: Optional[str]`, `trecho_achado: Optional[str]`, `destaques_achado: Optional[List[Tuple[int, int]]]`, `palavras: Optional[int]`, `total_palavras: Optional[int]`.
  - `async busca_ampla.buscar_ampla(db, consulta: str, versao: str, testamento, livro, page: int, limit: int, ordem: str) -> BuscaBibliaResultado`
  - `buscar_biblia(..., escopo: str = "versao")`: depois da checagem de referência, `escopo == "todas"` → `buscar_ampla`.
  - Rota: `escopo: str = Query(default="todas", pattern="^(todas|versao)$")`; a troca de licenciada para visitante só quando `escopo == "versao"`.

Regras de `buscar_ampla`:
- Exibição: versão aberta pedida → ela; licenciada com idioma em `ABERTA_DO_IDIOMA` → essa aberta; licenciada sem aberta (árabe) → nenhuma (texto da versão achada); id desconhecido → `blivre`.
- `res.versao` = pedida; `res.versao_texto` = exibição (ou a pedida quando não há); `provedor = None`; `recuo = False`.
- Por versículo: com texto na exibição → `texto` dela, `destaques` no idioma dela; achado em outra → `achado_em`, `trecho_achado`, `destaques_achado` (idioma da achada). Sem texto na exibição → texto da achada e `versao_texto` = achada. `palavras` e `total_palavras` sempre.
- `except SQLAlchemyError`: `await db.rollback()`, `logger.warning("busca ampla indisponível; usando a busca de uma versão")` (sem a consulta), `return await buscar_aberta(db, consulta, exibicao or "blivre", …)`.

- [ ] **Step 1: Write the failing tests**
  - serviço: `test_leitor_em_portugues_ve_texto_em_portugues` (busca em espanhol, `versao="blivre"` → `texto` da `blivre`, `achado_em == "rv1909"`, `trecho_achado` com "Dios", `destaques_achado` não vazio); `test_licenciada_mostra_aberta_do_idioma` (`versao="nvi"`, sem provedor chamado: `patch` de `apibible.buscar` e `youversion.buscar_referencias` com `assert_not_awaited`; `versao_texto == "blivre"`, `recuo is False`); `test_versiculo_que_falta_na_exibicao` (verso só na `kjv` → `texto` da `kjv`, `versao_texto == "kjv"`); `test_falha_do_banco_recua_sem_logar_a_consulta` (`monkeypatch` de `_ampla_like` lançando `OperationalError`; resultado = `buscar_aberta`; `caplog` sem a consulta); `test_referencia_continua_direta` (`escopo="todas"`, `"Jo 3:16"` → `referencia == "JHN.3.16"`).
  - rota: `test_escopo_padrao_e_amplo` (sem `escopo` → versos de mais de uma versão possíveis; `provedor` nulo); `test_escopo_invalido_422`; `test_visitante_nao_usa_licenciada` passa a mandar `escopo="versao"` (comportamento de hoje coberto) e ganha o par `test_visitante_amplo_nao_chama_provedor` (nvi/ara, `versao_texto == "blivre"`, `recuo is False`, provedores não chamados).

- [ ] **Step 2: Run to verify they fail** — os dois arquivos. Expected: FAIL (`ImportError: buscar_ampla` / `422` esperado, `200` recebido).

- [ ] **Step 3: Implement** conforme as regras acima.

- [ ] **Step 4: Run to verify they pass** — `src/tests/services/test_busca_ampla.py src/tests/services/test_busca_biblia.py src/tests/routers/test_search_busca_biblica_router.py`. Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git commit -am "feat(api): busca ampla na rota da Bíblia (escopo todas por padrão)"
```

---

### Task 4: Front — caixa "Só na versão" e linhas novas

**Files:**
- Modify: `apps/web/services/search/search.ts` (`BuscaBibliaParams.escopo`, `searchBible`)
- Modify: `apps/web/components/Busca/BuscaBiblia.tsx`
- Modify: `apps/web/components/Busca/ResultadosBiblicos.tsx` (`VersiculoApi`, `ListaVersiculos`)
- Modify: `apps/web/locales/{pt,en,es,ar}.json`
- Test: `apps/web/tests/buscaAmpla.test.mjs`

**Interfaces:**
- Consumes: campos da Task 3.
- Produces: `BuscaBibliaParams.escopo?: 'todas' | 'versao'` (só `versao` vai para a URL da API); chaves `busca.so_na_versao` (`{{versao}}`), `busca.achado_em` (`{{versao}}`), `busca.n_de_total_palavras` (`{{n}}`, `{{total}}`); `busca.biblia_dica` atualizada.

Textos (pt / en / es / ar):
- `so_na_versao`: "Só na {{versao}}" / "Only in {{versao}}" / "Solo en {{versao}}" / "فقط في {{versao}}"
- `achado_em`: "Achado na {{versao}}:" / "Found in {{versao}}:" / "Encontrado en {{versao}}:" / "وُجد في {{versao}}:"
- `n_de_total_palavras`: "{{n}} de {{total}} palavras" / "{{n}} of {{total}} words" / "{{n}} de {{total}} palabras" / "{{n}} من {{total}} كلمات"
- `biblia_dica`: acrescentar que procura também nas versões em inglês e espanhol, mantendo o resto da frase de hoje de cada idioma.

- [ ] **Step 1: Write the failing tests** (`buscaAmpla.test.mjs`, leitura de fonte como `barraVersiculos.test.mjs`)
  - `searchBible manda escopo só quando é versao`: `search.ts` contém `params.escopo === 'versao'` e `q.set('escopo', 'versao')`.
  - `caixa só na versão guardada na URL`: `BuscaBiblia.tsx` lê `params.get('e') === 'versao'`, tem `type="checkbox"`, chama `atualizar({ e: … 'versao' …, page: null })` e passa `escopo` para `searchBible`.
  - `linha achado em, com bdi`: `ResultadosBiblicos.tsx` usa `t('busca.achado_em'` e `<bdi>` em volta do `TextoDestacado` de `trecho_achado`.
  - `n de total só quando faltou palavra`: condição `v.palavras < v.total_palavras` antes de `t('busca.n_de_total_palavras'`.
  - `rótulo por versículo`: usa `v.versao_texto ??`.
  - `chaves nos quatro idiomas`: as 3 chaves novas existem em pt, en, es, ar; `biblia_dica` de en menciona "Spanish" e de pt menciona "espanhol".

- [ ] **Step 2: Run to verify they fail** — `bun test tests/buscaAmpla.test.mjs`. Expected: FAIL.

- [ ] **Step 3: Implement.** Caixa ao lado do seletor de ordem, alvo ≥ 44 px, rótulo com a sigla da versão pedida (`versaoPorId(v)?.sigla`); nas linhas, sigla via `versaoPorId(id)?.sigla ?? id.toUpperCase()`. A busca geral (`search/page.tsx`) não muda: o padrão já é amplo.

- [ ] **Step 4: Run to verify they pass** — `bun test tests` (só as falhas conhecidas da base) e tsc (20, lista idêntica).

- [ ] **Step 5: Commit**
```bash
git add apps/web/services/search/search.ts apps/web/components/Busca/BuscaBiblia.tsx apps/web/components/Busca/ResultadosBiblicos.tsx apps/web/locales apps/web/tests/buscaAmpla.test.mjs
git commit -m "feat(web): busca da Bíblia em todas as versões abertas"
```
