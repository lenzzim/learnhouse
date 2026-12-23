# MCP do Discipulei — conexão de assistentes (N58, Parte 2) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Pessoa adulta conecta o próprio assistente (Claude, Muse ou outro cliente MCP com OAuth) à sua conta, libera área por área, e o assistente lê o Caderno, lê/edita os próprios posts, publica, programa e (líder) publica avisos; tela "Assistentes conectados" para ver e desconectar.

**Architecture:** Servidor MCP do SDK oficial `mcp` (Python, v2) montado dentro da API FastAPI, com o servidor de autorização OAuth do próprio SDK. O Discipulei implementa o provedor (clientes, pedidos, códigos e tokens no banco, tokens só como hash) e a tela de consentimento no site. Cada ferramenta resolve a conexão pelo token, revalida a pessoa e chama os serviços das telas (inclusive o agendador/publicador da Parte 1).

**Tech Stack:** FastAPI 0.141 + SQLModel + Alembic, `mcp==2.4.0` (dependência aprovada pelo dono em 21/12/2026), Next.js 16, pytest, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-21-mcp-e-posts-programados-design.md` (§7, §8, §9, §10). **Pré-requisito:** Parte 1 (`docs/superpowers/plans/2026-12-21-posts-programados-avisos.md`) concluída na mesma branch.

## Global Constraints

- Escopos (exatos): `caderno.ler`, `posts.meus`, `posts.publicar`, `avisos.publicar`. Nenhuma ferramenta exclui nada.
- Elegível = `user_id in consented_user_ids(db, org_id, [user_id])` (adulto, aceite vigente, membro). Checado na tela de conectar **e a cada chamada**; inelegível na chamada → recusa e desativa a conexão (`revoked_at`, motivo `inelegivel`).
- Conexão presa à org em que foi autorizada; nenhuma ferramenta recebe org.
- Tokens: acesso **1 h**, renovação **30 dias** trocado a cada uso (o antigo é revogado; reuso de renovação revogada revoga a conexão inteira). Código de autorização: **5 min**, uso único, ≥ 160 bits. Pedido de autorização pendente: **10 min**. Tudo guardado **só como hash SHA-256**; nunca em log.
- PKCE obrigatório (o SDK faz); cadastro dinâmico de cliente ligado.
- Limites: por pessoa, via MCP, por dia civil de Brasília: **20** publicações/programações (inclui avisos e `publicar_nota_do_caderno`), **10** imagens; **60 chamadas/minuto por conexão** (em memória — produção roda um container só; documentar no docstring). Avisos: o limite de 3/espaço/dia da Parte 1 vale igual.
- Entradas de texto em Markdown → JSON Tiptap no servidor; saídas em Markdown (`tiptap_to_markdown`). Imagem só em base64, `image/png|image/jpeg|image/webp`, ≤ **5 MB**, assinatura do arquivo conferida; sem buscar URL.
- Ferramentas só devolvem dados da própria pessoa e nomes de espaços. `publicar_nota_do_caderno` exige `posts.publicar` **e** `caderno.ler` e nunca devolve o texto da nota.
- `editar_post` com texto e/ou imagem = **uma** edição no limite existente (`max_edits = 2`).
- Nomes e descrições de ferramentas e mensagens de erro em português, curtas e acionáveis.
- Desligado por padrão: só monta com `DISCIPULEI_MCP=1` **e** `DISCIPULEI_PUBLIC_URL` definido (sem valor padrão no código; repositório público).
- Registro das ações: tabela própria `mcp_action` (o `record_audit_event` existente é reservado a ações de estudante, ver docstring dele — desvio do spec §7.8 registrado aqui).
- Texto da tela de conectar é rascunho até revisão jurídica: constante `TEXTO_CONECTAR_E_RASCUNHO = True` (molde de `CONSENT_TEXT_IS_DRAFT`).
- Schema só por migration idempotente com downgrade; `down_revision` = cabeça atual da branch (a migration da Parte 1, `b2d4f6a8c0e1`, salvo rebase). Nunca ler `.env*`. Sem dependência nova além de `mcp`; se `mcp==2.4.0` conflitar com as versões fixadas (fastapi/starlette/pydantic), parar com BLOCKED.
- Testes API: um arquivo por comando com `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest`. Web: junction temporária de `node_modules`, removida no fim.

## Review Focus

1. Pessoa que revoga o aceite, sai da org ou vira inelegível depois de conectar: a próxima chamada é recusada e a conexão aparece desconectada — teste na Task 4.
2. Token de outra conexão/pessoa nunca alcança dados alheios (post de outro autor por uuid, nota de outra pessoa por uuid) — "não encontrado", igual a inexistente — testes nas Tasks 5 e 7.
3. Assistente pede escopo que a pessoa não marcou (ex.: tenta `caderno_buscar` só com `posts.publicar`) → erro de permissão claro, sem dado — teste na Task 4.
4. Markdown com HTML cru, `javascript:` em link ou imagem embutida não vira conteúdo ativo no post — teste na Task 6.
5. Desconectar na tela invalida na hora tokens de acesso **e** de renovação já emitidos — teste na Task 3.

---

### Task 1: Dependência, configuração e modelos

**Files:**
- Modify: `apps/api/pyproject.toml` (+ lockfile do projeto, se `uv lock` funcionar; senão registrar no relatório)
- Create: `apps/api/src/db/mcp.py`, `apps/api/src/services/mcp/__init__.py`, `apps/api/src/services/mcp/config.py`
- Create: `apps/api/migrations/versions/c3e5a7b9d1f2_mcp_assistentes.py`
- Test: `apps/api/src/tests/services/test_mcp_modelos.py`, `apps/api/src/tests/routers/test_mcp_migration_c3e5a7b9d1f2.py`

**Interfaces:**
- Produces (`services/mcp/config.py`): `ESCOPO_CADERNO="caderno.ler"`, `ESCOPO_POSTS_MEUS="posts.meus"`, `ESCOPO_PUBLICAR="posts.publicar"`, `ESCOPO_AVISOS="avisos.publicar"`, `ESCOPOS=(...)`, `ACESSO_TTL=3600`, `RENOVACAO_TTL=30*86400`, `CODIGO_TTL=300`, `PEDIDO_TTL=600`, `LIMITE_PUBLICACOES_DIA=20`, `LIMITE_IMAGENS_DIA=10`, `LIMITE_CHAMADAS_MINUTO=60`, `IMAGEM_MAX_BYTES=5*1024*1024`, `TEXTO_CONECTAR_E_RASCUNHO=True`; `def mcp_ligado() -> bool`; `def url_publica() -> Optional[str]` (env `DISCIPULEI_PUBLIC_URL`, sem barra final); `def hash_token(t: str) -> str` (sha256 hex).
- Produces (`db/mcp.py`), tabelas:
  - `mcp_client`: `id`, `client_id` (único), `client_info` (JSON, como o SDK entrega), `created_at`.
  - `mcp_auth_request`: `id`, `request_uuid` (único), `client_id`, `params` (JSON: redirect_uri, redirect_uri_provided_explicitly, state, code_challenge, scopes pedidos, resource), `expires_at`, `used_at`.
  - `mcp_connection`: `id`, `connection_uuid` (único), `user_id` (FK CASCADE), `org_id` (FK CASCADE), `client_id`, `client_name` (String(120), não confiável), `redirect_host`, `scopes` (JSON lista), `created_at`, `last_used_at`, `revoked_at`, `revoked_reason` (`usuario` | `inelegivel` | `reuso_renovacao`).
  - `mcp_auth_code`: `id`, `code_hash` (único), `connection_id` (FK CASCADE), `client_id`, `redirect_uri`, `redirect_uri_provided_explicitly`, `code_challenge`, `scopes`, `resource`, `expires_at`, `used_at`.
  - `mcp_token`: `id`, `token_hash` (único), `kind` (`acesso` | `renovacao`), `connection_id` (FK CASCADE), `client_id`, `scopes`, `resource`, `expires_at`, `revoked_at`.
  - `mcp_action`: `id`, `connection_id` (FK CASCADE), `user_id`, `org_id`, `action` (String(30): `publicar`, `agendar`, `aviso`, `editar_post`, `editar_programado`, `cancelar_programado`, `imagem`), `target_uuid`, `created_at` (UTC ISO). Índice `(user_id, action, created_at)`.
  - `scheduled_post_image`: `id`, `scheduled_post_id` (FK `scheduled_post.id` CASCADE), `storage_key`, `mime`, `size`, `created_at`.

- [ ] **Step 1:** Adicionar `"mcp==2.4.0"` às dependências; instalar no venv de testes (`C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pip install mcp==2.4.0`) e conferir `pip check` sem conflitos (conflito → BLOCKED). Tentar `uv lock` em `apps/api`; se não rodar, registrar no relatório.
- [ ] **Step 2: Testes que falham**: roundtrip de cada modelo; `hash_token("x") == sha256("x").hexdigest()`; `mcp_ligado()` falso sem env e sem `DISCIPULEI_PUBLIC_URL`; migration cria e (downgrade) remove as 7 tabelas, upgrade duas vezes não falha.
- [ ] **Step 3:** Rodar; esperado FAIL.
- [ ] **Step 4:** Implementar.
- [ ] **Step 5:** Rodar os dois arquivos; PASS. Commit `feat(mcp): dependência, configuração e modelos`.

### Task 2: Provedor OAuth

**Files:**
- Create: `apps/api/src/services/mcp/oauth_provider.py`
- Test: `apps/api/src/tests/services/test_mcp_oauth.py`

**Interfaces:**
- Consumes: Task 1; tipos do SDK `mcp.server.auth.provider` (`OAuthAuthorizationServerProvider`, `AuthorizationParams`, `AuthorizationCode`, `RefreshToken`, `AccessToken`, `AuthorizeError`, `TokenError`) e `mcp.shared.auth` (`OAuthClientInformationFull`, `OAuthToken`).
- Produces: `class DiscipuleiOAuthProvider(OAuthAuthorizationServerProvider[AuthorizationCode, RefreshToken, AccessToken])` com sessão de banco por chamada (`_async_session_factory`), implementando: `get_client`, `register_client`, `authorize` (grava `mcp_auth_request` e devolve `f"{url_publica()}/assistentes/conectar?pedido={request_uuid}"`), `load_authorization_code`, `exchange_authorization_code` (marca usado; emite acesso + renovação ligados à conexão), `load_refresh_token`, `exchange_refresh_token` (rotação; reuso de revogado → revoga conexão com `reuso_renovacao`), `load_access_token` (devolve `AccessToken` com `subject=connection_uuid`, `scopes` e `resource` da conexão; `None` se expirado, revogado ou conexão revogada), `revoke_token`.
- Produces (usado pela Task 3): `async def emitir_codigo(db, conexao: McpConnection, pedido: McpAuthRequest) -> str` (devolve o código em claro uma única vez).

- [ ] **Step 1: Testes que falham**: `test_authorize_grava_pedido_e_aponta_para_o_site`; `test_codigo_uso_unico_e_expira`; `test_troca_codigo_emite_acesso_e_renovacao_com_hash` (nada em claro no banco); `test_renovacao_rotaciona_e_reuso_revoga_conexao`; `test_load_access_token_nega_expirado_revogado_ou_conexao_revogada`; `test_revoke_token`.
- [ ] **Step 2:** Rodar; FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(mcp): provedor OAuth com tokens em hash`.

