# N60 — Termos, privacidade e exclusão de conta — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O Discipulei passa a ter termos e política próprios e versionados, aceite obrigatório (com consentimento destacado do dado de fé e idade mínima de 16 anos) travado no servidor, e pedido de exclusão de conta que um administrador conclui apagando tudo o que é da pessoa.

**Architecture:** Os textos são markdown versionados em `apps/web/content/legal/`. A API guarda as versões vigentes em constantes, e um teste confere a paridade com o markdown. O aceite fica numa tabela append-only. Uma dependência FastAPI no nível do router trava as áreas da comunidade e do Caderno, com códigos de erro próprios, e o web reage a esses códigos abrindo a tela de aceite ou de bloqueio. A exclusão é um serviço novo dirigido por um registro de regras, uma por coluna com FK para `user.id`. Um teste percorre o metadata do SQLModel para garantir que nenhuma tabela fica sem regra.

**Tech Stack:** FastAPI + SQLModel + Alembic (`apps/api`), Next.js 16 app router + react-query + formik (`apps/web`), react-markdown + remark-gfm (já instalados), Resend via `send_email`.

**Spec:** `docs/superpowers/specs/2026-12-22-termos-privacidade-exclusao-design.md`

## Global Constraints

- Idade mínima: **16 anos**, pela regra conservadora do mês. Só conta como 16 a partir do mês seguinte ao aniversário de 16 anos: `(hoje.ano*12+hoje.mes) - (ano*12+mes) >= 16*12+1`. Mês ausente ou inválido conta como "não informado".
- Fonte da idade: somente `User.birth_month` (`AAAA-MM`). A idade já informada não é pedida de novo.
- "Aceite atual" = `terms_version == TERMS_VERSION` **e** `privacy_version == PRIVACY_VERSION` **e** `faith_consent is True`. As versões começam em `1`.
- O aceite é por usuário (sem `org_id`), em tabela append-only: cada aceite é uma linha nova, nenhuma é sobrescrita.
- Códigos de erro (convenção do repositório: `detail = {"code": UPPER_SNAKE, "message": "..."}`): `TERMS_ACCEPTANCE_REQUIRED` (403), `ACCOUNT_BLOCKED_AGE` (403), `TERMS_VERSION_OUTDATED` (409), `FAITH_CONSENT_REQUIRED` (422), `BIRTH_MONTH_REQUIRED` (422), `UNDER_MIN_AGE` (422), `DELETION_FORBIDDEN` (403), `DELETION_NOT_PENDING` (409), `DELETION_CONFIRMATION_MISMATCH` (422).
- Marcador dos rascunhos, no topo de cada texto: `PROPOSTA — o dono revisa e decide (ideal: revisão de advogado)`. Dados que só o dono tem ficam como `[DONO: …]`.
- Texto do rodapé pt-BR: "Ao continuar, você concorda com os Termos de uso e a Política de privacidade do Discipulei". O link "Código-fonte" (AGPL §13) continua.
- Schema só por migration Alembic, no estilo idempotente da `e7f9a1c3b5d4_pessoas_visiveis_aceite.py`.
- Nenhuma dependência nova (nem Python nem npm). Nenhum segredo, nome de pessoa, IP ou ID em arquivo versionado. Nunca ler `.env*`.
- A exclusão completa é irreversível. Concluir exige confirmação digitada (o `username` da pessoa) e só pode ser feito por administrador da organização (`role_id == ADMIN_ROLE_ID`) ou pelo superadmin.
- Comandos:
  - API (rodar de `apps/api`, um arquivo por comando): `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <arquivo> -q`
  - Web (de `apps/web`): `node --test tests/<arquivo>.test.mjs`
  - tsc: `node node_modules/typescript/bin/tsc --noEmit -p .`. Os 20 erros TS2307 de imagem são esperados.
  - Junction do web: `cmd //c mklink //J node_modules "C:\dev\learnhouse-offline\apps\web\node_modules"`. Remover só com `cmd //c rmdir node_modules`, nunca com `rm -rf`. Apagar `apps/web/AGENTS.md` e `apps/web/CLAUDE.md` gerados antes de commitar.
- Commits em inglês, com o trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Sem push.

## Review Focus

1. **Conta do Google que já informou a idade na N55, mas não aceitou os termos.** Ela fica no portão estrito e consegue aceitar sem enviar `birth_month`, sem o mês ser pedido de novo. Teste na Task 3: `test_accept_without_birth_month_when_already_known`.
2. **Texto sobe de versão.** Quem aceitou a v1 volta a "pending". Um aceite enviado com a versão antiga recebe 409 `TERMS_VERSION_OUTDATED`. Teste na Task 3: `test_version_bump_requires_new_acceptance`.
3. **Token de API (`lh_...`) de uma pessoa sem aceite tentando escrever na comunidade.** Recebe 403 `TERMS_ACCEPTANCE_REQUIRED`, porque o token age em nome dela. Teste na Task 5: `test_api_token_owner_without_acceptance_is_blocked`.
4. **Exclusão de quem comentou em posts alheios e recebeu comentários de outros nos próprios posts.**
   - Os posts de outras pessoas continuam.
   - O comentário dela some.
   - Os comentários de outros nos posts dela somem junto com o post.
   - As notificações que apontavam para o que sumiu também somem.

   Teste na Task 7: `test_delete_account_keeps_other_peoples_posts`.
5. **Pedido em dobro, cancelar e pedir de novo, concluir duas vezes.**
   - O segundo pedido devolve o mesmo `request_uuid`.
   - Depois de cancelar, um novo pedido gera um novo pedido.
   - Concluir um pedido já concluído devolve 409.

   Testes nas Tasks 6 e 7: `test_request_is_idempotent`, `test_cancel_then_request_again`, `test_conclude_twice_conflicts`.

---

## Arquivos

API (`apps/api/src/`):
- `services/communities/consentimento.py`: modificado. Ganha `MIN_SIGNUP_AGE` e `meets_min_age`.
- `services/legal/__init__.py`, `versoes.py`: novos. Versões e códigos de erro.
- `db/legal.py`: novo. Tabelas e schemas.
- `db/users.py`: modificado. Ganha `User.terms_legacy`, e `UserCreate` ganha os campos legais.
- `../migrations/versions/f2b4d6e8a0c3_termos_e_exclusao.py`: novo.
- `services/legal/aceite.py`: novo. Situação e aceite.
- `services/legal/portao.py`: novo. A trava.
- `services/legal/pedidos.py`: novo. Pedido de exclusão e aviso aos administradores.
- `services/legal/exclusao.py`: novo. Registro de regras e exclusão completa.
- `routers/legal.py`: novo. `/api/v1/legal/*`.
- `routers/users.py`: modificado. Cadastro por e-mail exige aceite.
- `router.py`: modificado. Monta `/legal` e a trava nos routers.
- `db/user_audit_events.py`: modificado. Ganha o tipo `ACCOUNT_DELETED`.
- `services/admin/admin.py`: modificado. Extrai `scrub_user_fields` de `anonymize_user`.
- Testes novos: `tests/services/test_legal_regras.py`, `test_legal_modelos.py`, `test_legal_aceite.py`, `test_legal_cadastro.py`, `test_legal_portao.py`, `test_legal_pedidos.py`, `test_legal_exclusao.py`.

