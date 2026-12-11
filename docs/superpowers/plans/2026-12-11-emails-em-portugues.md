# E-mails da comunidade em português — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Todo e-mail que a comunidade manda (troca de senha, link de login, verificação, boas-vindas, convites, avisos) sai em português do Brasil, com o nome Discipulei.

**Architecture:** O LearnHouse já traduz os e-mails (`src/services/email/translations.py`, função `t(lang, chave)`) e escolhe o idioma pelo idioma padrão da organização, que em produção já é `pt`. Os e-mails saem em inglês por três motivos, e cada tarefa resolve um: (1) os envios sem organização (troca de senha "de plataforma", que é a que a tela usa; cadastro; verificação) não passam idioma; (2) o e-mail do link de login tem o texto fixo em inglês; (3) o pacote `pt` está em português de Portugal, cita "LearnHouse" e não tem 13 chaves.

**Tech Stack:** FastAPI + SQLModel (pytest com SQLite em memória).

**Spec:** sem documento de design (mudança pequena). Pedido do dono em 11/12: "traduzir os e-mails da comunidade para o português". Diagnóstico desta sessão: a org 1 em produção tem `default_language = pt`; o e-mail de troca de senha recebido veio em inglês.

## Global Constraints

- Worktree `C:\dev\learnhouse-offline`, branch `caderno-offline`. Commits na branch, **sem push**. Sem migração, sem dependência nova.
- Os outros idiomas não mudam. Inglês continua sendo o idioma de reserva de `t()`.
- Nenhum e-mail ou nome real em teste (use `@test.com`/`@x.test`, como os testes atuais).
- O texto em português é escrito pela IA e **o dono revisa antes de publicar** (Task 3, passo de revisão).
- pytest: `cd apps/api && /c/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <alvo> -q -p no:cacheprovider < /dev/null`
- Gate de cada tarefa: `src/tests/services/test_email_translations.py src/tests/services/test_emails_service.py src/tests/services/test_email_verification_service.py src/tests/services/test_nudges_translations.py src/tests/routers/test_auth_magic_link.py src/tests/services/test_email_language.py`
- Arquivos `.py` com CRLF na cópia de trabalho: preserve as quebras de linha ao editar por script.

## Decisões deste plano [escolha da IA, o dono pode corrigir]

1. **Envio sem organização usa o idioma da organização da comunidade.** Em `single` (o caso da Discipulei) há uma organização só: o idioma dela vale para a troca de senha, o cadastro e a verificação. Em `multi` continua inglês.
2. **"LearnHouse" vira "Discipulei" só no pacote `pt`**, escrito direto no texto. Os outros idiomas seguem dizendo LearnHouse. O logotipo do LearnHouse no topo do e-mail fica como está (fora deste plano).
3. **O pacote `pt` passa a ser português do Brasil**, tratando por "você". Como só existe um `pt`, ele deixa de servir Portugal. Ninguém usa a comunidade em português de Portugal.
4. **O link de login por e-mail ganha chaves de tradução** (`magic_login.*`) em `en` e `pt`. Os outros idiomas caem no inglês, como já acontece com chaves que faltam.

## Review Focus

1. Pedido de troca de senha pela tela (rota de plataforma) numa comunidade `single` em `pt`: assunto e corpo em português (teste na Task 1).
2. Comunidade `single` sem configuração de organização (instalação nova): o e-mail sai em inglês, sem erro (teste na Task 1).
3. Link de login pedido numa organização em `pt`: e-mail em português, e o link continua funcionando (teste na Task 2).
4. Chave nova em inglês sem tradução em `pt`: o teste de cobertura falha (teste na Task 3).
5. Texto com cara de Portugal ("palavra-passe", "utilizador", "ligação") ou "LearnHouse" no `pt`: o teste falha (teste na Task 3).

---

### Task 1: Idioma dos envios sem organização

**Files:**
- Create: `apps/api/src/services/email/language.py`
- Modify: `apps/api/src/services/users/password_reset.py` (`send_reset_password_code_platform`, linha ~312)
- Modify: `apps/api/src/services/users/users.py` (`create_user_without_org`, linha ~421: a chamada de `send_account_creation_email`)
- Modify: `apps/api/src/services/users/email_verification.py` (`send_verification_email`: o `lang = "en"` do caso sem organização)
- Modify: `apps/api/src/routers/auth.py` (`magic_link_request`, linha ~970: a chamada de `send_magic_login_email`)
- Test: `apps/api/src/tests/services/test_email_language.py`

