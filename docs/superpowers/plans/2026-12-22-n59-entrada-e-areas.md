# N59 — Entrada para visitantes, áreas organizadas e leitura completa opcional — Plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A comunidade fica fechada para quem não tem login. O visitante vê uma página de entrada com as áreas (capa e frase) e lê só os links compartilhados, com leitura parcial ou completa por escolha do autor. As áreas ganham seção, ordem, frase, ícone e cor.

**Architecture:**
- O acesso do visitante fecha no RBAC: a regra em Python e a cláusula SQL gêmea, mais os dois caminhos que não passam por ela.
- Um endpoint público "vitrine" devolve só os metadados das áreas abertas.
- O post ganha `leitura_completa_publica`, conferido de novo a cada leitura em `get_shared_post`.
- No web, uma função pura ordena e agrupa as áreas. Ela é usada pela lista e pela página de entrada.
- A capa é desenhada no navegador.

**Tech Stack:** FastAPI + SQLModel + Alembic (`apps/api`), Next.js 16 app router (`apps/web`), testes com pytest (SQLite) e `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-22-n59-entrada-e-areas-design.md` (inclui §10, respostas à checagem).

## Global Constraints

- **O visitante (`user_id == 0` / `AnonymousUser`) não recebe conteúdo da comunidade por nenhum caminho:** lista, detalhe, posts, comentários, contagens, busca, passagens, OG, sitemap. Exceções: `GET /compartilhado/{uuid}` e a vitrine (só metadados).
- **Nada muda para:**
  - usuário logado (qualquer conta);
  - `APITokenUser` e MCP;
  - cursos;
  - `GET /orgs/slug/...`, login e cadastro.
- **Seções (exatas):** `comunidade`, `discipulos`, `homens_mulheres`, `desafios`, nessa ordem.
- **Campos novos da área:**
  - `frase`: no máximo **90** caracteres, sem HTML.
  - `icone`: só da lista fixa.
  - `cor`: só da paleta fixa.
  - Valor fora da regra: **400**.
  - Lista de ícones e paleta com o mesmo conteúdo na API e no web (teste de paridade).
- **Ordem dentro da seção:** fixada (`pinned_at`) primeiro, depois `ordem` (nulos por último), depois `creation_date`.
- **Vitrine:** `public == True`, sem `course_id`, sem vínculo com grupo de usuários (`UserGroupResource`).
  - Devolve só `community_uuid`, `name`, `secao`, `ordem`, `frase`, `icone`, `cor`, `thumbnail_image`.
  - Limitador `membros._throttle_or_429(f"vitrine:{ip}", 120, 60)`.
- **Leitura completa:**
  - Só o autor liga.
  - Para ligar: `discussion_is_shareable` **e** `is_adult(author.birth_month)`. Mês desconhecido = menor.
  - Erros 400 com `detail` = `AUTOR_NAO_ADULTO` ou `POST_NAO_COMPARTILHAVEL`.
  - Na leitura, tudo é conferido de novo.
  - Sem comentários no `/p/`. `/p/` continua `noindex`. Menções viram texto simples.
- **Migração** idempotente com downgrade (molde de `e7f9a1c3b5d4_pessoas_visiveis_aceite.py`).
  - `down_revision` = saída de `alembic heads`. Se houver mais de uma cabeça: BLOCKED.
  - Não preenche dados.
- **Repositório público.** Nomes neutros nos testes ("Área A"). Nada de domínio, IP, IDs ou nomes reais.
- **Sem dependência nova.** Nunca ler `.env*`.
- **Testes da API:** em `apps/api`, um arquivo por comando:
  `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <arquivo> -q`.
- **Testes web:** junction temporária `cmd //c mklink //J node_modules "C:\dev\learnhouse-offline\apps\web\node_modules"` em `apps/web`.
  - Rodar `node --test <arquivo>` e `node node_modules/typescript/bin/tsc --noEmit -p .`. Os TS2307 de imagem já existem e não contam.
  - Remover a junction só com `cmd //c rmdir node_modules`.
  - Apagar `apps/web/AGENTS.md` e `CLAUDE.md` se forem gerados.
- **Textos novos** em pt, en e es.

## Review Focus