Web (`apps/web/`):
- `content/legal/termos.md`, `content/legal/privacidade.md`: novos (rascunhos).
- `lib/discipulei/legal.ts`: novo. Regras puras e versões.
- `lib/discipulei/legalServidor.ts`: novo. Lê o markdown no servidor.
- `services/legal/legal.ts`: novo. Chamadas da API.
- `services/utils/ts/requests.ts`: modificado. Dispara o evento do portão.
- `app/orgs/[orgslug]/termos/page.tsx`, `privacidade/page.tsx`, `excluir-conta/page.tsx`: novos. Ficam fora de `(withmenu)`.
- `components/Discipulei/Legal/*`: novos. Componentes `PaginaLegal`, `CamposLegais`, `PortaoLegal`, `TelaAceite`, `TelaBloqueioIdade`, `PedidoExclusao`, `PedidosExclusaoAdmin`.
- `components/Footers/LegalFooters.tsx`, `app/orgs/[orgslug]/(withmenu)/layout.tsx`: modificados. Rodapé e montagem do portão.
- `app/auth/signup/OpenSignup.tsx`, `InviteOnlySignUp.tsx`, `app/api/signup/route.ts`: modificados.
- `components/Objects/Account/subpages/AccountDangerZone.tsx`: modificado. Passa a pedir a exclusão.
- `app/orgs/[orgslug]/dash/users/settings/[subpage]/page.tsx`: modificado. Ganha a subpágina `exclusoes`.
- `locales/*.json`: modificados.
- `next.config.js`: modificado. Rastreia `content/legal`.
- Testes novos: `tests/legal.test.mjs`.

---

### Task 1: Regra dos 16 anos, versões e rascunhos dos textos

**Files:**
- Modify: `apps/api/src/services/communities/consentimento.py`
- Create: `apps/api/src/services/legal/__init__.py` (vazio), `apps/api/src/services/legal/versoes.py`
- Create: `apps/web/content/legal/termos.md`, `apps/web/content/legal/privacidade.md`
- Test: `apps/api/src/tests/services/test_legal_regras.py`

**Interfaces:**
- Produces:
  - `consentimento.MIN_SIGNUP_AGE: int = 16`
  - `consentimento.meets_min_age(birth_month: Optional[str], today: date) -> bool`
  - `versoes.TERMS_VERSION: int = 1`, `versoes.PRIVACY_VERSION: int = 1`
  - As constantes de código `versoes.TERMS_ACCEPTANCE_REQUIRED`, `ACCOUNT_BLOCKED_AGE`, `TERMS_VERSION_OUTDATED`, `FAITH_CONSENT_REQUIRED`, `BIRTH_MONTH_REQUIRED`, `UNDER_MIN_AGE`, `DELETION_FORBIDDEN`, `DELETION_NOT_PENDING`, `DELETION_CONFIRMATION_MISMATCH`, cada uma uma string igual ao próprio nome.
  - Os dois markdown, com o cabeçalho abaixo.

- [ ] **Step 0: Conferir a base.** Rodar `git fetch origin` e `git log --oneline origin/discipulei -5`. Se a `origin/discipulei` andou desde `0ea90e9b`, fazer `git rebase origin/discipulei` antes de começar. Depois, de `apps/api`, rodar `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m alembic heads` e anotar a head no ledger (no momento do plano era `e7f9a1c3b5d4`). A Task 2 encadeia a migration nela.

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_legal_regras.py
from datetime import date
from pathlib import Path
import re
import pytest
from src.services.communities.consentimento import MIN_SIGNUP_AGE, meets_min_age
from src.services.legal import versoes

WEB = Path(__file__).resolve().parents[5] / "apps" / "web" / "content" / "legal"

def _cabecalho(nome):
    if not WEB.exists():
        pytest.skip("apps/web não está ao lado da API")
    texto = (WEB / f"{nome}.md").read_text(encoding="utf-8")
    versao = int(re.search(r"^versao:\s*(\d+)\s*$", texto, re.M).group(1))
    return versao, texto

def test_min_age_constant():
    assert MIN_SIGNUP_AGE == 16

def test_meets_min_age_month_after_16th_birthday():
    assert meets_min_age("2010-12", date(2026, 12, 22)) is False
    assert meets_min_age("2010-12", date(2027, 1, 1)) is True
    assert meets_min_age("2010-11", date(2026, 12, 22)) is True
    assert meets_min_age(None, date(2026, 12, 22)) is False
    assert meets_min_age("abc", date(2026, 12, 22)) is False

def test_versions_match_web_texts():
    assert _cabecalho("termos")[0] == versoes.TERMS_VERSION
    assert _cabecalho("privacidade")[0] == versoes.PRIVACY_VERSION

def test_texts_are_marked_as_proposal():
    for nome in ("termos", "privacidade"):
        texto = _cabecalho(nome)[1]
        assert "PROPOSTA — o dono revisa e decide" in texto
        assert "[DONO:" in texto

TOPICOS_PRIVACIDADE = ["## Quem trata os seus dados", "## Quais dados", "## Para que usamos",
    "## Base legal", "## Com quem compartilhamos", "## Seus direitos", "## Idade mínima",
    "## Por quanto tempo guardamos", "## Cookies", "## Mudanças nesta política"]
TOPICOS_TERMOS = ["## Quem pode usar", "## Sua conta", "## O que você publica",
    "## Regras de convivência", "## Exclusão da conta", "## Mudanças nestes termos", "## Foro"]

def test_texts_cover_required_topics():
    for t in TOPICOS_PRIVACIDADE:
        assert t in _cabecalho("privacidade")[1]
    for t in TOPICOS_TERMOS:
        assert t in _cabecalho("termos")[1]
```

- [ ] **Step 2: Rodar e ver falhar.** Comando: `...python.exe -m pytest src/tests/services/test_legal_regras.py -q`. Esperado: falha de importação (`MIN_SIGNUP_AGE`, `versoes`).

- [ ] **Step 3: Implementar `meets_min_age`** ao lado de `is_adult`, com a mesma lógica e `MIN_SIGNUP_AGE * 12 + 1`. Criar `versoes.py` com as constantes.

- [ ] **Step 4: Escrever os rascunhos em pt-BR.** Cada arquivo começa com:

```
---
versao: 1
vigente_desde: 2026-12-22
---

> PROPOSTA — o dono revisa e decide (ideal: revisão de advogado).
```

  Os dois arquivos usam exatamente os títulos `##` do teste. Conteúdo:
  - **`privacidade.md`**:
    - Quem trata: `[DONO: controlador — nome ou CNPJ]`, encarregado `[DONO: e-mail do encarregado de dados]`.
    - Dados: conta, mês e ano de nascimento, conteúdo de fé (notas, posts, desafios, marcas na Bíblia), uso e dispositivo.
    - Finalidades e base legal de cada uma, com o art. 11, I para o dado de fé (consentimento específico e destacado).
    - Compartilhamento: hospedagem, envio de e-mail e provedores de IA do Plus, quando houver.
    - Direitos do art. 18 e como exercê-los, com o link para `/excluir-conta`.
    - Idade mínima de 16 anos. Quem tem 16 ou 17 anos não aparece em Pessoas e não liga a leitura completa.
    - Retenção e exclusão: prazo `[DONO: prazo da exclusão — proposta 15 dias]`, backups `[DONO: retenção dos backups]`, e o que fica (o registro do pedido).
    - Cookies: só os de sessão e preferência.
    - Mudanças: nova versão pede novo aceite.
  - **`termos.md`**:
    - Quem pode usar: 16 anos ou mais.
    - Conta e segurança.
    - Conteúdo publicado e responsabilidade.
    - Convivência e moderação: denúncia e bloqueio.
    - Exclusão: pedido que um administrador conclui, no prazo `[DONO: …]`.
    - Mudanças: novo aceite.
    - Foro: `[DONO: foro]`.
    - Contato: `[DONO: e-mail de contato]`.

  Sem nome de pessoa nem dado real.

- [ ] **Step 5: Rodar e ver passar.** Mesmo comando. Esperado: `6 passed`.

- [ ] **Step 6: Commit.** `git add` dos arquivos acima. Mensagem: `feat(legal): 16+ age rule, legal text versions and draft texts`.

---

### Task 2: Tabelas, coluna `terms_legacy` e migration

**Files:**
- Create: `apps/api/src/db/legal.py`
- Modify: `apps/api/src/db/users.py` (na classe `User`)
- Create: `apps/api/migrations/versions/f2b4d6e8a0c3_termos_e_exclusao.py`
- Test: `apps/api/src/tests/services/test_legal_modelos.py`