**Interfaces:**
- Produces: `async def get_email_language(db_session: AsyncSession, org_id: int | None = None) -> str` em `src/services/email/language.py`:
  - `org_id` dado → `get_org_default_language(<OrganizationConfig dessa org>)`;
  - sem `org_id` e `get_learnhouse_config().hosting_config.tenancy == "single"` → idioma da `OrganizationConfig` de menor `org_id`;
  - qualquer outro caso, ou nenhuma configuração → `"en"`.
  - O módulo importa `get_learnhouse_config` no topo (os testes fazem patch em `src.services.email.language.get_learnhouse_config`).

- [ ] **Step 1: Write the failing tests** (`org` e `db` são fixtures de `src/tests/conftest.py`):

```python
async def _set_lang(db, org_id, lang):
    db.add(OrganizationConfig(org_id=org_id, config={"customization": {"general": {"default_language": lang}}}))
    await db.commit()

async def test_org_language_is_used_when_org_given(db, org):
    await _set_lang(db, org.id, "pt")
    assert await get_email_language(db, org.id) == "pt"

async def test_single_tenancy_without_org_uses_the_community_language(db, org, monkeypatch):
    _tenancy(monkeypatch, "single")
    await _set_lang(db, org.id, "pt")
    assert await get_email_language(db) == "pt"

async def test_single_tenancy_without_config_falls_back_to_english(db, monkeypatch):
    _tenancy(monkeypatch, "single")
    assert await get_email_language(db) == "en"

async def test_multi_tenancy_without_org_stays_english(db, org, monkeypatch):
    _tenancy(monkeypatch, "multi")
    await _set_lang(db, org.id, "pt")
    assert await get_email_language(db) == "en"

async def test_platform_password_reset_is_sent_in_the_community_language(db, org, admin_user, monkeypatch):
    _tenancy(monkeypatch, "single")
    await _set_lang(db, org.id, "pt")
    with patch("src.services.users.password_reset._get_redis_connection", return_value=MagicMock()), \
         patch("src.services.users.password_reset.get_base_url_from_request", return_value="https://x.test"), \
         patch("src.services.users.password_reset.send_password_reset_email_platform", return_value=True) as send:
        await send_reset_password_code_platform(MagicMock(), db, AnonymousUser(), admin_user.email)
    assert send.call_args.kwargs["lang"] == "pt"
```

`_tenancy(monkeypatch, valor)` faz patch de `src.services.email.language.get_learnhouse_config` com um objeto cujo `hosting_config.tenancy` é `valor`. O último teste segue o padrão de `src/tests/services/test_password_reset_service.py` (linhas ~136-160), que já chama `send_reset_password_code_platform` com esses patches.

- [ ] **Step 2: Run to verify they fail.** Expected: `ModuleNotFoundError: src.services.email.language`.
- [ ] **Step 3: Implement** `get_email_language` e use-o nas quatro chamadas:
  - troca de senha de plataforma: `lang=await get_email_language(db_session)`;
  - cadastro sem organização: `lang=await get_email_language(db_session)`;
  - verificação: no caso `org_id is None`, `lang = await get_email_language(db_session)`;
  - link de login: `lang=await get_email_language(db_session, org.id if org else None)`.
- [ ] **Step 4: Run** `test_email_language.py`, depois o gate. Expected: tudo verde.
- [ ] **Step 5: Commit** `feat(email): org-less emails use the community language`

### Task 2: E-mail do link de login traduzido

**Files:**
- Modify: `apps/api/src/services/auth/magic_login.py` (`send_magic_login_email`)
- Modify: `apps/api/src/services/email/translations.py` (chaves novas em `en` e `pt`)
- Test: `apps/api/src/tests/routers/test_auth_magic_link.py`

**Interfaces:**
- Consumes: a Task 1 já passa `lang` para `send_magic_login_email`.
- Produces: chaves `magic_login.subject`, `magic_login.heading`, `magic_login.body` (com `{username}`), `magic_login.cta`, `magic_login.copy_paste`, `magic_login.footer`.
  - `en` = o texto de hoje, sem mudar uma palavra ("Your LearnHouse login link", "Sign in to LearnHouse", "Hi {username}, click the button below to sign in. This link works once and expires in 15 minutes. If you didn't request it, you can safely ignore this email.", "Sign in", "Or paste this link into your browser:", "This link signs you in to your LearnHouse account.").
  - `pt` = "Seu link para entrar no Discipulei", "Entrar no Discipulei", "Olá, {username}! Toque no botão abaixo para entrar. O link funciona uma vez só e vale por 15 minutos. Se não foi você que pediu, pode ignorar este e-mail.", "Entrar", "Ou copie e cole este link no navegador:", "Este link faz você entrar na sua conta do Discipulei."