1. **Visitante buscando conteúdo por caminho esquecido.** Por exemplo `get_comment_count`, a busca de passagens, o feed `social.py`, `/api/og?tipo=discussao` de um post não compartilhável, ou o sitemap. Resultado esperado: nada, ou a imagem genérica. Testes nas Tasks 2 e 6.
2. **Post com leitura completa ligada que depois deixa de poder.** Casos: o autor desliga o compartilhamento, a área vira restrita, ou o post vira privado. O link volta à prévia, ou a 404 quando não é mais compartilhável. Teste na Task 4.
3. **Homens/Mulheres e áreas dos Discípulos** marcados `public` mas ligados a grupo de usuários nunca aparecem na vitrine. Teste na Task 3.
4. **Usuário logado não perde nada.** Lista, post, comentário e busca seguem iguais para quem tem conta, inclusive para o token de API. Teste na Task 2.
5. **Área sem `secao`/`ordem`** (o estado logo depois do deploy) aparece na mesma seção e ordem de hoje. Teste na Task 5.

---

### Task 1: Campos da área e do post (migração, modelos, validação)

**Files:**
- Create: `apps/api/migrations/versions/<rev>_n59_areas_leitura_completa.py`
- Create: `apps/api/src/services/communities/areas.py`
- Modify: `apps/api/src/db/communities/communities.py` (Community, CommunityUpdate, CommunityRead)
- Modify: `apps/api/src/db/communities/discussions.py` (Discussion)
- Modify: `apps/api/src/services/communities/communities.py` (`update_community` valida os campos novos)
- Test: `apps/api/src/tests/services/test_n59_areas.py`, `apps/api/src/tests/routers/test_n59_migration.py`

**Interfaces:**
- Produces:
  - Colunas `community.secao` (String(20), nulo), `community.ordem` (Integer, nulo), `community.frase` (String(90), nulo), `community.icone` (String(40), nulo), `community.cor` (String(20), nulo) e `discussion.leitura_completa_publica` (Boolean, `server_default=false`, não nulo).
  - Em `areas.py`: `SECOES: tuple[str, ...]`, `ICONES: tuple[str, ...]` (≈20 nomes de ícone de traço já usados no web), `CORES: tuple[str, ...]` (≈8 chaves), `FRASE_MAX = 90`, e `validar_campos_area(dados: dict) -> dict` (normaliza: tira espaços; `""` vira `None`). Levanta `HTTPException(400)` com mensagem em pt.

- [ ] **Step 1: testes que falham.**
  - `test_valida_secao_icone_cor_e_frase`: valores válidos passam. `secao="x"`, `icone="x"`, `cor="#fff"`, frase de 91 caracteres e frase com `<b>` dão 400.
  - `test_update_community_grava_campos_novos`: um admin atualiza e `CommunityRead` traz os cinco campos.
  - `test_migration_cria_colunas_n59`: sobe e desce a migração em SQLite e confere as colunas, no molde de `test_pessoas_visiveis_migration.py`.
- [ ] **Step 2:** rodar e ver FALHAR.
- [ ] **Step 3:** implementar a migração (`down_revision` = `alembic heads`), os modelos, `areas.py` e a chamada a `validar_campos_area` em `update_community`.
- [ ] **Step 4:** rodar os dois arquivos e ver PASSAR. Rodar também `test_communities_service.py` e `test_communities_router.py`.
- [ ] **Step 5: commit** `feat(n59): seção, ordem, frase, ícone e cor da área e leitura completa do post`.

### Task 2: Fechar a comunidade para o visitante (API)

**Files:**
- Modify: `apps/api/src/security/rbac/resource_access.py`
  - `_check_anonymous_read_access`: o tipo comunidade nega.
  - `community_read_clause_for_user` / `readable_communities_clause`: `user_id == 0` vira cláusula falsa.
- Modify: `apps/api/src/services/communities/communities.py`
  - `get_communities_by_org`: o ramo do visitante devolve `[]`.
  - `get_community_user_rights`: devolve `read=False` ao visitante.
- Modify: `apps/api/src/services/search/search.py` (`search_across_org`: o visitante não recebe comunidades nem discussões).
- Modify, reescrevendo para o comportamento novo: `apps/api/src/tests/services/test_comunidade_v5.py`, `test_search_restricted_communities.py`.
- Test: `apps/api/src/tests/services/test_n59_visitante.py`

**Interfaces:**
- Consumes: nada da Task 1.
- Produces: o visitante recebe 403/404 em comunidade, post e comentários; lista vazia; busca sem itens da comunidade.