**Interfaces:**
- Produces (em `src/db/legal.py`; timestamps em `String(40)` ISO UTC, como em `CommunityProfileConsent`):
  - `TermsAcceptance` (`__tablename__ = "terms_acceptance"`): `id`, `user_id` (FK `user.id` CASCADE, NN, index), `terms_version: int`, `privacy_version: int`, `faith_consent: bool`, `accepted_at: str`.
  - `AccountDeletionRequest` (`"account_deletion_request"`): `id`, `request_uuid: str` (unique, index), `user_id` (FK `user.id` CASCADE, NN, index), `status: str` (`"pending" | "done" | "canceled"`, String(16)), `requested_at: str`, `canceled_at: Optional[str]`, `concluded_at: Optional[str]`, `concluded_by: Optional[int]` (FK `user.id` SET NULL).
  - Schemas:
    - `TermsAccept(terms_version: int, privacy_version: int, faith_consent: bool, birth_month: Optional[str] = None)`
    - `LegalStatusRead(state: str, needs_age: bool, legacy: bool, terms_version: int, privacy_version: int, accepted_terms_version: Optional[int], accepted_privacy_version: Optional[int])`, com `state` em `"ok" | "pending" | "blocked_age"`
    - `DeletionRequestRead(request_uuid, status, requested_at, canceled_at, concluded_at)`
    - `AdminDeletionRequestRead(DeletionRequestRead + user_uuid: str, username: str, display_name: str, email: str, can_conclude: bool)`
    - `ConcludeDeletion(confirmation: str)`
- `User.terms_legacy: bool`, com `default=False`, `sa_column=Column(Boolean, nullable=False, server_default=sa.false())`.

- [ ] **Step 1: Testes que falham**

```python
def test_single_alembic_head_is_n60():
    # parse com ast todos os arquivos de migrations/versions; heads = revisões que
    # não são down_revision de ninguém (tratar tupla e aspas duplas)
    assert heads == {"f2b4d6e8a0c3"}

def test_tables_registered_with_user_fks():
    t = SQLModel.metadata.tables
    assert {fk.ondelete for fk in t["terms_acceptance"].foreign_keys} == {"CASCADE"}
    fks = {fk.parent.name: fk.ondelete for fk in t["account_deletion_request"].foreign_keys}
    assert fks == {"user_id": "CASCADE", "concluded_by": "SET NULL"}

async def test_terms_legacy_defaults_false(db, regular_user):
    user = await db.get(User, regular_user.id)
    assert user.terms_legacy is False
```

- [ ] **Step 2: Rodar e ver falhar.** Esperado: `KeyError: 'terms_acceptance'` e a head errada.

- [ ] **Step 3: Implementar os modelos e a migration.**
  - `revision = 'f2b4d6e8a0c3'`, `down_revision` = a head anotada no Step 0 da Task 1.
  - `upgrade()` é idempotente (consulta o inspector):
    - cria as duas tabelas;
    - adiciona `user.terms_legacy` com `server_default=sa.false()`;
    - executa `UPDATE "user" SET terms_legacy = true`, para que **toda conta existente no deploy** seja "antiga".
  - `downgrade()` remove as tabelas e a coluna (com `batch_alter_table`).

- [ ] **Step 4: Rodar e ver passar.** Esperado: `3 passed`. Rodar também `src/tests/services/test_pessoas_visiveis.py`. Esperado: todos passam.

- [ ] **Step 5: Commit.** Mensagem: `feat(legal): terms acceptance and deletion request tables`.

---

### Task 3: Situação legal e aceite

**Files:**
- Create: `apps/api/src/services/legal/aceite.py`, `apps/api/src/routers/legal.py`
- Modify: `apps/api/src/router.py` (`v1_router.include_router(legal_router_module.router, prefix="/legal", tags=["legal"])`, sem dependências de trava)
- Test: `apps/api/src/tests/services/test_legal_aceite.py`

**Interfaces:**
- Consumes: Task 1 (`meets_min_age`, `parse_birth_month`, `versoes.*`) e Task 2 (modelos).
- Produces:
  - `async def get_legal_status(db, user_id: int, today: Optional[date] = None) -> LegalStatusRead`
  - `async def accept_terms(db, user_id: int, data: TermsAccept, today: Optional[date] = None) -> LegalStatusRead`
  - `def is_legacy(user: User) -> bool`: `user.terms_legacy` ou `user.signup_method == DEMO_SIGNUP_METHOD`
  - Rotas `GET /api/v1/legal/status` e `POST /api/v1/legal/accept`. Exigem usuário de sessão e recusam token de API (`get_authenticated_non_api_token_user`).
- Cálculo do `state`:
  - `blocked_age` se `birth_month` existe e `not meets_min_age`;
  - senão `ok` se o último aceite é atual e `birth_month` existe;
  - senão `pending`.
  - `needs_age = birth_month is None`.

- [ ] **Step 1: Testes que falham** (datas fixas via `today`; usar o helper `_months_ago` de `test_pessoas_visiveis.py`):

```python
async def test_new_user_is_pending_and_needs_age(db, regular_user):
    s = await get_legal_status(db, regular_user.id)
    assert (s.state, s.needs_age, s.legacy) == ("pending", True, False)

async def test_accept_records_row_and_birth_month(db, regular_user):
    s = await accept_terms(db, regular_user.id, TermsAccept(terms_version=1, privacy_version=1, faith_consent=True, birth_month=ADULT))
    assert s.state == "ok"
    assert (await db.get(User, regular_user.id)).birth_month == ADULT

async def test_accept_without_birth_month_when_already_known(db, regular_user):  # Review Focus 1
    # birth_month já gravado (como pelo aceite da N55) → aceitar sem birth_month dá "ok"

async def test_accept_requires_birth_month_when_unknown(db, regular_user):
    # sem birth_month gravado e sem enviar → HTTPException 422, detail["code"] == "BIRTH_MONTH_REQUIRED"

async def test_faith_consent_is_required(db, regular_user):
    # faith_consent=False → 422 "FAITH_CONSENT_REQUIRED"; nenhuma linha gravada

async def test_under_16_is_blocked_and_no_acceptance_row(db, regular_user):
    # birth_month de 15 anos → retorna state "blocked_age"; birth_month gravado; 0 linhas de aceite

async def test_block_lifts_after_16th_birthday(db, regular_user):
    # birth_month "2010-12", com aceite atual: today=date(2026,12,22) → "blocked_age"; today=date(2027,1,1) → "ok"

async def test_version_bump_requires_new_acceptance(db, regular_user, monkeypatch):  # Review Focus 2
    # aceita v1; monkeypatch versoes.TERMS_VERSION = 2 → status "pending";
    # aceitar com terms_version=1 → 409 "TERMS_VERSION_OUTDATED"; com 2 → "ok"; 2 linhas no total

async def test_acceptance_is_append_only(db, regular_user):
    # aceitar duas vezes → 2 linhas, a primeira inalterada

async def test_legacy_flag_is_reported(db, regular_user):
    # terms_legacy=True → s.legacy is True
```

- [ ] **Step 2: Rodar e ver falhar.** Esperado: `ModuleNotFoundError: src.services.legal.aceite`.
- [ ] **Step 3: Implementar o serviço e o router.**
  - O serviço lê `versoes.TERMS_VERSION` em tempo de chamada (por atributo do módulo, não por import do nome), para o monkeypatch funcionar.
  - Ordem das checagens no `accept_terms`:
    1. versões, que dão 409;
    2. `faith_consent`;
    3. `birth_month`: se o usuário não tem, é obrigatório; se tem, o valor enviado é ignorado. Validar com `parse_birth_month` (422 `BIRTH_MONTH_REQUIRED` se inválido) e gravar.
    4. Menor de 16: grava a idade, faz commit e devolve a situação sem criar a linha de aceite.
    5. Senão: insere a linha e faz commit.
- [ ] **Step 4: Rodar e ver passar.** Esperado: `9 passed`.
- [ ] **Step 5: Commit.** Mensagem: `feat(legal): legal status and terms acceptance endpoints`.

---

### Task 4: Cadastro por e-mail exige aceite e idade

