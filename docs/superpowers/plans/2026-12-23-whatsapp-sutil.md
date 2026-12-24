# Convite do WhatsApp sutil — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trocar o cartão grande do WhatsApp na tela Hoje por uma linha fina que pergunta "Entrou no grupo?" depois do toque no link e some de vez com "Sim, entrei".

**Architecture:** O backend guarda `whatsapp_joined` em `community_member_pref` e o devolve em `MyWhatsappRead`. Ele vem de uma migration nova e entra em `PUT /whatsapp` sem mexer no grupo. No web:
- uma função pura `estadoLinhaWhatsapp` decide o que a linha mostra;
- uma marca local por org ("abriu o link") liga a pergunta;
- o componente `LinhaWhatsapp` substitui `CartaoWhatsapp`.

**Tech Stack:** FastAPI + SQLModel + Alembic (pytest com SQLite em memória); Next.js 16 / React 19 / Tailwind 4; `bun test tests`.

**Spec:** `docs/superpowers/specs/2026-12-23-whatsapp-sutil-design.md`

## Global Constraints

- O link do grupo nunca vai para código versionado, página pública ou log (N31-b). Nos testes, use só os links fictícios que já existem (`FicticioHomens` / `FicticioMulheres`).
- Schema só muda por migration: `revision = 'd4f6a8c0e2b4'`, `down_revision = 'c3e5a7b9d1f2'`. A migration é idempotente: só adiciona a coluna se ela não existir.
- `whatsapp_joined`: `Boolean`, `nullable=False`, `server_default="false"`.
- `MyWhatsappUpdate.joined: Optional[bool] = None`:
  - `None` não mexe;
  - um valor booleano grava esse valor;
  - **só `joined` nunca apaga nem troca o grupo**.
- Textos novos (pt), com en/es/ar equivalentes:
  - `whatsapp.entrar` "Entrar";
  - `whatsapp.confirmar_pergunta` "Entrou no grupo?";
  - `whatsapp.sim_entrei` "Sim, entrei";
  - `whatsapp.ainda_nao` "Ainda não";
  - `whatsapp.abrir_grupo` "Abrir o grupo".
- A linha não usa painel nem borda de cartão. Altura mínima `min-h-11` (44px), mesma altura no estado de carregamento (sem CLS). Toda área de toque tem pelo menos 44px.
- Sem dependência nova.

## Review Focus

1. Um PUT só com `{joined: true}` vindo de quem já tem grupo mantém o grupo. Esse é o caminho padrão de "Sim, entrei", e hoje `group=None` sem `dismissed` apaga a escolha. Teste na Task 1.
2. A corrida entre duas abas (o ramo `IntegrityError`) também grava `joined` e também não apaga o grupo. Teste na Task 1.
3. Uma marca "abriu" com o grupo sem link configurado (`url` null) mostra "em breve", não a pergunta. Teste na Task 2.
4. `localStorage` que lança erro (Safari privado, cota cheia) não quebra a tela: a marca vira "não abriu". Teste na Task 2.
5. Quem já disse "Sim" e depois troca de grupo em Conta continua sem convite no Hoje. É assim por design: `joined` não depende do grupo. Teste na Task 1 (trocar o grupo mantém `joined`).

---

### Task 1: API — `whatsapp_joined`

**Files:**
- Create: `apps/api/migrations/versions/d4f6a8c0e2b4_whatsapp_joined.py`
- Modify: `apps/api/src/db/communities/membros.py` (adicionar `CommunityMemberPref.whatsapp_joined`, `MyWhatsappRead.joined`, `MyWhatsappUpdate.joined`)
- Modify: `apps/api/src/services/communities/membros.py` (`_my_whatsapp`, `update_my_whatsapp`, incluindo o ramo `IntegrityError`)
- Modify: o teste `test_single_alembic_head` (buscar com `grep -rn test_single_alembic_head apps/api/src/tests`): head esperada `d4f6a8c0e2b4`
- Test: `apps/api/src/tests/services/test_comunidade_v5.py`, ao lado de `test_whatsapp_passo_unico_e_escolha`, usando as fixtures `db`, `mundo` e os links `LINK_H` / `LINK_M` de lá

**Interfaces:**
- Produces: GET/PUT `/whatsapp` devolvem `joined: bool`; o PUT aceita `joined?: boolean`.

- [ ] **Step 1: Escrever os testes que falham**

```python
async def test_whatsapp_entrei_grava_e_nao_mexe_no_grupo(db, mundo):
    # membro escolhe "homens"; depois PUT só com joined=True
    w = await membros.update_my_whatsapp(db, m["membro"], org.id, MyWhatsappUpdate(joined=True))
    assert w.joined is True and w.group == "homens"
    w = await membros.get_my_whatsapp(db, m["membro"], org.id)
    assert w.joined is True and w.group == "homens"

async def test_whatsapp_joined_none_nao_apaga(db, mundo):
    # depois de joined=True, trocar para "mulheres" (sem joined) mantém joined
    w = await membros.update_my_whatsapp(db, m["membro"], org.id, MyWhatsappUpdate(group="mulheres"))
    assert w.joined is True and w.group == "mulheres"

async def test_whatsapp_joined_padrao_falso(db, mundo):
    w = await membros.get_my_whatsapp(db, m["membro"], org.id)
    assert w.joined is False
```

