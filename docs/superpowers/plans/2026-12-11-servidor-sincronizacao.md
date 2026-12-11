# Servidor da sincronização do Caderno — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A API passa a sustentar a sincronização do Caderno offline: revisão por nota, cursor de mudanças, lápides, criação idempotente, gravação condicional, feed `/notes/sync` e versão do esquema do editor; o site passa a enviar `base_revision` e, no conflito, guarda as duas versões.

**Architecture:** Cada nota e cada coleção ganham `revision` (sobe a cada gravação) e `change_seq` (posição no feed). O `change_seq` vem de um contador **por pessoa** (`note_sync_counter`), reservado sob trava de linha logo antes do commit, então a ordem dos números é a ordem dos commits de cada pessoa. Exclusões definitivas viram lápides (`note_tombstone`, 90 dias). O feed lê o contador primeiro e depois as linhas com `since < change_seq <= contador`. No site, um módulo puro (`lib/caderno/conflito.ts`) decide entre reenviar, adotar a versão do servidor ou criar a cópia de conflito.

**Tech Stack:** FastAPI + SQLModel + Alembic (pytest com SQLite em memória); Next.js + React + react-i18next (testes `node --test` em `lib/`).

**Spec:** `docs/superpowers/specs/2026-12-11-caderno-offline-design.md` §6.3 (servidor e site) e §10 (versões antigas na rua). Roteiro: `docs/superpowers/plans/2026-12-11-caderno-offline-roteiro.md`, parte 2.

## Global Constraints

- Worktree `C:\dev\learnhouse-offline`, branch `caderno-offline`. Commits na branch, **sem push** (publicar é decisão do dono, com backup do banco antes, porque há migração).
- Esquema só por migração Alembic. Head atual: `c4d6e8f0a2b5`. Migração nova: `d5e7f9a1b3c6_sincronia_caderno.py`. Ao final, **uma única head**.
- A migração é idempotente (padrão de `c4d6e8f0a2b5`): tabela, coluna ou índice que já existe (criado pelo `create_all`) é pulado.
- **Compatibilidade:** pedido sem os campos novos (`note_uuid`, `base_revision`, `editor_schema`, `collection_uuid`) se comporta exatamente como hoje (design §10).
- Privacidade: tudo filtra por `user_id` da pessoa logada. Nota ou coleção de outra pessoa é 404 (como hoje); uuid de cliente que pertence a outra pessoa é 409 **sem nada do registro no corpo**. Visitante e token de API ficam de fora (`require_user_id`).
- Formatos de uuid vindos do cliente: `note_<uuid4>` e `notecol_<uuid4>`, minúsculo (`^note_[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`, idem com `notecol_`). Fora disso: 422.
- Corpo do 409 de revisão: `{"detail": {"code": "revision_conflict", "message": "revision_conflict", "current": <NoteRead>}}`. Do esquema do editor: `{"detail": {"code": "editor_schema_too_old", "message": "editor_schema_too_old"}}`.
- Limites: título 300 (`TITLE_MAX`), 30 propriedades (`PROPERTIES_MAX`), feed `limit` padrão 200, de 1 a 500. Lápides guardadas por 90 dias.
- Textos novos em `pt`, `en`, `es` e `ar` (`apps/web/locales/*.json`; `ar` usa o texto em inglês, como o resto do Caderno). O dono revisa os textos de aviso antes de publicar (design §8).
- Comandos:
  - pytest: `cd apps/api && /c/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <alvo> -q -p no:cacheprovider < /dev/null`
  - testes da web: `cd apps/web && node --import ./lib/caderno/testes/registrar.mjs --test lib/caderno/<arquivo>.test.mjs`
  - tipos: `cd apps/web && node node_modules/typescript/bin/tsc --noEmit -p .` (há 20 erros antigos em arquivos de IA, editor e pagamentos; compare a contagem antes e depois)
  - lint: `cd apps/web && node node_modules/eslint/bin/eslint.js <arquivos>`
- Arquivos com CRLF na cópia de trabalho (`core.autocrlf=true`): ao editar por script, preserve as quebras de linha; o `git diff` deve mostrar só as linhas mudadas.

## Decisões deste plano [escolha da IA, o dono pode corrigir]

1. **Contador por pessoa, não sequência global do Postgres** (o design falava em sequência). Com uma sequência global, duas gravações simultâneas da mesma pessoa podem fazer commit fora de ordem (a de número 11 antes da de número 10), e um aparelho que sincroniza nesse meio-tempo pula a 10 para sempre. Com o contador por pessoa reservado sob trava até o commit, isso não acontece. Custo: gravações da mesma pessoa esperam uma pela outra por milissegundos.
2. **`revision` sobe em toda gravação da nota**: conteúdo, título, coleção, propriedades, lixeira e restauração, visibilidade (link e publicação) e tag renomeada. A mescla por campo fica no cliente.
3. **Lixeira e exclusão definitiva aceitam `base_revision`** (query), para o motor da parte 6 aplicar "a edição vence". O site não envia nessas duas ações.
4. **Ressincronização completa** (`full_resync: true`) quando o cursor é mais antigo que as lápides já apagadas **ou maior que o último número da pessoa** (banco restaurado de um backup).
5. **Site:** se o servidor mudou só metadados, reenvia com a revisão nova; se só as propriedades mudaram aqui, adota o texto do servidor e reenvia as propriedades; se título ou conteúdo mudaram nos dois lados, cria a cópia. Tag renomeada no servidor muda o conteúdo e, no site, vira cópia (nada se perde). A mescla mais fina fica para o motor (parte 6).
6. **`editor_schema`**: inteiro, 1 = conjunto atual de blocos do editor. O servidor recusa (409) gravar conteúdo com esquema menor que o guardado. Sem o campo, mantém o guardado.
7. **`POST /notes/tcd` aceita `note_uuid`**, usado só se o Tempo com Deus do dia ainda não existir. Existindo, devolve o existente (o cliente aplica a regra de duplicado da §6.3).
8. **Cópia de conflito de um Tempo com Deus** vira nota comum com `conflito_de`, `tcd_date_original` e `data` = dia do Tempo com Deus, para aparecer na mesma página do dia.

