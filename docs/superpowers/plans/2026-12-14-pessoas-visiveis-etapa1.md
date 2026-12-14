# Pessoas visíveis, etapa 1 (base legal e visibilidade) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Toda pessoa adulta que aceitar o aviso aparece para membros logados da comunidade, com seguidores públicos e aceite revogável; menores e quem não informou idade nunca aparecem.

**Architecture:** Nova tabela `community_profile_consent` e coluna `user.birth_month` (`AAAA-MM`). Um único portão, `_visible_profiles` e `list_people`, passa a exigir aceite vigente e idade adulta, no lugar de `community_profile.visible`. Aceitar cria ou liga o perfil; retirar o aceite desliga. A web ganha um aviso que não bloqueia e troca o interruptor "aparecer" por estado do aceite.

**Tech Stack:** FastAPI + SQLModel + Alembic (apps/api, testes pytest com SQLite), Next.js + React Query + i18next (apps/web, testes `node --test`).

**Spec:** `docs/superpowers/specs/2026-12-12-pessoas-visiveis-design.md` (aprovado em 12/12/2026). Este plano cobre só a **etapa 1**. Busca/descoberta (etapa 2) e interruptores (etapa 3) ficam para planos próprios.

## Global Constraints

- Só membros logados da org veem perfis; isolamento por organização (aceite numa org não vale em outra).
- Aceite **revogável**: `revoked_at`; só vale o último estado. Aceitar de novo apaga `revoked_at`.
- Maioridade: 18 anos completos, calculada só com `AAAA-MM`, conservadora: adulto só a partir do **mês seguinte** ao do 18º aniversário.
- Menor de 18 anos, ou sem idade informada, **não aceita** e **não aparece** (lista, busca, feed de seguidos, candidatos a menção, link direto).
- Idade é declarada pela pessoa, não verificada; pode corrigir depois e vale na hora (em qualquer direção).
- Aceite tem versão (`CONSENT_VERSION = 1`); mudar a versão exige novo aceite de todos.
- Seguidores: número público para logados; **não conta** quem tem bloqueio com quem vê, nem quem a moderação ocultou; nunca mostra a lista. Contagens de reações continuam só para o autor.
- Bloqueio (N53) continua valendo nos dois sentidos; perfil oculto pela moderação continua sumindo.
- Gênero continua invisível; grupos restritos continuam filtrando (`_visibility_for` / `can_see`).
- Texto do aviso é **rascunho** (`CONSENT_TEXT_IS_DRAFT = true`) e só vai para produção depois do texto final do dono e do jurídico.
- Schema só por migração Alembic; backup do banco antes do deploy é do dono. Não tocar dado real nem produção.
- Textos de tela em português com acento completo; chaves de i18n em `pt`, `en` e `es` (as demais línguas caem no padrão).

## Rulings (decididos no plano; custo se errado)

- **Idade só no aviso.** O cadastro por e-mail/convite não ganha campo de idade na etapa 1; quem se cadastra cai no aviso logo no primeiro acesso, como quem já existe. Custo se errado: uma tela a mais para quem acabou de entrar.
- **Menor: perfil 404 para os outros, também por link direto.** O design diz "só abre por link direto"; como menor não aceita e visibilidade = aceite, o 404 é a leitura segura. Custo se errado: ajuste pequeno em `_person_or_404`.
- **`community_profile.visible` deixa de decidir.** Fica a coluna, com `True` ao aceitar e `False` ao retirar, só para o código antigo não quebrar; o portão novo é o aceite. `PUT /profile` com `visible` é ignorado.
- **Aceite cria a linha de perfil** (`bio=""`) se não existir, para as junções atuais continuarem funcionando.

## Review Focus

1. `birth_month` inválido ou futuro (`2026-13`, `abc`, `2999-01`): 422, nada gravado.
2. Pessoa corrige a idade: menor → adulto aparece sem novo aceite; adulto → menor some na hora.
3. Subir `CONSENT_VERSION`: todos somem até aceitar de novo.
4. Retirar o aceite: some da lista, do feed de quem segue e dos candidatos a menção; as relações de seguir ficam.
5. Aceite na org A não faz a pessoa aparecer na org B.
6. Seguidor bloqueado ou oculto pela moderação não entra na contagem pública.
7. Cliente antigo mandando `PUT /profile` com `visible=true` não faz ninguém aparecer.