### Task 3: Consentimento e conexões (API)

**Files:**
- Create: `apps/api/src/services/mcp/conexoes.py`, `apps/api/src/routers/assistentes.py` (registrar em `router.py`, prefixo `/assistentes`)
- Test: `apps/api/src/tests/services/test_mcp_conexoes.py`

**Interfaces:**
- Consumes: Task 2 (`emitir_codigo`); `consented_user_ids`; `eh_lider_do_espaco` (Parte 1) para saber se a pessoa é líder de algum espaço da org.
- Produces (rotas autenticadas pela sessão normal do site):
  - `GET /assistentes/pedidos/{request_uuid}?org_id=` → `PedidoRead(client_name, redirect_host, elegivel: bool, lider: bool, escopos_oferecidos: list[str], texto_e_rascunho: bool)`; pedido expirado/usado → 404. `escopos_oferecidos` = os 4, sem `avisos.publicar` se não for líder.
  - `POST /assistentes/pedidos/{request_uuid}/aprovar` body `{org_id, escopos: list[str]}` → `{redirect_url}` (`redirect_uri?code=...&state=...`); inelegível → 403; `escopos` vazio ou fora de `escopos_oferecidos` → 422. Cria `mcp_connection` e código.
  - `POST /assistentes/pedidos/{request_uuid}/recusar` → `{redirect_url}` com `error=access_denied&state=...`.
  - `GET /assistentes?org_id=` → lista `ConexaoRead(connection_uuid, client_name, escopos, created_at, last_used_at, ativa: bool, revoked_reason)` só da pessoa.
  - `POST /assistentes/{connection_uuid}/desconectar` → revoga conexão (`usuario`) e todos os tokens dela; de outra pessoa → 404.