Monte a org e o membro como os testes vizinhos fazem.

O ramo `IntegrityError` precisa de um teste próprio. Simule a corrida assim:
1. faça `_pref` devolver `None` na primeira chamada, com monkeypatch;
2. crie a linha de preferência antes do commit;
3. chame `update_my_whatsapp(..., MyWhatsappUpdate(joined=True))` sobre uma pref que já tem `whatsapp_group="homens"`;
4. confira que o resultado tem `joined is True` e `group == "homens"`.

- [ ] **Step 2: Rodar e ver falhar**

Run (de `apps/api`): `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest src/tests/services/test_comunidade_v5.py -q -p no:cacheprovider -k whatsapp`
Expected: FAIL. O erro esperado é `MyWhatsappUpdate` sem `joined` ou `MyWhatsappRead` sem `joined`.

- [ ] **Step 3: Implementar**

- **Coluna:** espelha `whatsapp_prompted`.
- **Migration:** idempotente.
  - `upgrade` inspeciona as colunas de `community_member_pref` e faz `op.add_column` só se `whatsapp_joined` faltar;
  - `downgrade` faz `op.drop_column`.
- **`update_my_whatsapp`:** um PUT "só joined" é `data.joined is not None and data.group is None and not data.dismissed`.
  - Nesse caso, ele não toca em `whatsapp_group`.
  - Em qualquer caso com `joined` informado, grava `pref.whatsapp_joined = data.joined`.
  - A mesma regra vale no ramo `IntegrityError`.
- **`_my_whatsapp`:** devolve `joined=bool(pref and pref.whatsapp_joined)`.

- [ ] **Step 4: Rodar e ver passar, mais a suíte vizinha**

Run: `... -m pytest src/tests/services/test_comunidade_v5.py <arquivo do test_single_alembic_head> -q -p no:cacheprovider`
Expected: PASS em todos.

- [ ] **Step 5: Commit**

`git commit -m "feat(api): whatsapp_joined — 'Sim, entrei' sem mexer no grupo"`

---

### Task 2: Web — estado da linha e marca local

**Files:**
- Create: `apps/web/lib/discipulei/whatsappLinha.ts`
- Test: `apps/web/tests/whatsappLinha.test.mjs` (mesmo estilo de `tests/cantoInferior.test.mjs`)

**Interfaces:**
- Produces:
  - `type EstadoLinhaWhatsapp = 'oculta' | 'carregando' | 'escolher' | 'entrar' | 'em_breve' | 'confirmar'`
  - `estadoLinhaWhatsapp(e: { habilitado: boolean; carregando: boolean; group: 'homens' | 'mulheres' | null; joined: boolean; url: string | null; abriu: boolean }): EstadoLinhaWhatsapp`
  - `chaveAbriuWhatsapp(orgId: number): string` devolve `` `discipulei:whatsapp-abriu:${orgId}` ``
  - `lerAbriuWhatsapp(orgId: number, armazenamento?: Pick<Storage,'getItem'>): boolean`
  - `marcarAbriuWhatsapp(orgId: number, armazenamento?: Pick<Storage,'setItem'>): void`
  - `limparAbriuWhatsapp(orgId: number, armazenamento?: Pick<Storage,'removeItem'>): void`
  - O padrão de `armazenamento` é `globalThis.localStorage`. Qualquer exceção é engolida: ler vira `false`, gravar não faz nada.

- [ ] **Step 1: Escrever os testes que falham**

```js
test('ordem dos estados', () => {
  const base = { habilitado: true, carregando: false, group: 'homens', joined: false, url: 'x', abriu: false }
  assert.equal(estadoLinhaWhatsapp({ ...base, habilitado: false }), 'oculta')
  assert.equal(estadoLinhaWhatsapp({ ...base, joined: true, abriu: true }), 'oculta')
  assert.equal(estadoLinhaWhatsapp({ ...base, carregando: true }), 'carregando')
  assert.equal(estadoLinhaWhatsapp({ ...base, group: null, url: null }), 'escolher')
  assert.equal(estadoLinhaWhatsapp({ ...base, url: null }), 'em_breve')
  assert.equal(estadoLinhaWhatsapp({ ...base, url: null, abriu: true }), 'em_breve')
  assert.equal(estadoLinhaWhatsapp(base), 'entrar')
  assert.equal(estadoLinhaWhatsapp({ ...base, abriu: true }), 'confirmar')
})
test('marca por org, ida e volta', () => { /* Map falso com getItem/setItem/removeItem; marcar → ler true; limpar → false; outra org → false */ })
test('armazenamento que lança vira não abriu', () => { /* getItem/setItem que lançam: ler === false, marcar não lança */ })
```