- [ ] **Step 1: testes que falham** em `test_n59_visitante.py`, com área `public=True` e um post nela.
  - `test_visitante_nao_lista_areas` → `[]`.
  - `test_visitante_nao_le_area_nem_post_nem_comentarios`: `get_community`, `get_discussion`, `get_discussions_by_community`, `get_comments_by_discussion` e `get_comment_count` levantam `HTTPException` 401/403/404.
  - `test_visitante_busca_sem_comunidade`.
  - `test_visitante_sem_direito_de_leitura` (`read is False`).
  - `test_logado_continua_lendo_tudo`: um membro logado lê a lista, o post e os comentários como antes.
  - `test_token_de_api_continua_igual`.
  - `test_compartilhado_continua_aberto`: `get_shared_post` ainda devolve a prévia.
  - `test_curso_publico_continua_aberto` para visitante.
- [ ] **Step 2:** rodar e ver FALHAR.
- [ ] **Step 3:** implementar. Regra e cláusula SQL mudam juntas: os comentários do arquivo exigem a sincronia.
- [ ] **Step 4:** rodar `test_n59_visitante.py`, os dois arquivos reescritos, `test_discussion_visibility.py`, `test_communities_service.py`, `test_community_comments_votes_service.py` e `test_pessoas_visiveis.py` (um por comando) e ver PASSAR.
  - Procurar com Grep outros testes que usem `AnonymousUser` com comunidades e rodá-los.
- [ ] **Step 5: commit** `feat(n59): comunidade fechada para quem não tem login`.

### Task 3: Vitrine pública das áreas

**Files:**
- Modify: `apps/api/src/services/communities/areas.py` (adiciona `AreaVitrine` e `listar_vitrine`)
- Modify: `apps/api/src/routers/communities/communities.py` (`GET /org/{org_id}/vitrine`, sem login, com o limitador)
- Test: `apps/api/src/tests/services/test_n59_vitrine.py`

**Interfaces:**
- Consumes: os campos da Task 1.
- Produces: `class AreaVitrine(SQLModel)` com `community_uuid: str`, `name: str`, `secao`, `ordem`, `frase`, `icone`, `cor` (todos `Optional[...]`) e `thumbnail_image: str`. `async def listar_vitrine(db: AsyncSession, org_id: int) -> list[AreaVitrine]`, ordenada por fixada, depois `ordem` (nulos no fim), depois `creation_date`.

- [ ] **Step 1: testes que falham.**
  - `test_vitrine_so_areas_abertas`: `public` e sem grupo entra. Área com `UserGroupResource`, área com `course_id` e área `public=False` ficam fora.
  - `test_vitrine_ordem`: fixada, depois `ordem=1`, depois `ordem=2`, depois nulo mais antigo, depois nulo mais novo.
  - `test_vitrine_sem_conteudo`: a resposta tem só as 8 chaves.
  - `test_vitrine_rota_sem_login_e_limitada`: rota pelo cliente de teste sem cookie dá 200; a 121ª chamada em 60 s dá 429.
- [ ] **Step 2:** ver FALHAR.
- [ ] **Step 3:** implementar. O filtro de grupo segue o de `community_is_shareable` em `publicacao.py`; reaproveitar a função que ele usa, se houver.
- [ ] **Step 4:** ver PASSAR.
- [ ] **Step 5: commit** `feat(n59): vitrine pública das áreas abertas`.

### Task 4: Leitura completa opcional (API)

**Files:**
- Modify: `apps/api/src/services/communities/membros.py` (adiciona `set_leitura_completa`; `get_shared_post` devolve o conteúdo quando vale)
- Modify: `apps/api/src/routers/communities/membros.py` (`PUT /discussions/{discussion_uuid}/leitura-completa`)
- Modify: o modelo `SharedPostRead` (onde estiver definido) ganha `leitura_completa: bool = False` e `content: Optional[str] = None`
- Test: `apps/api/src/tests/services/test_n59_leitura_completa.py`

**Interfaces:**
- Consumes: `Discussion.leitura_completa_publica` (Task 1), `discussion_is_shareable` (`publicacao.py`), `is_adult` (`consentimento.py`).
- Produces: `async def set_leitura_completa(db, current_user, discussion_uuid: str, enabled: bool) -> dict` devolve `{"enabled": bool}`.
  - Quem não é o autor: 403.
  - Ligar sem ser compartilhável: 400 `POST_NAO_COMPARTILHAVEL`.
  - Autor não adulto: 400 `AUTOR_NAO_ADULTO`.
  - Desligar sempre funciona.

- [ ] **Step 1: testes que falham.**
  - `test_autor_adulto_liga_e_link_mostra_tudo`: `content` igual ao salvo e `leitura_completa=True`.
  - `test_nao_autor_recebe_403`.
  - `test_autor_sem_mes_de_nascimento_nao_liga` (`AUTOR_NAO_ADULTO`).
  - `test_post_nao_compartilhavel_nao_liga`: área de grupo, label `oracao` e `share_disabled`.
  - `test_ligado_mas_perdeu_condicao_volta_a_previa`, com três casos depois de ligado:
    - `share_disabled=True` dá 404;
    - autor passa a não ter mês de nascimento: prévia, com `content is None`;
    - post vira `private` dá 404.
  - `test_previa_continua_igual_sem_a_opcao`.
