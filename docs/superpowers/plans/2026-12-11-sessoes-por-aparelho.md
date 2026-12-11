# Sessões por aparelho — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cada login vira uma sessão própria (família de tokens): sair num aparelho não tira os outros, existe "sair de todos os aparelhos", reuso de refresh token derruba só a família onde aconteceu, o app ganha `/auth/app/*` com refresh no corpo, e o CORS aceita as origens locais do app só com Bearer.

**Architecture:** Todo token (access e refresh) ganha o claim `fam` (id aleatório da sessão) e `cli` (`"web"` ou `"app"`). A revogação por família é uma chave no Redis (`jwt_family_revoked:<fam>`), ao lado do corte por usuário que já existe (`jwt_revoked_before:<user_id>`), que continua valendo para "sair de todos" e troca de senha. A rotação do refresh sai do handler `/auth/refresh` para uma função compartilhada, usada pelo cookie (site) e pelo corpo (app). Um middleware ASGI na frente do `CORSMiddleware` responde às origens do app sem credenciais e tira o `Cookie` desses pedidos.

**Tech Stack:** FastAPI + PyJWT + Redis (pytest com SQLite em memória e um Redis falso em memória escrito no teste); Next.js + react-i18next (só tela).

**Spec:** `docs/superpowers/specs/2026-12-11-caderno-offline-design.md` §6.4 (autenticação do app, revogação, CORS) e §6.8 (segurança). Roteiro: `docs/superpowers/plans/2026-12-11-caderno-offline-roteiro.md`, parte 3.

## Global Constraints

- Worktree `C:\dev\learnhouse-offline`, branch `caderno-offline`. Commits na branch, **sem push** (publicar é decisão do dono). Sem migração de banco nesta parte.
- Nenhuma dependência nova (sem `fakeredis`: o Redis falso é uma classe de teste).
- **Compatibilidade:** tokens emitidos antes do deploy não têm `fam`. Eles continuam valendo até expirar; logout com um deles revoga tudo do usuário (como hoje); o primeiro refresh com um deles já devolve um par com `fam` novo.
- Troca de senha continua derrubando todas as sessões, inclusive as do app (`password_changed_at` e `revoke_user_sessions_before`, como hoje).
- Redis fora do ar: mesma postura de hoje (falha aberta; os tokens ainda respeitam `exp` e `password_changed_at`).
- Origens do app, exatas: `https://localhost` (Android) e `capacitor://localhost` (iOS). Nunca com `Access-Control-Allow-Credentials`.
- `localhost`/`127.0.0.1` na regex com credenciais do modo `single` só com `general_config.development_mode` verdadeiro.
- Logs sem token (padrão de `_log_refresh_outcome`).
- Textos novos em `pt`, `en`, `es` e `ar` (`apps/web/locales/*.json`; `ar` usa o inglês). O dono revisa antes de publicar.
- Comandos:
  - pytest: `cd apps/api && /c/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <alvo> -q -p no:cacheprovider < /dev/null`
  - conjunto de autenticação (gate de cada tarefa da API): `src/tests/routers/test_auth_router.py src/tests/routers/test_auth_logout_revocation.py src/tests/routers/test_auth_magic_link.py src/tests/routers/test_auth_third_party.py src/tests/security/test_auth.py src/tests/security/test_auth_core_hardening.py src/tests/security/test_auth_policy.py src/tests/security/test_auth_runtime.py src/tests/security/test_session_family.py src/tests/core/test_middleware_cors.py src/tests/routers/test_auth_sessions.py`
  - tipos e lint da web: `cd apps/web && node node_modules/typescript/bin/tsc --noEmit -p .` (20 erros antigos; compare a contagem) e `node node_modules/eslint/bin/eslint.js <arquivos>` (compare com a base do arquivo).
- Arquivos com CRLF na cópia de trabalho: preserve as quebras de linha ao editar por script.

## Decisões deste plano [escolha da IA, o dono pode corrigir]