- [ ] **Step 2: Rodar e ver falhar**

Run (de `apps/web`): `C:/Users/thele/.bun/bin/bun.exe test tests/whatsappLinha.test.mjs`
Expected: FAIL (módulo não existe).

- [ ] **Step 3: Implementar `whatsappLinha.ts`.** A ordem das checagens é a dos asserts acima.

- [ ] **Step 4: Rodar e ver passar**

Mesmo comando. Expected: PASS.

- [ ] **Step 5: Commit**

`git commit -m "feat(web): estado da linha do WhatsApp e marca 'abriu o link'"`

---

### Task 3: Web — `LinhaWhatsapp`, Hoje, menu, Conta, textos

**Files:**
- Create: `apps/web/components/Discipulei/WhatsApp/LinhaWhatsapp.tsx`
- Modify: `apps/web/app/orgs/[orgslug]/(withmenu)/hoje/hoje.tsx:18,270` (trocar `CartaoWhatsapp` por `LinhaWhatsapp`)
- Remove: `apps/web/components/Discipulei/WhatsApp/CartaoWhatsapp.tsx`, depois de confirmar com grep que não tem outro uso (fica no histórico do git)
- Modify: `apps/web/components/Discipulei/WhatsApp/comum.tsx`:
  - `useMeuWhatsapp().salvar` aceita `joined?: boolean`;
  - `BotaoGrupo` chama `marcarAbriuWhatsapp(orgId)` no `onClick` do link e dispara `EVENTO_ABRIU_WHATSAPP = 'discipulei:whatsapp-abriu'` na janela.
- Modify: `apps/web/services/communities/membros.ts`:
  - `MeuWhatsapp.joined: boolean`;
  - `salvarMeuWhatsapp` aceita `joined?: boolean`.
- Modify: `apps/web/components/Discipulei/Navegacao/MenuAvatar.tsx:178-194`. Remover o item do WhatsApp e os imports/hook que ficarem sem uso.
- Modify: `apps/web/components/Discipulei/WhatsApp/SecaoWhatsappConta.tsx`. O texto do link vira `t('whatsapp.abrir_grupo')`, mesmo com `joined`.
- Modify: `apps/web/locales/{pt,en,es,ar}.json`, com as chaves da seção Global Constraints.

**Interfaces:**
- Consumes:
  - da Task 1, o `joined` da API;
  - da Task 2, `estadoLinhaWhatsapp`, `lerAbriuWhatsapp`, `marcarAbriuWhatsapp`, `limparAbriuWhatsapp`.

- [ ] **Step 1: Montar `LinhaWhatsapp`.** O estado sai de `estadoLinhaWhatsapp`. A linha relê `lerAbriuWhatsapp` nestes momentos:
  - ao montar;
  - em `EVENTO_ABRIU_WHATSAPP`;
  - em `visibilitychange` com a página visível (é a volta da aba do WhatsApp).

  O que cada estado mostra:

  | Estado | Conteúdo |
  |---|---|
  | `carregando` | bloco `min-h-11` vazio, com `aria-hidden` |
  | `escolher` | ícone, `cartao_titulo`, e botões de texto "Homens" e "Mulheres" (chaves `conta_homens` e `conta_mulheres`) que chamam `escolher({ group })` |
  | `entrar` | ícone, `cartao_titulo`, e o link `entrar ›` em nova aba (`rel="noopener noreferrer"`, mais o `sr-only` `nova_aba`); o clique marca "abriu" |
  | `em_breve` | ícone e `em_breve` |
  | `confirmar` | `confirmar_pergunta`, `sim_entrei` e `ainda_nao` |

  No estado `confirmar`:
  - **"Sim, entrei"** chama `salvar({ group: dados.group, joined: true })`. Se der certo, limpa a marca. Se der erro, mostra o toast `whatsapp.erro` e a linha continua.
  - **"Ainda não"** limpa a marca, sem chamar o servidor.

  Visual: sem painel, `text-sm`, cor `var(--text-2)`, uma linha fina `border-t` / `border-b` `var(--line)` no máximo.

- [ ] **Step 2: Ligar no Hoje, remover o item do menu, trocar o texto na Conta e adicionar os textos nos 4 idiomas.**

- [ ] **Step 3: Rodar a verificação**

Run:
- de `apps/web`: `C:/Users/thele/.bun/bin/bun.exe test tests`
- typecheck do web, com a junction de `node_modules` descrita no ledger do projeto

Expected:
- todos os testes passam;
- o typecheck não tem erro novo;
- `grep -rn CartaoWhatsapp apps/web --include=*.tsx` não encontra nada.

- [ ] **Step 4: Commit**

`git commit -m "feat(web): linha discreta do WhatsApp no Hoje, com 'Entrou no grupo?'"`