---

### Task 1: Regras puras, modelos e migração

**Files:**
- Create: `apps/api/src/services/communities/consentimento.py` (parte pura)
- Modify: `apps/api/src/db/communities/social.py` (modelo `CommunityProfileConsent`, schemas `ConsentRead`, `ConsentAccept`), `apps/api/src/db/users.py` (`User.birth_month`)
- Create: `apps/api/migrations/versions/e7f9a1c3b5d4_pessoas_visiveis_aceite.py` (down_revision `d5e7f9a1b3c6`)
- Test: `apps/api/src/tests/services/test_pessoas_visiveis.py`, `apps/api/src/tests/routers/test_pessoas_visiveis_migration.py` (siga `test_bible_marks_migration.py`)

**Interfaces:**
- Produces: `CONSENT_VERSION: int = 1`, `ADULT_AGE: int = 18`; `parse_birth_month(value: str) -> tuple[int, int]` (levanta `ValueError` se não for `AAAA-MM` válido, mês 1–12, ano entre 1900 e o ano atual, nunca no futuro); `is_adult(birth_month: Optional[str], today: date) -> bool`.
- Produces (DB): `CommunityProfileConsent(id, user_id, org_id, version:int, accepted_at:str, revoked_at:Optional[str])` com `UniqueConstraint(user_id, org_id)`, FKs `ondelete=CASCADE`; `User.birth_month: Optional[str]` (`String(7)`, nulo).
- Produces (schemas): `ConsentAccept(birth_month: Optional[str])`; `ConsentRead(state: Literal["needs_age","underage","pending","accepted","revoked"], version: int, birth_month: Optional[str])`.

- [ ] **Step 1: Write the failing tests** em `test_pessoas_visiveis.py`: `test_is_adult_requires_month_after_18th_birthday` (nascido `2008-12` com `today=2026-12-14` → `False`; com `today=2027-01-01` → `True`; `2008-11`, `today=2026-12-14` → `True`), `test_is_adult_false_when_missing_or_invalid` (`None`, `""`, `"abc"` → `False`), `test_parse_birth_month_rejects_invalid` (`2026-13`, `2999-01`, `19-05`, `2026/05` → `ValueError`). No arquivo de migração: `test_migration_creates_consent_table_and_birth_month` (cria o esquema com a migração em SQLite e confere colunas e a restrição única).
- [ ] **Step 2: Run to verify they fail**
  Run: `cd apps/api && uv run pytest src/tests/services/test_pessoas_visiveis.py src/tests/routers/test_pessoas_visiveis_migration.py -v`
  Expected: FAIL (módulo e tabela inexistentes).
- [ ] **Step 3: Implement** as funções puras, o modelo, a coluna e a migração (somente `op.create_table` e `op.add_column`; `downgrade` desfaz). `is_adult` compara meses corridos: adulto se `(today.year*12+today.month) - (ano*12+mês) >= 18*12 + 1`.
- [ ] **Step 4: Run to verify they pass** (mesmo comando). Expected: PASS.
- [ ] **Step 5: Commit** `feat(pessoas): consent table, birth month and adulthood rule (N55 stage 1)`.

### Task 2: Serviço e rotas do aceite

**Files:**
- Modify: `apps/api/src/services/communities/consentimento.py`, `apps/api/src/routers/communities/social.py`
- Test: `apps/api/src/tests/services/test_pessoas_visiveis.py`

**Interfaces:**
- Consumes: Task 1 (`is_adult`, `parse_birth_month`, `CONSENT_VERSION`, modelos). Usa `_require_member` e `_now` de `social.py` (importe de lá; se houver ciclo, mova os dois helpers para `consentimento.py` sem mudar a assinatura).
- Produces: `async def get_consent_status(db, current_user, org_id) -> ConsentRead`; `async def accept_consent(db, current_user, org_id, data: ConsentAccept) -> ConsentRead`; `async def revoke_consent(db, current_user, org_id) -> ConsentRead`; `async def consented_user_ids(db, org_id, user_ids: Optional[Iterable[int]] = None, today: Optional[date] = None) -> Set[int]` (aceite vigente, não revogado, `version == CONSENT_VERSION`, adulto, ainda membro da org).
- Rotas: `GET /social/consent`, `POST /social/consent`, `DELETE /social/consent`, todas com `org_id` na query, como as demais.

