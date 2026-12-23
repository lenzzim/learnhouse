# Posts programados e avisos (N58, Parte 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Qualquer pessoa programa um post para sair num horário; líder publica aviso (fixado + sininho para todos os membros do espaço), agora ou programado.

**Architecture:** Tabela própria `scheduled_post` guarda o post até a hora; um laço asyncio na API (molde do `batepapos_scheduler`) publica pelo mesmo `create_discussion`/`pin_discussion` das telas, revalidando tudo. Publicação imediata (aviso agora, e depois a MCP) passa pela mesma tabela e pelo mesmo publicador, então limites, rastreio e regras ficam num lugar só.

**Tech Stack:** FastAPI + SQLModel + Alembic (apps/api), Next.js 16 + React Query + i18next (apps/web), pytest, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-21-mcp-e-posts-programados-design.md` (§6 é esta parte; §9 decisões da IA; §10 itens do builder).

## Global Constraints

- Horário digitado e mostrado em **America/Sao_Paulo**; guardado em UTC (ISO 8601 com `Z`). Mínimo **5 minutos** à frente; máximo **90 dias**.
- Status: `pendente` | `publicando` | `publicado` | `cancelado` | `falhou`. Origem (`source`): `texto` | `nota`. `created_via`: `app` | `mcp`.
- Só o autor vê os próprios programados. Editar/cancelar só em `pendente`; não consome o limite de edições.
- Na publicação, revalidar tudo como se a pessoa publicasse agora (membro, leitura do espaço, `ensure_can_post`, moderação; aviso: ainda admin/mantenedor do espaço). Falha → `falhou` + notificação `programado_falhou` ao autor, sem dados de terceiros.
- Aviso: só admin ou mantenedor do espaço (mesma checagem de `pin_discussion`). Ao sair: cria, fixa, notifica (`kind="aviso"`). Destinatários = quem lê o espaço, menos o autor, menos `relation_ids` do autor (bloqueio nos dois sentidos). Menores recebem.
- Limite: **3 avisos por espaço por dia civil de Brasília**, contando pelo dia em que **saem** (app + MCP).
- Agendador: tique **30 s**, atraso inicial 45 s, liga só com `DISCIPULEI_POSTS_PROGRAMADOS=1`, transição `pendente → publicando` por UPDATE condicional, publica atrasados assim que voltar, em ordem de `publish_at`.
- Só posts públicos são programáveis (visibilidade `private` do Caderno não).
- Schema só por migration; migration idempotente (inspeciona antes de criar), com downgrade. `down_revision` = a cabeça atual do Alembic na branch no momento da execução (hoje `e7f9a1c3b5d4`; se o PR #4 já estiver em `discipulei` e a branch for rebaseada, `f9a1c3e5b7d6`). Nunca dois heads.
- Sem dependência nova nesta parte. Nunca ler `.env*`. Repositório público: sem nomes reais, IPs, domínios internos ou IDs reais.
- i18n pt, en, es para todo texto novo da web; celular primeiro.
- Testes API: de `apps/api`, `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <UM arquivo> -q` (um arquivo por comando). Web: junction temporária de `node_modules` (ver Task 5) e `node --test` sem imports sem extensão.

## Review Focus

1. Post programado nunca aparece para outra pessoa antes de sair (lista do espaço, feed, busca, perfil, contagens) — garantido por estar em tabela própria; teste em Task 3 confere que o espaço não lista nada antes da publicação.
2. Dois tiques/réplicas ao mesmo tempo não publicam o mesmo programado duas vezes — teste de corrida na Task 4.
3. Autor que perdeu a permissão entre agendar e sair (saiu da org, foi suspenso, deixou de ser mantenedor no caso de aviso, espaço passou a exigir grupo) → `falhou` com notificação, nada publicado — testes na Task 3.
4. Horário perto da virada do dia em Brasília conta o aviso no dia certo (ex.: 23:59 BRT = 02:59 UTC do dia seguinte) — teste na Task 2.
5. Aviso não notifica quem bloqueou o autor nem quem o autor bloqueou, nem quem não lê o espaço restrito — teste na Task 3.

---

### Task 1: Modelo e migration

**Files:**
- Create: `apps/api/src/db/communities/programados.py`
- Modify: `apps/api/src/db/communities/social.py` (constantes de notificação; coluna `scheduled_post_id` em `CommunityNotification`; campos em `NotificationRead`)
- Create: `apps/api/migrations/versions/b2d4f6a8c0e1_posts_programados.py`
- Test: `apps/api/src/tests/services/test_posts_programados.py` (novo), `apps/api/src/tests/routers/test_programados_migration_b2d4f6a8c0e1.py` (novo; molde de `test_notes_migration_cc3d4e5f6a7b.py`)

**Interfaces:**
- Produces (`db/communities/programados.py`):
  - Constantes: `STATUS_PENDENTE="pendente"`, `STATUS_PUBLICANDO="publicando"`, `STATUS_PUBLICADO="publicado"`, `STATUS_CANCELADO="cancelado"`, `STATUS_FALHOU="falhou"`; `SOURCE_TEXTO="texto"`, `SOURCE_NOTA="nota"`; `VIA_APP="app"`, `VIA_MCP="mcp"`; `MIN_ANTECEDENCIA=timedelta(minutes=5)`, `MAX_ANTECEDENCIA=timedelta(days=90)`, `AVISOS_POR_ESPACO_DIA=3`, `FUSO="America/Sao_Paulo"`.
  - `class ScheduledPost(SQLModel, table=True)`, `__tablename__="scheduled_post"`, colunas do spec §6.1: `id`, `scheduled_uuid` (único), `org_id`, `author_id`, `community_id` (FK `community.id` ondelete CASCADE), `publish_at` (String(40), UTC ISO), `title`, `content` (Text, JSON Tiptap), `label`, `source`, `note_id` (FK nullable, ondelete SET NULL), `is_aviso` (bool), `status` (String(20)), `discussion_id` (FK nullable, SET NULL), `failure_reason` (String(200) nullable), `created_via` (String(10)), `connection_id` (Integer nullable, sem FK nesta parte), `created_at`, `updated_at`. Índice `(status, publish_at)`; índice `(author_id, org_id, status)`.
  - Schemas: `ScheduledPostCreate(title: str, content: str, label: str, publish_at_local: Optional[str], is_aviso: bool = False)` — `publish_at_local` formato `AAAA-MM-DDTHH:MM` em Brasília; `None` = publicar agora. `ScheduledPostUpdate(title: Optional[str], content: Optional[str], label: Optional[str], publish_at_local: Optional[str])`. `ScheduledPostRead(scheduled_uuid, community_uuid, community_name, title, label, publish_at: str (UTC), publish_at_local: str, status, is_aviso, source, discussion_uuid: Optional[str], failure_reason: Optional[str], created_via)`.
- Produces (`db/communities/social.py`): `NOTIFICATION_AVISO="aviso"`, `NOTIFICATION_PROGRAMADO_FALHOU="programado_falhou"`; `CommunityNotification.scheduled_post_id: Optional[int]` (FK `scheduled_post.id`, ondelete CASCADE); `NotificationRead.scheduled_uuid: Optional[str] = None`, `NotificationRead.scheduled_title: Optional[str] = None`.

- [ ] **Step 1: Testes que falham**
  - `test_scheduled_post_roundtrip`: cria `ScheduledPost` com os campos mínimos e lê de volta; `status == "pendente"` por padrão.
  - Migration: `test_upgrade_cria_tabela_e_coluna` (tabela `scheduled_post` e coluna `community_notification.scheduled_post_id` existem após upgrade; rodar upgrade duas vezes não falha) e `test_downgrade_remove` (downgrade remove ambas).
- [ ] **Step 2:** Rodar; esperado FAIL (ImportError / tabela ausente).
- [ ] **Step 3:** Implementar modelo, constantes, schemas e migration `b2d4f6a8c0e1` (idempotente; `down_revision` conforme Global Constraints).
- [ ] **Step 4:** Rodar os dois arquivos (um por comando) + `test_comunidade_social.py`; esperado PASS.
- [ ] **Step 5:** Commit `feat(programados): modelo e migration de posts programados`.

### Task 2: Serviço de agendamento e rotas

**Files:**
- Create: `apps/api/src/services/communities/programados.py`
- Create: `apps/api/src/routers/communities/programados.py`; registrar em `apps/api/src/router.py` no mesmo prefixo das rotas de comunidades.
- Test: `apps/api/src/tests/services/test_posts_programados.py`

**Interfaces:**
- Consumes: Task 1.
- Produces (`services/communities/programados.py`):
  - `def local_para_utc(publish_at_local: str) -> datetime` e `def utc_para_local(publish_at_utc: str) -> str` (fuso `FUSO`; entrada inválida → `HTTPException(422)`).
  - `def dia_brasilia(publish_at_utc: str) -> date`.
  - `async def eh_lider_do_espaco(db, user_id: int, community: Community) -> bool` — mesma regra de `pin_discussion` (admin da org ou mantenedor do espaço); extrair a checagem de `pin_discussion` para cá ou reutilizá-la sem duplicar.
  - `async def avisos_no_dia(db, community_id: int, dia: date, excluir_id: Optional[int] = None) -> int` — conta `is_aviso` com status `pendente|publicando|publicado` cujo `dia_brasilia(publish_at)` é `dia`.
  - `async def agendar_post(request, db, current_user, community_uuid: str, data: ScheduledPostCreate, *, created_via: str = VIA_APP, connection_id: Optional[int] = None, note_uuid: Optional[str] = None, imediato: bool = False) -> ScheduledPostRead` — valida leitura do espaço + `ensure_can_post` agora; aviso exige `eh_lider_do_espaco` (403) e `avisos_no_dia < 3` (429, `detail="Limite de 3 avisos por dia neste espaço"`); `imediato=True` grava com `publish_at=agora` e chama `publicar_programado` (Task 3) na mesma requisição; sem `imediato`, exige `publish_at_local` dentro da janela (422 fora); `note_uuid` → `source=nota`, `note_id` da nota da própria pessoa (404 se não for dela ou estiver na lixeira), `title`/`content` podem vir vazios.
  - `async def listar_meus_programados(db, current_user, org_id: int, incluir_encerrados: bool = False) -> List[ScheduledPostRead]` — só do autor; padrão `pendente|publicando|falhou`, ordem `publish_at`.
  - `async def editar_programado(db, current_user, scheduled_uuid: str, data: ScheduledPostUpdate) -> ScheduledPostRead` — só autor (404 para os demais), só `pendente` (409); `content` num `source=nota` troca para `source=texto` (spec §9.11); novo horário revalida janela e limite de aviso.
  - `async def cancelar_programado(db, current_user, scheduled_uuid: str) -> ScheduledPostRead` — só autor, só `pendente` (409).
- Produces (rotas, todas autenticadas):
  - `POST /communities/{community_uuid}/scheduled` (body `ScheduledPostCreate`; sem `publish_at_local` → `imediato=True`) → `ScheduledPostRead`
  - `GET /communities/scheduled/mine?org_id=&incluir_encerrados=` → `List[ScheduledPostRead]`
  - `PUT /communities/scheduled/{scheduled_uuid}` → `ScheduledPostRead`
  - `POST /communities/scheduled/{scheduled_uuid}/cancel` → `ScheduledPostRead`
  - Declarar `/communities/scheduled/...` antes de qualquer rota `/communities/{community_uuid}` que capture o segmento.

- [ ] **Step 1: Testes que falham** (usar fixtures `mundo`, `sem_efeitos_externos` e o padrão de `apps/api/src/tests/services/test_comunidade_social.py`; congelar "agora" injetando o relógio — adicionar parâmetro `agora: Optional[datetime] = None` às funções que leem o tempo):
  - `test_agendar_grava_utc_e_devolve_local`: `publish_at_local="2026-12-22T07:00"` → `publish_at == "2026-12-22T10:00:00Z"` e `publish_at_local == "2026-12-22T07:00"`.
  - `test_janela_minima_e_maxima`: 4 min à frente → 422; 90 dias + 1 min → 422; 5 min e 90 dias → ok.
  - `test_so_autor_ve_edita_e_cancela`: outra pessoa recebe lista vazia e 404 em editar/cancelar.
  - `test_editar_ou_cancelar_fora_de_pendente_da_409`.
  - `test_editar_conteudo_de_nota_vira_texto`.
  - `test_aviso_exige_lider`: membro comum → 403; mantenedor → ok.
  - `test_limite_de_3_avisos_por_dia_brasilia`: 3 avisos para `2026-12-22T23:59` (BRT) ok, 4º no mesmo dia → 429; um para `2026-12-23T00:01` ok (dia seguinte), mesmo sendo o mesmo dia em UTC.
  - `test_nao_membro_ou_sem_permissao_de_publicar_nao_agenda` (espaço `post_policy="group"` sem o grupo → 403).
- [ ] **Step 2:** Rodar; esperado FAIL.
- [ ] **Step 3:** Implementar serviço e rotas (sem o publicador: `imediato=True` pode lançar `NotImplementedError` até a Task 3 — o teste de imediato fica na Task 3).
- [ ] **Step 4:** Rodar `test_posts_programados.py`, `test_comunidade_social.py`, `test_comunidade_v5.py` (um por comando); esperado PASS.
- [ ] **Step 5:** Commit `feat(programados): agendar, listar, editar e cancelar posts`.

### Task 3: Publicador e aviso

**Files:**
- Create: `apps/api/src/services/communities/publicador.py`
- Modify: `apps/api/src/services/communities/programados.py` (ligar `imediato`), `apps/api/src/services/communities/social.py` (`list_notifications` preenche `discussion_uuid`/`community_uuid` para `aviso` e `scheduled_uuid`/`scheduled_title` para `programado_falhou`)
- Test: `apps/api/src/tests/services/test_posts_programados.py`

**Interfaces:**
- Consumes: Tasks 1–2; `create_discussion`, `pin_discussion` (discussions.py), `publish_note` (notes.py) ou a parte dele que copia anexos, `relation_ids` (bloqueios.py), regras de leitura de `readable_communities_clause` / `community_read_clause_for_user` (security/rbac/resource_access.py).
- Produces (`services/communities/publicador.py`):
  - `def request_de_sistema() -> Request` — `starlette.requests.Request` mínimo (tipo http, sem cabeçalhos) aceito por `create_discussion`; se algum caminho de `create_discussion` exigir algo do request, ajustar aqui e documentar no docstring.
  - `async def publicar_programado(db, sp: ScheduledPost, *, request: Optional[Request] = None) -> ScheduledPost` — carrega o autor como `PublicUser`; revalida (Global Constraints); `source=nota` lê a nota agora e publica pelo caminho de `publish_note` (copia imagens; nota na lixeira → falha); `source=texto` → `create_discussion(..., visibility="public")`; aviso → `pin_discussion(..., True)` + `notificar_aviso`; sucesso → `status=publicado`, `discussion_id`; qualquer `HTTPException` → `status=falhou`, `failure_reason` curto (mapa fixo: "sem permissão para publicar neste espaço", "nota não encontrada", "você não é mais líder deste espaço", "conteúdo recusado pela moderação"), notificação `programado_falhou` ao autor. Nunca levanta para o agendador.
  - `async def destinatarios_do_aviso(db, community: Community, autor_id: int) -> List[int]` — espaço com `UserGroupResource` → membros desses grupos; espaço ligado a curso → quem a regra de leitura deixa ler; senão membros da org; menos autor; menos `relation_ids(autor)`.
  - `async def notificar_aviso(db, discussion, community, autor_id: int) -> int` — inserção em lote de `CommunityNotification(kind="aviso", actor_id=autor_id, discussion_id=...)`; devolve quantos.

- [ ] **Step 1: Testes que falham**
  - `test_publica_no_horario_e_so_entao_aparece_no_espaco`: antes de `publicar_programado` a listagem do espaço (`get_discussions_by_community`) não tem o post; depois tem, com autor certo e `status=publicado`.
  - `test_aviso_imediato_fixa_e_notifica_membros`: via `agendar_post(..., imediato=True, is_aviso=True)` → post `is_pinned`, uma notificação `aviso` por membro, nenhuma para o autor.
  - `test_aviso_respeita_bloqueio_e_espaco_restrito`: quem bloqueou/foi bloqueado pelo autor não recebe; em espaço com grupo, quem não está no grupo não recebe; menor membro recebe.
  - `test_falha_se_perdeu_permissao`: parametrizado — autor removido da org; espaço passou a `post_policy="group"`; aviso cujo autor deixou de ser mantenedor → `status=falhou`, nada publicado, 1 notificação `programado_falhou` para o autor, `failure_reason` do mapa.
  - `test_nota_programada_usa_conteudo_atual_e_copia_imagens`: nota editada depois do agendamento sai com o texto novo; nota na lixeira → `falhou`.
  - `test_notificacoes_listam_aviso_e_falha` (via `list_notifications`): `aviso` traz `discussion_uuid` e `community_uuid`; `programado_falhou` traz `scheduled_uuid` e `scheduled_title`.
- [ ] **Step 2:** Rodar; esperado FAIL.
- [ ] **Step 3:** Implementar `publicador.py`; ligar `imediato` em `agendar_post`; ajustar `list_notifications`.
- [ ] **Step 4:** Rodar `test_posts_programados.py`, `test_comunidade_social.py`, `test_comunidade_v5.py`, `test_moderacao_denuncia_bloqueio.py` (este leva ~5 min; sozinho); esperado PASS.
- [ ] **Step 5:** Commit `feat(programados): publicador, aviso fixado e notificações`.

### Task 4: Agendador

**Files:**
- Create: `apps/api/src/services/communities/programados_scheduler.py`
- Modify: `apps/api/src/core/events/events.py` (iniciar junto do `batepapos_scheduler`; parar no shutdown como ele)
- Test: `apps/api/src/tests/services/test_posts_programados.py`

**Interfaces:**
- Consumes: `publicar_programado` (Task 3).
- Produces: `TICK_SECONDS=30`, `STARTUP_DELAY_SECONDS=45`, `def posts_programados_ligado() -> bool` (env `DISCIPULEI_POSTS_PROGRAMADOS == "1"`), `async def run_tick(agora: Optional[datetime] = None) -> int` (quantos publicou), `start_scheduler()`, `async stop_scheduler()`.
- Algoritmo do tique: seleciona ids `pendente` com `publish_at <= agora` em ordem de `publish_at` (lote de até 50); para cada um, `UPDATE scheduled_post SET status='publicando', updated_at=... WHERE id=:id AND status='pendente'`; só segue se `rowcount == 1`; chama `publicar_programado` numa sessão própria; um programado preso em `publicando` há mais de 10 minutos volta a `pendente` no início do tique (queda no meio da publicação).

- [ ] **Step 1: Testes que falham**
  - `test_tick_publica_vencidos_em_ordem_e_ignora_futuros`.
  - `test_dois_ticks_concorrentes_publicam_uma_vez`: dois `run_tick` com `asyncio.gather` → exatamente 1 discussion criada.
  - `test_atrasado_publica_ao_voltar`: `publish_at` 3 horas no passado → publicado no próximo tique.
  - `test_publicando_preso_volta_para_pendente`.
  - `test_desligado_sem_env`: `start_scheduler()` sem a env não cria tarefa.
- [ ] **Step 2:** Rodar; esperado FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** Rodar `test_posts_programados.py`; esperado PASS.
- [ ] **Step 5:** Commit `feat(programados): agendador em processo`.

### Task 5: Web — serviço, regras puras e composer

**Files:**
- Create: `apps/web/lib/discipulei/programados.ts` (sem imports), `apps/web/tests/programados.test.mjs`, `apps/web/services/communities/programados.ts`
- Modify: `apps/web/components/Objects/Modals/Communities/CreateDiscussionModal.tsx`, `apps/web/locales/{pt,en,es}.json`

**Interfaces:**
- Consumes: rotas da Task 2.
- Produces:
  - `lib/discipulei/programados.ts`: `type StatusProgramado = 'pendente'|'publicando'|'publicado'|'cancelado'|'falhou'`; `function validarHorario(local: string, agora: Date): 'cedo'|'longe'|'invalido'|null` (5 min / 90 dias, interpretando `local` como Brasília UTC−3 — Brasil sem horário de verão desde 2019); `function chaveDoStatus(s: string): string` (`programados.status.<s>`, desconhecido → `programados.status.outro`).
  - `services/communities/programados.ts`: `agendarPost(communityUuid, body, token)`, `listarMeusProgramados(orgId, token, incluirEncerrados?)`, `editarProgramado(uuid, body, token)`, `cancelarProgramado(uuid, token)`; tipo `Programado` espelhando `ScheduledPostRead`.
- Composer: opção "Programar" (desligada por padrão) com `input type="datetime-local"`; erro de `validarHorario` inline; só para visibilidade pública (com `private` a opção some). Caixa "Publicar como aviso (fixa e notifica todos os membros)" só quando a pessoa pode fixar posts no espaço — mesma condição que hoje mostra "Fixar" em `DiscussionCard.tsx`. Com aviso sem programar → `agendarPost` sem `publish_at_local` (publica agora). Sucesso programado: toast "Programado para {data} às {hora}" e fecha; invalida `['programados']`.
  - i18n: chaves `programados.*` (opção, campo, erros `cedo|longe|invalido`, toast, status) e `aviso.*` (rótulo da caixa, limite) em pt, en, es.

- [ ] **Step 1: Teste que falha** (`tests/programados.test.mjs`): `validarHorario` com 4 min → `'cedo'`, 5 min → `null`, 90 d + 1 min → `'longe'`, `'abc'` → `'invalido'`; `chaveDoStatus('xyz') === 'programados.status.outro'`; todas as chaves usadas existem em pt, en e es.
- [ ] **Step 2:** Junction temporária `cmd //c "mklink /J C:\dev\learnhouse-mcp\apps\web\node_modules C:\dev\learnhouse-offline\apps\web\node_modules"`; `node --test tests/programados.test.mjs`; esperado FAIL.
- [ ] **Step 3:** Implementar lib, serviço, composer e i18n.
- [ ] **Step 4:** `node --test tests/programados.test.mjs` PASS; `npx tsc --noEmit -p .` sem erros novos nos arquivos tocados.
- [ ] **Step 5:** Commit `feat(programados): programar e publicar aviso pelo composer`. Remover a junction e `apps/web/AGENTS.md`/`CLAUDE.md` gerados.

