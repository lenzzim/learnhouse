# Bíblia com o mapa da YouVersion — Onda 1 (navegação) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganizar a navegação do leitor da Bíblia no mapa da YouVersion (versão/busca/⋯ em cima, pílula ‹ livro capítulo › embaixo, seletor único livro→capítulo com recentes), com o visual do Discipulei.

**Architecture:** Lógica pura nova em `lib/biblia/recentes.ts` e `rotaLeitorBiblia` em `lib/discipulei/nav.ts`. Um contêiner responsivo `FolhaResponsiva` (folha no celular, popover no computador) serve ao seletor de capítulo, ao menu ⋯ e à busca. `LeitorBiblia` perde o cabeçalho e ganha `BarraLeitor` (topo) e `PilulaCapitulo` (embaixo); `ShellDiscipulei` deixa de mostrar a `BarraSuperior` na rota do leitor.

**Tech Stack:** Next.js 16, React 19, Tailwind 4.1; `@radix-ui/react-dialog`, `@radix-ui/react-popover`, `lucide-react` (já instalados); testes `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-23-biblia-mapa-navegacao-design.md`

## Global Constraints

- Nenhuma dependência nova.
- Mesmo mapa, visual próprio: nada de ícone, cor, ilustração ou texto da YouVersion.
- Cores só por tokens de `styles/discipulei-dark.css` e classes de `components/Discipulei/Navegacao/estilos.ts` (`FOCO`, `BOTAO_ICONE`, `BOTAO_PRIMARIO`, `BOTAO_SECUNDARIO`, `SERIF`); nada de dourado/gradiente. Tema escuro e claro.
- Toda chave i18n nova em `apps/web/locales/{pt,en,es,ar}.json` sob `biblia.*`; `ar` é RTL: só `ms/me/ps/pe/start/end`; setas com `rtl:-scale-x-100`.
- Alvos de toque ≥ 44px; gatilhos e pílula em formato pílula; folhas raio 24px.
- "Celular" é < 1024px (`lg:`), como o resto do shell. A folha vs popover segue o `Seletor` (< 640px folha).
- A URL não muda (`?ref=JHN.3.16-18&v=…&c=…`).
- Convidado: mesma barra; "Meus destaques" some do ⋯; botão **Entrar** à direita do ⋯ (pílula de contorno), só quando `status === 'unauthenticated'`; leva a `hrefEntrar` (já existe em `LeitorBiblia`).
- Acessibilidade: nomes acessíveis "Livro e capítulo: João 3" e "Versão: NVI"; foco volta ao gatilho ao fechar; Esc fecha só a folha de cima; H1 continua para leitor de tela (visualmente oculto).
- Testes web: de `apps/web`, `node --test tests/<arquivo>.test.mjs`; antes de cada commit `C:/Users/thele/.bun/bin/bun.exe test tests` (falhas conhecidas: "ar.json covers every en.json key"; intermitente "rota antiga DELETE users/user_id/").
- Typecheck: da raiz do worktree `cmd //c "mklink /J apps\web\node_modules C:\dev\learnhouse-offline\apps\web\node_modules"`, em `apps/web` `node node_modules/typescript/bin/tsc --noEmit -p .` (base: 0 erros fora de `.next/`); remover só com `cmd //c rmdir apps\web\node_modules`, antes do commit.
- Verificação visual: página descartável `app/examples/<nome>/page.tsx`, `next dev --webpack -p 3077`, capturas 390×844 e 1280×800, escuro e claro, e uma em `ar`; mover página e `AGENTS.md`/`CLAUDE.md` gerados para o scratchpad antes do commit (mover, não apagar).
- Commits com trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Push e PR só com ok do dono.

## Review Focus

- `localStorage` com recentes corrompidos (JSON inválido, livro que não existe, capítulo fora do livro): lista vazia ou só os válidos, nunca erro (teste em Task 1).
- Folha aberta (seletor, ⋯, busca) e rolagem: o modo imersivo não esconde as barras com a folha aberta — o conteúdo carrega `data-seletor-conteudo` (teste em Task 2).
- Visitante enquanto a sessão carrega (`status === 'loading'`): nem "Entrar" nem espaço pulando; logado nunca vê "Entrar" (teste em Task 3).
- Gênesis 1 / Apocalipse 22: ‹ ou › desativado na pílula, sem link quebrado (teste em Task 4).
- Faixa "Entrar na organização" (`topo > 0` no shell): a barra do leitor fica abaixo dela, sem sobrepor (captura em Task 3).

