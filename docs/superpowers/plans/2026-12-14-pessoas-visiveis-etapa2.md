# Pessoas visíveis, etapa 2 (busca e descoberta) — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reforçar a busca de pessoas e criar a descoberta "Sugeridas para você" na página Pessoas, sem ranking por popularidade e sem anúncios.

**Architecture:** Um serviço novo `descoberta.py` junta três fontes de sugestão (quem as pessoas que você segue seguem, novos membros, quem participa dos seus espaços abertos) sobre o mesmo portão de visibilidade já existente (`consented_user_ids`, `relation_ids`, `_Visibility`). Uma coluna nova `first_accepted_at` dá a data de "novo membro" sem ser reescrita por reaceite. A web ganha uma seção acima da lista, só em "Todas" e sem busca.

**Tech Stack:** FastAPI + SQLModel + Alembic (`apps/api`); Next.js 16 + React Query + i18next (`apps/web`); testes pytest (um arquivo por comando) e `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-12-pessoas-visiveis-design.md` (etapa 2). Etapa 1 já em `discipulei` (PR #3, `consentimento.py`, `consented_user_ids`).

## Global Constraints

- Só membros logados da organização; nada cruza orgs.
- Fora de TODA sugestão e busca: menor de 18, sem idade, sem aceite vigente, aceite revogado, bloqueado nos dois sentidos (`relation_ids`), perfil oculto pela moderação, quem o leitor já segue, o próprio leitor.
- "Sem ranking por popularidade e sem anúncios": nunca ordenar por `follower_count` nem por contagem de interações. Ordem: fonte (prioridade fixa abaixo), depois nome (`lower(first_name), lower(last_name), id`).
- Grupos restritos de gênero (N31, N42) continuam valendo: aplicar `_Visibility.can_see` a toda sugestão.
- "Quem participa dos seus espaços" = só espaços abertos (comunidade sem grupo restrito vinculado) que o leitor pode ler. A sugestão **não nomeia** o espaço, só a categoria.
- "Novos membros" = primeiro aceite nos últimos 30 dias (`first_accepted_at`). Quem revoga e aceita de novo continua com a data do primeiro aceite.
- Texto de motivo da sugestão nunca cita nomes de terceiros (nem "seguido por Fulano").
- Mudança de schema só por migration (head atual `e7f9a1c3b5d4`); backup do banco é do dono antes do deploy. Sessão de IA nunca toca dado real nem produção; nada de Docker.
- Etapa 3 (interruptores) vai precisar tirar da fonte "seguidos por quem você segue" quem desligar "Quem eu sigo"; esta etapa deixa o ponto único `_seguidos_de` para isso.
- i18n: chaves novas em pt, en e es (demais idiomas caem no pt); teste de i18n existente deve continuar verde.
- Constantes: `SUGESTOES_LIMITE_PADRAO = 12`, `SUGESTOES_LIMITE_MAX = 30`, `NOVO_MEMBRO_DIAS = 30`, `ESPACOS_JANELA_DIAS = 90`.

## Review Focus

1. Pessoa que o leitor já segue, o próprio leitor, bloqueados (nos dois sentidos), menores, sem aceite, revogados e ocultos pela moderação nunca aparecem em sugestão (Task 4, teste por categoria).
2. Pessoa em grupo restrito que o leitor não pertence nunca é sugerida (Task 4).
3. Espaço fechado (restrito) nunca gera "participa dos seus espaços", nem se o leitor também participa (Task 3).
4. Revogar e aceitar de novo não faz a pessoa virar "novo membro" outra vez (Task 1 e Task 3).
5. Busca com `%`, `_`, espaços extras, maiúsculas e nome composto ("maria silva") não quebra nem devolve a org inteira (Task 2).

---

### Task 1: Data do primeiro aceite

**Files:**
- Create: `apps/api/migrations/versions/f9a1c3e5b7d6_pessoas_primeiro_aceite.py`
- Modify: `apps/api/src/db/communities/social.py` (modelo `CommunityProfileConsent`), `apps/api/src/services/communities/consentimento.py` (`accept_consent`)
- Test: `apps/api/src/tests/services/test_pessoas_visiveis.py` (casos novos de aceite), `apps/api/src/tests/routers/test_pessoas_visiveis_migration.py` (migration)

**Interfaces:**
- Consumes: `CommunityProfileConsent`, `accept_consent(db, current_user, org_id, data)`.
- Produces: coluna `community_profile_consent.first_accepted_at: Optional[str]` (`String(40)`, nula), mesmo formato de `accepted_at` (`_now()`); preenchida só na primeira vez que o aceite fica vigente e nunca sobrescrita. Backfill das linhas existentes: `first_accepted_at = accepted_at` onde `accepted_at <> ''`.

- [ ] **Step 1: Write the failing tests**
  - `test_first_accept_sets_first_accepted_at_equal_to_accepted_at`
  - `test_accept_again_after_revoke_keeps_first_accepted_at` (primeiro aceite, revoga, reaceita: `first_accepted_at` igual ao do primeiro, `accepted_at` pode mudar)
  - `test_minor_never_gets_first_accepted_at`
  - Migration: upgrade cria a coluna e faz backfill de uma linha com `accepted_at` preenchido; segundo upgrade é no-op; downgrade remove a coluna.
- [ ] **Step 2: Run to verify they fail**

  Run (de `apps/api`): `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest src/tests/services/test_pessoas_visiveis.py -k first_accept -v` e o arquivo de migration. Expected: FAIL (coluna inexistente).
- [ ] **Step 3: Implement** a coluna no modelo, a migration idempotente (`revision='f9a1c3e5b7d6'`, `down_revision='e7f9a1c3b5d4'`, mesmo estilo da `e7f9a1c3b5d4`: inspeciona antes de criar, backfill, downgrade remove), e em `accept_consent` definir `first_accepted_at = _now()` apenas quando estiver nulo, no mesmo ponto em que `accepted_at` é gravado.
- [ ] **Step 4: Run both files, expect PASS** (45 + novos no de aceite; migration verde).
- [ ] **Step 5: Commit** `feat(pessoas): data do primeiro aceite (N55 etapa 2)`

---

### Task 2: Busca reforçada

**Files:**
- Modify: `apps/api/src/services/communities/social.py` (`list_people`, pedaço do filtro `q`)
- Test: `apps/api/src/tests/services/test_pessoas_descoberta.py` (arquivo novo; helpers próprios usando `accept_consent`, sem importar fixtures de outro módulo)

**Interfaces:**
- Consumes: `list_people(db, current_user, org_id, q, page, limit, only_following)`.
- Produces: helper privado `_filtro_busca(q: str) -> list[str]` (devolve os termos já limpos: minúsculos, no máximo 4 termos de no máximo 60 caracteres, `%` `_` `\` escapados) e `list_people` usando `ilike`-equivalente com `escape="\\"`. Cada termo precisa casar em `username`, `first_name` ou `last_name` (AND entre termos), então "maria silva" acha Maria Silva.

- [ ] **Step 1: Write the failing tests**
  - `test_busca_por_nome_composto_exige_todos_os_termos` ("maria silva" acha Maria Silva e não Maria Souza)
  - `test_busca_com_porcentagem_e_underscore_nao_vira_curinga` (`q="%"` e `q="_"` devolvem lista vazia, não a org inteira)
  - `test_busca_ignora_maiusculas_e_espacos_extras`
  - `test_busca_nao_acha_menor_sem_aceite_nem_bloqueado` (regressão do portão)
  - `test_filtro_busca_limita_termos` (unitário em `_filtro_busca`)
- [ ] **Step 2: Run to verify they fail**

  Run: `... -m pytest src/tests/services/test_pessoas_descoberta.py -v`. Expected: FAIL (função/ comportamento ausente).
- [ ] **Step 3: Implement** `_filtro_busca` e aplicá-lo em `list_people`; manter ordenação e paginação atuais.
- [ ] **Step 4: Run `test_pessoas_descoberta.py` e `test_pessoas_visiveis.py`, expect PASS**
- [ ] **Step 5: Commit** `feat(pessoas): busca por termos com curingas escapados (N55 etapa 2)`

---

### Task 3: Fontes de sugestão

**Files:**
- Create: `apps/api/src/services/communities/descoberta.py`
- Test: `apps/api/src/tests/services/test_pessoas_descoberta.py`

**Interfaces:**
- Consumes: `consented_user_ids`, `relation_ids`, `_following_ids`, `_restricted_group_ids`, `readable_communities_clause`, modelos `UserFollow`, `Discussion`, `DiscussionComment`, `Community`, `UserGroupResource`.
- Produces (todas `async`, devolvem `Set[int]` de user ids **ainda sem os filtros comuns**, que a Task 4 aplica):
  - `_seguidos_de(db, org_id, user_ids: Set[int]) -> Set[int]`: quem `user_ids` segue na org. Único ponto que a etapa 3 vai restringir.
  - `async def candidatos_seguidos_por_quem_sigo(db, org_id, viewer_id) -> Set[int]`: `_seguidos_de(db, org_id, _following_ids(...))`.
  - `async def candidatos_novos_membros(db, org_id, hoje: Optional[date] = None) -> Set[int]`: consentimento com `first_accepted_at` dentro de `NOVO_MEMBRO_DIAS` e (via interseção posterior) vigente.
  - `async def candidatos_mesmos_espacos(request, db, current_user, org, viewer_id, hoje: Optional[date] = None) -> Set[int]`: autores de discussão (visibilidade pública, não oculta pela moderação) ou comentário (não oculto) nos últimos `ESPACOS_JANELA_DIAS`, em comunidades abertas que o leitor pode ler **e** onde o próprio leitor também participou (autor de discussão ou comentário) nessa janela.

- [ ] **Step 1: Write the failing tests**
  - `test_seguidos_por_quem_sigo_traz_so_quem_meus_seguidos_seguem`
  - `test_novos_membros_so_dentro_de_30_dias_e_reaceite_nao_renova` (monta `first_accepted_at` 40 dias atrás com `accepted_at` de ontem: não entra; 10 dias atrás: entra)
  - `test_mesmos_espacos_exige_participacao_do_leitor_e_do_candidato_em_espaco_aberto_legivel`
  - `test_mesmos_espacos_ignora_espaco_restrito_mesmo_com_os_dois_participando`
  - `test_mesmos_espacos_ignora_post_oculto_pela_moderacao_e_fora_da_janela_de_90_dias`
- [ ] **Step 2: Run to verify they fail** (`ImportError` do módulo `descoberta`).
- [ ] **Step 3: Implement** as quatro funções acima. Espaço aberto = `Community.community_uuid` fora de `UserGroupResource.resource_uuid` de qualquer grupo (use `_restricted_group_ids` para o conjunto de grupos e a tabela para os uuids). Datas das discussões e comentários são strings ISO; comparar com o corte em ISO.
- [ ] **Step 4: Run, expect PASS**
- [ ] **Step 5: Commit** `feat(pessoas): fontes de sugestão (N55 etapa 2)`

---

### Task 4: Sugestões combinadas e rota

**Files:**
- Modify: `apps/api/src/services/communities/descoberta.py`, `apps/api/src/db/communities/social.py` (schema), `apps/api/src/routers/communities/social.py`
- Test: `apps/api/src/tests/services/test_pessoas_descoberta.py`

**Interfaces:**
- Consumes: as três `candidatos_*` da Task 3, `_person_read`, `_follower_counts`, `_visibility_for`, `_visible_profiles`.
- Produces:
  - `class SuggestionRead(PersonRead)` com `reason: Literal["followed_by_following", "new_member", "shared_space"]`.
  - `async def suggest_people(request, db, current_user, org_id: int, limit: int = SUGESTOES_LIMITE_PADRAO) -> List[SuggestionRead]`.
  - Rota `GET /social/people/suggestions?org_id=&limit=` (`limit` 1 a 30), declarada **antes** de `/people/{user_uuid}` para não ser capturada.
- Regras: junta as três fontes; remove o próprio leitor, quem o leitor segue, `relation_ids`; mantém só quem está em `_visible_profiles` (adulto, aceite vigente, não oculto); aplica `_Visibility.can_see`; cada pessoa recebe **um** motivo, na prioridade `followed_by_following` > `shared_space` > `new_member`; ordena por prioridade do motivo e depois por nome; corta no `limit`. `follower_count` preenchido como nas listas, mas nunca usado para ordenar.

- [ ] **Step 1: Write the failing tests**
  - `test_sugestoes_excluem_self_seguidos_bloqueados_nos_dois_sentidos`
  - `test_sugestoes_excluem_menor_sem_idade_sem_aceite_revogado_e_moderado`
  - `test_sugestoes_respeitam_grupo_restrito_do_leitor`
  - `test_sugestoes_um_motivo_por_pessoa_na_prioridade_fixa`
  - `test_sugestoes_nao_ordenam_por_seguidores` (candidato com mais seguidores vem depois do de nome anterior)
  - `test_sugestoes_limit_e_vazio_sem_candidatos`
  - `test_rota_sugestoes_nao_colide_com_people_uuid` (a rota literal responde 200 e não 404)
  - `test_sugestoes_exigem_membro` (403 para não membro)
- [ ] **Step 2: Run to verify they fail**
- [ ] **Step 3: Implement** `SuggestionRead`, `suggest_people` e a rota; `Literal` importado de `typing`.
- [ ] **Step 4: Run `test_pessoas_descoberta.py`, `test_pessoas_visiveis.py`, `test_comunidade_social.py` (um por comando), expect PASS**
- [ ] **Step 5: Commit** `feat(pessoas): sugestões para você (N55 etapa 2)`

---

### Task 5: Seção "Sugeridas para você" na web

**Files:**
- Create: `apps/web/lib/discipulei/sugestoes.ts` (sem imports, para o `node --test`), `apps/web/tests/sugestoes.test.mjs`, `apps/web/components/Discipulei/Social/Sugeridas.tsx`
- Modify: `apps/web/services/communities/social.ts` (`listarSugestoes`, tipo `Sugestao`), `apps/web/components/Discipulei/Social/Pessoas.tsx` (montar a seção), locales pt, en, es (`social.pessoas.sugeridas.*`), `apps/web/tests/consentimento.test.mjs` só se a lista de chaves de i18n vive nele (manter o teste verde)

**Interfaces:**
- Consumes: `GET /social/people/suggestions`, `BotaoSeguir`, `AvatarPessoa`, `rotaPessoa`, `nomeDaPessoa`, `Pessoa`.
- Produces:
  - `sugestoes.ts`: `export type MotivoSugestao = 'followed_by_following' | 'new_member' | 'shared_space'`, `export const MOTIVOS: MotivoSugestao[]` e `export function chaveDoMotivo(m: string): string` que devolve `social.pessoas.sugeridas.motivo_<m>` para os três valores e `social.pessoas.sugeridas.motivo_outro` para qualquer outro valor (cliente antigo, servidor novo).
  - `listarSugestoes(orgId: number, opcoes: { limit?: number }, token?: string): Promise<Sugestao[]>` e `Sugestao = Pessoa & { reason: string }`.
  - `<Sugeridas orgId token />`: só renderiza com dados; some se a lista vem vazia ou dá erro; ao seguir, a pessoa sai da seção e as listas `['social','pessoas']` e `['social','feed-seguindo']` são invalidadas.
- Regras de tela: a seção aparece só no filtro "Todas" e sem termo de busca; cartão compacto com foto/inicial, nome, motivo em texto curto (sem citar nomes), botão Seguir (alvo mínimo 44px); região com `aria-label` próprio, sem `aria-live` agressivo; sem ranking visível ("mais seguidos" proibido no texto).

- [ ] **Step 1: Write the failing test** `sugestoes.test.mjs`: `chaveDoMotivo` para os três motivos e para um valor desconhecido; `MOTIVOS` tem exatamente três itens; (no mesmo teste) as chaves `social.pessoas.sugeridas.titulo` e `motivo_*` existem em pt, en e es.
- [ ] **Step 2: Run to verify it fails**

  Run (de `apps/web`): `node --test tests/sugestoes.test.mjs`. Expected: FAIL (módulo ausente). `apps/web` não tem `node_modules` nesta worktree; para `tsc`/Next, usar a junction temporária para `C:\dev\learnhouse-offline\apps\web\node_modules` e `next dev --webpack`, e removê-la ao fim com `cmd //c "rmdir ..."`.
- [ ] **Step 3: Implement** o módulo, o serviço, o componente, a montagem em `Pessoas.tsx` e as chaves de i18n nos três idiomas (textos curtos e sem hierarquia de popularidade).
- [ ] **Step 4: Run `node --test tests/sugestoes.test.mjs tests/consentimento.test.mjs`, expect PASS**; rodar o typecheck e conferir que não há erro novo nos arquivos tocados (há 20 erros antigos fora deles).
- [ ] **Step 5: Commit** `feat(pessoas): seção Sugeridas para você (N55 etapa 2)`

---

### Task 6: Verificação e fumaça

**Files:**
- Modify: `docs/superpowers/specs/2026-12-12-pessoas-visiveis-design.md` (uma linha final: "Etapa 2 implementada em <data> na branch pessoas-etapa2 (commit <hash>); aguardando backup e deploy.")

- [ ] **Step 1: API, um arquivo por comando:** `test_pessoas_descoberta.py`, `test_pessoas_visiveis.py`, `test_comunidade_social.py`, `test_moderacao_denuncia_bloqueio.py`, `test_comunidade_v5.py`, a migration. Comparar qualquer falha com a base `0ea90e9b` (as falhas antigas conhecidas: 8 em `test_content_files_router.py`, 2 em `test_account_lockout_service`).
- [ ] **Step 2: Web:** `node --test` nos arquivos executáveis (os que importam `bun:test` abortam por ambiente) e typecheck.
- [ ] **Step 3: Fumaça no navegador** (Chrome headless pelo DevTools, API falsa em Python, `next dev --webpack`, cookies JWT falsos): (a) "Todas" sem busca mostra a seção com os três motivos; (b) buscar esconde a seção; (c) seguir tira a pessoa da seção; (d) lista vazia não deixa título solto; (e) busca "maria silva" acha a pessoa certa. Parar só o que você iniciou, por id.
- [ ] **Step 4: Commit da doc** `docs(pessoas): etapa 2 implementada`. **Não** fazer push nem deploy: push, PR e merge dependem de autorização do dono.

---

## Pendências do dono antes de produção

- **[DONO]** Backup do banco: esta etapa tem migration (`f9a1c3e5b7d6`).
- **[DONO]** Confirmar que "seguido por quem você segue" pode aparecer enquanto o interruptor "Quem eu sigo" não existe (etapa 3 fecha isso).
- **[DONO]** E-mail único aos cadastrados continua pendente; sem ele, a lista e as sugestões crescem só conforme as pessoas aceitam.