**Files:**
- Modify: `apps/api/src/db/users.py` (`UserCreate` ganha `birth_month: Optional[str] = None`, `terms_version: Optional[int] = None`, `privacy_version: Optional[int] = None`, `faith_consent: bool = False`)
- Modify: `apps/api/src/routers/users.py`, nas rotas `POST /{org_id}` (`api_create_user_with_orgid`), `POST /{org_id}/invite/{invite_code}` e `POST /` (`api_create_user_without_org`)
- Modify: `apps/api/src/services/legal/aceite.py`
- Test: `apps/api/src/tests/services/test_legal_cadastro.py`

**Interfaces:**
- Produces:
  - `def validate_signup_legal(data: UserCreate, today: Optional[date] = None) -> None`. Levanta 422 com códigos, nesta ordem: `BIRTH_MONTH_REQUIRED` (ausente ou inválido), `UNDER_MIN_AGE`, `TERMS_VERSION_OUTDATED` (409, versão ausente ou diferente da vigente), `FAITH_CONSENT_REQUIRED`.
  - `async def record_signup_acceptance(db, user_id: int, data: UserCreate) -> None`. Grava `birth_month` e a linha de aceite.
- As três rotas chamam `validate_signup_legal` **antes** de `create_user`, para que não se crie a conta. Depois do sucesso, chamam `record_signup_acceptance(db, created.id, user_object)`.
- O caminho do Google (`services/auth/utils.py`) **não muda**: a conta nasce sem aceite e com `terms_legacy=False`, e cai no portão estrito.

- [ ] **Step 1: Testes que falham**

```python
def test_validate_rejects_missing_birth_month(): ...      # 422 BIRTH_MONTH_REQUIRED
def test_validate_rejects_bad_birth_month(): ...          # "2026-13" → 422 BIRTH_MONTH_REQUIRED
def test_validate_rejects_under_16(): ...                 # 422 UNDER_MIN_AGE
def test_validate_rejects_old_version(): ...              # terms_version=0 → 409 TERMS_VERSION_OUTDATED
def test_validate_rejects_missing_faith_consent(): ...    # 422 FAITH_CONSENT_REQUIRED
def test_validate_accepts_complete_adult(): ...           # não levanta

async def test_signup_route_under_16_creates_no_user(...):
    # app FastAPI mínimo com o router de users (padrão de tests/routers/test_admin_router.py),
    # override de get_db_session / get_current_user (anônimo); bypass_rbac/bypass_webhooks/bypass_analytics;
    # POST /api/v1/users/{org.id} com birth_month de 15 anos → 422, detail.code == "UNDER_MIN_AGE";
    # count(User where email == enviado) == 0

async def test_signup_route_records_acceptance(...):
    # cadastro completo e adulto → 200; status do novo usuário == "ok"; 1 linha de TermsAcceptance
```

- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar.**
  - Conferir com um teste que `User.model_validate(user_object)` em `create_user` copia `birth_month` sem quebrar e ignora os campos `terms_*` e `faith_consent`.
  - Se `model_validate` não ignorar algum campo, remover os campos legais do objeto antes de `create_user`, com `user_object.model_copy(update=...)`, e registrar a ruling no ledger.
- [ ] **Step 4: Rodar e ver passar.** Rodar também os testes de cadastro já existentes: `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest src/tests/routers -q -k "user or signup"`. Esperado: verdes. Testes antigos que cadastram sem os campos novos devem ser atualizados para enviar um cadastro completo, e cada atualização é registrada no ledger.
- [ ] **Step 5: Commit.** Mensagem: `feat(legal): email signup requires birth month, terms and faith consent`.

---

### Task 5: A trava no servidor

**Files:**
- Create: `apps/api/src/services/legal/portao.py`
- Modify: `apps/api/src/router.py`
- Test: `apps/api/src/tests/services/test_legal_portao.py`

**Interfaces:**
- Consumes: `get_legal_status` (Task 3).
- Produces:
  - `def subject_user_id(user) -> Optional[int]`: o id de `PublicUser`, `APITokenUser.created_by_user_id`, ou `None` para `AnonymousUser` e `SuperadminAPITokenUser`.
  - `async def check_legal_access(db, user_id: int, *, scope: Literal["read", "write"], today: Optional[date] = None) -> None`:
    - `blocked_age` → 403 `ACCOUNT_BLOCKED_AGE` sempre;
    - `pending` + `write` → 403 `TERMS_ACCEPTANCE_REQUIRED`;
    - `pending` + `read` → 403 `TERMS_ACCEPTANCE_REQUIRED` só se `not legacy`.
  - `def legal_gate(area: Literal["community", "notes"]) -> Callable`: uma dependência FastAPI `(request: Request, db = Depends(get_db_session), current_user = Depends(get_current_user))`.
    - `scope` é `"read"` se `area == "notes"` ou se o método está em GET/HEAD/OPTIONS; senão é `"write"`.
    - Sem `subject_user_id`, deixa passar.
    - A função devolvida carrega o atributo `legal_gate_area = area`.
- Montagem em `router.py`. Acrescentar `Depends(legal_gate("community"))` às `dependencies` já existentes de:
  - `communities_router_module`
  - `discussions_router_module`
  - `social_router_module`
  - `membros_router_module`
  - `moderacao_router_module`
  - `batepapos_router_module` (as duas montagens, `/agenda` e `/batepapos`)

  Acrescentar `dependencies=[Depends(legal_gate("notes"))]` a:
  - `notes_router_module` (`/notes`)
  - `bible_marks_router_module` (`/biblia/marcas`)

  O router `/legal` fica **sem** trava.

- [ ] **Step 1: Testes que falham**

```python
async def test_write_blocked_without_acceptance(db, regular_user):  # 403 TERMS_ACCEPTANCE_REQUIRED
async def test_legacy_can_read_but_not_write(db, regular_user):    # terms_legacy=True: read passa, write 403
async def test_new_account_cannot_read(db, regular_user):          # terms_legacy=False: read 403
async def test_blocked_age_blocks_read_and_write(db, regular_user): # 403 ACCOUNT_BLOCKED_AGE nos dois
async def test_accepted_user_passes(db, regular_user)

def test_subject_user_id_variants():
    # PublicUser → id; APITokenUser(created_by_user_id=7) → 7; AnonymousUser → None

async def test_api_token_owner_without_acceptance_is_blocked(...):  # Review Focus 3
    # app mínimo com o router de discussions montado como no router.py (com a trava);
    # override de get_current_user → APITokenUser cujo created_by_user_id não tem aceite;
    # POST de criar discussão → 403, detail.code == "TERMS_ACCEPTANCE_REQUIRED"

def test_every_community_and_notes_route_is_gated():
    from src.router import v1_router
    GATED = {
        "src.routers.communities.communities": "community", "src.routers.communities.discussions": "community",
        "src.routers.communities.social": "community", "src.routers.communities.membros": "community",
        "src.routers.communities.moderacao": "community", "src.routers.communities.batepapos": "community",
        "src.routers.notes": "notes", "src.routers.bible_marks": "notes",
    }
    for route in v1_router.routes:
        area = GATED.get(getattr(route.endpoint, "__module__", ""))
        if area:
            areas = {getattr(d.call, "legal_gate_area", None) for d in route.dependant.dependencies}
            assert area in areas, route.path

def test_legal_router_is_not_gated(): ...  # nenhuma rota /api/v1/legal tem legal_gate_area
```

- [ ] **Step 2: Rodar e ver falhar.**
- [ ] **Step 3: Implementar o `portao.py` e a montagem no `router.py`.**
- [ ] **Step 4: Rodar e ver passar.** Rodar também, um arquivo por vez, as suítes da comunidade e do Caderno, que passam a ver a trava: `test_comunidade_social.py`, `test_comunidade_v5.py`, `test_moderacao_denuncia_bloqueio.py`, `test_agenda.py`, `test_pessoas_visiveis.py`, e os arquivos `tests/services/test_notes*.py`.
  - Testes de serviço chamados direto não passam pelo router e não mudam.
  - Testes de rota que quebrarem pela trava ganham um usuário com aceite atual, num helper `aceitar(db, user_id)` em `tests/services/legal_apoio.py`, e não um bypass.
  - Registrar no ledger cada teste ajustado.