- [ ] **Step 1: Write the failing tests** (patch de `send_email` em `src.services.auth.magic_login.send_email`, capturando `subject` e `body`):
  - `test_magic_login_email_in_portuguese`: `send_magic_login_email(user, "a@test.com", "https://x.test", "tok", lang="pt")` → `subject == "Seu link para entrar no Discipulei"`, `"Entrar no Discipulei" in body`, `"https://x.test/auth/magic?token=tok" in body`.
  - `test_magic_login_email_in_english_is_unchanged`: com `lang="en"`, `subject == "Your LearnHouse login link"`.
  - `test_magic_login_escapes_the_username`: usuário com `username="<b>x</b>"` → `"&lt;b&gt;x&lt;/b&gt;" in body`.
- [ ] **Step 2: Run to verify they fail.** Expected: o assunto em português não bate.
- [ ] **Step 3: Implement** `send_magic_login_email` com `t(lang, "magic_login.*")`; o nome continua passando por `html.escape` antes do `t()`.
- [ ] **Step 4: Run** os testes novos, depois o gate. Expected: tudo verde.
- [ ] **Step 5: Commit** `feat(email): translatable magic-login email (en, pt)`

### Task 3: Pacote `pt` em português do Brasil, completo e com o nome Discipulei

**Files:**
- Modify: `apps/api/src/services/email/translations.py` (bloco `"pt": {`, linha ~320)
- Modify: `apps/api/src/services/email/nudge_translations/pt.py`
- Test: `apps/api/src/tests/services/test_email_translations.py`

**Interfaces:**
- Consumes: as chaves `magic_login.*` da Task 2 (já em pt-BR).

- [ ] **Step 1: Write the failing tests** em `test_email_translations.py`:

```python
PT_PORTUGAL = ["palavra-passe", "utilizador", "ligação", "registou", "aderir", "aderindo",
               "convidou-o", "convidou-a", "clique na ligação", "telemóvel", "equipa "]

def test_pt_covers_every_english_key():
    missing = sorted(set(EMAIL_TRANSLATIONS["en"]) - set(EMAIL_TRANSLATIONS["pt"]))
    assert missing == []

def test_pt_never_names_learnhouse():
    assert [k for k, v in EMAIL_TRANSLATIONS["pt"].items() if "LearnHouse" in v] == []

def test_pt_is_brazilian_portuguese():
    bad = [(k, w) for k, v in EMAIL_TRANSLATIONS["pt"].items() for w in PT_PORTUGAL if w in v.lower()]
    assert bad == []

def test_pt_keeps_the_same_placeholders_as_english():
    import string
    fields = lambda s: {f for _, f, _, _ in string.Formatter().parse(s) if f}
    diff = [k for k in EMAIL_TRANSLATIONS["pt"] if k in EMAIL_TRANSLATIONS["en"]
            and fields(EMAIL_TRANSLATIONS["pt"][k]) != fields(EMAIL_TRANSLATIONS["en"][k])]
    assert diff == []
```

- [ ] **Step 2: Run to verify they fail.** Expected: faltam 13 chaves (`account_deleted.*`, `org_created.*`, `org_deleted.*`), 10 textos com "LearnHouse" e palavras de Portugal.
- [ ] **Step 3: Reescrever** todos os valores de `pt` (os dois arquivos) e acrescentar as 13 chaves. Regras: "você"; "senha" (nunca "palavra-passe"); "link" (nunca "ligação"); "usuário"; "entrar" ou "participar" (nunca "aderir"); "celular"; "equipe"; "Discipulei" onde o inglês diz "LearnHouse" (inclusive "Desenvolvido por Discipulei" e "LearnHouse Academy" → "Central de ajuda do Discipulei"); frases curtas, sem jargão. Mantenha HTML e marcadores (`{username}`, `{org_name}`…) exatamente como no inglês.
- [ ] **Step 4: Run** `test_email_translations.py` e `test_nudges_translations.py`, depois o gate. Expected: tudo verde.
- [ ] **Step 5: Revisão do dono.** Gere `docs/superpowers/plans/2026-12-11-emails-pt-revisao.md` com uma tabela `chave | inglês | português` de todas as chaves `pt` (os dois arquivos), para o dono ler antes de publicar. Os ajustes que ele pedir entram nesta mesma tarefa.
- [ ] **Step 6: Commit** `feat(email): Brazilian Portuguese email copy, complete, branded Discipulei`

## Depois do plano

- Suíte completa da API comparada com as 25 falhas antigas.
- Teste do dono depois do deploy: "esqueci a senha" e "entrar com link por e-mail", conferindo assunto, texto e botão em português.
- Fora deste plano: o logotipo do LearnHouse no topo dos e-mails e o "Powered by" do rodapé (se aparecer em algum modelo fora de `t()`).
