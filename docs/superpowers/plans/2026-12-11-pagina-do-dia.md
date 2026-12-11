# Página do dia — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clicar num dia do calendário do Caderno abre a página daquele dia, com o Tempo com Deus no topo e todas as outras notas do dia.

**Architecture:** O servidor passa a guardar em cada nota o dia local em que ela foi criada (`created_day`) e o dia a que ela pertence (`day`, recalculado a cada gravação). Uma rota nova devolve as notas de um dia, e o calendário do mês ganha a lista de dias com outras notas. No site, o calendário aponta para a rota nova `/caderno/dia/[data]`.

**Tech Stack:** FastAPI + SQLModel + Alembic (testes pytest com SQLite em memória); Next.js App Router + React + react-i18next (testes `node --test` em `lib/`).

**Spec:** `docs/superpowers/specs/2026-12-11-caderno-offline-design.md` §6.9 (roteiro: `docs/superpowers/plans/2026-12-11-caderno-offline-roteiro.md`, parte 1).

## Global Constraints

- Worktree `C:\dev\learnhouse-offline`, branch `caderno-offline`. Commits na branch, **sem push** (publicar é decisão do dono).
- Esquema só por migração Alembic. Head atual: `b3e5d7f9a1c4`. Ao final deve haver **uma única head**.
- Dia sempre em `YYYY-MM-DD`. Fuso de fallback: `America/Sao_Paulo`.
- Chaves de propriedade que definem o dia: `data` ou `date`, sem diferenciar caixa. Valor aceito: `YYYY-MM-DD` de uma data válida. Qualquer outro valor é ignorado e vale o dia da criação.
- Tempo com Deus: o dia dele é sempre `tcd_date`. Continua único por dia. Calendário e sequência continuam contando só Tempo com Deus com texto (regra atual de `tcd_calendar`).
- Privacidade: as rotas devolvem só notas da própria pessoa. Outras pessoas, admin, visitante e token de API não veem nada (padrão de `src/tests/routers/test_notes_router.py`).
- Textos novos em `pt`, `en`, `es` e `ar` (`apps/web/locales/*.json`).
- Comandos:
  - pytest: `cd apps/api && /c/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <alvo> -q < /dev/null`
  - testes da web: `cd apps/web && node --test lib/caderno/<arquivo>.test.mjs`
  - tipos: `cd apps/web && node node_modules/typescript/bin/tsc --noEmit -p .` (os erros TS2307 de importação de imagem já existem; compare a contagem antes e depois)
  - lint: `cd apps/web && node node_modules/eslint/bin/eslint.js <arquivos>`

## Review Focus

- Nota criada às 23h30 no Brasil (já é o dia seguinte em UTC): deve cair no dia local, não no seguinte → testes `test_late_night_note_uses_local_date` e `test_missing_local_date_uses_sao_paulo` (Tarefa 1).
- Propriedade data no formato brasileiro (`14/12/2026`) ou com texto livre: ignorada sem erro, e a nota cai no dia da criação → teste `test_invalid_data_property_falls_back` (Tarefa 1).
- Nota movida para a lixeira some da página do dia e da marca do calendário; restaurada, volta → teste `test_trashed_note_leaves_day_and_calendar` (Tarefa 2).
- Datas nos testes: a criação recusa `local_date` a mais de 1 dia de hoje e o Tempo com Deus recusa data futura. Testes com dia fixo usam a **propriedade data** e dias passados (`2026-12-07` a `2026-12-10`); testes de `local_date` usam o dia de hoje em São Paulo, calculado no teste.
- Dia só com um Tempo com Deus vazio e uma nota de culto: a página mostra "começar", o calendário não marca o Tempo com Deus, mas marca o dia com notas → testes `test_empty_tcd_day_with_note` (Tarefa 2) e `acaoTcd sem texto é começar` (Tarefa 4).
- Mudar a propriedade data de uma nota a leva para o novo dia, e o dia antigo perde a marca → teste `test_changing_data_property_moves_note` (Tarefa 2).

---

### Task 1: Dia da nota no servidor

**Files:**
- Create: `apps/api/src/services/notes/days.py`
- Create: `apps/api/src/tests/services/test_note_days.py`
- Create: `apps/api/migrations/versions/c4d6e8f0a2b5_nota_dia.py`
- Modify: `apps/api/src/db/notes.py` (`Note`, `NoteCreate`, `NoteSummary`, `NoteRead`)
- Modify: `apps/api/src/services/notes/notes.py` (`create_note`, `update_note`, `get_or_create_tcd`, `summaries`, `note_read`)
- Test: `apps/api/src/tests/routers/test_notes_router.py` (classe nova `TestNoteDay`)