- [ ] **Step 5: Commit.** Mensagem: `feat(legal): server-side gate on community and notes routers`.

---

### Task 6: Pedido de exclusão e aviso aos administradores

**Files:**
- Create: `apps/api/src/services/legal/pedidos.py`
- Modify: `apps/api/src/routers/legal.py`
- Test: `apps/api/src/tests/services/test_legal_pedidos.py`

**Interfaces:**
- Produces:
  - `async def request_deletion(db, user_id: int) -> DeletionRequestRead`: idempotente; se já há um pedido `pending`, devolve esse.
  - `async def get_my_deletion_request(db, user_id: int) -> Optional[DeletionRequestRead]`: o mais recente.
  - `async def cancel_deletion(db, user_id: int) -> DeletionRequestRead`: 409 `DELETION_NOT_PENDING` se não houver pedido pendente.
  - `async def can_conclude(db, actor_id: int, target_user_id: int) -> bool`:
    - superadmin → True;
    - `actor_id == target_user_id` → False;
    - senão True só se o alvo pertence a **exatamente uma** organização e o ator tem `role_id == ADMIN_ROLE_ID` nela.
  - `async def list_deletion_requests(db, actor_id: int, org_id: int, status: str, page: int = 1, per_page: int = 20) -> list[AdminDeletionRequestRead]`:
    - 403 `DELETION_FORBIDDEN` se o ator não é admin (role 1) da organização nem superadmin;
    - lista os pedidos de membros da organização, mais recentes primeiro.
  - `def notify_admins_of_request(admins: list[tuple[str, str]], username: str, painel_url: str) -> None`:
    - envio síncrono por `send_email`, um e-mail por administrador, cada envio em try/except com `logger.warning`;
    - HTML inline com `html.escape`, em pt-BR fixo, no padrão de `batepapos_scheduler._send`;
    - assunto: "Pedido de exclusão de conta no Discipulei".
  - O `request_deletion` chama o aviso em thread (`asyncio.to_thread`) para os administradores (role 1, `email_verified`) de todas as organizações da pessoa, e **só na criação**, não no retorno idempotente.
  - Rotas:
    - `GET /legal/deletion-request`, `POST /legal/deletion-request`, `DELETE /legal/deletion-request`: usuário de sessão; **não** passam pela trava, para que a conta bloqueada consiga pedir.
    - `GET /legal/admin/deletion-requests?org_id=&status=pending|done|canceled&page=`.

- [ ] **Step 1: Testes que falham**

```python
async def test_request_is_idempotent(db, regular_user, monkeypatch):   # Review Focus 5
    # 2 chamadas → mesmo request_uuid; 1 linha; aviso chamado 1 vez (monkeypatch em notify_admins_of_request)
async def test_cancel_then_request_again(db, regular_user):            # Review Focus 5
    # cancel → status "canceled"; novo request → uuid diferente, "pending"
async def test_cancel_without_pending_conflicts(db, regular_user):     # 409 DELETION_NOT_PENDING
async def test_admin_lists_pending_of_own_org(db, admin_user, regular_user, org)
async def test_member_cannot_list(db, regular_user, org):              # 403 DELETION_FORBIDDEN
async def test_can_conclude_rules(db, admin_user, regular_user, org, other_org):
    # admin da única org do alvo → True; alvo também em other_org → False; ator == alvo → False;
    # ator superadmin → True
def test_notify_escapes_username(monkeypatch):
    # username "<b>x</b>" → o corpo enviado contém "&lt;b&gt;x&lt;/b&gt;"
```

- [ ] **Step 2: Rodar e ver falhar.** **Step 3: Implementar.** **Step 4: Rodar e ver passar** (`7 passed`).
- [ ] **Step 5: Commit.** Mensagem: `feat(legal): account deletion requests with admin notice`.

---

### Task 7: Exclusão completa, guiada pelo metadata

**Files:**
- Create: `apps/api/src/services/legal/exclusao.py`
- Modify: `apps/api/src/services/admin/admin.py`. Extrair de `anonymize_user` a função `def scrub_user_fields(user: User, now: str) -> None`, com os mesmos campos (`email`/`username` placeholders `deleted-user-{id}@anonymized.example.com` / `deleted_user_{id}`, `first_name` "Deleted", `last_name` "User", `avatar_image` "", `bio` "", `details` {}, `profile` {}, `password` "", `email_verified` False, `email_verified_at` None, `last_login_ip` None, `signup_method` "anonymized", `birth_month` None, `update_date`). Na exclusão completa também limpar `extra_metadata = {}` e `is_superadmin = False`. `anonymize_user` passa a chamar o helper, sem mudança de comportamento.
- Modify: `apps/api/src/db/user_audit_events.py`. Adicionar `ACCOUNT_DELETED = "account_deleted"` ao `UserAuditEventType`.
- Modify: `apps/api/src/routers/legal.py`. Nova rota `POST /legal/admin/deletion-requests/{request_uuid}/conclude`, com corpo `ConcludeDeletion`.
- Test: `apps/api/src/tests/services/test_legal_exclusao.py`

**Interfaces:**
- Produces:
  - `DELETION_RULES: dict[str, tuple[Literal["delete", "keep"], str]]`. A chave é `"tabela.coluna"` de cada FK para `user.id` e o valor é `(ação, motivo em pt-BR)`.
  - `EXTRA_USER_COLUMNS: dict[str, tuple[...]]`: colunas de usuário sem FK, com `"code_submission.user_id": ("delete", ...)` e `"media_share_token.created_by_user_id": ("delete", ...)`.
  - `@dataclass DeletionReport(rows: dict[str, int], storage_keys: list[str], user_dir: Optional[str])`.
  - `async def delete_account(db, user_id: int) -> DeletionReport`: não faz commit.
  - `async def conclude_deletion(db, actor_id: int, request_uuid: str, confirmation: str) -> DeletionRequestRead`.
- Regras **keep**, com o motivo e tudo o mais `delete`:
  - `board.created_by`, `playground.created_by`, `activity.last_modified_by_id`, `activityversion.created_by_id`, `resourceauthor.user_id`, `community_event.created_by`: conteúdo compartilhado com outras pessoas; a autoria fica anônima pela anonimização da linha `user`.
  - `moderation_case.target_user_id`, `moderation_case.decided_by`, `moderation_action.actor_id`: registro de moderação; denúncias de terceiros ficam sem o nome.
  - `webhook_endpoint.created_by_user_id`: configuração da organização, sem dado pessoal.
  - `userorganization.user_id`: o vínculo anônimo fica, para o pedido continuar visível no painel da organização (igual a `anonymize_user`).
  - `account_deletion_request.user_id`, `account_deletion_request.concluded_by`: o registro mínimo do pedido.
  - Toda outra coluna do inventário é `delete`, inclusive:
    - `user_audit_event.user_id` (os eventos antigos têm IP);
    - `terms_acceptance.user_id`;
    - `apitoken.created_by_user_id` (de todas as organizações);
    - as duas colunas de `user_follow`, de `user_block` e de `community_notification`;
    - `community_report.reporter_id`.
- Algoritmo de `delete_account` (o SQLite dos testes não aplica `ON DELETE`, então a cascata é feita no código, igual ao que o Postgres faria):

```
storage_keys = note_attachment.storage_key onde user_id == uid
para cada regra "delete" (e EXTRA_USER_COLUMNS): ids = pk das linhas com coluna == uid; await _purge(tabela, ids)
_purge(tabela, ids):
    se não há ids: return
    para cada tabela filha com FK apontando para tabela.pk (exceto a tabela "user"):
        CASCADE  → _purge(filha, pks das filhas com fk in ids)
        SET NULL → UPDATE filha SET fk = NULL WHERE fk in ids
    DELETE FROM tabela WHERE pk in ids
tabelas sem coluna "id" (ex.: note_sync_counter): DELETE direto pela coluna de usuário; nada aponta para elas
scrub_user_fields(user, now)
user_dir = f"content/users/{user_uuid}"  (capturar o user_uuid antes do scrub)
```