1. **Revogação por família no Redis, não numa tabela.** Mesmo lugar e mesma postura do corte por usuário que já existe; sem migração. Custo: não há lista de aparelhos conectados (o design não pede); se um dia pedir, vira tabela.
2. **O logout do site passa a sair só daquele navegador.** Era "sair de todos" escondido. Agora `DELETE /auth/logout` revoga a família do token; o "sair de todos" é um botão novo na tela de segurança.
3. **Reuso de refresh token fora da janela de 5 minutos derruba só a família**, no site e no app. Token sem `fam` (antigo) continua derrubando tudo.
4. **`POST /auth/app/sessions` exige uma sessão de pessoa** (cookie ou Bearer de sessão; token de API `lh_` é recusado) e herda dela o método de login e a organização (`carry_session_claims`), para a política de método de login por organização continuar valendo no app.
5. **`/auth/app/refresh` só aceita refresh com `cli: "app"`.** Um refresh do site não vira sessão do app.
6. **Pedido vindo das origens do app tem o `Cookie` removido** antes de chegar na API: as telas locais autenticam só por Bearer, como o design pede.

## Review Focus

1. Refresh do app roubado e usado depois da janela: só aquela família cai; o site e outro aparelho seguem logados (teste em Task 3).
2. App acorda e manda dois refresh com o mesmo token ao mesmo tempo: os dois recebem o mesmo par, ninguém é deslogado (teste em Task 3).
3. Troca de senha: a sessão do app para de funcionar no access e no refresh (teste em Task 3).
4. Página aberta em `https://localhost` com cookie da comunidade: o pedido chega sem cookie e é tratado como visitante (teste em Task 4).
5. Sessões abertas antes do deploy (sem `fam`): continuam funcionando, o refresh delas devolve um par com `fam`, e o logout delas revoga tudo como hoje (testes em Task 1 e Task 2).

---

### Task 1: Família de sessão nos tokens

**Files:**
- Modify: `apps/api/src/security/auth.py` (funções novas perto de `revoke_user_sessions_before`; checagem em `get_current_user`)
- Modify: `apps/api/src/services/auth/session.py` (`mint_session_tokens`, `SessionIssueResult`, `mint_app_session` nova)
- Create: `apps/api/src/tests/security/fake_redis.py`
- Test: `apps/api/src/tests/security/test_session_family.py`

**Interfaces:**
- Produces (em `src/security/auth.py`):
  - `FAMILY_CLAIM = "fam"`, `CLIENT_CLAIM = "cli"`, `CLIENT_WEB = "web"`, `CLIENT_APP = "app"`
  - `new_session_family() -> str` (`secrets.token_urlsafe(16)`)
  - `revoke_session_family(fam: str) -> bool` (`setex jwt_family_revoked:<fam>`, TTL = `JWT_REFRESH_TOKEN_EXPIRES`)
  - `is_session_family_revoked(fam: str | None) -> bool` (`None` → `False`; Redis fora → `False`)
- Produces (em `src/services/auth/session.py`):
  - `mint_session_tokens(email, amr=None, org_id=None, client: str = CLIENT_WEB) -> SessionIssueResult`, com `fam` novo e `cli` nos dois tokens
  - `SessionIssueResult.family: Optional[str] = None`
  - `mint_app_session(email: str, current_payload: dict) -> SessionIssueResult`: claims de `carry_session_claims(current_payload)`, `purpose: "session"`, `fam` novo, `cli: "app"`
- Produces (teste): `FakeRedis` com `get`, `set(key, value, nx=False, ex=None)`, `setex(key, ttl, value)`, `delete(key)`, e a fixture `fake_redis` que faz `monkeypatch.setattr("src.security.auth._get_revocation_redis_client", lambda: fake)`. Os testes importam a fixture (`from src.tests.security.fake_redis import fake_redis  # noqa: F401`); o arquivo não começa com `test_`, então o pytest não o coleta.

- [ ] **Step 1: Write the failing tests** em `test_session_family.py`:

```python
def test_minted_tokens_carry_family_and_client():
    r = mint_session_tokens("a@x.test")
    acc, ref = decode_jwt(r.access_token), decode_refresh_token(r.refresh_token)
    assert acc["fam"] == ref["fam"] == r.family and len(r.family) >= 16
    assert acc["cli"] == ref["cli"] == "web"

def test_each_login_is_a_new_family():
    assert mint_session_tokens("a@x.test").family != mint_session_tokens("a@x.test").family

def test_app_session_carries_provenance_and_app_client():
    web = decode_jwt(mint_session_tokens("a@x.test", amr="password", org_id=7).access_token)
    app = mint_app_session("a@x.test", web)
    acc = decode_jwt(app.access_token)
    assert acc["cli"] == "app" and acc["fam"] != web["fam"]
    assert acc[AMR_CLAIM] == "password" and acc[SORG_CLAIM] == 7

def test_family_revocation_roundtrip(fake_redis):
    fam = new_session_family()
    assert is_session_family_revoked(fam) is False
    assert revoke_session_family(fam) is True
    assert is_session_family_revoked(fam) is True
    assert is_session_family_revoked(None) is False

async def test_access_token_of_revoked_family_is_rejected(client, admin_user, fake_redis):
    r = mint_session_tokens(admin_user.email)
    h = {"Authorization": f"Bearer {r.access_token}"}
    assert (await client.get("/me", headers=h)).status_code == 200
    revoke_session_family(r.family)
    assert (await client.get("/me", headers=h)).status_code == 401

async def test_legacy_access_token_without_family_still_works(client, admin_user, fake_redis):
    legacy = create_access_token({"sub": admin_user.email, "purpose": "session"})
    assert (await client.get("/me", headers={"Authorization": f"Bearer {legacy}"})).status_code == 200
```

`client` monta um `FastAPI()` com uma rota `GET /me` que depende de `get_authenticated_user` e devolve `{"id": user.id}`, com `get_db_session` sobrescrito por `db` (padrão de `test_auth_logout_revocation.py`).

- [ ] **Step 2: Run to verify they fail**

Run: pytest `src/tests/security/test_session_family.py`
Expected: FAIL (`ImportError` de `new_session_family` / `mint_app_session`).

- [ ] **Step 3: Implement** as funções da seção Interfaces. Em `get_current_user`, logo depois da checagem `_is_token_revoked_for_user`: `if is_session_family_revoked(payload.get(FAMILY_CLAIM)): raise credentials_exception`.

- [ ] **Step 4: Run to verify they pass**, depois o conjunto de autenticação inteiro.

Expected: tudo verde (os testes antigos não conhecem `fam`, e nada muda para eles).

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/security/auth.py apps/api/src/services/auth/session.py apps/api/src/tests/security/fake_redis.py apps/api/src/tests/security/test_session_family.py
git commit -m "feat(auth): session families (fam/cli claims) with per-family revocation"
```

### Task 2: Rotação compartilhada, logout por aparelho e "sair de todos"

**Files:**
- Modify: `apps/api/src/routers/auth.py` (`refresh`, `logout`; rota nova `logout-all`)
- Test: `apps/api/src/tests/routers/test_auth_sessions.py` (novo; cresce na Task 3)
- Modify (só se quebrar): `apps/api/src/tests/routers/test_auth_router.py`

**Interfaces:**
- Consumes: Task 1 inteira.
- Produces (em `src/routers/auth.py`, nível de módulo, para os patches existentes de `src.routers.auth.*` continuarem valendo):
  - `async def _rotate_refresh(request, db_session, refresh_token: str | None, client: str) -> dict` → `{"access_token", "refresh_token", "expiry"}`; levanta 401/429 como hoje. Faz, na ordem de hoje: rate limit, decode, usuário, `password_changed_at`, corte por usuário, **família revogada** (outcome `family_revoked`), **`cli` diferente de `client`** quando `client == CLIENT_APP` (outcome `wrong_client`), jti com janela de 5 min. Reuso fora da janela: `revoke_session_family(fam)` se houver `fam`, senão `revoke_user_sessions_before(user.id)`. Par novo: `carry_session_claims(payload)` + `fam` do payload (ou `new_session_family()` se não houver) + `cli` do payload (ou `CLIENT_WEB`).
  - `POST /api/v1/auth/logout-all` (precisa de sessão de pessoa): `revoke_user_sessions_before(user.id)`, apaga os cookies, devolve `{"msg": "Logged out of all devices"}`.
- `GET /auth/refresh` passa a ser: ler o cookie, chamar `_rotate_refresh(..., client=CLIENT_WEB)` e gravar os cookies como hoje.
- `DELETE /auth/logout`: com `fam` no payload, `revoke_session_family(fam)`; sem `fam`, `revoke_user_sessions_before` como hoje.

- [ ] **Step 1: Write the failing tests** em `test_auth_sessions.py` (app com o router de auth em `/api/v1/auth`, `db` e `fake_redis`; `check_refresh_rate_limit` com patch para `(True, None)`):

```python
async def test_logout_ends_only_this_browser(client, admin_user):
    a, b = mint_session_tokens(admin_user.email), mint_session_tokens(admin_user.email)
    r = await client.delete("/api/v1/auth/logout", headers=bearer(a.access_token))
    assert r.status_code == 200
    assert is_session_family_revoked(a.family) and not is_session_family_revoked(b.family)
    assert (await me(client, b.access_token)).status_code == 200