## Review Focus

- Duas gravações simultâneas da mesma pessoa (celular e computador): o feed não pode pular nenhuma. `reserve_seqs` precisa rodar dentro da mesma transação da mudança, logo antes do commit, e a trava da linha do contador só sai no commit → teste `test_seq_strictly_increasing_per_user_across_tables` (Tarefa 2); o revisor confere cada função que faz mais de um commit (`get_or_create_tcd`, por exemplo).
- Banco restaurado de backup: o aparelho tem cursor maior que o último número da pessoa e precisa ressincronizar → `test_cursor_beyond_last_seq_requests_full_resync` (Tarefa 4).
- Mudanças que não passam pelo `PUT` (tag renomeada, coleção apagada, link compartilhado e revogado, publicação): precisam aparecer no feed e invalidar o `base_revision` antigo → `test_indirect_changes_bump` (Tarefa 2).
- Cópia de conflito com título perto de 300 caracteres ou nota com 30 propriedades: a criação da cópia não pode ser recusada pelo servidor, senão o salvamento entra em laço e o texto local fica preso → testes `tituloCopia cabe em 300` e `propriedadesDaCopia cabe em 30` (Tarefa 5).
- Aba antiga do site e app antigo (sem `base_revision`): continuam salvando, com a última gravação vencendo → `test_put_without_base_revision_keeps_last_write_wins` (Tarefa 3).

---

### Task 1: Esquema, contador por pessoa e migração

**Files:**
- Create: `apps/api/src/services/notes/sync.py`
- Create: `apps/api/src/tests/services/test_note_sync.py`
- Create: `apps/api/migrations/versions/d5e7f9a1b3c6_sincronia_caderno.py`
- Modify: `apps/api/src/db/notes.py` (`Note`, `NoteCollection`, tabelas novas, constantes)

**Interfaces:**
- Produces (em `db/notes.py`):
  - constantes `TOMBSTONE_DAYS = 90`, `SYNC_LIMIT_DEFAULT = 200`, `SYNC_LIMIT_MAX = 500`, `EDITOR_SCHEMA_DEFAULT = 1`, `TOMBSTONE_KIND_NOTE = "note"`, `TOMBSTONE_KIND_COLLECTION = "collection"`
  - em `Note`: `revision: int` (`Integer`, default 1, `server_default="1"`), `change_seq: int` (`BigInteger`, default 0, `server_default="0"`), `editor_schema: int` (`Integer`, default 1, `server_default="1"`), índice `ix_note_user_seq (user_id, change_seq)`
  - em `NoteCollection`: `revision` e `change_seq` iguais, índice `ix_note_collection_user_seq (user_id, change_seq)`
  - tabela `NoteTombstone` (`note_tombstone`): `id` PK, `uuid` `String(64)`, `kind` `String(12)`, `user_id` (FK `user`, CASCADE), `org_id` (FK `organization`, CASCADE), `change_seq` `BigInteger`, `deleted_at` `String(40)`; índice `ix_note_tombstone_user_seq (user_id, change_seq)`
  - tabela `NoteSyncCounter` (`note_sync_counter`): `user_id` PK (FK `user`, CASCADE), `last_seq` `BigInteger` default 0, `purged_through` `BigInteger` default 0
- Produces (em `services/notes/sync.py`; **não importa** `services/notes/notes.py`):
  - `validate_client_uuid(value: str, prefix: str) -> str`: devolve o valor ou levanta 422 (`prefix` é `"note"` ou `"notecol"`)
  - `async reserve_seqs(db, user_id: int, n: int) -> List[int]`: reserva `n` números seguidos da pessoa e devolve em ordem crescente. `UPDATE note_sync_counter SET last_seq = last_seq + n`; se nenhuma linha mudou, cria a linha dentro de `db.begin_nested()` e, em `IntegrityError` (corrida na criação), refaz o `UPDATE`; depois lê `last_seq`. A trava da linha fica até o commit da transação.
  - `async touch_notes(db, notes: Sequence[Note], *, created: bool = False) -> None`: `revision = 1` se `created`, senão `revision + 1`; `change_seq` de `reserve_seqs` (agrupado por `user_id`, na ordem da lista)
  - `async touch_collections(db, cols: Sequence[NoteCollection], *, created: bool = False) -> None`: a mesma regra
  - `async add_tombstones(db, user_id: int, org_id: int, kind: str, uuids: Sequence[str]) -> None`: uma lápide por uuid, com `change_seq` reservado e `deleted_at = agora`
  - `async purge_old_tombstones(db, user_id: Optional[int] = None, now: Optional[datetime] = None, days: int = TOMBSTONE_DAYS) -> int`: apaga lápides com `deleted_at` anterior a `now - days` e grava em `purged_through` da pessoa o maior `change_seq` apagado; devolve quantas