- `conclude_deletion`:
  1. 404 se o pedido não existe; 409 `DELETION_NOT_PENDING` se não está `pending`; 403 `DELETION_FORBIDDEN` se `not can_conclude`.
  2. 422 `DELETION_CONFIRMATION_MISMATCH` se `confirmation.strip() != username atual do alvo`.
  3. `delete_account`. O pedido fica `done`, com `concluded_at` e `concluded_by`. Commit.
  4. Depois do commit: `remove_bytes(key)` para cada chave; `asyncio.to_thread(delete_storage_directory, user_dir)`; `routers.users._invalidate_session_cache(uid)` em try/except; `record_audit_event(event_type="account_deleted", user_id=uid, metadata={"request_uuid": ..., "concluded_by": actor_id})`.
- Os testes fazem monkeypatch em `remove_bytes` e `delete_storage_directory`. Nenhum toca o disco real.

- [ ] **Step 1: Testes que falham**

```python
def test_every_user_fk_has_a_rule():
    import_all_models()  # de src.core.events.database
    fks = {f"{t.name}.{fk.parent.name}" for t in SQLModel.metadata.tables.values()
           for fk in t.foreign_keys if fk.column.table.name == "user" and fk.column.name == "id"}
    faltando = fks - DELETION_RULES.keys()
    assert not faltando, f"tabelas sem regra de exclusão: {sorted(faltando)}"
    assert not (DELETION_RULES.keys() - fks), "regra para coluna que não existe"

def test_rules_have_reasons():
    assert all(acao in ("delete", "keep") and motivo.strip() for acao, motivo in DELETION_RULES.values())

async def test_delete_account_removes_personal_content(db, regular_user, org, monkeypatch):
    # semear para o alvo: Note + NoteAttachment(storage_key), BibleVerseMark, Discussion + comentário,
    # DiscussionReaction, CommunityEventRsvp, UserFollow (nos dois sentidos), CommunityProfile + CommunityProfileConsent,
    # APIToken, TermsAcceptance, UserAuditEvent
    # delete_account → nenhuma linha restante com o user_id dele em cada uma dessas tabelas;
    # report.storage_keys contém a chave; a linha user existe, com email "deleted-user-{id}@anonymized.example.com"
    # e birth_month None

async def test_delete_account_keeps_other_peoples_posts(db, admin_user, regular_user, org):  # Review Focus 4
    # A = alvo, B = outra pessoa. Post de B com comentário de A; post de A com comentário de B;
    # CommunityNotification para B apontando para o post de A
    # depois: o post de B existe; o comentário de A sumiu; o post de A e o comentário de B nele sumiram;
    # a notificação sumiu

async def test_original_email_is_free_again(db, regular_user):
    # depois da exclusão, nenhum User tem o e-mail original

async def test_conclude_requires_typed_username(db, admin_user, regular_user, org):
    # confirmação "errado" → 422 DELETION_CONFIRMATION_MISMATCH; o pedido continua pending

async def test_conclude_marks_done_and_deletes_files(db, admin_user, regular_user, org, monkeypatch):
    # confirmação == username → status "done", concluded_by == admin_user.id;
    # remove_bytes chamado com a chave; delete_storage_directory chamado com "content/users/{uuid}"

async def test_conclude_twice_conflicts(db, admin_user, regular_user, org, monkeypatch):  # Review Focus 5
    # segunda conclusão → 409 DELETION_NOT_PENDING

async def test_member_cannot_conclude(db, regular_user, ...):  # 403 DELETION_FORBIDDEN
```

- [ ] **Step 2: Rodar e ver falhar.** Esperado: falha de importação. Depois do registro inicial, o teste de metadata lista as colunas que faltam. O inventário do recon tem 54 colunas FK em 51 tabelas, mais as 3 novas da Task 2.
- [ ] **Step 3: Implementar `exclusao.py`, `scrub_user_fields` e a rota.** Rodar `src/tests/admin/test_admin_api.py` para provar que `anonymize_user` não mudou.
- [ ] **Step 4: Rodar e ver passar.** Rodar `test_legal_exclusao.py` e `test_admin_api.py`. Esperado: verdes.
- [ ] **Step 5: Commit.** Mensagem: `feat(legal): full account deletion driven by a per-table rule registry`.

---

### Task 8: Web — regras puras, serviços e evento do portão

**Files:**
- Create: `apps/web/lib/discipulei/legal.ts` (puro, sem imports)
- Create: `apps/web/services/legal/legal.ts`
- Modify: `apps/web/services/utils/ts/requests.ts` (em `errorHandling`, depois de `error.detail = detail`)
- Test: `apps/web/tests/legal.test.mjs`

**Interfaces:**
- Produces (`lib/discipulei/legal.ts`):
  - `VERSOES_LEGAIS = { termos: 1, privacidade: 1 } as const`
  - `IDADE_MINIMA = 16`
  - `temIdadeMinima(valor: string | null | undefined, hoje: Date): boolean`, com a mesma regra da API
  - `lerCabecalho(md: string): { versao: number; vigenteDesde: string; corpo: string }`
  - `validarCamposLegais(v: { birth_month: string; aceitou_termos: boolean; consentiu_fe: boolean }, hoje: Date): Partial<Record<'birth_month' | 'aceitou_termos' | 'consentiu_fe', string>>`, que devolve chaves i18n `legal.erros.mes_obrigatorio`, `legal.erros.menor_16`, `legal.erros.aceite_obrigatorio`, `legal.erros.fe_obrigatoria`
  - `CODIGOS_PORTAO = ['TERMS_ACCEPTANCE_REQUIRED', 'ACCOUNT_BLOCKED_AGE'] as const`
  - `EVENTO_PORTAO_LEGAL = 'discipulei:portao-legal'`
  - `chaveErroLegal(code: string): string | null`, que mapeia os 9 códigos da API para `legal.erros.<snake>`
- Produces (`services/legal/legal.ts`). Todas usam `errorHandling` e `RequestBodyWithAuthHeader`, e todas têm o token como último parâmetro:
  - `obterSituacaoLegal(token)`
  - `aceitarTermos(body: { terms_version; privacy_version; faith_consent; birth_month? }, token)`
  - `obterPedidoExclusao(token)`, `pedirExclusao(token)`, `cancelarPedidoExclusao(token)`
  - `listarPedidosExclusao(orgId, situacao, pagina, token)`, `concluirExclusao(requestUuid, confirmacao, token)`
- `requests.ts`: se `res.status === 403` e `detail?.code` está em `CODIGOS_PORTAO` e existe `window`, dispara `window.dispatchEvent(new CustomEvent(EVENTO_PORTAO_LEGAL, { detail: { code } }))` e segue lançando o erro, como já faz.

- [ ] **Step 1: Testes que falham** (`node:test` com `assert/strict`):
  - `temIdadeMinima('2010-12', new Date(2026, 11, 22)) === false`; `(…, new Date(2027, 0, 1)) === true`; `null` → false.
  - `lerCabecalho` do texto real `content/legal/termos.md` (via `readFileSync`) → `versao === VERSOES_LEGAIS.termos`. O mesmo para a privacidade.
  - `validarCamposLegais` com tudo vazio → as 3 chaves (`mes_obrigatorio`, `aceite_obrigatorio`, `fe_obrigatoria`). Com 15 anos → `menor_16`. Adulto completo → `{}`.
  - `chaveErroLegal('UNDER_MIN_AGE') === 'legal.erros.under_min_age'`; código desconhecido → `null`.
  - `readFileSync('services/utils/ts/requests.ts')` contém `EVENTO_PORTAO_LEGAL`.
- [ ] **Step 2: Rodar e ver falhar.** `node --test tests/legal.test.mjs`. **Step 3: Implementar.** **Step 4: Rodar e ver passar.**
- [ ] **Step 5: Commit.** Mensagem: `feat(web): legal rules, legal API services and gate event`.

---

### Task 9: Web — páginas `/termos` e `/privacidade`, rodapé e textos

