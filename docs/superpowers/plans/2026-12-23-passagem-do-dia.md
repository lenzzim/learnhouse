# Passagem do dia Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um trecho bíblico completo por dia, de uma lista fixa versionada. O post é publicado sozinho às 00:01 de Brasília no espaço da igreja, e a tela Hoje mostra um cartão com o texto na versão da pessoa, a pergunta, "Anotar" e "Conversar".

**Architecture:** A lista JSON vive na API (`services/passagem/`). Um laço `asyncio` no molde de `programados_scheduler.py` cria o post do dia com `create_discussion` e registra a publicação em `daily_passage_post`, única por org e dia. `GET /api/v1/passagem/hoje` alimenta o cartão. O web busca o texto pelo mesmo caminho do `PopoverVersiculo`, e "Anotar" abre o Tempo com Deus com a citação.

**Tech Stack:** FastAPI, SQLModel, Alembic, pytest (SQLite em memória); Next.js 16, React 19, react-query, react-i18next, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-23-passagem-do-dia-design.md`

## Global Constraints

- Nenhuma dependência nova. Schema só por migration Alembic: `down_revision = 'c3e5a7b9d1f2'`, e `test_single_alembic_head` (`apps/api/src/tests/services/test_legal_modelos.py:36`) passa a esperar a nova revisão.
- Sessão de IA não toca dado real nem produção; não ler `.env*`; nada de nome de pessoa, IP, IDs ou links de grupos no repositório.
- Desligado por padrão: o agendador só roda com `DISCIPULEI_PASSAGEM_DIA=1`. Sem `passagem_community_id` e `passagem_author_id` na org, nada é publicado.
- O "dia" é sempre o de `America/Sao_Paulo`. O post sai a partir das **00:01** desse fuso.
- O post não guarda texto bíblico: título = referência formatada em pt; corpo = pergunta + link "Ler a passagem".
- A lista e as perguntas são `PROPOSTA — o dono revisa e decide`. O arquivo entra com `"inicio": null`, e com `inicio` nulo nada é publicado.
- Antiobjetivos: nada de sequência, medalha, curtida, avatar ou nome no cartão; nada de versículo solto.
- Toda chave i18n nova em `apps/web/locales/{pt,en,es,ar}.json`. `ar` é RTL: usar `ms/me/ps/pe/start/end`, nunca `ml/mr/left/right`.
- Cores só pelos tokens de `styles/discipulei-dark.css` e pelas classes de `components/Discipulei/Navegacao/estilos.ts` (`FOCO`, `BOTAO_PRIMARIO`, `BOTAO_SECUNDARIO`, `SERIF`, `PAINEL`). Alvos de toque ≥ 44px; raio 16px no cartão; pílula nos botões.
- Admin (`components/Dashboard/*`) continua com `<select>` nativo.
- Testes API, de `apps/api`: `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <ids> -q -p no:cacheprovider`. Testes web, de `apps/web`: `node --test tests/<arquivo>.test.mjs`.
- Typecheck:
  - criar a junção a partir da raiz: `cmd //c "mklink /J apps\web\node_modules C:\dev\learnhouse-offline\apps\web\node_modules"`;
  - rodar em `apps/web`: `node node_modules/typescript/bin/tsc --noEmit -p .` (não usar `npx`);
  - remover a junção só com `cmd //c rmdir apps\web\node_modules`.
  - Base de comparação: 20 erros TS2307 de assets ausentes. `bun test tests` tem 1–2 falhas pré-existentes ("ar.json covers every en.json key" e um timeout em "rota antiga DELETE users").
- Verificação visual:
  - página descartável `app/examples/<nome>/page.tsx`, com `next dev --webpack -p 3077`;
  - capturas 390×844 e 1280×800, temas escuro e claro;
  - antes do commit, mover para o scratchpad a página de teste e os `AGENTS.md`/`CLAUDE.md` gerados.
- Commits com o trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Sem push.

## Review Focus

- **Virada da meia-noite com o servidor em UTC:** às 02:59Z (23:59 em Brasília) nada sai para o dia seguinte; às 03:01Z sai o post da data de Brasília certa. Teste na Task 3.
- **Duas réplicas no mesmo tique:** um post só por org e dia, sem exceção vazando do laço. Teste na Task 3.
- **Autor sem aceite dos termos atuais ou fora da org:** nada é publicado, a linha fica `falhou` com o motivo, o laço segue para a próxima org e o cartão não aparece. Testes nas Tasks 3 e 4.
- **Post do dia escondido pela moderação ou apagado:** o cartão some (204), em vez de levar a um post inexistente. Teste na Task 4.
- **Antes de `inicio`, depois do último item, ou `inicio` nulo:** nada é publicado e não há erro. Teste na Task 1.

---

### Task 1: lista da passagem (carregar, validar, item do dia)

**Files:**
- Create: `apps/api/src/services/passagem/__init__.py`, `apps/api/src/services/passagem/lista.py`, `apps/api/src/services/passagem/lista.json`
- Test: `apps/api/src/tests/services/test_passagem_lista.py`

**Interfaces:**
- Consumes: `ler_codigo(codigo: str) -> Optional[Referencia]` e `Referencia.formatar()` de `src/services/biblia/referencias.py`.
- Produces:
  - `@dataclass(frozen=True) class ItemPassagem: ref: str; pergunta: str`
  - `@dataclass(frozen=True) class ListaPassagem: versao: int; inicio: Optional[date]; itens: tuple[ItemPassagem, ...]`
  - `class ListaInvalida(ValueError)`
  - `def ler_lista(dados: dict) -> ListaPassagem`
  - `def carregar_lista(caminho: Optional[Path] = None) -> ListaPassagem` (padrão: `lista.json` ao lado do módulo; cache por processo)
  - `def item_do_dia(lista: ListaPassagem, dia: date) -> Optional[ItemPassagem]`

- [ ] **Step 1: Write the failing tests** em `test_passagem_lista.py`:
  - `test_ler_lista_valida`: `{"versao":1,"inicio":"2027-01-01","itens":[{"ref":"MRK.1.1-8","pergunta":"P1"},{"ref":"MRK.1.9-11","pergunta":"P2"}]}` → `inicio == date(2027,1,1)` e `len(itens) == 2`.
  - `test_ref_invalida_ou_sem_intervalo`: `ListaInvalida` para cada uma: `"MRK.17.1-3"` (capítulo inexistente), `"MRK.1.1-99"`, `"XXX.1.1-2"`, `"MRK.1"` (sem versículos), `"MRK.1.8-1"` (fim antes do início).
  - `test_pergunta_vazia_ou_longa`: `ListaInvalida` para `""`, para só espaços e para 301 caracteres.
  - `test_item_do_dia_limites`, com a lista de 2 itens e `inicio` 2027-01-01:
    - 2026-12-31 → None;
    - 2027-01-01 → item 0;
    - 2027-01-02 → item 1;
    - 2027-01-03 → None;
    - com `inicio=None`, qualquer dia → None.
  - `test_arquivo_do_repositorio_carrega`: `carregar_lista()` não lança.
  - Campos desconhecidos no topo (`"status"`) são ignorados.
- [ ] **Step 2: Run** `... -m pytest src/tests/services/test_passagem_lista.py -q -p no:cacheprovider`. Expected: FAIL com `ModuleNotFoundError: src.services.passagem`.
- [ ] **Step 3: Implement** `lista.py` conforme as Interfaces. Regras de validação:
  - `ref` passa em `ler_codigo` e tem `verso_ini` e `verso_fim`, com `verso_ini ≤ verso_fim`;
  - `pergunta` tem de 1 a 300 caracteres depois do `strip`;
  - `inicio` é ISO `AAAA-MM-DD` ou `null`.
  - O índice é `(dia - inicio).days`, sem repetir a lista. Crie também `lista.json` = `{"versao": 1, "status": "PROPOSTA — o dono revisa e decide", "inicio": null, "itens": []}`.
- [ ] **Step 4: Run** o mesmo comando. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): lista da passagem do dia, validada e com item por data`.

### Task 2: configuração por org e tabela do post diário

**Files:**
- Create: `apps/api/src/db/passagem.py`, `apps/api/migrations/versions/a7c9e1f3b5d2_passagem_do_dia.py`
- Modify:
  - `apps/api/src/db/communities/membros.py`: `CommunityOrgSettings`, `OrgSettingsRead`, `OrgSettingsUpdate`;
  - `apps/api/src/services/communities/membros.py`: `get_org_settings`, `update_org_settings`;
  - `apps/api/src/tests/services/test_legal_modelos.py`: head e comentário da cadeia.
- Test: `apps/api/src/tests/services/test_passagem_config.py`

**Interfaces:**
- Produces:
  - Colunas em `CommunityOrgSettings`:
    - `passagem_community_id: Optional[int]` (FK `community.id`, `ondelete="SET NULL"`);
    - `passagem_author_id: Optional[int]` (FK `user.id`, `ondelete="SET NULL"`).
  - Tabela `daily_passage_post` (`class DailyPassagePost(SQLModel, table=True)` em `db/passagem.py`):
    - `id`, `org_id` (FK CASCADE), `dia: date`, `ref: str (String(40))`;
    - `discussion_id: Optional[int]` (FK `discussion.id`, SET NULL);
    - `status: str (String(12))`, com as constantes `STATUS_PUBLICADO = "publicado"` e `STATUS_FALHOU = "falhou"`;
    - `motivo: Optional[str] (String(40))`, `created_at: str`;
    - `UniqueConstraint("org_id", "dia", name="uq_daily_passage_post_org_dia")`.
  - `OrgSettingsRead` ganha:
    - `passagem_community: Optional[CommunityRef]`, com `class CommunityRef(SQLModel): community_uuid: str; name: str` no mesmo arquivo;
    - `passagem_author_name: Optional[str]` (o `username` do autor).
  - `OrgSettingsUpdate` ganha:
    - `passagem_community_uuid: Optional[str]` ("" limpa, None mantém);
    - `passagem_author_self: Optional[bool]` (True = a conta que salva passa a assinar; False limpa; None mantém).

- [ ] **Step 1: Write the failing tests** em `test_passagem_config.py`, com os fixtures `db`, `org`, `admin_user`, `regular_user` do `conftest.py` e um espaço criado como `_espaco` em `test_posts_programados.py`:
  - `test_admin_define_espaco_e_assina`: o update com `passagem_community_uuid="community_passagem"` e `passagem_author_self=True` faz a leitura trazer o `community_uuid` e `passagem_author_name == admin_user.username`.
  - `test_limpar_campos`: `""` e `False` voltam os campos a None.
  - `test_espaco_de_outra_org_422`: espaço de `other_org` → `HTTPException` 422.
  - `test_membro_comum_403`: `regular_user` → 403.
  - `test_migration_unica_cabeca`: em `test_legal_modelos.py`, `_alembic_heads() == {"a7c9e1f3b5d2"}`.
- [ ] **Step 2: Run** `... -m pytest src/tests/services/test_passagem_config.py src/tests/services/test_legal_modelos.py -q -p no:cacheprovider`. Expected: FAIL (campos inexistentes; cabeça `c3e5a7b9d1f2`).
- [ ] **Step 3: Implement**:
  - Migration `a7c9e1f3b5d2` (`down_revision = 'c3e5a7b9d1f2'`), idempotente via `sa.inspect(op.get_bind())`, no padrão de `d4f6a8c0e2b4`/`e2a1b3c5d7f9`: cria as 2 colunas e a tabela; o downgrade é simétrico.
  - O espaço é validado na org (`Community.org_id == org_id`), senão 422 "Espaço não encontrado nesta organização.".
  - `passagem_author_self=True` grava `current_user.id`, que já passou por `_require_admin`.
  - Atualizar o comentário da cadeia em `test_legal_modelos.py`.
- [ ] **Step 4: Run** o mesmo comando, mais `src/tests/services/test_comunidade_v5.py -k "settings or whatsapp"`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): configuração e registro diário da passagem do dia`.

### Task 3: publicação diária e agendador

**Files:**
- Create: `apps/api/src/services/passagem/publicar.py`, `apps/api/src/services/passagem/agendador.py`
- Modify:
  - `apps/api/src/services/communities/publicador.py`: extrair as checagens de autor;
  - `apps/api/src/core/events/events.py`: start em `start_app` e stop em `close_app`, como em l.90-91 e l.136-137.
- Test: `apps/api/src/tests/services/test_passagem_publicar.py`

**Interfaces:**
- Consumes:
  - Task 1: `carregar_lista`, `item_do_dia`, `ListaPassagem`.
  - Task 2: `DailyPassagePost`, `STATUS_*`, as colunas `passagem_*`.
  - Do publicador: `create_discussion(request, community_uuid, title, content, label, current_user, db_session, emoji=None, visibility=DISCUSSION_VISIBILITY_PUBLIC)`, `request_de_sistema()` e `_esquecer_caches_da_sessao(db)`.
- Produces:
  - Em `publicador.py`: `async def autor_para_publicar(db: AsyncSession, author_id: int, community: Community) -> PublicUser`. Lança `_Falha(FALHA_SEM_PERMISSAO)` se o usuário não existe ou não é membro da org, e `_Falha(FALHA_TERMOS)` se `check_legal_access(db, id, scope="write")` falha. `_publicar` passa a usá-la, sem mudar o comportamento.
  - `def dia_brasilia_de(agora_utc: datetime) -> date` e `def ja_e_hora(agora_utc: datetime) -> bool` (00:01 ≤ hora local), em `publicar.py`.
  - `async def publicar_passagem_do_dia(db: AsyncSession, org_id: int, agora_utc: datetime, *, lista: Optional[ListaPassagem] = None) -> Optional[DailyPassagePost]`:
    - devolve None se não é hora, se a org não está configurada, se não há item ou se já existe linha do dia;
    - devolve a linha criada (`publicado` ou `falhou`) nos outros casos.
  - Em `agendador.py`:
    - `def passagem_dia_ligada() -> bool` (`DISCIPULEI_PASSAGEM_DIA == "1"`);
    - `async def run_tick(agora: Optional[datetime] = None, session_factory=None, lista=None) -> int` (posts criados);
    - `def start_scheduler() -> None`, `async def stop_scheduler() -> None`;
    - `TICK_SECONDS = 300`, `STARTUP_DELAY_SECONDS = 60`.

- [ ] **Step 1: Write the failing tests** em `test_passagem_publicar.py`:
  - **Ambiente:** os fixtures `fabrica`, `sem_efeitos_externos` e `aceitar` são copiados ou importados de `test_posts_programados.py` / `legal_apoio`. A lista fixa de teste começa em 2027-03-10, com `MRK.1.1-8` "P1".
  - `test_publica_as_0001_de_brasilia`:
    - `2027-03-10T03:01:00Z` → 1 post, com título `"Marcos 1:1-8"` (saída de `Referencia.formatar()`) e corpo contendo "P1" e `/biblia?ref=MRK.1.1-8`;
    - a linha fica `publicado`, com `discussion_id`.
  - `test_antes_da_meia_noite_de_brasilia_nao_publica`: `2027-03-10T02:59:00Z` (23:59 do dia 9) → 0 post.
  - `test_idempotente_e_corrida`: `run_tick` duas vezes no mesmo instante → 1 post; duas chamadas concorrentes (`asyncio.gather`, sessões da `fabrica`) → 1 post e nenhuma exceção.
  - `test_autor_sem_aceite_fica_falhou`: autor sem `aceitar` → nenhum post, linha `falhou` com `motivo == FALHA_TERMOS`, e um segundo tique no mesmo dia não tenta de novo.
  - `test_org_sem_config_ou_sem_item_ignora`: org sem `passagem_community_id` → 0; dia sem item → 0 e nenhuma linha.
  - `test_uma_org_falhando_nao_trava_outra`: org 1 com autor inválido e `other_org` configurada → a `other_org` publica.
  - `test_publicador_programado_inalterado`: `src/tests/services/test_posts_programados.py` inteiro continua passando (rodar no Step 4).
- [ ] **Step 2: Run** `... -m pytest src/tests/services/test_passagem_publicar.py -q -p no:cacheprovider`. Expected: FAIL (`ModuleNotFoundError: src.services.passagem.publicar`).
- [ ] **Step 3: Implement**:
  - Reivindicar o dia com `INSERT` da linha (status `falhou`, `motivo="publicando"`) dentro de `try/except IntegrityError` → None. Depois publicar e atualizar para `publicado` + `discussion_id`. Em `_Falha`, gravar `motivo` com o código e não tentar de novo no dia: a falha fica registrada uma vez, sem spam de log a cada tique.
  - O corpo do post segue o formato que `create_discussion` recebe do MCP `publicar_post` (ver `services/mcp/ferramentas_escrita.py` e `markdown_tiptap.py`): a pergunta em um parágrafo, depois o link `[Ler a passagem](/biblia?ref=<ref>)`.
  - `label="general"`.
  - `run_tick` abre uma sessão por org e chama `_esquecer_caches_da_sessao` antes de cada uma; uma exceção numa org é registrada em log e não interrompe as outras.
- [ ] **Step 4: Run** `... -m pytest src/tests/services/test_passagem_publicar.py src/tests/services/test_posts_programados.py -q -p no:cacheprovider`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): post da passagem do dia às 00:01 de Brasília`.

### Task 4: `GET /api/v1/passagem/hoje`

**Files:**
- Create: `apps/api/src/routers/passagem.py`, `apps/api/src/services/passagem/hoje.py`
- Modify: `apps/api/src/router.py` (montar em `/passagem` no `v1_router`, com as mesmas `dependencies` dos routers de comunidade: `require_plan_for_community("standard","Communities")` e `legal_gate("community")`)
- Test: `apps/api/src/tests/services/test_passagem_hoje.py`

**Interfaces:**
- Consumes: Task 3 (linhas `publicado`); `_require_member(db, current_user, org_id) -> int` (`services/communities/social.py:144`); `DiscussionComment` (`discussion_id`, `author_id`, `moderation_state`).
- Produces:
  - `class PassagemHojeRead(SQLModel): ref: str; referencia: str; pergunta: str; community_uuid: str; discussion_uuid: str; respostas: int`
  - `async def obter_passagem_hoje(db, current_user, org_id: int, agora_utc: Optional[datetime] = None) -> Optional[PassagemHojeRead]`
  - `GET /api/v1/passagem/hoje?org_id=` → 200 com o corpo acima, ou `204` sem corpo.
  - `pergunta` vem da lista pelo `ref` publicado. Se o `ref` não estiver mais na lista, o valor é `""` e o cartão mostra só a referência.

- [ ] **Step 1: Write the failing tests**:
  - `test_sem_post_204`: sem linha → None.
  - `test_com_post`: traz `ref`, `referencia == "Marcos 1:1-8"`, `pergunta`, os uuids e `respostas == 0`.
  - `test_respostas_conta_pessoas`: 3 comentários de 2 membros, mais 1 do autor do post, mais 1 com `moderation_state` preenchido → `respostas == 2`.
  - `test_post_escondido_ou_apagado`: discussão com `moderation_state` preenchido → None; linha com `discussion_id` None (post apagado) → None.
  - `test_linha_falhou_204`: linha `falhou` → None.
  - `test_nao_membro_403`: usuário fora da org → 403.
- [ ] **Step 2: Run** `... -m pytest src/tests/services/test_passagem_hoje.py -q -p no:cacheprovider`. Expected: FAIL (módulo inexistente).
- [ ] **Step 3: Implement** o serviço e o router (`org_id: int = Query(...)`, `get_current_user`, `get_db_session`). O 204 é `Response(status_code=204)`. Não há cache no servidor: a consulta é barata e o web usa `staleTime: 60_000`.
- [ ] **Step 4: Run** o mesmo comando. Expected: PASS.
- [ ] **Step 5: Commit** `feat(api): endpoint da passagem de hoje`.

### Task 5: campos no admin da comunidade

**Files:**
- Modify:
  - `apps/web/services/communities/membros.ts`: tipos `ConfigOrgAdmin` e `ConfigOrgAdminUpdate`;
  - `apps/web/components/Dashboard/Pages/Community/ComunidadeConfigOrg.tsx`;
  - locales.

**Interfaces:**
- Consumes: Task 2 (`passagem_community`, `passagem_author_name`, `passagem_community_uuid`, `passagem_author_self`).
- Produces: as chaves i18n `admin_comunidade.passagem_titulo` "Passagem do dia", `.passagem_espaco` "Espaço da passagem", `.passagem_nenhum` "Nenhum (desligada)", `.passagem_autor` "Quem assina os posts", `.passagem_assinar` "Assinar com a minha conta", `.passagem_sem_autor` "Ninguém ainda" e `.passagem_ajuda` "A conta que assina precisa ter aceitado os termos atuais. Sem espaço e sem quem assine, nada é publicado." Siga o prefixo que o arquivo já usa, se não for `admin_comunidade`.

- [ ] **Step 1:** Seção nova em `ComunidadeConfigOrg`:
  - um `<select>` nativo com os espaços da org (as comunidades vêm da mesma fonte usada no painel de comunidades, `apps/web/app/orgs/[orgslug]/dash/communities/client.tsx`) e a opção "Nenhum";
  - o nome de quem assina, com o botão "Assinar com a minha conta" (envia `passagem_author_self: true`) e um "Remover" (envia `false`);
  - o texto de ajuda.
  - O salvar segue o fluxo existente de `salvar` (l.90-112).
- [ ] **Step 2:** typecheck (ver Global Constraints). Expected: só os 20 TS2307 de base.
- [ ] **Step 3:** captura do painel em 1280×800 escuro, com a API simulada na página descartável.
- [ ] **Step 4: Commit** `feat(web): configuração da passagem do dia no admin da comunidade`.

### Task 6: cartão "Passagem de hoje" na tela Hoje

**Files:**
- Create:
  - `apps/web/services/passagem/passagem.ts`
  - `apps/web/lib/discipulei/passagem.ts`
  - `apps/web/components/Discipulei/Passagem/CartaoPassagem.tsx`
- Modify:
  - `apps/web/lib/biblia/versoes.ts`: exportar a chave da versão do leitor;
  - `apps/web/components/Biblia/LeitorBiblia.tsx`: usar a chave exportada;
  - `apps/web/app/orgs/[orgslug]/(withmenu)/hoje/hoje.tsx`;
  - locales.
- Test: `apps/web/tests/passagem.test.mjs`

**Interfaces:**
- Consumes:
  - Task 4 (`GET /passagem/hoje`);
  - `getVersesComRecuo(versionId, ref, opcoes)` (`@/lib/biblia/fontes`), `useAcessoBiblia()` e `useFums(tokens)` (`@components/Biblia/useFonteBiblia`);
  - `lerCodigoReferencia` (`@/lib/biblia/referencias`), `versaoPorId` (`@/lib/biblia/versoes`) e `useBibliaIdioma()` (`versaoPadrao`, `versaoAberta`);
  - `caminhoDiscussao(communityUuid, discussionUuid)` (`estilos.ts:42`) e `getUriWithOrg`;
  - `useDadosNav()` (`autenticado`, `orgId`, `token`).
- Produces:
  - `export interface PassagemHoje { ref: string; referencia: string; pergunta: string; community_uuid: string; discussion_uuid: string; respostas: number }`
  - `export async function obterPassagemHoje(orgId: number, token: string): Promise<PassagemHoje | null>` (204 → null). Usa `getAPIUrl()` + `RequestBodyWithAuthHeader` + `errorHandling`, como em `services/communities/membros.ts`.
  - `export const CHAVE_VERSAO_LEITOR = 'discipulei_biblia_versao'` em `lib/biblia/versoes.ts`. O valor atual de `LeitorBiblia.tsx:74` não muda.
  - Em `lib/discipulei/passagem.ts`:
    - `export function versaoDoCartao(salva: string | null, padrao: string): string` (salva válida por `versaoPorId`, senão a padrão);
    - `export function chaveRespostas(n: number): { chave: 'passagem.respostas' | 'passagem.primeira'; count: number }`;
    - `export function urlLeitor(ref: string): string` → `/biblia?ref=<ref>`;
    - `export function urlTcdComCitacao(dia: string, ref: string, versao: string): string` → `/caderno/tcd/<dia>?citar=<ref>&versao=<versao>`.
  - Query key: `['discipulei', 'passagem', 'hoje', orgId ?? 0]`.

- [ ] **Step 1: Write the failing test** `tests/passagem.test.mjs`:
  - `versaoDoCartao('nvi','blivre') === 'nvi'`, `versaoDoCartao('naoexiste','blivre') === 'blivre'` e `versaoDoCartao(null,'blivre') === 'blivre'`;
  - `chaveRespostas(0)` → `{ chave: 'passagem.primeira', count: 0 }` e `chaveRespostas(3)` → `{ chave: 'passagem.respostas', count: 3 }`;
  - `urlLeitor('MRK.1.1-8') === '/biblia?ref=MRK.1.1-8'`;
  - `urlTcdComCitacao('2027-03-10','MRK.1.1-8','nvi') === '/caderno/tcd/2027-03-10?citar=MRK.1.1-8&versao=nvi'`.
- [ ] **Step 2: Run** `node --test tests/passagem.test.mjs`. Expected: FAIL (`ERR_MODULE_NOT_FOUND`).
- [ ] **Step 3: Implement** a lib, o serviço e o `CartaoPassagem`:
  - **Busca da passagem:** `useQuery`, `enabled: autenticado && !!orgId && !!token`, `staleTime: 60_000`.
  - **Texto:**
    - `getVersesComRecuo(versao, lerCodigoReferencia(ref), acesso)`, com a versão de `versaoDoCartao(localStorage[CHAVE_VERSAO_LEITOR], versaoPadrao)` e esperando a sessão se a versão for licenciada, como no `PopoverVersiculo`;
    - em erro, tentar de novo com `versaoAberta` e mostrar o nome da versão;
    - se falhar de novo, mostrar só a referência, a pergunta e "Ler a passagem";
    - crédito `copyrightCurto` e `useFums`, como no `PopoverVersiculo` (l.215).
  - **Layout:**
    - título `SERIF`;
    - o texto em até 6 linhas (`line-clamp-6`), com esmaecimento por máscara usando um token de cor (sem gradiente de cor). "Continuar no leitor ›" só aparece se o texto foi cortado;
    - a pergunta;
    - "Anotar" (`BOTAO_SECUNDARIO`, link `urlTcdComCitacao(dataLocal(), ref, versao)`);
    - "Conversar" (`BOTAO_PRIMARIO`, link `caminhoDiscussao` + `#comentar`; se a página do post ainda não trata `#comentar`, acrescente nela o foco no campo de comentário quando o hash vier);
    - a linha de respostas com `t(chaveRespostas(n).chave, { count })`.
  - **Carregando:** um placeholder com a mesma altura mínima do cartão. Se a resposta é `null`, o cartão não renderiza nada.
  - **Na tela Hoje:**
    - colocar `<CartaoPassagem className="mt-8" />` logo depois do `</header>` (l.164) e antes de `{pessoaNova ? (`;
    - se a branch de aniversário já estiver mergeada, o cartão vai depois dos cartões de parabéns e de pedido do dia.
  - **i18n**, chaves `passagem.*`:
    - `titulo` "Passagem de hoje", `continuar` "Continuar no leitor", `ler` "Ler a passagem", `anotar` "Anotar", `conversar` "Conversar";
    - `respostas_one` "{{count}} pessoa da igreja respondeu" e `respostas_other` "{{count}} pessoas da igreja responderam";
    - `primeira` "Seja a primeira pessoa a responder";
    - `versao_aberta` "Mostrando na {{versao}}".
- [ ] **Step 4: Run** `node --test tests/passagem.test.mjs`. Expected: PASS. Depois, typecheck e `bun test tests` (falhas de base apenas).
- [ ] **Step 5:** Capturas do cartão com a API simulada, nos casos de trecho curto, trecho longo, 0 respostas, 3 respostas e `ar`. Sempre em 390×844 e 1280×800, escuro e claro.
- [ ] **Step 6: Commit** `feat(web): cartão da passagem de hoje no Hoje`.

### Task 7: "Anotar" abre o Tempo com Deus com a citação

**Files:**
- Modify:
  - `apps/web/components/Caderno/Paginas.tsx` (`PaginaTcd`)
  - `apps/web/components/Caderno/EditorNota.tsx`
  - `apps/web/lib/discipulei/passagem.ts`
- Test: `apps/web/tests/passagem.test.mjs`

**Interfaces:**
- Consumes:
  - Task 6: `urlTcdComCitacao`.
  - `blocoCitacao({ referencia, sigla, licenciada, texto? }): NoJson` (`lib/biblia/citacao.ts:53`), `textoDoBloco(versos)` e `inserirCitacao(editor, bloco)` (`components/Biblia/citarNoEditor.ts`).
- Produces:
  - `export function conteudoVazio(contentJson: string | null | undefined): boolean` em `lib/discipulei/passagem.ts`. Vale `true` para `''`, `null`, `{"type":"doc","content":[]}` e para um doc com um único parágrafo vazio.
  - Nova prop `EditorNota({ ..., citacaoInicial?: NoJson })`: o editor insere a citação uma vez, quando o conteúdo está vazio, e depois cria a nota pelo `aoCriar` existente.

- [ ] **Step 1: Write the failing test** em `passagem.test.mjs`:
  - `conteudoVazio('') === true` e `conteudoVazio(null) === true`;
  - `conteudoVazio('{"type":"doc","content":[{"type":"paragraph"}]}') === true`;
  - `conteudoVazio('{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"oi"}]}]}') === false`.
- [ ] **Step 2: Run** `node --test tests/passagem.test.mjs`. Expected: FAIL (`conteudoVazio` não exportado).
- [ ] **Step 3: Implement**:
  - `PaginaTcd` lê `citar` e `versao` de `useSearchParams` e monta o bloco com `blocoCitacao`:
    - versão licenciada → só a referência, como já faz `blocoCitacao`;
    - versão aberta → com o texto, de `getVersesComRecuo` + `textoDoBloco`.
  - Passa `citacaoInicial` só se `conteudoVazio(nota.content_json)`.
  - Depois de inserir, `router.replace` para a mesma rota sem os parâmetros, assim recarregar não insere de novo.
  - Se o TCD já tem texto, só abre.
- [ ] **Step 4: Run** `node --test tests/passagem.test.mjs`, depois o typecheck. Expected: PASS; só os 20 TS2307 de base.
- [ ] **Step 5:** Verificação na página descartável que monta o `EditorNota` com uma nota vazia e `citacaoInicial` (captura em 390×844 escuro). Repetir com uma nota com texto: nada é inserido.
- [ ] **Step 6: Commit** `feat(web): Anotar abre o Tempo com Deus com a passagem citada`.

### Task 8: rascunho da lista de Marcos

**Files:**
- Modify: `apps/api/src/services/passagem/lista.json`
- Test: `apps/api/src/tests/services/test_passagem_lista.py` (teste novo)

**Interfaces:**
- Consumes: Task 1 (`carregar_lista`); `livro_por_id("MRK").versos` (versículos por capítulo).

- [ ] **Step 1: Write the failing test** `test_lista_de_marcos_cobre_o_livro_em_ordem`:
  - `carregar_lista()` traz pelo menos 80 itens, todos de `MRK`, cada um dentro de um capítulo;
  - concatenados, cobrem cada versículo de Marcos 1:1 até 16:20 exatamente uma vez e em ordem;
  - cada item tem de 3 a 20 versículos, exceto onde o capítulo inteiro tem menos;
  - `inicio is None` (o dono define).
- [ ] **Step 2: Run** `... -m pytest src/tests/services/test_passagem_lista.py -q -p no:cacheprovider`. Expected: FAIL (a lista está vazia).
- [ ] **Step 3:** Escrever a divisão de Marcos em perícopes, seguindo os subtítulos usuais das edições em português. Cada trecho precisa ter sentido completo e ficar dentro de um capítulo. Cada pergunta de discipulado:
  - tem uma frase, em pt, com até 160 caracteres;
  - é dirigida à vida da pessoa ("O que…", "Como…"), não um teste de conteúdo;
  - não leva conteúdo doutrinário controverso entre tradições.
  - O topo mantém `"status": "PROPOSTA — o dono revisa e decide"`.
  - A ordem do texto em Marcos 16:9-20 segue a versão aberta padrão do leitor; o dono decide se o final longo entra.
- [ ] **Step 4: Run** o mesmo comando. Expected: PASS.
- [ ] **Step 5:** Gerar a tabela de revisão (referência e pergunta) em `docs/superpowers/plans/2026-12-23-passagem-do-dia-lista-revisao.md`, para o dono ler.
- [ ] **Step 6: Commit** `feat(api): rascunho da lista de Marcos para a passagem do dia (proposta)`.
