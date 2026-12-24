# Barra dupla de seleção de versículos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No celular, a barra da seleção de versículos mostra tudo a um toque, em duas faixas ("marcar" e "estudar"), sem o menu "⋯".

**Architecture:** Só front. `BarraVersiculos.tsx` ganha um bloco de celular (`lg:hidden`) com cabeçalho, faixa marcar e faixa estudar. O bloco de computador fica como está. `LeitorBiblia.tsx` rola a página o mínimo para o versículo tocado não ficar atrás da barra, com um cálculo puro em `lib/biblia/selecao.ts`.

**Tech Stack:** Next.js 16, React 19, Tailwind 4, i18next, Phosphor icons (já no projeto).

**Spec:** `docs/superpowers/specs/2026-12-24-barra-dupla-design.md`

## Global Constraints

- Computador (lg+): sem mudança visual nem de comportamento.
- Sem dependência nova; sem servidor, banco ou migração.
- Visual próprio do Discipulei: tokens e classes já usados na barra (`ALVO`, `ITEM_MENU`, `CAIXA_POPOVER`, `var(--…)`). Nada copiado da YouVersion.
- Alvos de toque ≥ 44 px (`min-h-11 min-w-11`).
- RTL: classes lógicas (`ps`, `pe`, `ms`, `me`, `start`, `end`); nada de `left`/`right` novo.
- i18n: `biblia.grupo_marcar` = "Marcar" / "Mark" / "Marcar" / "تمييز"; `biblia.grupo_estudar` = "Estudar" / "Study" / "Estudiar" / "دراسة", em `locales/pt.json`, `en.json`, `es.json`, `ar.json`.
- Destacar, Favorito e Anotar continuam pedindo sessão (mesmos textos de hoje).
- Commits terminam com `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Sem push.

## Review Focus

1. **Sem sessão no celular.** Esperado: no lugar das cores, o link "Entrar para destacar" (`biblia.entrar_para_destacar`, `href={p.hrefEntrar}`); Anotar abre o menu com "Entrar para anotar". Teste: Task 1, `sem sessao: entrar no lugar das cores`.
2. **Leitura imersiva.** A pílula "João 3:16-17 · 2" e o `reabrir()` seguem iguais; o bloco novo também some com `oculta`. Teste: Task 1, `a pilula continua`.
3. **360 px e árabe.** Cinco botões de estudo em ~286 px úteis: rótulo pequeno com `truncate`, nome completo em `aria-label`/`title`. Teste: Task 1, `estudar: rotulo curto com nome inteiro acessivel`.
4. **Seleção grande.** Selecionar um trecho longo não pode rolar o topo do versículo para baixo do cabeçalho. Teste: Task 2, `nao passa do topo minimo`.
5. **Computador intacto.** O bloco de computador mantém Compartilhar/Comparar/Original inline e as cores inline. Teste: Task 1, `computador sem mudanca`.

---

### Task 1: Barra de duas faixas no celular

**Files:**
- Modify: `apps/web/components/Biblia/BarraVersiculos.tsx`
- Modify: `apps/web/locales/{pt,en,es,ar}.json` (chaves `biblia.grupo_marcar`, `biblia.grupo_estudar`, junto das outras `biblia.*`; manter final de linha do arquivo)
- Test: `apps/web/tests/barraVersiculos.test.mjs` (estilo do arquivo: `node:test`, lê o fonte como texto)

**Interfaces:**
- Consumes: `PropsBarraVersiculos` sem mudança (nenhuma prop nova).
- Produces: o elemento raiz `role="toolbar"` ganha o atributo `data-barra-selecao`. A Task 2 usa `document.querySelector('[data-barra-selecao]')`.

**Comportamento no celular (< lg):**
- Faixa 1, cabeçalho: `rotuloCurto` · contagem (o `<span className="truncate">{p.rotuloCurto}</span>` atual) e o ✕ (`p.aoFechar`).
- Faixa 2, `role="group" aria-label={t('biblia.grupo_marcar')}`: `CORES.map` em botões redondos; clique chama `p.aoDestacar(cor)` direto; `aria-pressed={p.corAtual === cor}` e anel na cor em uso; `aria-label={t('biblia.destacar_cor', …)}` como hoje. "Remover destaque" (`p.aoDestacar(null)`, ícone `Eraser`) só se `p.algumDestaque`. Favorito no fim (`p.aoFavoritar`, `aria-pressed={p.todosFavoritos}`). Sem sessão: um `Link` "Entrar para destacar" no lugar das cores e do remover.
- Faixa 3, `role="group" aria-label={t('biblia.grupo_estudar')}`, cinco botões iguais (`flex-1`, ícone em cima, rótulo `text-[0.7rem] truncate` embaixo, `aria-label`/`title` com o nome inteiro), nesta ordem: Anotar (abre o `menuAnotar` atual), Copiar, Comparar (`aria-pressed={p.comparando}`), Original (`aria-pressed={p.originalAberto}`), Compartilhar.
- Some do celular: o botão Destacar que abria as cores, o popover `'cores'`, o botão "⋯" e o popover `'mais'`. `type Popover` fica `'anotar' | null`; remover o import `DotsThree` se ficar sem uso.
- O bloco do computador (`max-lg:hidden` / `lg:` atuais) fica igual.
- Atualizar o comentário do topo do arquivo para descrever as duas faixas.

- [ ] **Step 1: Write the failing tests** (acrescentar a `tests/barraVersiculos.test.mjs`; os dois testes atuais ficam):
  - `celular sem menu mais`: o fonte não contém `DotsThree` nem `'mais'`.
  - `cores a um toque`: contém `aria-label={t('biblia.grupo_marcar')}` e `aria-pressed={p.corAtual === cor}`; não contém `alternar('cores')`.
  - `estudar na ordem`: depois de `t('biblia.grupo_estudar')`, os índices crescem em `alternar('anotar')` < `p.aoCopiar` < `p.aoComparar` < `p.aoOriginal` < `p.aoCompartilhar`.
  - `estudar: rotulo curto com nome inteiro acessivel`: contém `text-[0.7rem]` e `truncate` no rótulo da faixa estudar.
  - `sem sessao: entrar no lugar das cores`: contém `t('biblia.entrar_para_destacar')` junto de `href={p.hrefEntrar}` dentro do trecho entre `grupo_marcar` e `grupo_estudar`.
  - `a pilula continua`: contém `onClick={reabrir}` e `t('biblia.abrir_acoes')`.
  - `computador sem mudanca`: contém pelo menos uma ocorrência de `p.aoCompartilhar`, `p.aoComparar` e `p.aoOriginal` em elemento com `SO_COMPUTADOR`.
  - `marcada para a rolagem`: contém `data-barra-selecao`.
  - `chaves nos quatro idiomas`: cada locale tem `biblia.grupo_marcar` e `biblia.grupo_estudar`, não vazias, com os valores da Global Constraints.
- [ ] **Step 2: Run, expect FAIL:** de `apps/web`, `C:/Users/thele/.bun/bin/bun.exe test tests/barraVersiculos.test.mjs` → os testes novos falham (os dois antigos passam).
- [ ] **Step 3: Implement** a barra e as chaves.
- [ ] **Step 4: Run, expect PASS:** o mesmo comando, todos verdes; depois `bun test tests` completo (falhas de base conhecidas: "ar.json covers every en.json key" e 2 testes da Bíblia em worktree CRLF) e `tsc --noEmit -p .` com a junction de node_modules (mesma contagem de erros da base). Opcional: render isolado a 360 e 390 px, pt e ar, capturas no scratchpad.
- [ ] **Step 5: Commit** `feat(web): barra da seleção em duas faixas no celular`.

### Task 2: Rolar para o versículo tocado não ficar atrás da barra

**Files:**
- Modify: `apps/web/lib/biblia/selecao.ts`
- Modify: `apps/web/components/Biblia/LeitorBiblia.tsx`
- Test: `apps/web/lib/biblia/selecao.test.mjs` (o cálculo) e `apps/web/tests/barraVersiculos.test.mjs` (a ligação no leitor)

**Interfaces:**
- Consumes: `data-barra-selecao` da Task 1; no leitor, `selecao` e `foco` (o versículo tocado ou estendido por último).
- Produces: `export function rolagemParaMostrar(verso: { topo: number; fundo: number }, topoBarra: number, folga = 12, topoMinimo = 80): number` — pixels a rolar para baixo (≥ 0). Vale `max(0, min(verso.fundo + folga - topoBarra, verso.topo - topoMinimo))`.

- [ ] **Step 1: Write the failing tests** em `lib/biblia/selecao.test.mjs`:
  - `ja visivel nao rola`: `rolagemParaMostrar({ topo: 300, fundo: 360 }, 600) === 0`.
  - `atras da barra rola o necessario`: `rolagemParaMostrar({ topo: 520, fundo: 580 }, 500) === 92` (580 + 12 − 500).
  - `nao passa do topo minimo`: `rolagemParaMostrar({ topo: 150, fundo: 900 }, 500) === 70` (150 − 80).
  - `topo acima do minimo nao rola para cima`: `rolagemParaMostrar({ topo: 40, fundo: 900 }, 500) === 0`.
  E em `tests/barraVersiculos.test.mjs`:
  - `o leitor rola para o versiculo tocado`: `LeitorBiblia.tsx` contém `rolagemParaMostrar(`, `[data-barra-selecao]` e `max-width: 1023.98px`.
- [ ] **Step 2: Run, expect FAIL:** `node --import ./lib/caderno/testes/registrar.mjs --test lib/biblia/selecao.test.mjs` (função inexistente) e `bun test tests/barraVersiculos.test.mjs` (ligação ausente).
- [ ] **Step 3: Implement** a função e, em `LeitorBiblia.tsx`, um `useEffect` com dependências `[selecao, foco]`: só se há seleção, `foco` está nela e `window.matchMedia('(max-width: 1023.98px)').matches`; num `requestAnimationFrame`, lê o retângulo de `#v{foco}` e o `top` de `[data-barra-selecao]`, e chama `window.scrollBy({ top: dy, behavior })` quando `dy > 0`, com `behavior` `'auto'` se `prefers-reduced-motion: reduce`, senão `'smooth'`.
- [ ] **Step 4: Run, expect PASS:** os dois comandos do Step 2; `bun test tests` completo e `tsc` como na Task 1.
- [ ] **Step 5: Commit** `feat(web): seleção rola para o versículo não ficar atrás da barra`.