**Interfaces:**
- Produces:
  - `days.DEFAULT_TZ: str = "America/Sao_Paulo"`
  - `days.date_from_properties(properties: list[dict] | None) -> str | None`: a primeira propriedade com chave `data`/`date` (caixa ignorada) cujo valor é uma data `YYYY-MM-DD` válida
  - `days.creation_day(local_date: str | None, created_at_iso: str) -> str`: `local_date` se for uma data válida a no máximo 1 dia de distância da data UTC de `created_at`; senão, a data de `created_at` convertida para `DEFAULT_TZ`
  - `days.note_day(kind: str, tcd_date: str | None, properties: list[dict] | None, created_day: str) -> str`: `tcd_date` se `kind == "tcd"`; senão, `date_from_properties(...)`; senão, `created_day`
  - colunas `Note.created_day: str` e `Note.day: str` (`String(10)`), índice `ix_note_user_org_day (user_id, org_id, day)`
  - `NoteCreate.local_date: Optional[str] = None`; campo `day: Optional[str] = None` em `NoteSummary` e `NoteRead`

- [ ] **Step 1: Escrever os testes unitários das funções puras** em `test_note_days.py`:
  - `test_property_wins`: `note_day("note", None, [{"key": "Data", "value": "2026-12-14"}], "2026-12-15") == "2026-12-14"`
  - `test_date_key_alias`: chave `date` também vale
  - `test_invalid_data_property_falls_back`: valores `"14/12/2026"`, `"2026-02-30"` e `"domingo"` dão `"2026-12-15"` (o `created_day`)
  - `test_tcd_uses_tcd_date`: `note_day("tcd", "2026-12-10", [{"key": "data", "value": "2026-12-14"}], "2026-12-15") == "2026-12-10"`
  - `test_late_night_note_uses_local_date`: `creation_day("2026-12-14", "2026-12-15T02:30:00+00:00") == "2026-12-14"`
  - `test_far_local_date_ignored`: `creation_day("2026-11-01", "2026-12-15T02:30:00+00:00") == "2026-12-14"` (ignora e converte para São Paulo)
  - `test_missing_local_date_uses_sao_paulo`: `creation_day(None, "2026-12-15T02:30:00+00:00") == "2026-12-14"`

- [ ] **Step 2: Rodar e ver falhar**
  Run: `... -m pytest src/tests/services/test_note_days.py -q < /dev/null`
  Expected: FAIL com `ModuleNotFoundError: src.services.notes.days`

- [ ] **Step 3: Implementar `days.py`** com as três funções da seção Interfaces. Use `zoneinfo.ZoneInfo(DEFAULT_TZ)` e `date.fromisoformat` para validar.

- [ ] **Step 4: Rodar e ver passar** (mesmo comando). Expected: 7 passed.

- [ ] **Step 5: Escrever os testes de rota** na classe `TestNoteDay` de `test_notes_router.py` (use `_create` e `_doc` do arquivo):
  - `test_create_sets_day_from_local_date`: com `hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()`, `POST /api/v1/notes` com `local_date: hoje` → resposta com `day == hoje`
  - `test_create_with_data_property`: com `properties: [{"key": "data", "value": "2026-12-07"}]` → `day == "2026-12-07"`
  - `test_removing_data_property_returns_to_creation_day`: cria com `local_date: hoje` e propriedade `data=2026-12-07`; `PUT` com `properties: []` → `day == hoje`
  - `test_tcd_day`: `POST /api/v1/notes/tcd` com `date: "2026-12-10"` → `day == "2026-12-10"`

- [ ] **Step 6: Rodar e ver falhar.** Run: `... -m pytest src/tests/routers/test_notes_router.py -k TestNoteDay -q < /dev/null`. Expected: FAIL (`day` ausente na resposta).

- [ ] **Step 7: Implementar o modelo e o serviço:**
  - em `Note`: `created_day` e `day` (`String(10)`, `nullable=False`, `server_default=""`), mais o índice da seção Interfaces;
  - em `create_note`: `created_day = creation_day(data.local_date, now)`, e `day = note_day(...)` depois de gravar as propriedades;
  - em `update_note`: recalcular `day` sempre que `properties` vier no corpo;
  - em `get_or_create_tcd`: na criação, `created_day = day = tcd_date`;
  - em `summaries` e `note_read`: preencher `day`.