- Produces (serviço): `async def pessoa_elegivel(db, org_id: int, user_id: int) -> bool`; `async def lider_de_algum_espaco(db, org_id: int, user_id: int) -> bool`.

- [ ] **Step 1: Testes que falham**: `test_menor_sem_idade_sem_aceite_revogado_nao_aprovam` (parametrizado, 403 e `elegivel=False`); `test_avisos_so_oferecido_a_lider`; `test_aprovar_cria_conexao_e_redireciona_com_codigo_e_state`; `test_escopo_nao_oferecido_da_422`; `test_recusar_redireciona_access_denied`; `test_lista_so_minhas_conexoes`; `test_desconectar_invalida_acesso_e_renovacao_ja_emitidos` (após desconectar, `load_access_token` e `load_refresh_token` → `None`).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(mcp): consentimento e lista de assistentes conectados`.

### Task 4: Servidor MCP montado, guarda por chamada e fluxo de ponta a ponta

**Files:**
- Create: `apps/api/src/services/mcp/servidor.py`
- Modify: `apps/api/app.py` (montar quando `mcp_ligado()`; o `lifespan` da app entra em `mcp.session_manager.run()` — sub-app montada não roda o próprio lifespan), `docker/nginx.conf` (encaminhar à API, porta 9000, os caminhos `.well-known` de OAuth/MCP e os caminhos do servidor que ficarem fora de `/api/v1`)
- Test: `apps/api/src/tests/services/test_mcp_servidor.py`

**Interfaces:**
- Consumes: Tasks 1–3; `MCPServer` (`mcp.server`), `AuthSettings`/`ClientRegistrationOptions`/`RevocationOptions` (`mcp.server.auth.settings`), `get_access_token` (`mcp.server.auth.middleware.auth_context`).
- Produces:
  - `mcp_server: MCPServer` ("Discipulei") com `auth_server_provider=DiscipuleiOAuthProvider()`, `AuthSettings(issuer_url=…, resource_server_url=…, client_registration_options=ClientRegistrationOptions(enabled=True, valid_scopes=list(ESCOPOS), default_scopes=[]), revocation_options=RevocationOptions(enabled=True), validate_token_resource=True)`. URLs derivadas de `url_publica()`; endpoint MCP em `{url_publica()}/api/v1/mcp` (ou caminho equivalente que o SDK exija — registrar a escolha no docstring). As rotas de descoberta exigidas (`/.well-known/oauth-protected-resource…` e `/.well-known/oauth-authorization-server…`) precisam responder no caminho que os clientes buscam a partir da raiz do domínio; se o SDK só as servir sob o ponto de montagem, expor rotas na raiz que devolvem o mesmo documento.
  - Proteção de DNS rebinding: `TransportSecuritySettings` com `allowed_hosts`/`allowed_origins` derivados de `url_publica()` (e `localhost` só nos testes).
  - `@dataclass class ContextoMcp: user: PublicUser; user_id: int; org_id: int; connection_id: int; connection_uuid: str; escopos: set[str]`.
  - `async def contexto(db, *escopos_exigidos: str) -> ContextoMcp` — lê `get_access_token()`, carrega conexão ativa, confere escopos (faltando → `PermissionError("Esta ação precisa da permissão “{área}”. Desconecte e conecte de novo liberando essa área.")`), `pessoa_elegivel` (falso → revoga com `inelegivel` e recusa), limite por minuto, atualiza `last_used_at` no máximo 1×/min.
  - `async def registrar_acao(db, ctx: ContextoMcp, action: str, target_uuid: str) -> None` e `async def acoes_no_dia(db, user_id: int, actions: tuple[str, ...], dia: date) -> int` (dia de Brasília).
  - Ferramenta provisória `quem_sou()` (sem escopo extra) devolvendo `{nome, areas}` — fica como diagnóstico.

- [ ] **Step 1: Testes que falham**:
  - `test_fluxo_completo_registra_autoriza_aprova_troca_e_chama`: com a app FastAPI via `httpx.ASGITransport` (ambiente com `DISCIPULEI_MCP=1`, `DISCIPULEI_PUBLIC_URL=https://exemplo.test`): descoberta dos metadados → `/register` → `/authorize` (PKCE) devolve redirecionamento para `/assistentes/conectar?pedido=` → `POST /api/v1/assistentes/pedidos/{p}/aprovar` como a pessoa logada → `/token` → cliente MCP do SDK (`ClientSession` sobre streamable HTTP) com o bearer → `tools/list` contém `quem_sou` e `tools/call quem_sou` devolve as áreas aprovadas.
  - `test_sem_token_401_com_www_authenticate_apontando_metadados`.
  - `test_escopo_faltando_da_erro_claro`.
  - `test_pessoa_que_revogou_aceite_e_recusada_e_conexao_desativada`.
  - `test_limite_por_minuto` (61ª chamada recusada).
  - `test_desligado_sem_env_nao_monta` (`/api/v1/mcp` → 404).