**Files:**
- Create: `apps/web/lib/discipulei/legalServidor.ts`: `lerTextoLegal(nome: 'termos' | 'privacidade')`, com `fs.readFileSync(path.join(process.cwd(), 'content/legal', nome + '.md'))` e `lerCabecalho`.
- Create: `apps/web/components/Discipulei/Legal/PaginaLegal.tsx`: server component que recebe `{ titulo, versao, vigenteDesde, corpo }`. Renderiza com `react-markdown` + `remark-gfm`, no padrão de `MarkdownActivity.tsx`. Mostra "Versão {n} · em vigor desde {dd/mm/aaaa}". Tem coluna de leitura estreita, sem shell do app, e um link "Voltar ao Discipulei" para `/`.
- Create: `apps/web/app/orgs/[orgslug]/termos/page.tsx`, `app/orgs/[orgslug]/privacidade/page.tsx`: server components com `export const metadata` (título e descrição). São públicas e indexáveis.
- Modify: `apps/web/next.config.js`: `outputFileTracingIncludes: { '/orgs/[orgslug]/termos': ['./content/legal/**'], '/orgs/[orgslug]/privacidade': ['./content/legal/**'] }`, mesclado com o que existir. Conferir no `Dockerfile` que o standalone não copia `content/`; se copiar, o include continua inofensivo.
- Modify: `apps/web/components/Footers/LegalFooters.tsx`: `TERMS_URL = '/termos'`, `PRIVACY_URL = '/privacidade'`, com `next/link` na mesma aba (sem `target="_blank"`). `SOURCE_URL` continua. Acrescentar `t('auth.terms_suffix')` depois do link da privacidade.
- Modify: `apps/web/app/orgs/[orgslug]/(withmenu)/layout.tsx`: no `OrgFooter`, links "Termos de uso · Privacidade" para `/termos` e `/privacidade`, ao lado do `LinkDenunciarProblema`.
- Modify: `apps/web/locales/*.json`, chaves de `auth`:
  - pt: `terms_text` "Ao continuar, você concorda com os", `terms_of_service` "Termos de uso", `and` "e a", `privacy_policy` "Política de privacidade", `terms_suffix` "do Discipulei".
  - en: "By continuing, you agree to Discipulei's", "Terms of use", "and", "Privacy policy", `terms_suffix` "".
  - es: "Al continuar, aceptas los", "Términos de uso", "y la", "Política de privacidad", "de Discipulei".
  - Os outros 19 idiomas: trocar "LearnHouse" por "Discipulei" em `terms_text` e acrescentar `terms_suffix` "".
- Modify: `apps/web/locales/{pt,en,es}.json`: bloco novo `legal`, com `titulo_termos`, `titulo_privacidade`, `versao_vigente` ("Versão {versao} · em vigor desde {data}") e `voltar`, mais as chaves das Tasks 10 a 12. Os outros idiomas caem no fallback do i18n existente.
- Test: `apps/web/tests/legal.test.mjs` (acrescentar)

- [ ] **Step 1: Testes que falham:**
  - `LegalFooters.tsx` não contém `learnhouse.io` e contém `'/termos'`, `'/privacidade'` e o `SOURCE_URL`.
  - `pt.json`: `auth.terms_of_service === 'Termos de uso'`, `auth.terms_suffix === 'do Discipulei'`.
  - Nenhum `locales/*.json` tem "LearnHouse" em `auth.terms_text`.
  - `next.config.js` contém `content/legal`.
  - As páginas `termos/page.tsx` e `privacidade/page.tsx` existem fora de `(withmenu)`.
- [ ] **Step 2: Ver falhar.**
- [ ] **Step 3: Implementar.**
- [ ] **Step 4: Ver passar.** Rodar o tsc: só os 20 TS2307 esperados.
- [ ] **Step 5: Verificação manual.** Subir o dev (`node node_modules/next/dist/bin/next dev --webpack -p 3333`) e abrir `http://localhost:3333/termos` sem login. A página renderiza com versão e data. Parar o dev pelo id.
- [ ] **Step 6: Commit.** Mensagem: `feat(web): public terms and privacy pages; footer points to Discipulei texts`.

---

### Task 10: Web — campos legais no cadastro

**Files:**
- Create: `apps/web/components/Discipulei/Legal/CamposLegais.tsx`. Componente controlado com props `{ valores, erros, onChange }`. Tem:
  - `<select>` de mês e ano com `mesesDeNascimento(new Date())` (de `lib/discipulei/consentimento.ts`), rótulo "Mês e ano de nascimento" e ajuda "Você precisa ter 16 anos ou mais.";
  - checkbox "Li e aceito os [Termos de uso] e a [Política de privacidade].", com links que abrem `/termos` e `/privacidade` em `target="_blank"`;
  - **caixa em destaque e separada** (borda e fundo próprios) com o checkbox de fé: "Autorizo o Discipulei a tratar dados sobre a minha fé — o que escrevo em notas, posts e desafios — para o app funcionar. É um dado sensível pela LGPD (art. 11). Sem essa autorização não é possível usar o app."
- Modify: `apps/web/app/auth/signup/OpenSignup.tsx` e `InviteOnlySignUp.tsx`:
  - `initialValues` ganha `birth_month: ''`, `aceitou_termos: false`, `consentiu_fe: false`;
  - o `validate` mescla `validarCamposLegais`;
  - o envio inclui `birth_month`, `terms_version: VERSOES_LEGAIS.termos`, `privacy_version: VERSOES_LEGAIS.privacidade`, `faith_consent: consentiu_fe`;
  - no erro, se `chaveErroLegal(message?.detail?.code)` existir, mostra `t(chave)`; senão mantém o `getErrorMessage`.
- Modify: `apps/web/app/api/signup/route.ts`: `SignupBody`, a desestruturação **e** o `backendBody` ganham `birth_month`, `terms_version`, `privacy_version`, `faith_consent`.
- Modify: `apps/web/services/auth/auth.ts`: o tipo `NewAccountBody` ganha os 4 campos.
- Locales pt/en/es: `legal.campos.*` (`nascimento`, `nascimento_ajuda`, `aceite`, `fe`) e `legal.erros.*` (as 4 chaves de validação mais as 9 da API).
- Test: `apps/web/tests/legal.test.mjs` (acrescentar)

- [ ] **Step 1: Testes que falham** (por leitura de arquivo):
  - `route.ts` contém `birth_month`, `terms_version`, `privacy_version`, `faith_consent` dentro do trecho do `backendBody`;
  - `OpenSignup.tsx` e `InviteOnlySignUp.tsx` importam `CamposLegais` e `validarCamposLegais`;
  - `pt.json` tem `legal.campos.fe` contendo "art. 11".
- [ ] **Step 2: Ver falhar.** **Step 3: Implementar.** **Step 4: Ver passar e rodar o tsc.**
- [ ] **Step 5: Commit.** Mensagem: `feat(web): signup asks birth month, terms acceptance and highlighted faith consent`.

---

### Task 11: Web — portão de aceite e tela de bloqueio

**Files:**
- Create: `apps/web/components/Discipulei/Legal/PortaoLegal.tsx`. Usa o padrão de `components/Objects/Banners/OrgMFAPolicyGate.tsx`:
  - react-query `['legal','situacao']` com `obterSituacaoLegal`, só quando autenticado (`useLHSession`), `staleTime: Infinity`; em erro de rede, falha aberta (o servidor trava de qualquer jeito);
  - escuta `EVENTO_PORTAO_LEGAL`: invalida a query e liga `forcarAceite`;
  - render:
    - `state === 'blocked_age'` → `<TelaBloqueioIdade/>`;
    - `state === 'pending' && (!legacy || forcarAceite)` → `<TelaAceite dispensavel={legacy}/>`;
    - senão nada.
- Create: `apps/web/components/Discipulei/Legal/TelaAceite.tsx`:
  - camada fixa em tela cheia, que bloqueia o fundo;
  - título "Antes de continuar";
  - corpo: "O Discipulei tem termos de uso e política de privacidade próprios. Leia e aceite para usar a comunidade e o Caderno.";
  - reusa os blocos de `CamposLegais`, sem o `<select>` quando `needs_age` é falso;
  - botão "Aceitar e continuar", que chama `aceitarTermos` e invalida a query;
  - "Agora não", só quando `dispensavel`;
  - "Sair" (`signOut`).