---

### Task 1: lógica pura — recentes e rota do leitor

**Files:**
- Create: `apps/web/lib/biblia/recentes.ts`
- Modify: `apps/web/lib/discipulei/nav.ts` (nova função junto de `rotaAprender`)
- Test: `apps/web/tests/bibliaNavegacao.test.mjs`

**Interfaces:**
- Produces:
  - `export const CHAVE_RECENTES = 'discipulei_biblia_recentes'`
  - `export const MAX_RECENTES = 5`
  - `export type Recente = { livroId: string; capitulo: number }`
  - `export function adicionarRecente(lista: Recente[], item: Recente, max?: number): Recente[]` — item no topo, sem repetido (mesmo livro e capítulo), corta em `max`.
  - `export function lerRecentes(bruto: string | null): Recente[]` — `JSON.parse` protegido; descarta itens com livro fora de `LIVROS` ou capítulo fora de `1..versos.length`; corta em `MAX_RECENTES`.
  - `export function rotaLeitorBiblia(pathname: string | null | undefined): boolean` em `nav.ts` — true quando o último segmento é `biblia` (não `biblia/buscar`).

- [ ] **Step 1: Write the failing test** `tests/bibliaNavegacao.test.mjs`:
  - `adicionarRecente([], {livroId:'JHN',capitulo:3})` → `[{JHN,3}]`
  - repetido sobe ao topo: lista `[GEN1, JHN3, PSA23]` + `JHN3` → `[JHN3, GEN1, PSA23]`
  - corta em 5: 6 itens distintos → 5, o mais antigo sai
  - `lerRecentes(null)`, `lerRecentes('x{')`, `lerRecentes('{"a":1}')` → `[]`
  - `lerRecentes('[{"livroId":"XXX","capitulo":1},{"livroId":"JHN","capitulo":99},{"livroId":"JHN","capitulo":3}]')` → `[{JHN,3}]`
  - `rotaLeitorBiblia('/biblia')` e `'/orgs/x/biblia'` → true; `'/biblia/buscar'`, `'/hoje'`, `null` → false
- [ ] **Step 2:** `node --test tests/bibliaNavegacao.test.mjs` → FAIL (módulo não existe).
- [ ] **Step 3:** Implementar as funções acima.
- [ ] **Step 4:** `node --test tests/bibliaNavegacao.test.mjs` → PASS.
- [ ] **Step 5:** Commit `feat(web): recentes da Bíblia e rota do leitor`.

### Task 2: `FolhaResponsiva` e `SeletorCapitulo`

**Files:**
- Create: `apps/web/components/Discipulei/Folha/FolhaResponsiva.tsx`, `apps/web/components/Biblia/SeletorCapitulo.tsx`
- Modify (se extrair algo compartilhado): `apps/web/components/Discipulei/Seletor/Seletor.tsx` — sem mudar o comportamento dele
- Test: `apps/web/tests/seletorCapitulo.test.mjs`

**Interfaces:**
- Consumes: `Recente`, `lerRecentes`, `CHAVE_RECENTES` (Task 1); `LIVROS`, `livroPorId` (`lib/biblia/referencias.ts`).
- Produces:
  - `FolhaResponsiva({ aberto, aoMudar, titulo, ancora, children }: { aberto: boolean; aoMudar: (a: boolean) => void; titulo: string; ancora?: React.ReactNode; children: React.ReactNode })` — < 640px: Radix Dialog como folha que sobe (raio 24px em cima, título visível, botão fechar); ≥ 640px: Radix Popover ancorado em `ancora` (sem `ancora`, Dialog centrado). O conteúdo tem `data-seletor-conteudo`. Mesmo z-index e mesma volta do botão "voltar" do Android que o `Seletor` usa.
  - `SeletorCapitulo({ aberto, aoMudar, livroId, capitulo, nomes, aoEscolher, ancora }: { aberto: boolean; aoMudar: (a: boolean) => void; livroId: string; capitulo: number; nomes?: NomesLivros | null; aoEscolher: (r: Recente) => void; ancora?: React.ReactNode })`.