### Task 6: Web — lista "Programados" e sininho

**Files:**
- Create: `apps/web/app/orgs/[orgslug]/(withmenu)/programados/page.tsx`, `apps/web/components/Discipulei/Programados/Programados.tsx`
- Modify: `apps/web/components/Discipulei/Social/Notificacoes.tsx`, entrada de menu onde ficam "Salvos"/"Notificações" (mesmo padrão), `apps/web/locales/{pt,en,es}.json`

**Interfaces:**
- Consumes: Task 5 (`services/communities/programados.ts`, `chaveDoStatus`).
- Lista: query `['programados', orgId]`; cada item: título, espaço, "{data} às {hora}" (local), selo de aviso, status; ações Editar (título, texto simples, horário — mesmo `validarHorario`) e Cancelar (confirmação) só em `pendente`; `falhou` mostra `failure_reason`; alternância "Mostrar encerrados". Vazio: texto explicando como programar.
- Dentro de cada espaço, link "Meus programados" (para quem tem programados naquele espaço) levando à lista filtrada (`?espaco=`).
- Sininho: `kind === 'aviso'` → "Novo aviso em {espaço}" (link para o post); `kind === 'programado_falhou'` → "Seu post programado “{título}” não foi publicado" (link para `/programados`).

- [ ] **Step 1: Teste que falha**: ampliar `tests/programados.test.mjs` para conferir as chaves novas (`programados.lista.*`, `notificacao.aviso`, `notificacao.programado_falhou`) em pt, en, es.
- [ ] **Step 2:** Rodar; esperado FAIL.
- [ ] **Step 3:** Implementar página, componente, sininho, menu e i18n.
- [ ] **Step 4:** `node --test tests/programados.test.mjs` PASS; `tsc` sem erros novos. Smoke no navegador headless com API falsa (método das etapas anteriores: Chrome DevTools, cookies `LH_access`/`LH_refresh`/`LH_session` falsos): composer programa → lista mostra pendente → cancelar → sininho com aviso; 0 erros de console.
- [ ] **Step 5:** Commit `feat(programados): lista de programados e avisos no sininho`. Remover junction e arquivos gerados.

### Task 7: Documentação

**Files:**
- Modify: `docs/superpowers/specs/2026-12-21-mcp-e-posts-programados-design.md` (uma linha no fim: "Parte 1 implementada em {data} na branch mcp-posts-programados; aguardando backup e deploy; ligar `DISCIPULEI_POSTS_PROGRAMADOS=1` no Coolify.")

- [ ] **Step 1:** Rodar uma última vez `test_posts_programados.py`, `test_comunidade_social.py`, `test_comunidade_v5.py` e o teste da migration (um por comando); esperado PASS.
- [ ] **Step 2:** Commit `docs(programados): parte 1 implementada`.