- [ ] **Step 2:** ver FALHAR.
- [ ] **Step 3:** implementar.
- [ ] **Step 4:** rodar este arquivo e `test_comunidade_v5.py` e ver PASSAR.
- [ ] **Step 5: commit** `feat(n59): autor pode liberar a leitura completa do post compartilhado`.

### Task 5: Ordem, seções e capa das áreas (web)

**Files:**
- Create: `apps/web/lib/communities/areas.ts`
- Create: `apps/web/lib/communities/areas.test.mjs`
- Create: `apps/web/components/Discipulei/Areas/CapaArea.tsx`
- Create: `apps/web/components/Discipulei/Areas/iconesArea.tsx` (mapa nome → componente de ícone, com os mesmos nomes de `ICONES`)
- Modify: `apps/web/lib/communities/audiencia.ts` (`agruparEmSecoes` usa `secao` e a ordem nova, e cai no cálculo de hoje quando `secao` é nulo)
- Modify: `apps/web/components/Objects/Communities/CommunityCard.tsx` (`CapaArea` quando não há `thumbnail_image`; frase sob o nome)
- Modify: `apps/web/components/Dashboard/Pages/Community/CommunityEditGeneral.tsx` (campos seção, ordem, frase, ícone e cor)
- Modify: os tipos da comunidade no web (onde `thumbnail_image` está tipado) e `apps/web/locales/{pt,en,es}.json`

**Interfaces:**
- Consumes: os campos da Task 1, vindos em `CommunityRead`.
- Produces:
  - Em `areas.ts`: `SECOES = ['comunidade','discipulos','homens_mulheres','desafios'] as const`, `ICONES: readonly string[]`, `CORES: Record<string, string>` (chave → cor CSS), `ordenarAreas<T extends AreaOrdenavel>(areas: T[]): T[]` e `agruparPorSecao<T>(areas: T[], secaoCalculada: (a: T) => string): { secao: string; areas: T[] }[]`.
  - `<CapaArea nome cor icone className? />`.

- [ ] **Step 1: testes que falham** em `areas.test.mjs`.
  - Ordem fixada → `ordem` → nulos por data.
  - Seções na ordem exata, e área sem `secao` cai em `secaoCalculada`.
  - Seção vazia não aparece.
  - **Paridade:** ler o texto de `apps/api/src/services/communities/areas.py` e conferir que `SECOES`, `ICONES` e as chaves de `CORES` são iguais às do TS.
- [ ] **Step 2:** ver FALHAR.
- [ ] **Step 3:** implementar.
  - `CapaArea` em 16:9, com o essencial no quadrado central.
  - Molde P&B do OG atual (nome em serifa sobre textura), com fundo ou faixa na cor e o ícone.
  - Sem rede, sem foto.
  - As cores da paleta têm contraste AA com o texto da capa.
- [ ] **Step 4:** `node --test lib/communities/areas.test.mjs` e todos os `*.test.mjs` de `lib/communities` passam. `tsc` não mostra erro novo.
- [ ] **Step 5: commit** `feat(n59): áreas por seção e ordem, com capa padrão e campos no painel`.

### Task 6: Página de entrada e fim do acesso do visitante (web)

**Files:**
- Create: `apps/web/components/Discipulei/Entrada/EntradaVisitante.tsx`
- Create: `apps/web/services/communities/vitrine.ts` (`obterVitrine(orgId)`)
- Modify: `apps/web/app/orgs/[orgslug]/(withmenu)/page.tsx`. Sem sessão: `EntradaVisitante` em cima e o `HomeClient` de cursos embaixo; o JSON-LD continua.
- Modify: as páginas `communities/page.tsx`, `community/[communityuuid]/page.tsx` e `.../discussion/[discussionuuid]/page.tsx` em `(withmenu)`. Sem sessão: `redirect` para o login com `next=` da rota pedida. Usar o parâmetro de volta que a tela de login já aceita; se não aceitar nenhum, acrescentar `next` com o mesmo cuidado de origem que o login já tem (só caminho interno começando com `/`).
- Modify: `apps/web/app/api/og/route.tsx`. `tipo=espaco` usa a vitrine e `tipo=discussao` usa o `/compartilhado`; sem acesso, imagem genérica.
- Modify: `apps/web/app/api/sitemap/route.ts` (para de listar comunidades e posts) e o `robots` das páginas da comunidade (`noindex`).
- Modify: `apps/web/locales/{pt,en,es}.json`
- Test: `apps/web/lib/discipulei/entrada.test.mjs` (funções puras extraídas: montar o destino do login com `next` seguro e escolher a fonte do OG)