- [ ] **Step 1: Write the failing test** (lê o código-fonte como texto, como `tests/caixaMarcar.test.mjs`):
  - `FolhaResponsiva.tsx` contém `data-seletor-conteudo`, `@radix-ui/react-dialog` e `@radix-ui/react-popover`;
  - `SeletorCapitulo.tsx` usa `lerRecentes` e `CHAVE_RECENTES`, contém `scrollIntoView` e `aria-expanded`;
  - nenhum dos dois contém `amber`, `yellow`, `gradient`, `ml-`, `mr-`, `left-`, `right-`.
- [ ] **Step 2:** `node --test tests/seletorCapitulo.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar conforme spec §4.2:
  1. "Recentes" (pílulas, até 5, lidos de `localStorage` ao abrir; ocultos se vazio);
  2. busca de livro (mesma normalização do `Seletor`: `filtrarOpcoes` de `lib/discipulei/seletor.ts`);
  3. lista AT/NT; ao abrir, o **livro atual já expandido** e rolado até o nome (`scrollIntoView({ block: 'start' })`), marcado;
  4. tocar num livro abre/fecha a grade dele (botão com `aria-expanded`); só um aberto por vez;
  5. grade de números ≥ 44px; o capítulo atual marcado; tocar chama `aoEscolher` e `aoMudar(false)`;
  6. abrir a grade ≈ 250 ms com desaceleração; nada se move com `motion-reduce`.
- [ ] **Step 4:** `node --test tests/seletorCapitulo.test.mjs` → PASS; typecheck.
- [ ] **Step 5:** Commit `feat(web): seletor único de livro e capítulo`.

### Task 3: `BarraLeitor`, menu ⋯ e busca; troca da barra do app

**Files:**
- Create: `apps/web/components/Biblia/BarraLeitor.tsx`
- Modify: `apps/web/components/Biblia/LeitorBiblia.tsx` (cabeçalho `~650-715`), `apps/web/components/Discipulei/Navegacao/ShellDiscipulei.tsx` (`~62`), locales
- Test: `apps/web/tests/barraLeitor.test.mjs`

**Interfaces:**
- Consumes: `FolhaResponsiva`, `SeletorCapitulo` (Task 2); `rotaLeitorBiblia` (Task 1); `SeletorVersao`, `CampoBuscaBiblia`, `OutrasTraducoes`, `useDadosNav` (existentes).
- Produces: `BarraLeitor(props)` com
  `{ rotuloCapitulo: string; versaoA: string; versaoB: string | null; aoMudarVersao: (id: string) => void; aoMudarComparar: (id: string) => void; mostrarOriginal: boolean; aoAlternarOriginal: () => void; aoAbrirDestaques?: () => void; referenciaPassagem: Referencia; hrefEntrar: string; aoAbrirCapitulo: () => void; ancoraCapitulo?: React.Ref<HTMLButtonElement> }`.
  `ShellDiscipulei` expõe a altura da faixa como CSS `--topo-faixa` (px) no contêiner do app.

- [ ] **Step 1: Write the failing test** (código-fonte como texto):
  - `ShellDiscipulei.tsx` usa `rotaLeitorBiblia` para não renderizar `<BarraSuperior` e define `--topo-faixa`;
  - `BarraLeitor.tsx` contém `data-barra-imersiva="superior"`, `status === 'unauthenticated'` e `--topo-faixa`; o gatilho "livro e capítulo" tem `hidden lg:` (só computador);
  - `LeitorBiblia.tsx` não contém mais `t('biblia.mostrar_original')` nem `<CampoBuscaBiblia` dentro do `<header` e renderiza `<BarraLeitor`.
- [ ] **Step 2:** `node --test tests/barraLeitor.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar conforme spec §4.1, 4.3–4.5, 4.8:
  - celular: `versão ▾ · 🔍 · ⋯ · (Entrar)`; computador: `livro e capítulo ▾` à esquerda + o resto;
  - sticky no topo (`top: var(--topo-faixa, 0px)`), mesmos estilos de área segura da `BarraSuperior`; no computador, fixa no topo da coluna do texto;
  - gatilho de versão mostra `NVI` ou `NVI · ARA` com comparar ligado (se o `SeletorVersao` não permitir, acrescentar `rotuloGatilho?: string` a ele);
  - lupa abre `FolhaResponsiva` com `CampoBuscaBiblia` focado;
  - ⋯ abre `FolhaResponsiva` com, nesta ordem: `SeletorVersao` de comparação (linha "Comparar com…", "Não comparar" desliga), "Mostrar original" (`aria-pressed`), "Meus destaques" (só com `aoAbrirDestaques`), `OutrasTraducoes`;
  - em `LeitorBiblia`, remover do cabeçalho H1 visível (vira `sr-only`), campo de busca, os 4 seletores, "Mostrar original", "Meus destaques" e `OutrasTraducoes`; dicas continuam;
  - i18n pt (en/es/ar equivalentes): `biblia.livro_capitulo` "Livro e capítulo", `biblia.mais_opcoes` "Mais opções", `biblia.buscar_na_biblia` "Buscar na Bíblia" (reusar se já existir), `biblia.recentes` "Recentes".
