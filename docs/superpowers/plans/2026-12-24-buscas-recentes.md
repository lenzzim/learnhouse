# Buscas recentes na Bíblia Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A folha de busca do leitor mostra as últimas 5 buscas deste aparelho, com um toque para repetir e um botão para limpar.

**Architecture:** Funções puras em `lib/biblia/buscasRecentes.ts` (mesmo padrão de `lib/biblia/recentes.ts`) mais três invólucros do `localStorage` com `try/catch`. `CampoBuscaBiblia` grava ao enviar e mostra a lista com o campo vazio; `BuscaBiblia` grava ao enviar.

**Tech Stack:** Next.js 16, React 19, i18next, lucide-react, bun test.

**Spec:** `docs/superpowers/specs/2026-12-24-buscas-recentes-design.md`

## Global Constraints

- Até **5** buscas (`MAX_BUSCAS = 5`), a mais nova em cima; repetida sobe (sem diferença de maiúsculas e espaços); menos de 2 letras não entra; cada uma cortada em 200 caracteres.
- Só no aparelho (`localStorage`, chave `discipulei_biblia_buscas`); nada vai ao servidor; funciona sem sessão.
- Armazenamento bloqueado ou dado quebrado: lista vazia, sem erro.
- Sem dependência nova; 4 idiomas (pt, en, es, ar); texto da busca em `<bdi>`; alvos ≥ 44 px.
- Comandos (de `apps/web`, com a junção `cmd //c "mklink /J apps\web\node_modules C:\dev\learnhouse-offline\apps\web\node_modules"` feita na raiz do worktree): `C:/Users/thele/.bun/bin/bun.exe test tests`; tsc `node node_modules/typescript/bin/tsc --noEmit -p .` (base: 20 erros). Falhas conhecidas da base: "ar.json covers every en.json key", 2 testes da Bíblia em CRLF, timeout intermitente "rota antiga DELETE users".
- Arquivos em CRLF: editar lendo bytes → LF → editar → CRLF.

## Review Focus

1. **Abrir `/biblia/buscar` por link não grava** (busca geral, compartilhamento): só o envio do formulário grava.
2. **"Limpar" com o foco no botão:** o botão some com a lista; o foco precisa ir para o campo, não para o `<body>`.
3. **Busca em árabe ou texto misto** na lista: `<bdi>` e alinhamento pelo início.
4. **Modo privado / armazenamento cheio:** gravar e ler falham em silêncio.
5. **Folha fecha ao tocar numa recente** (mesmo caminho `aoNavegar` do envio), sem disputar o histórico.

---

### Task 1: Lista de buscas (funções puras + aparelho)

**Files:**
- Create: `apps/web/lib/biblia/buscasRecentes.ts`
- Test: `apps/web/tests/buscasRecentes.test.mjs`

**Interfaces:**
- Produces:
  - `CHAVE_BUSCAS = 'discipulei_biblia_buscas'`, `MAX_BUSCAS = 5`
  - `adicionarBusca(lista: string[], busca: string, max = MAX_BUSCAS): string[]`
  - `lerBuscas(bruto: string | null): string[]`
  - `buscasDoAparelho(): string[]`, `gravarBuscaNoAparelho(busca: string): void`, `limparBuscasDoAparelho(): void` — cada um em `try/catch`, sem lançar.

- [ ] **Step 1: Write the failing tests** (`buscasRecentes.test.mjs`)
  - `adicionarBusca(['b', 'c'], '  a  ')` → `['a', 'b', 'c']` (espaços colapsados e aparados).
  - repetida sobe: `adicionarBusca(['amor', 'Fé'], 'fé')` → `['fé', 'amor']`.
  - limite: 6 buscas distintas → 5, a mais antiga sai.
  - curta não entra: `adicionarBusca(['x1'], 'a')` → `['x1']`; vazia idem.
  - corta em 200: busca de 250 caracteres fica com 200.
  - `lerBuscas('{')`, `lerBuscas('{"a":1}')`, `lerBuscas(null)` → `[]`; `lerBuscas('["amor", 3, "", "Amor", "fé"]')` → `['amor', 'fé']`.
  - `buscasDoAparelho()` sem `window` (bun) → `[]`, e `gravarBuscaNoAparelho('amor')` não lança.