async def test_legacy_logout_still_revokes_everything(client, admin_user):
    legacy = create_access_token({"sub": admin_user.email, "purpose": "session"}, expires_delta=timedelta(hours=1))
    other = mint_session_tokens(admin_user.email)  # emitido antes do logout
    time.sleep(1)  # o corte é em segundos
    await client.delete("/api/v1/auth/logout", headers=bearer(legacy))
    assert (await me(client, other.access_token)).status_code == 401

async def test_logout_all_ends_every_session(client, admin_user):
    a, b = mint_session_tokens(admin_user.email), mint_session_tokens(admin_user.email)
    time.sleep(1)
    assert (await client.post("/api/v1/auth/logout-all", headers=bearer(a.access_token))).status_code == 200
    assert (await me(client, b.access_token)).status_code == 401

async def test_logout_all_requires_a_session(client):
    assert (await client.post("/api/v1/auth/logout-all")).status_code == 401

async def test_cookie_refresh_keeps_family(client, admin_user):
    a = mint_session_tokens(admin_user.email)
    r = await client.get("/api/v1/auth/refresh", cookies={JWT_REFRESH_COOKIE_NAME: a.refresh_token})
    assert r.status_code == 200
    assert decode_refresh_token(r.json()["refresh_token"])["fam"] == a.family

async def test_legacy_refresh_gets_a_family(client, admin_user):
    legacy = create_refresh_token({"sub": admin_user.email, "purpose": "session"})
    r = await client.get("/api/v1/auth/refresh", cookies={JWT_REFRESH_COOKIE_NAME: legacy})
    assert decode_refresh_token(r.json()["refresh_token"]).get("fam")

async def test_cookie_replay_after_grace_revokes_only_that_family(client, admin_user, fake_redis):
    a, b = mint_session_tokens(admin_user.email), mint_session_tokens(admin_user.email)
    await client.get("/api/v1/auth/refresh", cookies={JWT_REFRESH_COOKIE_NAME: a.refresh_token})
    fake_redis.expire_grace()  # apaga as chaves refresh_grace:* (simula a janela vencida)
    r = await client.get("/api/v1/auth/refresh", cookies={JWT_REFRESH_COOKIE_NAME: a.refresh_token})
    assert r.status_code == 401
    assert is_session_family_revoked(a.family)
    assert (await me(client, b.access_token)).status_code == 200
```

Helpers do arquivo: `bearer(tok) -> dict`, `me(client, tok)` (rota `GET /me` de teste, como na Task 1). `FakeRedis.expire_grace()` apaga as chaves que começam com `refresh_grace:` (acrescente em `fake_redis.py`). O `time.sleep(1)` existe porque `revoke_user_sessions_before` trunca o corte para segundos; escreva assim mesmo, não mexa no corte.

- [ ] **Step 2: Run to verify they fail**

Run: pytest `src/tests/routers/test_auth_sessions.py`
Expected: FAIL (logout revoga tudo; `logout-all` dá 404/405; refresh não leva `fam`).

- [ ] **Step 3: Implement** `_rotate_refresh`, o novo `refresh`, o `logout` por família e o `logout-all` (dependência `get_authenticated_user`, que aceita `PublicUser`, `APITokenUser` e `SuperadminAPITokenUser`: devolva 403 quando não for `PublicUser`). Acrescente o teste `test_logout_all_refuses_api_token` (usuário `APITokenUser` via override de `get_authenticated_user` → 403).

- [ ] **Step 4: Run** `test_auth_sessions.py`, depois o conjunto de autenticação.

Expected: tudo verde. `test_refresh_replay_revokes_sessions_and_401` (payload sem `fam`) continua esperando `revoke_user_sessions_before(auth_user.id)` e deve passar sem mudança. Se algum teste antigo travar só por causa da extração do helper (por exemplo, patch em nome que mudou de lugar), ajuste o patch e registre um ruling.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/routers/auth.py apps/api/src/tests/routers/test_auth_sessions.py apps/api/src/tests/security/fake_redis.py
git commit -m "feat(auth): per-device logout, logout-all, replay revokes only the session family"
```

### Task 3: Rotas do app (`/auth/app/*`)