- [ ] **Step 8: Rodar e ver passar.** Mesmo comando do Step 6 e depois o arquivo inteiro: `... -m pytest src/tests/routers/test_notes_router.py src/tests/routers/test_note_templates_router.py -q < /dev/null`. Expected: tudo passa.

- [ ] **Step 9: Escrever a migração `c4d6e8f0a2b5_nota_dia.py`** (`down_revision = "b3e5d7f9a1c4"`):
  - adiciona `created_day` e `day` com `server_default=""` e cria `ix_note_user_org_day`;
  - preenche linha a linha com uma **cópia local** da regra de `days.py` (a migração não importa código do app), ou seja:
    - `created_day` = data de `created_at` em `America/Sao_Paulo`;
    - `day` = `tcd_date` para Tempo com Deus, senão a propriedade data válida, senão `created_day`;
  - o `downgrade` remove o índice e as colunas.

- [ ] **Step 10: Conferir a head única.**
  Run: `cd apps/api && /c/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -c "from alembic.config import Config; from alembic.script import ScriptDirectory; print(ScriptDirectory.from_config(Config('alembic.ini')).get_heads())" < /dev/null`
  Expected: `['c4d6e8f0a2b5']`

- [ ] **Step 11: Commit**
  ```bash
  git add apps/api/src/services/notes/days.py apps/api/src/tests/services/test_note_days.py apps/api/migrations/versions/c4d6e8f0a2b5_nota_dia.py apps/api/src/db/notes.py apps/api/src/services/notes/notes.py apps/api/src/tests/routers/test_notes_router.py
  git commit -m "feat(caderno): store each note's day (data property or local creation day)"
  ```

### Task 2: Rota do dia e dias com notas no calendário

**Files:**
- Modify: `apps/api/src/db/notes.py` (novo `DayNotes`; `TcdCalendar.note_dates`)
- Modify: `apps/api/src/services/notes/notes.py` (novo `notes_of_day`; `tcd_calendar`)
- Modify: `apps/api/src/routers/notes.py` (rota nova, perto das rotas `/tcd`)
- Test: `apps/api/src/tests/routers/test_notes_router.py` (classe `TestDayPage`)

**Interfaces:**
- Consumes: `Note.day` (Tarefa 1)
- Produces:
  - `DayNotes(BaseModel)` com `date: str`, `tcd: Optional[NoteSummary]` e `notes: List[NoteSummary]`
  - `notes_of_day(db, current_user, org_id: int, date_str: str) -> DayNotes`: o Tempo com Deus do dia (mesmo vazio) em `tcd`; as demais notas com `day == date_str`, fora da lixeira, em ordem de `created_at`, em `notes`
  - `GET /api/v1/notes/day/{date}?org_id=` → `DayNotes` (422 para data inválida, mesma validação de `_parse_date`)
  - `TcdCalendar.note_dates: List[str] = []`: dias do mês com notas que não são Tempo com Deus, fora da lixeira, em ordem e sem repetição

- [ ] **Step 1: Escrever os testes** em `TestDayPage`:
  - `test_day_page_lists_tcd_and_other_notes`: Tempo com Deus de `2026-12-10` com texto, duas notas com `data=2026-12-10` e uma com `data=2026-12-09` → em `GET /day/2026-12-10`, `tcd.note_uuid` correto e `notes` com as duas do dia 10, em ordem de criação
  - `test_day_page_is_private`: outra pessoa (`e["other"]`) consulta o mesmo dia → `tcd is None` e `notes == []`
  - `test_trashed_note_leaves_day_and_calendar`: nota com `data=2026-12-10` para a lixeira → fora de `notes` e `2026-12-10` fora de `note_dates`; `POST /{uuid}/restore` → volta aos dois
  - `test_empty_tcd_day_with_note`: Tempo com Deus vazio em `2026-12-09` mais uma nota com `tipo=Culto` e `data=2026-12-09` → a página traz o `tcd` (excerpt vazio) e a nota; no calendário de `2026-12`, o dia 09 fica fora de `dates` e dentro de `note_dates`
  - `test_changing_data_property_moves_note`: nota com `data=2026-12-07`; `PUT` com `data=2026-12-08` → 07 sai de `note_dates`, 08 entra, e a página do dia 08 lista a nota
  - `test_invalid_day`: `GET /api/v1/notes/day/2026-13-01?org_id=1` → 422