- [ ] **Step 2: Run to verify they fail** — `bun test tests/buscasRecentes.test.mjs`. Expected: FAIL (módulo não existe).

- [ ] **Step 3: Implement** `lib/biblia/buscasRecentes.ts`. Normalização para comparar: `trim`, espaços colapsados, `toLocaleLowerCase()`; o texto guardado mantém as maiúsculas digitadas.

- [ ] **Step 4: Run to verify they pass** — mesmo comando. Expected: PASS.

- [ ] **Step 5: Commit**
```bash
git add apps/web/lib/biblia/buscasRecentes.ts apps/web/tests/buscasRecentes.test.mjs
git commit -m "feat(web): lista de buscas recentes da Bíblia no aparelho"
```

---

### Task 2: Folha de busca mostra, grava e limpa

**Files:**
- Modify: `apps/web/components/Busca/CampoBuscaBiblia.tsx`
- Modify: `apps/web/components/Busca/BuscaBiblia.tsx` (`enviar`)
- Modify: `apps/web/locales/{pt,en,es,ar}.json`
- Test: `apps/web/tests/buscasRecentes.test.mjs`

**Interfaces:**
- Consumes: Task 1.
- Produces: chaves `busca.recentes`, `busca.limpar_recentes`, `busca.limpar_recentes_rotulo`.

Textos (pt / en / es / ar):
- `recentes`: "Buscas recentes" / "Recent searches" / "Búsquedas recientes" / "عمليات البحث الأخيرة"
- `limpar_recentes`: "Limpar" / "Clear" / "Borrar" / "مسح"
- `limpar_recentes_rotulo`: "Limpar buscas recentes" / "Clear recent searches" / "Borrar búsquedas recientes" / "مسح عمليات البحث الأخيرة"

Comportamento:
- `CampoBuscaBiblia`: `enviar` vira `buscar(q: string)`, usado pelo formulário e pelas recentes; grava antes de navegar.
- Lista só com o campo vazio (`valor.trim() === ''`) e itens: cabeçalho "Buscas recentes" + botão "Limpar" (`aria-label` = rótulo longo); cada item é `<button type="button">` de ≥ 44 px, ícone `History` (lucide), texto em `<bdi>` com `truncate`.
- "Limpar": `limparBuscasDoAparelho()`, lista vazia no estado, foco no `#campo-busca-biblia`.
- `BuscaBiblia.enviar`: `gravarBuscaNoAparelho(texto)` antes de `atualizar`.

- [ ] **Step 1: Write the failing tests** (no mesmo arquivo, leitura de fonte)
  - `campo grava ao buscar`: `CampoBuscaBiblia.tsx` chama `gravarBuscaNoAparelho(q)` dentro de `buscar`, antes de `router.push`.
  - `lista só com o campo vazio`: contém `valor.trim() === ''` e `t('busca.recentes')`; itens com `onClick={() => buscar(` e `<bdi`.
  - `limpar devolve o foco ao campo`: `limparBuscasDoAparelho()` seguido de `.focus()` no campo.
  - `página grava só no envio`: em `BuscaBiblia.tsx`, `gravarBuscaNoAparelho` aparece uma vez, dentro de `const enviar`.
  - `chaves nos quatro idiomas`: as 3 chaves em pt, en, es, ar.

- [ ] **Step 2: Run to verify they fail** — `bun test tests/buscasRecentes.test.mjs`. Expected: os 5 novos FAIL.

- [ ] **Step 3: Implement** conforme acima.

- [ ] **Step 4: Run to verify they pass** — `bun test tests` (só as falhas da base) e tsc (20, mesma lista).

- [ ] **Step 5: Commit**
```bash
git add apps/web/components/Busca/CampoBuscaBiblia.tsx apps/web/components/Busca/BuscaBiblia.tsx apps/web/locales apps/web/tests/buscasRecentes.test.mjs
git commit -m "feat(web): buscas recentes na folha de busca do leitor"
```