- Produces (na migração): função `_backfill(bind) -> None`, chamada pelo `upgrade` e pelo teste

- [ ] **Step 1: Escrever os testes** em `test_note_sync.py` (fixture `db` do `conftest`; crie usuários e notas mínimas como em `test_notes_router.py`):
  - `test_reserve_seqs_per_user`: `reserve_seqs(db, 1, 1) == [1]`, depois `reserve_seqs(db, 1, 3) == [2, 3, 4]`, e `reserve_seqs(db, 2, 1) == [1]`
  - `test_touch_notes_revision_and_seq`: nota nova com `touch_notes(..., created=True)` fica com `revision == 1` e `change_seq == 1`; um segundo `touch_notes` dá `revision == 2` e `change_seq == 2`
  - `test_touch_mixed_tables_share_counter`: nota, coleção e lápide da mesma pessoa recebem 1, 2 e 3, na ordem das chamadas
  - `test_validate_client_uuid`: aceita `f"note_{uuid4()}"`; levanta `HTTPException` 422 para `"note_123"`, `str(uuid4())` sem prefixo, `f"notecol_{uuid4()}"` com `prefix="note"`, `f"note_{uuid1()}"` e o uuid em maiúsculas
  - `test_purge_old_tombstones_records_boundary`: duas lápides (uma com `deleted_at` de 91 dias atrás, outra de hoje) → `purge_old_tombstones(db, user_id=1) == 1`, sobra a de hoje e `purged_through` é o `change_seq` da apagada
  - `test_migration_backfill`: carregue a migração por caminho (`importlib.util.spec_from_file_location`); com duas pessoas, notas e coleções gravadas com `change_seq = 0`, rode `await db.run_sync(lambda s: mig._backfill(s.connection()))` e confira: por pessoa, notas recebem `1..N` em ordem de `id`, coleções recebem `N+1..` em ordem de `id`, `revision == 1`, e `note_sync_counter.last_seq` é o maior número de cada pessoa. Rodar `_backfill` de novo não muda nada.

- [ ] **Step 2: Rodar e ver falhar**
  Run: `... -m pytest src/tests/services/test_note_sync.py -q -p no:cacheprovider < /dev/null`
  Expected: FAIL com `ModuleNotFoundError: src.services.notes.sync`

- [ ] **Step 3: Implementar** as colunas, tabelas e constantes em `db/notes.py` e as funções de `sync.py` da seção Interfaces.

- [ ] **Step 4: Implementar a migração** `d5e7f9a1b3c6_sincronia_caderno.py` (`down_revision = "c4d6e8f0a2b5"`):
  - cria colunas, tabelas e índices que ainda não existem (`sa.inspect(bind)`);
  - `_backfill(bind)` em SQL portátil (roda no Postgres e no SQLite; o teste usa SQLite): só linhas com `change_seq = 0`; nota recebe a contagem de notas da mesma pessoa com `id <=` o dela; coleção recebe o total de notas da pessoa mais a contagem de coleções da pessoa com `id <=` a dela; depois insere em `note_sync_counter`, para cada pessoa ainda sem linha, o maior número dela;
  - `downgrade` apaga índices, colunas e tabelas. **Diga no docstring** que o downgrade perde revisões, cursores e lápides.

- [ ] **Step 5: Rodar e ver passar** (comando do Step 2). Expected: 6 passed.

- [ ] **Step 6: Conferir a head única.**
  Run: `cd apps/api && /c/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -c "from alembic.config import Config; from alembic.script import ScriptDirectory; print(ScriptDirectory.from_config(Config('alembic.ini')).get_heads())" < /dev/null`
  Expected: `['d5e7f9a1b3c6']`

- [ ] **Step 7: Rodar os testes de notas existentes** (nada pode quebrar só com o esquema novo).
  Run: `... -m pytest src/tests/routers/test_notes_router.py src/tests/routers/test_note_templates_router.py src/tests/services/test_note_days.py -q -p no:cacheprovider < /dev/null`
  Expected: tudo passa.

- [ ] **Step 8: Commit**
  ```bash
  git add apps/api/src/db/notes.py apps/api/src/services/notes/sync.py apps/api/src/tests/services/test_note_sync.py apps/api/migrations/versions/d5e7f9a1b3c6_sincronia_caderno.py
  git commit -m "feat(caderno): per-user change counter, revisions and tombstones schema"
  ```

### Task 2: Toda gravação sobe a revisão e o cursor; exclusão definitiva deixa lápide

**Files:**
- Modify: `apps/api/src/db/notes.py` (`NoteRead.revision`, `NoteRead.editor_schema`, `CollectionRead.revision`)
- Modify: `apps/api/src/services/notes/notes.py`
- Test: `apps/api/src/tests/routers/test_notes_router.py` (classe nova `TestSyncBumps`)