- [ ] **Step 1: Write the failing tests:** `test_accept_adult_creates_consent_and_profile_row` (estado `accepted`, linha de `CommunityProfile` com `visible=True`), `test_accept_minor_stores_age_but_not_consent` (estado `underage`, sem linha de aceite), `test_accept_without_age_returns_needs_age` (nenhum `birth_month` guardado nem enviado), `test_accept_invalid_month_is_422`, `test_revoke_sets_revoked_at_and_hides` (estado `revoked`, `visible=False`), `test_accept_again_after_revoke_clears_revoked_at`, `test_consent_in_org_a_not_valid_in_org_b`, `test_version_bump_makes_state_pending` (monkeypatch `CONSENT_VERSION`), `test_correcting_age_changes_state_immediately` (menor → adulto e adulto → menor).
- [ ] **Step 2: Run to verify they fail:** `uv run pytest src/tests/services/test_pessoas_visiveis.py -v`. Expected: FAIL (funções inexistentes).
- [ ] **Step 3: Implement** os quatro serviços e as três rotas; `POST` sem `birth_month` usa o que já está gravado; com `birth_month` grava (validado) antes de decidir. Menor nunca cria linha de aceite.
- [ ] **Step 4: Run to verify they pass.** Expected: PASS.
- [ ] **Step 5: Commit** `feat(pessoas): accept, revoke and status endpoints for the profile consent`.

### Task 3: O portão de visibilidade passa a ser o aceite

**Files:**
- Modify: `apps/api/src/services/communities/social.py` (`_visible_profiles`, `list_people`, `update_my_profile`, `get_my_profile`)
- Modify (testes existentes): `apps/api/src/tests/services/test_comunidade_social.py`, `test_comunidade_v5.py`, `test_moderacao_denuncia_bloqueio.py`
- Test: `apps/api/src/tests/services/test_pessoas_visiveis.py`

**Interfaces:**
- Consumes: `consented_user_ids` (Task 2).
- Produces: `_visible_profiles` e `list_people` só devolvem quem está em `consented_user_ids`; `MyProfileRead.visible` passa a significar "aceite vigente"; `ProfileUpdate.visible` é aceito e ignorado.