- [ ] **Step 2: Rodar e ver falhar.** Run: `... -m pytest src/tests/routers/test_notes_router.py -k TestDayPage -q < /dev/null`. Expected: FAIL (404 na rota).

- [ ] **Step 3: Implementar** `DayNotes`, `notes_of_day` (reaproveite `require_user_id`, `require_member`, `_parse_date`, `_find_tcd` e `summaries`), a rota e `note_dates` em `tcd_calendar` (consulta de `Note.day` distintos com `kind != "tcd"`, `deleted_at` nulo e `day` no mês).

- [ ] **Step 4: Rodar e ver passar.** O comando do Step 2 e depois o arquivo inteiro. Expected: tudo passa, inclusive `TestTcd`.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/db/notes.py apps/api/src/services/notes/notes.py apps/api/src/routers/notes.py apps/api/src/tests/routers/test_notes_router.py
  git commit -m "feat(caderno): day endpoint and calendar days with notes"
  ```

### Task 3: Site cria notas com a data local e a propriedade data correta

**Files:**
- Modify: `apps/web/services/caderno/notas.ts` (`criarNota`, `calendarioTcd`, novo `notasDoDia` e tipo `NotasDoDia`)
- Modify: `apps/web/components/Caderno/Propriedades.tsx:108`
- Modify: `apps/web/components/Caderno/Paginas.tsx` (`NovaNota`)
- Test: `apps/web/lib/caderno/conteudo.test.mjs`

**Interfaces:**
- Consumes: `POST /notes` com `local_date`, `GET /notes/day/{date}`, `note_dates` (Tarefas 1 e 2); `dataLocal()` e `dataValida()` de `lib/caderno/conteudo.ts`
- Produces:
  - `criarNota(dados, token)`: envia `local_date: dataLocal()` quando `dados.local_date` não vier
  - `calendarioTcd(...)` com retorno `{ dates: string[]; streak: number; note_dates: string[] }`
  - `type NotasDoDia = { date: string; tcd: NotaResumo | null; notes: NotaResumo[] }` (`NotaResumo` já existe no arquivo; acrescente `day?: string` a ele)
  - `notasDoDia(orgId: number, data: string, token?: string): Promise<NotasDoDia>`
  - `/caderno/new?data=AAAA-MM-DD`: cria a nota com `properties: [{ key: 'data', value: <data> }]` quando `dataValida(data)`

- [ ] **Step 1: Escrever o teste** em `conteudo.test.mjs`: `dataLocal` de `new Date(2026, 11, 14, 23, 30)` dá `'2026-12-14'`, garantindo que a função usa a hora local e não a UTC.

- [ ] **Step 2: Rodar.** Run: `cd apps/web && node --test lib/caderno/conteudo.test.mjs`. Expected: PASS. A função já existe; o teste trava o comportamento de que as mudanças abaixo dependem.

- [ ] **Step 3: Trocar as datas UTC do Caderno.** Em `Propriedades.tsx:108`, troque `new Date().toISOString().slice(0, 10)` por `dataLocal()`. Depois rode `grep -rn "toISOString().slice(0, 10)" components/Caderno lib/caderno` e troque toda ocorrência que represente "o dia de hoje" para a pessoa.

- [ ] **Step 4: Implementar as mudanças de `notas.ts` e de `NovaNota`** descritas na seção Interfaces.

- [ ] **Step 5: Tipos e lint.** Run: o comando de tipos e o de lint em `services/caderno/notas.ts components/Caderno/Propriedades.tsx components/Caderno/Paginas.tsx`. Expected: nenhum erro novo.

- [ ] **Step 6: Commit**
  ```bash
  git add apps/web/services/caderno/notas.ts apps/web/components/Caderno/Propriedades.tsx apps/web/components/Caderno/Paginas.tsx apps/web/lib/caderno/conteudo.test.mjs
  git commit -m "feat(caderno): send local date on create and fix UTC date property"
  ```

### Task 4: Página do dia e calendário no site

**Files:**
- Create: `apps/web/lib/caderno/dia.ts`
- Create: `apps/web/lib/caderno/dia.test.mjs`
- Create: `apps/web/components/Caderno/PaginaDia.tsx`
- Create: `apps/web/app/orgs/[orgslug]/(withmenu)/caderno/dia/[data]/page.tsx`
- Modify: `apps/web/components/Caderno/Calendario.tsx` (link, marca de notas, regex de dia aberto)
- Modify: `apps/web/locales/pt.json`, `en.json`, `es.json`, `ar.json`

**Interfaces:**
- Consumes: `notasDoDia`, `NotasDoDia`, `calendarioTcd().note_dates` (Tarefa 3); `useCaderno()`, `hrefCaderno`, `idDaNota` (já existentes)
- Produces:
  - `acaoTcd(tcd: { excerpt: string } | null): 'abrir' | 'comecar'`: `'comecar'` quando não há Tempo com Deus ou o `excerpt` está vazio só com espaços
  - `tituloDoDia(data: string, local: string): string`: dia da semana, dia e mês por extenso, por exemplo `"domingo, 14 de dezembro"` em `pt-BR`
  - rota `/caderno/dia/[data]` (data inválida mostra a mensagem de erro, sem chamar a API)

- [ ] **Step 1: Escrever os testes** em `dia.test.mjs`:
  - `acaoTcd sem tcd é começar`
  - `acaoTcd sem texto é começar`: `{ excerpt: '  ' }` → `'comecar'`
  - `acaoTcd com texto é abrir`
  - `tituloDoDia em pt-BR`: `tituloDoDia('2026-12-14', 'pt-BR') === 'segunda-feira, 14 de dezembro'`

- [ ] **Step 2: Rodar e ver falhar.** Run: `cd apps/web && node --test lib/caderno/dia.test.mjs`. Expected: FAIL (módulo inexistente).

- [ ] **Step 3: Implementar `dia.ts`.** `tituloDoDia` usa `toLocaleDateString(local, { weekday: 'long', day: 'numeric', month: 'long' })` sobre `new Date(a, m - 1, d)`.

- [ ] **Step 4: Rodar e ver passar** (mesmo comando).

- [ ] **Step 5: Implementar a tela e o calendário:**
  - **`PaginaDia`:** siga o padrão de busca de dados do `Calendario.tsx`. Mostre:
    - o título do dia;
    - a linha do Tempo com Deus, com link para `/caderno/tcd/<data>` e rótulo conforme `acaoTcd`;
    - a lista de notas, cada uma com o `tipo` (propriedade) quando houver, o título e um link para a nota;
    - o botão "Nova nota neste dia", com link para `/caderno/new?data=<data>`;
    - o estado vazio.
  - **`Calendario.tsx`:**
    - o link do dia passa a ser `/dia/<data>`;
    - a regex de `aberto` aceita `/caderno/(dia|tcd)/(data)`;
    - uma marca discreta aparece nos dias de `note_dates`, separada da marca do Tempo com Deus;
    - o `aria-label` ganha o texto "tem notas".
  - **Textos novos** nos 4 idiomas: `caderno.dia.nova_nota`, `caderno.dia.tcd_abrir`, `caderno.dia.tcd_comecar`, `caderno.dia.vazio`, `caderno.dia.data_invalida` e `caderno.tem_notas`. Ponha ao lado de `caderno.tem_tcd`, no mesmo objeto que o `Calendario.tsx` usa.

- [ ] **Step 6: Verificação completa da web.**
  Run: `node --test lib/caderno/*.test.mjs`, o comando de tipos e o de lint nos arquivos tocados.
  Expected: testes passam e não há erro novo de tipo nem de lint. Confira também que as 6 chaves novas existem em `pt.json`, `en.json`, `es.json` e `ar.json`.

- [ ] **Step 7: Verificação completa da API.**
  Run: `... -m pytest src/tests/routers/test_notes_router.py src/tests/routers/test_note_templates_router.py src/tests/services/test_note_days.py -q < /dev/null`
  Expected: tudo passa.

- [ ] **Step 8: Commit**
  ```bash
  git add apps/web/lib/caderno/dia.ts apps/web/lib/caderno/dia.test.mjs apps/web/components/Caderno/PaginaDia.tsx "apps/web/app/orgs/[orgslug]/(withmenu)/caderno/dia/[data]/page.tsx" apps/web/components/Caderno/Calendario.tsx apps/web/locales/pt.json apps/web/locales/en.json apps/web/locales/es.json apps/web/locales/ar.json
  git commit -m "feat(caderno): day page opened from the calendar"
  ```

**Depois do plano (fora das tarefas):** a conferência visual é feita depois do Redeploy, em produção, com autorização do dono para publicar (backup do banco antes, porque há migração).