**Files:**
- Create: `apps/api/src/routers/auth_app.py`
- Modify: `apps/api/src/router.py` (incluir em `/auth/app`, antes de `auth.router`)
- Test: `apps/api/src/tests/routers/test_auth_sessions.py`

**Interfaces:**
- Consumes: `mint_app_session`, `revoke_session_family`, `decode_refresh_token`, `_rotate_refresh`, `get_token_expiry_ms`, `extract_jwt_from_request`, `decode_jwt`.
- Produces:
  - `POST /api/v1/auth/app/sessions` (sessão de pessoa obrigatória; não `PublicUser` → 403; payload lido com `decode_jwt(extract_jwt_from_request(request))`): `mint_app_session(user.email, payload_do_token_atual)` → `{"access_token", "refresh_token", "expiry"}`. Não grava cookie.
  - `POST /api/v1/auth/app/refresh`, corpo `AppRefreshRequest {refresh_token: str}` → `_rotate_refresh(..., client=CLIENT_APP)`. Não grava cookie.
  - `POST /api/v1/auth/app/logout`, corpo `AppRefreshRequest` → refresh decodificável com `cli == "app"`: `revoke_session_family(fam)` e `{"msg": "Logged out"}`; senão 401.

- [ ] **Step 1: Write the failing tests** (mesmo arquivo; o app de teste inclui também `auth_app.router` em `/api/v1/auth/app`):

```python
async def app_pair(client, web_access):
    r = await client.post("/api/v1/auth/app/sessions", headers=bearer(web_access))
    assert r.status_code == 200
    return r.json()

async def test_app_session_is_a_separate_family(client, admin_user):
    web = mint_session_tokens(admin_user.email)
    pair = await app_pair(client, web.access_token)
    ref = decode_refresh_token(pair["refresh_token"])
    assert ref["cli"] == "app" and ref["fam"] != web.family
    assert (await me(client, pair["access_token"])).status_code == 200

async def test_app_session_requires_login(client):
    assert (await client.post("/api/v1/auth/app/sessions")).status_code == 401

async def test_app_refresh_rotates_in_the_body(client, admin_user):
    pair = await app_pair(client, mint_session_tokens(admin_user.email).access_token)
    r = await client.post("/api/v1/auth/app/refresh", json={"refresh_token": pair["refresh_token"]})
    assert r.status_code == 200 and "set-cookie" not in r.headers
    assert decode_refresh_token(r.json()["refresh_token"])["fam"] == decode_refresh_token(pair["refresh_token"])["fam"]

async def test_web_refresh_token_is_refused_by_app_refresh(client, admin_user):
    web = mint_session_tokens(admin_user.email)
    r = await client.post("/api/v1/auth/app/refresh", json={"refresh_token": web.refresh_token})
    assert r.status_code == 401

async def test_concurrent_app_refresh_gets_the_same_pair(client, admin_user):
    pair = await app_pair(client, mint_session_tokens(admin_user.email).access_token)
    body = {"refresh_token": pair["refresh_token"]}
    r1 = await client.post("/api/v1/auth/app/refresh", json=body)
    r2 = await client.post("/api/v1/auth/app/refresh", json=body)
    assert r1.status_code == r2.status_code == 200 and r1.json() == r2.json()

async def test_stolen_app_refresh_revokes_only_the_app_family(client, admin_user, fake_redis):
    web = mint_session_tokens(admin_user.email)
    pair = await app_pair(client, web.access_token)
    body = {"refresh_token": pair["refresh_token"]}
    await client.post("/api/v1/auth/app/refresh", json=body)
    fake_redis.expire_grace()
    assert (await client.post("/api/v1/auth/app/refresh", json=body)).status_code == 401
    assert (await me(client, pair["access_token"])).status_code == 401
    assert (await me(client, web.access_token)).status_code == 200

async def test_app_logout_keeps_the_browser_logged_in(client, admin_user):
    web = mint_session_tokens(admin_user.email)
    pair = await app_pair(client, web.access_token)
    assert (await client.post("/api/v1/auth/app/logout", json={"refresh_token": pair["refresh_token"]})).status_code == 200
    assert (await me(client, pair["access_token"])).status_code == 401
    assert (await me(client, web.access_token)).status_code == 200

async def test_password_change_ends_app_sessions(client, admin_user, db):
    pair = await app_pair(client, mint_session_tokens(admin_user.email).access_token)
    time.sleep(1)
    admin_user.password_changed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(admin_user); await db.commit()
    assert (await me(client, pair["access_token"])).status_code == 401
    r = await client.post("/api/v1/auth/app/refresh", json={"refresh_token": pair["refresh_token"]})
    assert r.status_code == 401
```