- [ ] **Step 1: Write the failing tests:** `test_unconsented_people_not_listed_or_found_by_link` (lista e `get_person` 404), `test_minor_never_listed_searched_followed_feed_or_mentionable` (um menor com aceite forçado no banco continua fora, cobrindo a checagem de idade no leitor), `test_revoked_person_leaves_list_feed_and_mention_candidates_but_follow_stays`, `test_old_client_put_visible_true_does_not_expose` (`ProfileUpdate(visible=True)` não cria aparição), `test_my_profile_visible_reflects_consent`.
- [ ] **Step 2: Run to verify they fail:** `uv run pytest src/tests/services/test_pessoas_visiveis.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Em `_visible_profiles` e em `list_people`, trocar `CommunityProfile.visible == True` por filtro `user_id IN consented_user_ids(...)` (mantendo `moderation_state` nulo, bloqueio e `can_see`). `update_my_profile` ignora `visible`. Em seguida, nos três arquivos de teste existentes, troque o helper que liga o perfil com `ProfileUpdate(visible=True)` por `accept_consent(..., ConsentAccept(birth_month="1990-01"))` e ajuste as asserções de "desligado por padrão" para "sem aceite".
- [ ] **Step 4: Run the whole social suite:**
  `uv run pytest src/tests/services/test_comunidade_social.py src/tests/services/test_comunidade_v5.py src/tests/services/test_moderacao_denuncia_bloqueio.py src/tests/services/test_pessoas_visiveis.py -v`
  Expected: PASS, com as contagens anteriores preservadas (nenhum teste removido; só os helpers e as asserções de padrão mudam).
- [ ] **Step 5: Commit** `feat(pessoas): visibility gate is the consent, not community_profile.visible`.

### Task 4: Seguidores públicos

**Files:**
- Modify: `apps/api/src/services/communities/social.py` (`_person_read`, `list_people`, `get_person`, os retornos de seguir/deixar de seguir)
- Test: `apps/api/src/tests/services/test_pessoas_visiveis.py`

**Interfaces:**
- Produces: `async def _follower_counts(db, org_id: int, viewer_id: int, user_ids: Iterable[int]) -> Dict[int, int]`: uma consulta agrupada que exclui seguidores com bloqueio em relação a `viewer_id` (`relation_ids`) e seguidores cujo perfil tem `moderation_state` não nulo. `PersonRead.follower_count` passa a vir sempre preenchido (inclusive para quem vê outra pessoa).

- [ ] **Step 1: Write the failing tests:** `test_follower_count_public_to_logged_members`, `test_follower_count_excludes_blocked_relation_with_viewer`, `test_follower_count_excludes_moderation_hidden_followers`, `test_reaction_counts_still_author_only` (regressão da N22).
- [ ] **Step 2: Run to verify they fail.** Expected: FAIL (contagem hoje só para o dono).
- [ ] **Step 3: Implement** `_follower_counts` e usá-lo em `_person_read` (receba o mapa por parâmetro, sem consulta por pessoa).
- [ ] **Step 4: Run** `uv run pytest src/tests/services/test_pessoas_visiveis.py src/tests/services/test_comunidade_social.py -v`. Expected: PASS (ajuste `test_so_segue_perfil_visivel_e_contagem_so_para_o_dono` para o novo comportamento, mantendo a parte das reações).
- [ ] **Step 5: Commit** `feat(pessoas): public follower count with block and moderation exclusions`.

### Task 5: Serviços web e aviso de aceite

**Files:**
- Modify: `apps/web/services/communities/social.ts` (tipos e chamadas), `apps/web/app/orgs/[orgslug]/(withmenu)/layout.tsx` (montar o aviso)
- Create: `apps/web/components/Discipulei/Social/AvisoAceite.tsx`, `apps/web/lib/discipulei/consentimento.ts`
- Test: `apps/web/tests/consentimento.test.mjs`

**Interfaces:**
- Produces (`lib/discipulei/consentimento.ts`, sem dependências de React, importável pelo Node): `CONSENT_TEXT_IS_DRAFT = true`; `mesesDeNascimento(hoje: Date): { valor: string; rotulo: string }[]` (de 100 anos atrás até o mês atual, mais recentes primeiro); `eMaiorDeIdade(valor: string, hoje: Date): boolean` (mesma regra do servidor).
- Produces (`services/communities/social.ts`): `type EstadoAceite = 'needs_age'|'underage'|'pending'|'accepted'|'revoked'`; `obterAceite(orgId, token): Promise<{ state: EstadoAceite; version: number; birth_month: string | null }>`; `aceitarAceite(orgId, birthMonth: string | null, token)`; `retirarAceite(orgId, token)`.
- Comportamento do `AvisoAceite`: aparece só para logado cujo estado é `needs_age` ou `pending`; quem retirou o aceite (`revoked`) não é incomodado. Não bloqueia o uso. Mostra o texto provisório, o seletor de mês e ano, "Aceitar e aparecer" e "Agora não" (dispensa até o próximo acesso, só em memória). Se a idade informada for de menor, mostra a mensagem de que a pessoa continua usando a comunidade mas não aparece na lista, e o estado vira `underage`.
- Texto provisório (copiar como está, marcado como rascunho na tela enquanto `CONSENT_TEXT_IS_DRAFT`): título "Seu perfil vai aparecer na comunidade"; corpo "Para a comunidade ficar mais viva, todas as pessoas passam a ter um perfil visível para os outros membros logados: foto, nome, bio e quantas pessoas seguem você. Participar de uma comunidade cristã pode revelar a sua religião, que é um dado pessoal sensível. Por isso pedimos o seu aceite. Você pode retirá-lo quando quiser, em Pessoas."; rótulo "Mês e ano de nascimento"; ajuda "Pessoas com menos de 18 anos não aparecem na lista de pessoas."; menor: "Você continua usando a comunidade normalmente, mas não aparece na lista de pessoas."

- [ ] **Step 1: Write the failing tests** em `consentimento.test.mjs`: `eMaiorDeIdade` nos mesmos três casos do servidor, `mesesDeNascimento` (primeiro item é o mês atual, ordem decrescente, 1.201 itens, formato `AAAA-MM`), `CONSENT_TEXT_IS_DRAFT` é `true` (trava para lembrar de virar antes do deploy; o teste muda junto com o texto final).
- [ ] **Step 2: Run:** `cd apps/web && node --test tests/consentimento.test.mjs`. Expected: FAIL.
- [ ] **Step 3: Implement** o módulo, os tipos e chamadas, o componente (reuse o mesmo componente de diálogo dos diálogos de moderação) e a montagem no layout `(withmenu)`.
- [ ] **Step 4: Run** `node --test tests/consentimento.test.mjs`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(pessoas): consent notice with age and draft copy (N55 stage 1)`.