**Interfaces:**
- Consumes: `touch_notes`, `touch_collections`, `add_tombstones`, `purge_old_tombstones` (Tarefa 1)
- Produces:
  - `NoteRead.revision: int = 1`, `NoteRead.editor_schema: int = 1`, `CollectionRead.revision: int = 1`, preenchidos em `note_read`, `_collection_read` e `list_collections`
  - cada função abaixo chama `touch_*` **uma vez**, na transação da mudança, logo antes do commit que a grava:
    - `create_note` (`created=True`), `update_note`, `trash_note` (só se mudou), `restore_note` (só se mudou)
    - `get_or_create_tcd` (criação com `created=True`; restauração da lixeira)
    - `create_share`, `revoke_share`, `publish_note` (visibilidade)
    - `rename_tag` (todas as notas reescritas, numa chamada só)
    - `migrate_legacy_for_user` (as notas criadas, `created=True`)
    - `create_collection` (`created=True`), `update_collection`
    - `delete_collection`: troque os dois `update()` em massa por leitura e alteração dos objetos; toque as notas que foram para a raiz e as coleções filhas que mudaram de pai, e grave a lápide da coleção (`TOMBSTONE_KIND_COLLECTION`)
  - `_hard_delete` grava uma lápide (`TOMBSTONE_KIND_NOTE`) por nota apagada, agrupando por pessoa e org, **antes** do `DELETE`; vale para `delete_note_permanently` e `purge_expired_trash`
  - `purge_expired_trash(..., user_id=X)` também chama `purge_old_tombstones(db, user_id=X, now=now)` e faz commit

- [ ] **Step 1: Escrever os testes** em `TestSyncBumps` (use `_create`, `_doc` e um helper novo `async def _seq(e, model, uuid_field, uuid)` que lê `change_seq` direto do banco em `e["db"]`):
  - `test_create_starts_at_revision_1`: `_create(e)["revision"] == 1` e `change_seq > 0`
  - `test_update_trash_restore_bump`: depois de `PUT`, `DELETE` e `POST /restore`, a revisão vai de 1 a 4 e o `change_seq` sobe a cada passo; `DELETE` repetido numa nota já na lixeira não muda nada
  - `test_tcd_create_and_restore_bump`: `POST /tcd` cria com revisão 1; lixeira e de novo `POST /tcd` (que restaura) sobe a revisão e o cursor
  - `test_indirect_changes_bump`: cada ação abaixo sobe a revisão e o `change_seq` das notas atingidas:
    - renomear a tag `#fe` presente em duas notas (as duas sobem; uma terceira sem a tag não muda);
    - criar e revogar um link compartilhado;
    - publicar na comunidade (com o mesmo `patch` do serviço de discussão usado em `test_publish_reuses_discussion_service`);
    - apagar uma coleção com uma nota dentro e uma coleção filha (a nota vai para a raiz e sobe; a filha sobe a revisão e passa a ter o pai da apagada; existe lápide `collection` com o uuid da apagada)
  - `test_collection_create_update_bump`: coleção nova com `revision == 1` na resposta; `PUT` com nome novo → `revision == 2` e `change_seq` maior
  - `test_permanent_delete_and_purge_leave_tombstones`: exclusão definitiva grava lápide `note` com o uuid; nota na lixeira há 31 dias some com `purge_expired_trash(db, user_id=...)` e também deixa lápide
  - `test_seq_strictly_increasing_per_user_across_tables`: uma sequência de criação de nota, coleção, edição, lixeira e exclusão definitiva gera `change_seq` todos diferentes e crescentes na ordem das ações (juntando nota, coleção e lápide)
  - `test_other_user_counter_independent`: a pessoa `e["other"]` cria uma nota e recebe `change_seq == 1`, sem relação com os números da autora

- [ ] **Step 2: Rodar e ver falhar.** Run: `... -m pytest src/tests/routers/test_notes_router.py -k TestSyncBumps -q -p no:cacheprovider < /dev/null`. Expected: FAIL (`revision` ausente e `change_seq` 0).

- [ ] **Step 3: Implementar** a seção Interfaces. Em `get_or_create_tcd`, a criação e o `touch` vão na mesma transação do primeiro commit (o ramo de `IntegrityError` não toca nada).

- [ ] **Step 4: Rodar e ver passar.** O comando do Step 2 e depois os arquivos inteiros: `... -m pytest src/tests/routers/test_notes_router.py src/tests/routers/test_note_templates_router.py src/tests/services -q -p no:cacheprovider < /dev/null`. Expected: tudo passa.

- [ ] **Step 5: Conferir que nenhuma gravação ficou de fora.**
  Run: `cd apps/api && grep -n "db.commit()" src/services/notes/notes.py`
  Expected: cada commit que grava `Note` ou `NoteCollection` tem um `touch_*` antes, na mesma função. Os únicos sem `touch` são os de leitura ou só de anexos e tags órfãs. Registre a lista conferida no ledger.

- [ ] **Step 6: Commit**
  ```bash
  git add apps/api/src/db/notes.py apps/api/src/services/notes/notes.py apps/api/src/tests/routers/test_notes_router.py
  git commit -m "feat(caderno): every note write bumps revision and change_seq; hard deletes leave tombstones"
  ```