- [ ] **Step 2:** FAIL. **Step 3:** Implementar (montagem, lifespan, nginx). **Step 4:** PASS + `test_comunidade_social.py` (regressão da app).
- [ ] **Step 5:** Commit `feat(mcp): servidor MCP montado com OAuth e guarda por chamada`.

### Task 5: Ferramentas de leitura

**Files:**
- Create: `apps/api/src/services/mcp/ferramentas_leitura.py` (registradas em `mcp_server`)
- Test: `apps/api/src/tests/services/test_mcp_leitura.py`

**Interfaces:**
- Consumes: `contexto`; serviços do Caderno (`services/notes`: TCD por dia, notas do dia, busca, leitura; `tiptap_to_markdown`); `get_discussions_by_community`/consultas de `Discussion` por autor.
- Produces (ferramentas; datas `AAAA-MM-DD`; `post`/`nota`/`programado`/`espaco` = uuids):
  - `caderno_tempo_com_deus(data)` → `{nota, titulo, texto, data}` ou `{encontrado: false}` — `caderno.ler`. **Não cria** TCD (só lê).
  - `caderno_notas_do_dia(data)` → lista `{nota, titulo, tipo}` — `caderno.ler`.
  - `caderno_buscar(texto, limite=10)` → lista `{nota, titulo, trecho}` (máx. 25; sem lixeira) — `caderno.ler`.
  - `caderno_ler_nota(nota)` → `{nota, titulo, texto, data}` — `caderno.ler`; nota de outra pessoa ou na lixeira → "Nota não encontrada".
  - `meus_posts(espaco=None, limite=20)` → lista `{post, titulo, espaco, criado_em, edicoes_restantes}` (máx. 50) — `posts.meus`.
  - `ler_post(post)` → `{post, titulo, texto, espaco, edicoes_restantes, fixado}` — `posts.meus`; post de outro autor → "Post não encontrado".
  - `meus_programados()` → lista de `ScheduledPostRead` resumido (horário local) — `posts.meus`.