### Task 6: Página Pessoas e perfil

**Files:**
- Modify: `apps/web/components/Discipulei/Social/Pessoas.tsx` (`CartaoMeuPerfil`), `apps/web/components/Discipulei/Social/PerfilPessoa.tsx`, `apps/web/locales/pt.json`, `en.json`, `es.json`
- Test: `apps/web/tests/consentimento.test.mjs` (chaves de i18n)

**Interfaces:**
- Consumes: `obterAceite`, `retirarAceite`, `aceitarAceite` (Task 5); `PersonRead.follower_count` agora sempre presente.
- Produces: no `CartaoMeuPerfil`, o interruptor "aparecer" é substituído por: estado "Seu perfil aparece na comunidade" com o botão "Retirar meu aceite" (pede confirmação) quando `accepted`; "Seu perfil não aparece" com "Aceitar e aparecer" quando `revoked`; mensagem de menor quando `underage`. A bio continua editável. O cartão de cada pessoa e `PerfilPessoa` mostram "N seguidores" para qualquer logado.

- [ ] **Step 1: Write the failing test:** `test_i18n_keys_for_consent_exist_in_pt_en_es` (lê os três JSON e confere todas as chaves novas de `social.aceite.*` e `social.pessoas.seguidores_publico`).
- [ ] **Step 2: Run:** `node --test tests/consentimento.test.mjs`. Expected: FAIL (chaves ausentes).
- [ ] **Step 3: Implement** as telas e as chaves nas três línguas.
- [ ] **Step 4: Run** `node --test tests/consentimento.test.mjs`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(pessoas): consent status card and public follower count in the UI`.

### Task 7: Verificação final

**Files:** nenhum novo; atualiza `docs/superpowers/specs/2026-12-12-pessoas-visiveis-design.md` com uma linha "Etapa 1 implementada em <data>, commit <hash>".

- [ ] **Step 1: API:** `cd apps/api && uv run pytest src/tests/services src/tests/routers -q`. Expected: nenhuma falha nova; as 25 falhas antigas conhecidas continuam as mesmas (liste por nome no relatório).
- [ ] **Step 2: Web:** `cd apps/web && node --test tests/*.test.mjs`. Expected: sem falha nova.
- [ ] **Step 3: Fumaça no navegador** (mesmo método da N53: Chrome headless por CDP, API de mentira, sem Docker): perfil adulto sem aceite → aviso aparece e a pessoa não está na lista; aceitar → "Seu perfil aparece" e a pessoa na lista com seguidores; retirar → some; menor → mensagem e fora da lista. Registre as capturas no relatório.
- [ ] **Step 4: Gate de produção:** confirmar com o dono antes do deploy: texto final do aviso (virar `CONSENT_TEXT_IS_DRAFT` para `false`), backup do banco (há migração) e Redeploy. **Não** fazer push para a `discipulei` sem a autorização do dono.
- [ ] **Step 5: Commit** `docs(pessoas): stage 1 implemented`.