- [ ] **Step 4:** `node --test tests/barraLeitor.test.mjs tests/bibliaNavegacao.test.mjs tests/seletorCapitulo.test.mjs` → PASS; typecheck; bun.
- [ ] **Step 5:** Capturas (página de exemplo com o leitor e dados de teste, ou `/biblia` local se a API estiver de pé): 390 e 1280, escuro e claro, visitante e logado, e uma com a faixa `topo > 0`. Expected: barra do app some só na Bíblia; nada sobreposto.
- [ ] **Step 6:** Commit `feat(web): barra do leitor no mapa da YouVersion`.

### Task 4: pílula de capítulo, nome do livro e número grande, recentes gravados

**Files:**
- Create: `apps/web/components/Biblia/PilulaCapitulo.tsx`
- Modify: `apps/web/components/Biblia/LeitorBiblia.tsx` (botões flutuantes `~800-822`, início do texto, carregamento do capítulo), locales
- Test: `apps/web/tests/pilulaCapitulo.test.mjs`

**Interfaces:**
- Consumes: `adicionarRecente`, `lerRecentes`, `CHAVE_RECENTES` (Task 1); `SeletorCapitulo` (Task 2); `BarraLeitor.aoAbrirCapitulo` (Task 3); `capituloVizinho`, `formatarReferencia` (existentes).
- Produces: `PilulaCapitulo({ rotulo, hrefAnterior, hrefProximo, rotuloAnterior, rotuloProximo, aoAbrir, oculta }: { rotulo: string; hrefAnterior: string | null; hrefProximo: string | null; rotuloAnterior?: string; rotuloProximo?: string; aoAbrir: () => void; oculta: boolean })`.

- [ ] **Step 1: Write the failing test**:
  - `capituloVizinho('GEN', 1, -1) === null` e `capituloVizinho('REV', 22, 1) === null` (pontas);
  - `PilulaCapitulo.tsx`: com `href*` nulo renderiza `aria-disabled="true"` em vez de `<Link`; setas com `rtl:-scale-x-100`; `lg:hidden`; `bottom` por `--altura-barra-inferior`;
  - `LeitorBiblia.tsx` não contém mais os botões redondos (`h-11 w-11 items-center justify-center rounded-full` com `ChevronLeft`) e grava recentes com `adicionarRecente` e `CHAVE_RECENTES`.
- [ ] **Step 2:** `node --test tests/pilulaCapitulo.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar conforme spec §4.6–4.7:
  - pílula `‹  João 3  ›` centrada acima das abas; ‹ › navegam; o nome abre o `SeletorCapitulo` (mesma instância que o gatilho do computador abre); some com versículo selecionado e no modo imersivo (como os botões de hoje);
  - início do texto: nome do livro pequeno (`SERIF`, `--text-2`) e o número grande do capítulo (`SERIF`, `--text-3`); botões "‹ Jo 2 / Jo 4 ›" do fim ficam;
  - quando um capítulo carrega (`estadoTexto.tipo === 'pronto'`), gravar `adicionarRecente(lerRecentes(…), {livroId, capitulo})` em `CHAVE_RECENTES` (try/catch como `gravarArmazenado`).
- [ ] **Step 4:** `node --test tests/pilulaCapitulo.test.mjs tests/barraLeitor.test.mjs tests/seletorCapitulo.test.mjs tests/bibliaNavegacao.test.mjs tests/leituraImersiva.test.mjs` → PASS; typecheck; bun.
- [ ] **Step 5:** Capturas 390 (escuro, claro, `ar`) e 1280: pílula, seletor aberto com o livro atual expandido e recentes, menu ⋯, versículo selecionado (pílula some). Expected: 2 toques para trocar de capítulo no mesmo livro.
- [ ] **Step 6:** Commit `feat(web): pílula de capítulo e cabeçalho do texto`; **parar e pedir ao dono** ok para push e PR.