- Nenhuma ferramenta devolve comentários, reações com nomes ou dados de outros autores.

- [ ] **Step 1: Testes que falham** (chamar as ferramentas pela função registrada, com `contexto` simulado por token real emitido pelo provedor): uma por ferramenta, incluindo `test_nota_e_post_de_outra_pessoa_dao_nao_encontrado` e `test_tcd_inexistente_nao_e_criado`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(mcp): ferramentas de leitura do Caderno e dos meus posts`.

### Task 6: Conversor Markdown → Tiptap

**Files:**
- Create: `apps/api/src/services/mcp/markdown_tiptap.py`
- Test: `apps/api/src/tests/services/test_markdown_tiptap.py`

**Interfaces:**
- Produces: `def markdown_para_tiptap(md: str) -> str` (JSON string no formato que `create_discussion`/`update_discussion` gravam hoje; conferir o formato num post existente nos testes) — subconjunto: parágrafos, títulos `#`–`###`, `**negrito**`, `*itálico*`, listas `-`/`1.`, citações `>`, links `[t](https://…)`. Sem dependência nova (parser próprio, linha a linha + inline por regex). HTML cru vira texto literal; link só `http(s)://`/`mailto:` (outros viram texto); imagem Markdown `![](…)` vira texto (imagens só por `imagem_base64`). Limite de 50.000 caracteres (acima → `ValueError("Texto longo demais")`).