**Interfaces:**
- Consumes: a vitrine (Task 3) e `agruparPorSecao`/`ordenarAreas`/`CapaArea` (Task 5).

- [ ] **Step 0: auditoria.** Com Grep, achar todo chamador web sem sessão de `getCommunities`, `getCommunity`, `getDiscussions`, `getDiscussion` e comentários, além de `/hoje` e `proxy.ts`. Listar no relatório o que cada um faz e o que foi ajustado. `proxy.ts` (cookie leva a `/hoje`) não muda.
- [ ] **Step 1: testes que falham.**
  - `destinoLogin('/community/x')` dá `/auth/login?next=%2Fcommunity%2Fx` (ou o parâmetro que o login usa).
  - `destinoLogin('https://evil')` e `destinoLogin('//evil')` caem em `/`.
  - `fonteOg('discussao')` aponta para o compartilhado.
- [ ] **Step 2:** ver FALHAR.
- [ ] **Step 3:** implementar.
  - A página de entrada tem uma chamada curta ("O Discipulei é…"), as seções e áreas da vitrine com capa e frase, e "Entrar" / "Criar conta".
  - Mobile primeiro (casca Capacitor).
- [ ] **Step 4:** os testes passam e `tsc` não mostra erro novo.
- [ ] **Step 5: commit** `feat(n59): página de entrada para visitantes e comunidade só com login`.

### Task 7: Leitura completa no link e opção do autor (web)

**Files:**
- Modify: `apps/web/components/Discipulei/Compartilhar/PostCompartilhado*`. Com `leitura_completa`, renderiza `content` com o leitor só-leitura já usado nas páginas de post: menções como texto simples, sem comentários, com o convite "Entre ou crie sua conta para comentar" no fim. Sem a opção, a prévia continua igual.
- Modify: `apps/web/services/communities/membros.ts` (`definirLeituraCompleta(uuid, enabled)` e o tipo de `SharedPostRead`)
- Modify: o menu do post onde já existe o liga/desliga do compartilhamento (achar pelo uso de `/compartilhamento`): nova opção "Liberar leitura completa para quem não tem conta", com a explicação; escondida quando o compartilhamento está desligado; mostra o motivo para `AUTOR_NAO_ADULTO` e `POST_NAO_COMPARTILHAVEL`.
- Modify: `apps/web/locales/{pt,en,es}.json`
- Test: `apps/web/lib/discipulei/leituraCompleta.test.mjs` (funções puras: `mensagemDoErro(detail)` e o conversor que troca menções por texto, se ficar no web)

**Interfaces:**
- Consumes: Task 4 (`PUT /discussions/{uuid}/leitura-completa` e os campos novos de `SharedPostRead`).

- [ ] **Step 1: testes que falham.**
  - `mensagemDoErro('AUTOR_NAO_ADULTO')` e `mensagemDoErro('POST_NAO_COMPARTILHAVEL')` devolvem chaves de texto distintas.
  - O conversor de menções devolve o nome sem link.
- [ ] **Step 2:** ver FALHAR.
- [ ] **Step 3:** implementar. `/p/` continua `noindex`.
- [ ] **Step 4:** os testes passam e `tsc` não mostra erro novo.
- [ ] **Step 5: commit** `feat(n59): link compartilhado mostra o post inteiro quando o autor libera`.

### Task 8: Lista do dono e rodada final

**Files:**
- Modify: `docs/superpowers/specs/2026-12-22-n59-entrada-e-areas-design.md`. Acrescentar a linha final "Implementado em <data>; ver plano" e confirmar a §9, incluindo a lista de ícones e cores que o dono escolhe.

- [ ] **Step 1:** rodar, um por comando, todos os arquivos de teste da API tocados ou criados nas Tasks 1–4. Rodar também `test_comunidade_social.py`, `test_discussion_visibility.py` e `test_search_restricted_communities.py`.
- [ ] **Step 2:** rodar todos os `*.test.mjs` criados ou tocados e o `tsc`.
- [ ] **Step 3:** limpar a junction, `AGENTS.md` e `CLAUDE.md`.
- [ ] **Step 4: commit** `docs(n59): lista do dono e fechamento`.