- [ ] **Step 2: Run to verify they fail**

Expected: FAIL (404 nas rotas `/auth/app/*`).

- [ ] **Step 3: Implement** `auth_app.py` e o `include_router` em `src/router.py` (`v1_router.include_router(auth_app.router, prefix="/auth/app", tags=["auth"])`).

- [ ] **Step 4: Run** `test_auth_sessions.py`, depois o conjunto de autenticação.

Expected: tudo verde.

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/routers/auth_app.py apps/api/src/router.py apps/api/src/tests/routers/test_auth_sessions.py
git commit -m "feat(auth): app sessions with body refresh and per-device logout (/auth/app/*)"
```

### Task 4: CORS das origens do app e `localhost` só no desenvolvimento

**Files:**
- Modify: `apps/api/src/core/middleware/cors.py`
- Modify: `apps/api/src/tests/core/test_middleware_cors.py`

**Interfaces:**
- Produces (em `cors.py`):
  - `APP_ORIGINS = frozenset({"https://localhost", "capacitor://localhost"})`
  - `class AppOriginCORSMiddleware` (ASGI puro, recebe `app`): se o `Origin` estiver em `APP_ORIGINS` (comparação exata, sensível a maiúsculas como o navegador manda):
    - pré-voo (`OPTIONS` com `access-control-request-method`): responde 200 sem chamar a app, com `access-control-allow-origin: <origin>`, `access-control-allow-methods: GET, POST, PUT, PATCH, DELETE, OPTIONS`, `access-control-allow-headers: Authorization, Content-Type, Accept`, `access-control-max-age: 600`, `vary: Origin`;
    - demais pedidos: remove o cabeçalho `cookie` do `scope` antes de passar adiante e, na resposta, põe `access-control-allow-origin: <origin>` e `vary: Origin` e **remove** `access-control-allow-credentials`.
    - Outras origens: passa direto.
  - `configure_cors(app)`: registra o `CORSMiddleware` como hoje e **depois** o `AppOriginCORSMiddleware` (o último registrado fica por fora).
  - `_single_tenancy_origin_regex(config)`: `localhost|127\.0\.0\.1` só entram na alternância se `config.general_config.development_mode` for verdadeiro. Sem host configurado continua `_SINGLE_TENANCY_LOCALHOST_REGEX`.

- [ ] **Step 1: Write the failing tests.** `_config()` do teste ganha `development_mode: bool = False` em `general_config`. Mude `test_single_tenancy_pins_to_configured_hosts` para não aceitar mais `http://localhost:3000` (assert `not`) e acrescente:

```python
def test_single_tenancy_accepts_localhost_only_in_development(self):
    with patch("src.core.middleware.cors.get_learnhouse_config", return_value=_config("single", development_mode=True)):
        assert re.fullmatch(get_cors_origin_regex(), "http://localhost:3000")

def test_app_origins_are_never_in_the_credentialed_regex(self):
    with patch("src.core.middleware.cors.get_learnhouse_config", return_value=_config("single")):
        regex = get_cors_origin_regex()
    assert not re.fullmatch(regex, "https://localhost")
    assert not re.fullmatch(regex, "capacitor://localhost")
```

E uma classe `TestAppOrigins` com um `FastAPI()` + `configure_cors` (config `single`, `development_mode=True`, para provar que nem em desenvolvimento a origem do app ganha credenciais) e uma rota `GET /eco` que devolve `{"cookie": request.headers.get("cookie")}`:

```python
async def test_preflight_from_android_app_without_credentials(client):
    r = await client.options("/eco", headers={"Origin": "https://localhost", "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization,content-type"})
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == "https://localhost"
    assert "access-control-allow-credentials" not in r.headers
    assert "authorization" in r.headers["access-control-allow-headers"].lower()

async def test_ios_app_request_has_cookie_removed(client):
    r = await client.get("/eco", headers={"Origin": "capacitor://localhost", "Cookie": "LH_access=abc"})
    assert r.json() == {"cookie": None}
    assert r.headers["access-control-allow-origin"] == "capacitor://localhost"
    assert "access-control-allow-credentials" not in r.headers

async def test_site_origin_still_gets_credentials(client):
    r = await client.get("/eco", headers={"Origin": "https://app.example.com", "Cookie": "LH_access=abc"})
    assert r.json() == {"cookie": "LH_access=abc"}
    assert r.headers["access-control-allow-credentials"] == "true"
```