- [ ] **Step 1: Testes que falham**: um caso por construção; `test_ida_e_volta_preserva_texto` (`tiptap_to_markdown(markdown_para_tiptap(md))` mantém o conteúdo de um devocional típico com referências "Jo 3:16"); `test_html_cru_e_javascript_viram_texto`; `test_texto_longo_demais`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS.
- [ ] **Step 5:** Commit `feat(mcp): conversor de Markdown para o editor`.

### Task 7: Ferramentas de escrita e imagens

**Files:**
- Create: `apps/api/src/services/mcp/ferramentas_escrita.py`, `apps/api/src/services/mcp/imagens.py`
- Modify: `apps/api/src/services/communities/publicador.py` (na publicação, materializar `scheduled_post_image` como anexos do post e acrescentar os nós de imagem ao fim do conteúdo, mesmo caminho dos anexos copiados por `publish_note`)
- Test: `apps/api/src/tests/services/test_mcp_escrita.py`

**Interfaces:**
- Consumes: Tasks 4–6; Parte 1 (`agendar_post`, `editar_programado`, `cancelar_programado`, `listar_meus_programados`, `eh_lider_do_espaco`); `update_discussion`; armazenamento de anexos de discussion existente (`services/notes/attachments.py`).
- Produces (`imagens.py`): `def validar_imagem(b64: str, tipo: str) -> bytes` (decodifica, ≤ 5 MB, assinatura PNG/JPEG/WEBP bate com `tipo`, senão `ValueError` com mensagem curta); `async def guardar_imagem_de_programado(db, sp, dados, tipo) -> None`; `async def anexar_imagem_ao_post(db, discussion, dados, tipo) -> str` (devolve o conteúdo Tiptap com o nó de imagem ao fim).
- Produces (ferramentas; `quando` = `AAAA-MM-DDTHH:MM` em Brasília ou ausente = agora; toda escrita chama `registrar_acao`):
  - `espacos_onde_posso_publicar()` → lista `{espaco, nome, posso_aviso}` — `posts.publicar`.
  - `publicar_post(espaco, titulo, texto, quando=None)` → `{programado, status, post?, quando_local?}` — `posts.publicar`; via `agendar_post(created_via="mcp", connection_id=…, imediato=quando is None)`; conta em `LIMITE_PUBLICACOES_DIA`.
  - `publicar_nota_do_caderno(nota, espaco, quando=None)` — `posts.publicar` + `caderno.ler`; via `agendar_post(note_uuid=…)`; resposta sem o texto da nota.
  - `editar_programado(programado, titulo=None, texto=None, quando=None)` — `posts.publicar`; se era `nota` e veio `texto`, resposta inclui `"aviso": "Este programado deixou de acompanhar a nota e vai sair com o texto revisado."`.
  - `cancelar_programado(programado)` — `posts.publicar`.
  - `anexar_imagem(programado, imagem_base64, tipo)` — `posts.publicar`; só `pendente`; conta em `LIMITE_IMAGENS_DIA`.
  - `editar_post(post, titulo=None, texto=None, imagem_base64=None, tipo=None)` — `posts.meus`; uma única chamada a `update_discussion` (uma edição); imagem conta no limite de imagens; sem edições restantes → "Limite de edições deste post atingido".
  - `publicar_aviso(espaco, titulo, texto, quando=None)` — `avisos.publicar`; `agendar_post(is_aviso=True, …)`; não líder → "Só líderes deste espaço publicam avisos".
- Limites diários contados por `acoes_no_dia` no dia de Brasília **no momento da chamada**: `publicar`+`agendar`+`aviso` ≤ 20; `imagem` ≤ 10. Excedido → "Limite diário do assistente atingido; tente amanhã ou use o app".

- [ ] **Step 0 (herdado da revisão final da Parte 1):** em `services/communities/programados.py` (`agendar_post`), aplicar `validate_label` só quando `source == SOURCE_TEXTO`; para `nota`, guardar o label como veio (vazio fica vazio), para `publish_note` escolher o padrão (`devocional` no TCD). Teste `test_agendar_tcd_sem_label_sai_como_devocional` (falha antes, passa depois).
- [ ] **Step 1: Testes que falham**: `test_publicar_agora_e_programado`; `test_publicar_nota_exige_area_do_caderno` (só `posts.publicar` → erro de permissão); `test_editar_programado_de_nota_vira_texto_e_avisa`; `test_editar_post_texto_e_imagem_conta_uma_edicao`; `test_post_de_outro_autor_nao_encontrado`; `test_aviso_so_lider`; `test_limite_diario_20_e_imagens_10_por_dia_brasilia`; `test_imagem_invalida_ou_grande` (tipo trocado, > 5 MB, base64 quebrado); `test_imagem_de_programado_sai_no_post`; `test_cada_escrita_registra_acao`.
- [ ] **Step 2:** FAIL. **Step 3:** Implementar. **Step 4:** PASS + `test_posts_programados.py`.
- [ ] **Step 5:** Commit `feat(mcp): ferramentas de publicação, edição, avisos e imagens`.