### Task 3: Criação idempotente, gravação condicional e esquema do editor

**Files:**
- Modify: `apps/api/src/db/notes.py` (`NoteCreate`, `NoteUpdate`, `TcdRequest`, `CollectionCreate`)
- Modify: `apps/api/src/services/notes/notes.py` (`create_note`, `update_note`, `trash_note`, `delete_note_permanently`, `get_or_create_tcd`, `create_collection`)
- Modify: `apps/api/src/routers/notes.py` (query `base_revision` em `DELETE /{note_uuid}` e `DELETE /{note_uuid}/permanent`; `get_or_create_tcd` recebe `body.note_uuid`)
- Test: `apps/api/src/tests/routers/test_notes_router.py` (classe nova `TestIdempotencyConditions`)

**Interfaces:**
- Consumes: `validate_client_uuid`, `touch_*` (Tarefas 1 e 2)
- Produces:
  - `NoteCreate.note_uuid: Optional[str] = None`, `NoteCreate.editor_schema: Optional[int] = None`
  - `NoteUpdate.base_revision: Optional[int] = None`, `NoteUpdate.editor_schema: Optional[int] = None`
  - `TcdRequest.note_uuid: Optional[str] = None`, `CollectionCreate.collection_uuid: Optional[str] = None`
  - `async conflict_error(db, note: Note) -> HTTPException`: o 409 `revision_conflict` com `current = (await note_read(db, note)).model_dump()`
  - `trash_note(db, current_user, note_uuid, base_revision: Optional[int] = None)` e `delete_note_permanently(..., base_revision: Optional[int] = None)`
  - `get_or_create_tcd(db, current_user, org_id, date_str, note_uuid: Optional[str] = None)`
  - regras:
    - **uuid do cliente na criação** (nota, coleção, Tempo com Deus): valida o formato; se já existe para a mesma pessoa, devolve o registro existente sem mudar nada (mesmo na lixeira, mesmo com corpo diferente); se existe para outra pessoa, 409 com `detail` só `"conflict"`; corrida de duas criações iguais (`IntegrityError`) é tratada relendo o registro
    - **`base_revision`**: a nota é buscada primeiro (`get_owned_note`, então nota alheia continua 404); se `base_revision` veio e é diferente de `note.revision`, levanta `conflict_error` sem gravar nada
    - **`editor_schema`**: menor que 1 → 422; na criação, grava o valor ou `EDITOR_SCHEMA_DEFAULT`; no `PUT` com `content_json`, se o valor veio e é menor que o guardado → 409 `editor_schema_too_old`; se veio, grava; se não veio, mantém

- [ ] **Step 1: Escrever os testes** em `TestIdempotencyConditions`:
  - `test_create_with_client_uuid_and_replay`: `u = f"note_{uuid4()}"`; dois `POST` com `note_uuid: u` (o segundo com outro título) → os dois 200, mesmo `note_uuid`, título do primeiro, uma linha só no banco
  - `test_client_uuid_of_other_user_is_409_without_leak`: a autora cria com `u`; `e["other"]` faz `POST` com o mesmo `u` → 409, e o título da autora não aparece em `res.text`
  - `test_invalid_client_uuid_is_422`: `"note_123"`, `"abc"` e `f"notecol_{uuid4()}"` em `POST /notes` → 422
  - `test_collection_create_idempotent`: `collection_uuid` repetido devolve a mesma coleção; de outra pessoa → 409
  - `test_tcd_with_client_uuid`: `POST /tcd` com `date: "2026-12-08"` e `note_uuid: u1` → `note_uuid == u1`; de novo com `u2` → continua `u1`
  - `test_put_with_stale_base_revision_is_409_with_current`: cria (revisão 1); `PUT` com `base_revision: 1` e título "B" → 200, revisão 2; `PUT` com `base_revision: 1` e título "C" → 409, `detail.code == "revision_conflict"`, `detail.current.revision == 2`, `detail.current.title == "B"`; o banco continua com "B"
  - `test_put_without_base_revision_keeps_last_write_wins`: dois `PUT` sem `base_revision` → os dois 200, vale o último
  - `test_trash_and_permanent_with_stale_base_are_409`: `DELETE /{uuid}?base_revision=<velha>` → 409 e a nota continua fora da lixeira; com a revisão certa → 200; `DELETE /{uuid}/permanent?base_revision=<velha>` → 409 e a nota continua existindo
  - `test_conflict_check_after_ownership`: `e["other"]` faz `PUT` com `base_revision` na nota da autora → 404, não 409
  - `test_editor_schema_rules`: cria com `editor_schema: 2` → leitura dá 2; `PUT` com conteúdo e `editor_schema: 1` → 409 `editor_schema_too_old`; `PUT` com conteúdo sem `editor_schema` → 200 e continua 2; `PUT` com `editor_schema: 3` → 3; criação com `editor_schema: 0` → 422

- [ ] **Step 2: Rodar e ver falhar.** Run: `... -m pytest src/tests/routers/test_notes_router.py -k TestIdempotencyConditions -q -p no:cacheprovider < /dev/null`. Expected: FAIL.

- [ ] **Step 3: Implementar** a seção Interfaces.