- [ ] **Step 2: Run to verify they fail**

Run: pytest `src/tests/core/test_middleware_cors.py`
Expected: FAIL (localhost ainda aceito; sem middleware das origens do app).

- [ ] **Step 3: Implement** o que está em Interfaces.

- [ ] **Step 4: Run** `test_middleware_cors.py`, depois o conjunto de autenticação.

Expected: tudo verde. `test_registers_cors_middleware_on_app` e `test_propagates_tenancy_into_middleware_options` continuam valendo (o `CORSMiddleware` segue registrado com as mesmas opções).

- [ ] **Step 5: Commit**

```bash
git add apps/api/src/core/middleware/cors.py apps/api/src/tests/core/test_middleware_cors.py
git commit -m "feat(cors): app origins with bearer only (no credentials, cookies stripped); localhost only in development"
```

### Task 5: "Sair de todos os aparelhos" na tela de segurança

**Files:**
- Modify: `apps/web/components/Objects/Account/subpages/AccountSecurity.tsx` (seção "Sessão atual", por volta da linha 1115)
- Modify: `apps/web/locales/pt.json`, `en.json`, `es.json`, `ar.json` (`user.settings.security`)

**Interfaces:**
- Consumes: `POST /api/v1/auth/logout-all` (Task 2).

- [ ] **Step 1: Add the texts** em `user.settings.security`:
  - `sign_out_all`: pt "Sair de todos os aparelhos" · en/ar "Sign out of all devices" · es "Cerrar sesión en todos los dispositivos"
  - `sign_out_all_hint`: pt "Encerra a sessão no computador, no celular e no app. Anotações que ainda não foram enviadas pelo app continuam guardadas nele." · en/ar "Ends the session on your computer, phone and app. Notes the app has not sent yet stay saved on it." · es "Cierra la sesión en el ordenador, el móvil y la app. Las notas que la app aún no envió siguen guardadas en ella."
  - `sign_out_all_confirm`: pt "Sair de todos os aparelhos agora?" · en/ar "Sign out of all devices now?" · es "¿Cerrar sesión en todos los dispositivos ahora?"
  - `sign_out_all_error`: pt "Não foi possível sair de todos os aparelhos. Tente de novo." · en/ar "Could not sign out of all devices. Try again." · es "No se pudo cerrar sesión en todos los dispositivos. Inténtalo de nuevo."
- [ ] **Step 2: Add the button** abaixo do bloco do aparelho atual: botão `variant="outline"` com o texto `sign_out_all` e a dica `sign_out_all_hint` em `text-xs text-gray-500`. Ao clicar: `window.confirm(t(...confirm))`; se sim, `fetch(\`${getAPIUrl()}auth/logout-all\`, RequestBodyWithAuthHeader('POST', null, null, access_token))` (mesmo formato das chamadas de MFA no arquivo); resposta ok → `signOut({ redirect: true, callbackUrl: getUriWithoutOrg('/') })`; falha → `toast.error(t(...error))`. Botão desabilitado enquanto a chamada roda.
- [ ] **Step 3: Verify:** tsc com a mesma contagem de antes (20); eslint do arquivo igual à base; os 4 JSON continuam válidos (`node -e "for (const l of ['pt','en','es','ar']) JSON.parse(require('fs').readFileSync('locales/'+l+'.json','utf8'))"`).
- [ ] **Step 4: Commit**

```bash
git add apps/web/components/Objects/Account/subpages/AccountSecurity.tsx apps/web/locales/pt.json apps/web/locales/en.json apps/web/locales/es.json apps/web/locales/ar.json
git commit -m "feat(web): sign out of all devices from the security settings"
```

## Depois do plano

- Suíte completa da API comparada com as 25 falhas antigas (nenhuma nova).
- Teste manual depois do deploy (dono): logar no computador e no celular; sair no computador e conferir que o celular continua logado; "sair de todos" no computador e conferir que o celular sai.
- As partes 4 e 5 usam `/auth/app/sessions` e `/auth/app/refresh`; a ponte da comunidade para o nativo e o cofre do sistema ficam nelas.