### Task 8: Web — conectar e assistentes conectados

**Files:**
- Create: `apps/web/lib/discipulei/assistentes.ts` (sem imports), `apps/web/tests/assistentes.test.mjs`, `apps/web/services/assistentes.ts`, `apps/web/components/Discipulei/Assistentes/Conectar.tsx`, `apps/web/components/Discipulei/Assistentes/Conectados.tsx`, `apps/web/app/orgs/[orgslug]/(withmenu)/assistentes/page.tsx`, `apps/web/app/orgs/[orgslug]/(withmenu)/assistentes/conectar/page.tsx`
- Modify: entrada "Assistentes conectados" nas configurações do perfil/conta; `apps/web/locales/{pt,en,es}.json`

**Interfaces:**
- Consumes: rotas da Task 3.
- Produces (`lib/discipulei/assistentes.ts`): `const AREAS = [{escopo:'caderno.ler', chave:'assistentes.area.caderno'}, {escopo:'posts.meus', chave:'assistentes.area.meus_posts'}, {escopo:'posts.publicar', chave:'assistentes.area.publicar'}, {escopo:'avisos.publicar', chave:'assistentes.area.avisos'}]`; `function areasVisiveis(oferecidos: string[]): typeof AREAS`; `function podeEnviar(marcados: string[]): boolean` (≥ 1).
- Conectar: exige login (sem sessão → login com retorno para a mesma URL); inelegível → mensagem `assistentes.inelegivel` sem botões de permitir; senão: "{nome} se apresenta como um assistente e quer acessar sua conta", domínio de retorno, caixas **desmarcadas** por padrão, aviso destacado do Caderno (`assistentes.aviso_caderno`: as anotações vão para o serviço de IA escolhido, fora do Discipulei) visível quando a caixa do Caderno é marcada, selo "rascunho" se `texto_e_rascunho`; Permitir (desabilitado sem área marcada) → `window.location = redirect_url`; Cancelar → recusar.
- Conectados: lista com nome, áreas (rótulos), conectado em, último uso, estado; Desconectar com confirmação; vazio explica como conectar (endereço da MCP = `{origem}/api/v1/mcp`, com botão copiar).

- [ ] **Step 1: Teste que falha**: `areasVisiveis` sem `avisos.publicar` oculta avisos; `podeEnviar([])` falso; todas as chaves `assistentes.*` existem em pt, en, es.
- [ ] **Step 2:** Junction; `node --test tests/assistentes.test.mjs`; FAIL. **Step 3:** Implementar.
- [ ] **Step 4:** PASS; `tsc` sem erros novos; smoke headless com API falsa: conectar (inelegível, líder, não líder), permitir redireciona, lista, desconectar; 0 erros de console.
- [ ] **Step 5:** Commit `feat(mcp): telas de conectar e de assistentes conectados`. Remover junction e arquivos gerados.

### Task 9: Documentação e verificação final

**Files:**
- Modify: spec (linha final: "Parte 2 implementada em {data}; ligar `DISCIPULEI_MCP=1` e `DISCIPULEI_PUBLIC_URL` no Coolify após backup; texto da tela de conectar aguarda jurídico.")
- Create: `docs/discipulei/mcp-conectar.md` — passo a passo para a pessoa conectar no Claude (conector personalizado com o endereço da MCP), sem domínio real hardcoded além do público do produto se já estiver em docs existentes.

- [ ] **Step 1:** Rodar, um por comando: `test_mcp_modelos.py`, migration, `test_mcp_oauth.py`, `test_mcp_conexoes.py`, `test_mcp_servidor.py`, `test_mcp_leitura.py`, `test_markdown_tiptap.py`, `test_mcp_escrita.py`, `test_posts_programados.py`, `test_comunidade_social.py`; PASS.
- [ ] **Step 2:** Commit `docs(mcp): parte 2 implementada e guia de conexão`.