- [ ] **Step 4: Rodar e ver passar.** O comando do Step 2 e depois o arquivo inteiro com os de modelos e serviços (comando do Step 4 da Tarefa 2). Expected: tudo passa.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/db/notes.py apps/api/src/services/notes/notes.py apps/api/src/routers/notes.py apps/api/src/tests/routers/test_notes_router.py
  git commit -m "feat(caderno): idempotent creates with client uuids, conditional writes and editor schema"
  ```

### Task 4: Feed `/notes/sync`

**Files:**
- Create: `apps/api/src/services/notes/feed.py`
- Modify: `apps/api/src/db/notes.py` (modelos de resposta do feed)
- Modify: `apps/api/src/routers/notes.py` (rota `GET /sync`, declarada **antes** de `GET /{note_uuid}`)
- Test: `apps/api/src/tests/routers/test_notes_router.py` (classe nova `TestSyncFeed`)

**Interfaces:**
- Consumes: colunas e contador (Tarefa 1); `require_user_id`, `require_member`, `_tags_by_note`, `_collection_uuids`, `_props_out` de `notes.py`
- Produces:
  - `NoteSyncItem(BaseModel)`: `note_uuid`, `org_id`, `title`, `content_json`, `kind`, `tcd_date`, `collection_uuid`, `visibility`, `properties: List[PropertyItem]`, `tags: List[str]`, `day`, `created_day`, `revision`, `editor_schema`, `change_seq`, `created_at`, `updated_at`, `deleted_at`
  - `CollectionSyncItem(BaseModel)`: `collection_uuid`, `name`, `parent_uuid`, `position`, `revision`, `change_seq`, `created_at`, `updated_at`
  - `TombstoneItem(BaseModel)`: `uuid`, `kind`, `change_seq`, `deleted_at`
  - `SyncResponse(BaseModel)`: `notes`, `collections`, `tombstones` (listas), `cursor: int`, `has_more: bool`, `full_resync: bool = False`
  - `async sync_feed(db, current_user, org_id: int, since: int, limit: int) -> SyncResponse`
  - `GET /api/v1/notes/sync?org_id=&since=0&limit=200` → `SyncResponse` (`since >= 0`; `limit` de 1 a 500, fora disso 422)
- Algoritmo de `sync_feed` (a ordem das leituras importa):
  1. `require_user_id`, `require_member`.
  2. Lê **primeiro** o contador da pessoa: `S = last_seq` e `P = purged_through` (0 e 0 sem linha).
  3. Se `since > S`, ou `0 < since < P`: devolve listas vazias, `cursor = 0`, `has_more = false`, `full_resync = true`.
  4. Lê notas, coleções e lápides da pessoa **na org** com `since < change_seq <= S`, cada uma em ordem de `change_seq` com `limit + 1`. Com `since == 0`, não lê lápides.
  5. Junta as três listas por `change_seq`, fica com as `limit` primeiras e marca `has_more` se sobrou alguma.
  6. `cursor` = `change_seq` do último item mantido quando `has_more`; senão, `S`.
  7. Notas na lixeira entram (com `deleted_at`).

- [ ] **Step 1: Escrever os testes** em `TestSyncFeed`:
  - `test_feed_initial_lists_everything_in_order`: duas notas (uma na lixeira) e uma coleção → `since=0` traz as três, `tombstones == []`, `has_more` falso e `cursor` igual ao maior `change_seq`
  - `test_feed_since_returns_only_newer`: com o `cursor` da primeira chamada, edita uma nota → a chamada seguinte traz só essa nota, com `revision == 2`
  - `test_feed_tombstone_after_permanent_delete`: lixeira e exclusão definitiva depois do cursor → a chamada traz a lápide `note` com o uuid e não traz a nota
  - `test_feed_pagination_across_tables`: três notas e duas coleções criadas intercaladas; `limit=2` em laço até `has_more` falso → todos os uuids aparecem uma vez e os `change_seq` vêm crescentes de página em página
  - `test_feed_is_private`: `e["other"]` recebe listas vazias (e o `cursor` dele); `e["outsider"]` (fora da org) recebe 403; visitante e token de API são recusados (mesmos códigos de `test_anon_and_api_token_rejected`)
  - `test_cursor_beyond_last_seq_requests_full_resync`: `since = cursor + 1000` → `full_resync` verdadeiro e listas vazias
  - `test_cursor_before_purged_tombstones_requests_full_resync`: lápide com `deleted_at` de 91 dias atrás apagada por `purge_old_tombstones`; `since=1` → `full_resync` verdadeiro; `since=0` → listagem normal
  - `test_limit_bounds`: `limit=0` e `limit=501` → 422
  - `test_sync_route_not_shadowed`: `GET /api/v1/notes/sync?org_id=1` responde 200 com a forma de `SyncResponse` (e não 404 de nota)

- [ ] **Step 2: Rodar e ver falhar.** Run: `... -m pytest src/tests/routers/test_notes_router.py -k TestSyncFeed -q -p no:cacheprovider < /dev/null`. Expected: FAIL (rota inexistente).

- [ ] **Step 3: Implementar** `feed.py`, os modelos e a rota.

- [ ] **Step 4: Rodar e ver passar.** O comando do Step 2 e depois o arquivo inteiro com os de modelos e serviços. Expected: tudo passa.

- [ ] **Step 5: Commit**
  ```bash
  git add apps/api/src/services/notes/feed.py apps/api/src/db/notes.py apps/api/src/routers/notes.py apps/api/src/tests/routers/test_notes_router.py
  git commit -m "feat(caderno): /notes/sync change feed with tombstones and full resync"
  ```

### Task 5: Site envia `base_revision` e guarda as duas versões no conflito

**Files:**
- Create: `apps/web/lib/caderno/conflito.ts`
- Create: `apps/web/lib/caderno/conflito.test.mjs`
- Modify: `apps/web/lib/caderno/conteudo.ts` (constante `ESQUEMA_EDITOR`)
- Modify: `apps/web/services/caderno/notas.ts`
- Modify: `apps/web/components/Caderno/EditorNota.tsx` (`salvarAgora`, `moverPara`, `restaurar`, prop nova)
- Modify: `apps/web/components/Caderno/Paginas.tsx` (`PaginaNota`, `PaginaTcd`, `tcdNaoSalvo`)
- Modify: `apps/web/locales/pt.json`, `en.json`, `es.json`, `ar.json`

**Interfaces:**
- Consumes: 409 `revision_conflict` com `current`, `revision` e `editor_schema` no `NoteRead`, `note_uuid` na criação (Tarefas 2 e 3)
- Produces:
  - em `conteudo.ts`: `export const ESQUEMA_EDITOR = 1` (comentário: sobe quando o editor ganha um tipo de bloco ou marca que versões antigas não sabem mostrar)
  - em `conflito.ts` (sem React, sem Next):
    - `mesmoConteudo(a: string, b: string): boolean`: compara dois `content_json` em forma canônica (chaves ordenadas); `''` e o documento vazio `{"type":"doc","content":[{"type":"paragraph"}]}` são iguais; JSON inválido cai na comparação de texto
    - `decidirConflito(x: { base: { titulo: string; json: string }; local: { titulo: string; json: string }; servidor: { titulo: string; json: string } }): 'reenviar' | 'servidor' | 'copia'`: `'reenviar'` se título e conteúdo do servidor iguais à base; senão `'servidor'` se título e conteúdo locais iguais à base; senão `'copia'`
    - `carimbo(d: Date): string`: `dd/mm hh:mm` na hora local
    - `tituloCopia(titulo: string, sufixo: string, semTitulo: string): string`: `"<título> (<sufixo>)"`, com `semTitulo` no lugar do título vazio e o título cortado para o total caber em 300
    - `propriedadesDaCopia(props: Propriedade[], uuidOriginal: string, tcdDate: string | null): Propriedade[]`: põe `conflito_de` (troca um existente); com `tcdDate`, põe também `tcd_date_original` e `data` (se não houver `data` nem `date`); as do sistema vêm primeiro e as locais são cortadas para o total caber em 30
    - `novoUuidNota(): string`: `` `note_${crypto.randomUUID()}` ``
  - em `notas.ts`:
    - `Nota` ganha `revision: number` e `editor_schema?: number`
    - `salvarNota` aceita `base_revision?: number` e envia `editor_schema: ESQUEMA_EDITOR` quando há `content_json`
    - `criarNota` aceita `note_uuid?: string` e envia `editor_schema: ESQUEMA_EDITOR`
    - `conflitoDeRevisao(e: unknown): Nota | null`: `e.detail.current` quando `e.status === 409` e `e.detail.code === 'revision_conflict'`
  - em `EditorNota`: prop `aoRecarregar?: () => void`; no `vivo`: `revisao`, `ultimoTitulo`, `copiaUuid`
  - em `Paginas.tsx`: `key` do editor = `` `${uuid}:${revision}` `` e `aoRecarregar={tentar}` nas duas páginas; `tcdNaoSalvo` com `revision: 0`
  - textos novos: `caderno.conflito.sufixo` ("cópia do computador, {{quando}}"), `caderno.conflito.copia_criada` ("Esta nota mudou em outro aparelho. A versão daqui foi guardada como cópia."), `caderno.conflito.abrir_copia` ("Abrir cópia"), `caderno.conflito.atualizada` ("Esta nota foi atualizada em outro aparelho.")

- [ ] **Step 1: Escrever os testes** em `conflito.test.mjs`:
  - `mesmoConteudo trata vazio e doc vazio como iguais`
  - `mesmoConteudo ignora a ordem das chaves`: `'{"a":1,"b":2}'` e `'{"b":2,"a":1}'` → `true`
  - `mesmoConteudo vê texto diferente`: `false`
  - `decidirConflito: servidor mudou só metadados → reenviar`
  - `decidirConflito: aqui mudaram só propriedades → servidor`
  - `decidirConflito: texto mudou nos dois lados → copia`
  - `decidirConflito: título mudou nos dois lados → copia`
  - `carimbo`: `carimbo(new Date(2026, 11, 14, 9, 5)) === '14/12 09:05'`
  - `tituloCopia simples`: `tituloCopia('Culto', 'cópia do computador, 14/12 09:05', 'Sem título') === 'Culto (cópia do computador, 14/12 09:05)'`
  - `tituloCopia sem título`: título `''` → `'Sem título (cópia do computador, 14/12 09:05)'`
  - `tituloCopia cabe em 300`: com título de 300 `x` → tamanho ≤ 300 e termina com `')'`
  - `propriedadesDaCopia troca conflito_de`: com um `conflito_de` antigo → fica um só, com o uuid novo
  - `propriedadesDaCopia de TCD`: `tcdDate = '2026-12-10'` → tem `tcd_date_original: '2026-12-10'` e `data: '2026-12-10'`; se já houver `data`, ela é mantida
  - `propriedadesDaCopia cabe em 30`: 30 propriedades locais → resultado com 30, contendo `conflito_de`
  - `novoUuidNota tem o formato aceito pela API`: casa com `/^note_[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/`

- [ ] **Step 2: Rodar e ver falhar.** Run: `cd apps/web && node --import ./lib/caderno/testes/registrar.mjs --test lib/caderno/conflito.test.mjs`. Expected: FAIL (módulo inexistente).

- [ ] **Step 3: Implementar `conflito.ts`, `ESQUEMA_EDITOR` e as mudanças de `notas.ts`.**

- [ ] **Step 4: Rodar e ver passar** (comando do Step 2).

- [ ] **Step 5: Ligar o editor e as páginas.** Em `EditorNota`:
  - `vivo.revisao` começa em `notaInicial.revision ?? 0` e `vivo.ultimoTitulo` em `notaInicial.title`; são atualizados pela resposta de todo salvamento bem-sucedido, de `moverPara`, de `restaurar` e da criação em `garantirUuid`;
  - `salvarAgora` envia `base_revision: v.revisao` quando `v.revisao > 0`;
  - no `catch`, se `conflitoDeRevisao(e)` devolver a versão do servidor, resolve com `decidirConflito` (base = `v.ultimoTitulo`/`v.ultimoJson`; local = título e JSON que acabaram de ser enviados; servidor = `current`):
    - `'reenviar'`: `v.revisao = current.revision`, `v.pendente = true` e salva de novo na hora;
    - `'servidor'`: se as propriedades mudaram aqui, `salvarNota` só com `properties` e `base_revision: current.revision`; depois `toast(t('caderno.conflito.atualizada'))`, `v.pendente = false` e `aoRecarregar()`;
    - `'copia'`: `v.copiaUuid ??= novoUuidNota()`; `criarNota` com `note_uuid: v.copiaUuid`, `kind: 'note'`, título `tituloCopia(título local, t('caderno.conflito.sufixo', { quando: carimbo(new Date()) }), t('caderno.sem_titulo'))`, o JSON local, `collection_uuid: current.collection_uuid` e `propriedadesDaCopia(props locais, uuid, nota.kind === 'tcd' ? nota.tcd_date : null)`; depois um toast com `caderno.conflito.copia_criada` e o botão `caderno.conflito.abrir_copia` (leva a `hrefCaderno(c.orgslug, '/' + idDaNota(copia.note_uuid))`), `v.pendente = false`, `v.copiaUuid = null` e `aoRecarregar()`;
    - se a criação da cópia falhar, mantém `v.pendente = true` e o status de erro: a próxima tentativa recebe o 409 de novo e repete a cópia com o **mesmo** `copiaUuid` (criação idempotente).
  - Confira se `caderno.sem_titulo` já existe nos locales; se não existir, crie nos 4 idiomas.

- [ ] **Step 6: Verificação completa da web.**
  Run: `cd apps/web && node --import ./lib/caderno/testes/registrar.mjs --test lib/caderno/*.test.mjs`, o comando de tipos e o de lint em `lib/caderno/conflito.ts lib/caderno/conteudo.ts services/caderno/notas.ts components/Caderno/EditorNota.tsx components/Caderno/Paginas.tsx`.
  Expected: todos os testes passam; nenhum erro novo de tipo nem de lint; as chaves novas existem nos 4 locales (`node -e` lendo os JSON).

- [ ] **Step 7: Verificação completa da API.**
  Run: `cd apps/api && ... -m pytest src/tests/routers/test_notes_router.py src/tests/routers/test_note_templates_router.py src/tests/services -q -p no:cacheprovider < /dev/null`
  Expected: tudo passa.

- [ ] **Step 8: Commit**
  ```bash
  git add apps/web/lib/caderno/conflito.ts apps/web/lib/caderno/conflito.test.mjs apps/web/lib/caderno/conteudo.ts apps/web/services/caderno/notas.ts apps/web/components/Caderno/EditorNota.tsx apps/web/components/Caderno/Paginas.tsx apps/web/locales/pt.json apps/web/locales/en.json apps/web/locales/es.json apps/web/locales/ar.json
  git commit -m "feat(caderno): site sends base_revision and keeps both versions on conflict"
  ```

**Depois do plano (fora das tarefas):**
- Suíte completa da API comparada com as 25 falhas que já existem (`f-final.txt` no scratchpad), sem falha nova.
- Teste manual depois do Redeploy, feito pelo dono, com duas abas: editar a mesma nota nas duas → a segunda a salvar gera a cópia e o aviso, e nada se perde.
- Publicar só com autorização do dono, com backup do banco antes (migração `d5e7f9a1b3c6`).