- Create: `apps/web/components/Discipulei/Legal/TelaBloqueioIdade.tsx`:
  - camada fixa;
  - título "Sua conta está pausada";
  - corpo: "Pela data de nascimento informada, você ainda não tem 16 anos, a idade mínima para usar o Discipulei. Sua conta e suas notas ficam guardadas e voltam a funcionar quando você fizer 16 anos. Se preferir, você pode pedir a exclusão da conta.";
  - botões "Pedir exclusão da minha conta" (abre o `PedidoExclusao` da Task 12 num diálogo) e "Sair".
- Modify: `apps/web/app/orgs/[orgslug]/(withmenu)/layout.tsx`: montar `<PortaoLegal/>` em `LayoutContent`, ao lado de `AvisoAceite`, e respeitar `chromeless`. O portão também cobre as rotas `/account/*`; não copiar a exceção do MFA, porque a conta bloqueada pede exclusão pela tela de bloqueio.
- Locales pt/en/es: `legal.portao.*` e `legal.bloqueio.*` com os textos acima.
- Test: `apps/web/tests/legal.test.mjs` (acrescentar)

- [ ] **Step 1: Testes que falham** (por leitura de arquivo):
  - o `layout.tsx` monta `PortaoLegal`;
  - `PortaoLegal.tsx` referencia `EVENTO_PORTAO_LEGAL`, `'blocked_age'` e `legacy`;
  - `pt.json` `legal.bloqueio.titulo === 'Sua conta está pausada'`.
- [ ] **Step 2: Ver falhar.** **Step 3: Implementar.** **Step 4: Ver passar e rodar o tsc.**
- [ ] **Step 5: Commit.** Mensagem: `feat(web): terms acceptance gate and under-16 block screen`.

---

### Task 12: Web — pedido de exclusão (conta, página pública e painel)

**Files:**
- Create: `apps/web/components/Discipulei/Legal/PedidoExclusao.tsx`. Usa `obterPedidoExclusao`.
  - Sem pedido: mostra o texto "O pedido é analisado por um administrador. Quando concluído, apagamos tudo o que é seu: notas, posts, comentários, reações, imagens e perfil. Isso não pode ser desfeito." e o botão "Pedir exclusão da minha conta", que abre um diálogo de confirmação (`@components/ui/dialog`) e chama `pedirExclusao`.
  - Com pedido `pending`: mostra "Pedido enviado em {data}." e o botão "Cancelar pedido".
- Modify: `apps/web/components/Objects/Account/subpages/AccountDangerZone.tsx`. Trocar a exclusão imediata (`deleteAccount`) por `<PedidoExclusao/>`. `services/settings/deleteAccount.ts` fica sem uso no web; não apagar, registrar no ledger.
- Create: `apps/web/app/orgs/[orgslug]/excluir-conta/page.tsx`. Pública, fora de `(withmenu)`, usa `PaginaLegal` para o cabeçalho.
  - Explica o processo e o prazo `[DONO: prazo da exclusão — proposta 15 dias]`.
  - Com sessão, mostra `<PedidoExclusao/>` (componente cliente).
  - Sem sessão, mostra o link "Entrar para pedir" para `/login?callbackUrl=/excluir-conta` e a linha "Sem acesso à conta? Escreva para [DONO: e-mail de contato]."
- Create: `apps/web/components/Discipulei/Legal/PedidosExclusaoAdmin.tsx`. Segue o padrão de `FilaModeracao.tsx`:
  - abas `pending | done | canceled` e `POR_PAGINA = 20`;
  - cartão com nome, `username`, e-mail e data;
  - o botão "Concluir exclusão" (só com `can_conclude`) abre um diálogo que exige digitar o `username`, com aviso "Isso apaga tudo o que é dessa pessoa e não pode ser desfeito.";
  - erros por `chaveErroLegal`.
- Modify: `apps/web/app/orgs/[orgslug]/dash/users/settings/[subpage]/page.tsx`: nova subpágina `exclusoes` ("Pedidos de exclusão") que renderiza `PedidosExclusaoAdmin`, seguindo como as outras subpáginas entram no switch e no menu.
- Locales pt/en/es: `legal.exclusao.*` e `legal.admin.*`.
- Test: `apps/web/tests/legal.test.mjs` (acrescentar)

- [ ] **Step 1: Testes que falham** (por leitura de arquivo):
  - `AccountDangerZone.tsx` não importa `deleteAccount` e importa `PedidoExclusao`;
  - `excluir-conta/page.tsx` existe fora de `(withmenu)`;
  - a página de settings referencia `'exclusoes'`;
  - `PedidosExclusaoAdmin.tsx` chama `concluirExclusao`.
- [ ] **Step 2: Ver falhar.** **Step 3: Implementar.** **Step 4: Ver passar e rodar o tsc.**
- [ ] **Step 5: Verificação manual** com a API e o web locais e dados de teste, nunca dados reais. Pedir a exclusão como membro, ver o pedido no painel como admin, recusar com confirmação errada e concluir com a certa. Conferir que a conta não entra mais e que o e-mail fica livre. Parar os servidores pelo id.
- [ ] **Step 6: Commit.** Mensagem: `feat(web): account deletion request in settings, public page and admin queue`.

---

### Task 13: Integração com a N58 e conferência final

**Files:** dependem do que já estiver em `discipulei`.

- [ ] **Step 1:** Rodar `git fetch origin` e `gh pr list --repo lenzzim/learnhouse --state merged --limit 10`.
  - Se os PRs #5 (posts programados) ou #7 (MCP) já estão em `origin/discipulei`, fazer `git rebase origin/discipulei` e reencadear o `down_revision` da migration na head nova (o `test_single_alembic_head_is_n60` aponta o erro).
  - Se #5 e #7 ainda estão abertos, pular para o Step 4 e registrar no ledger: "N58 sem merge — integração fica para quem fizer o merge por último", com a lista do Step 2 como pendência no corpo do PR.
- [ ] **Step 2 (só com a N58 presente). Testes que falham** em `test_legal_portao.py`:
  - `test_programados_router_is_gated`: o módulo `src.routers.communities.programados` entra no `GATED` com `"community"`.
  - `test_mcp_write_tools_require_acceptance`: chamar uma ferramenta de escrita do MCP (por exemplo `publicar_post`) com o contexto de um usuário sem aceite dá recusa com `TERMS_ACCEPTANCE_REQUIRED`.
  - `test_scheduled_post_of_user_without_acceptance_fails`: um post programado de autor sem aceite atual no momento de publicar é marcado como falha com motivo `TERMS_ACCEPTANCE_REQUIRED`, e não publica.
- [ ] **Step 3: Implementar.**
  - Acrescentar a trava ao router de programados em `router.py`.
  - Chamar `check_legal_access(db, <id do usuário do ContextoMcp>, scope="write")` no início de cada ferramenta de escrita de `services/mcp/ferramentas_escrita.py`, dentro do `_recusando` que já converte `HTTPException` em mensagem.
  - Chamar a mesma checagem em `publicador._publicar` antes de publicar.
  - Acrescentar à `DELETION_RULES` as colunas com FK para usuário que a N58 criou. O teste de metadata as lista.
- [ ] **Step 4: Rodar tudo.**
  - API: cada arquivo `test_legal_*.py`, mais `test_pessoas_visiveis.py`, `test_comunidade_social.py`, `test_moderacao_denuncia_bloqueio.py`, `test_agenda.py`, `test_admin_api.py` e os testes de users. Esperado: verdes.
  - Web: `node --test tests/legal.test.mjs tests/consentimento.test.mjs` e o tsc (só os 20 TS2307).
  - Apagar `apps/web/AGENTS.md` e `apps/web/CLAUDE.md` se foram gerados, e remover a junction com `cmd //c rmdir node_modules`.
- [ ] **Step 5: Commit** (se houve mudança). Mensagem: `feat(legal): gate scheduled posts and MCP writes on current terms acceptance`.
