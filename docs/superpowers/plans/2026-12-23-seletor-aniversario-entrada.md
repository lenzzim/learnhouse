# Seletor P&B, data de nascimento completa e entrada do visitante — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Trocar as seleções do membro por um `Seletor` P&B, guardar o dia de nascimento (com parabéns só para a pessoa) e refazer a página do visitante como porta curta.

**Architecture:** PR 1 cria `Seletor` (Radix Popover no computador, Radix Dialog como folha no celular, `cmdk` para lista com busca, grade própria para números) e troca os `<select>` do membro. PR 2 acrescenta `User.birth_day` ao lado de `birth_month`, regras de idade exatas quando há dia, endpoint para informar o dia, cartões em Hoje e textos legais v2. PR 3 reescreve `EntradaVisitante` e para de renderizar `HomeClient` para quem não tem sessão.

**Tech Stack:** FastAPI + SQLModel + Alembic; Next.js 16, React 19, Tailwind 4.1; `@radix-ui/react-popover`, `@radix-ui/react-dialog`, `cmdk` (já instalados); testes `node --test` e `pytest`.

**Spec:** `docs/superpowers/specs/2026-12-23-seletor-aniversario-entrada-design.md`

## Global Constraints

- Nenhuma dependência nova.
- Schema só por migration Alembic; `down_revision = 'c3e5a7b9d1f2'`; depois dela, `alembic heads` deve listar a nova revisão no lugar de `c3e5a7b9d1f2`.
- Sessão de IA não toca dado real nem produção; não ler `.env*`; nada de nome de pessoa, IP, IDs ou links de grupos no repositório.
- Toda chave i18n nova em `apps/web/locales/{pt,en,es,ar}.json` (seguir o padrão de `biblia.*`); `ar` é RTL: usar `ms/me/ps/pe/start/end`, nunca `ml/mr/left/right`.
- Cores só pelos tokens de `styles/discipulei-dark.css` e classes de `components/Discipulei/Navegacao/estilos.ts` (`FOCO`, `BOTAO_PRIMARIO`, `BOTAO_SECUNDARIO`, `SERIF`); nenhum `amber`, `yellow`, `#ddb46a`, `#f39c12`, `#F5E14B`, gradiente.
- Alvos de toque ≥ 44px; raio 16px em cartões, 24px em painéis/folhas, pílula em botões/chips.
- Telas de admin/painel (`app/admin`, `app/(hub)`, `components/Objects/Modals/Dash/*`, `components/Dashboard/*`) continuam com `<select>` nativo.
- `birth_day` e `birthday` nunca aparecem fora de `GET /api/v1/legal/status` do próprio usuário.
- Textos de privacidade/termos/cartões: rascunho da IA; mantêm "PROPOSTA — o dono revisa e decide" e `[DONO: …]`; PR 2 não vai para produção sem o ok do dono no texto.
- Testes web: de `apps/web`, `node --test tests/<arquivo>.test.mjs`. Testes API: de `apps/api`, `C:/dev/learnhouse-fase1/apps/api/.venv/Scripts/python.exe -m pytest <ids> -q -p no:cacheprovider` (há ~29 falhas pré-existentes no Windows fora destes arquivos).
- Typecheck: junção `cmd //c "mklink /J apps\web\node_modules C:\dev\learnhouse-offline\apps\web\node_modules"`, `node node_modules/typescript/bin/tsc --noEmit -p .` em `apps/web`; remover só com `cmd //c rmdir apps\web\node_modules`.
- Verificação visual: página descartável `app/examples/<nome>/page.tsx`, `next dev --webpack -p 3077`, capturas 390×844 e 1280×800, tema escuro e claro; mover `AGENTS.md`/`CLAUDE.md` gerados e a página de teste para o scratchpad antes do commit.
- Commits com trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. Push e PR só com ok do dono, no fim de cada PR.

## Review Focus

- Dia 31 escolhido e depois mês trocado para fevereiro/abril: o dia inválido é limpo, nunca enviado (teste em Task 7).
- `Seletor` aberto dentro de um modal Radix já aberto (`CreateDiscussionModal`, `DialogoCompartilhar`): abre por cima, Esc fecha só o `Seletor`, foco volta ao gatilho (captura em Task 4).
- Idioma `ar` (RTL): chevron, folha e grade espelhados; busca digita da direita (captura em Task 2).
- Nascido em 29/02 e virada de meia-noite: parabéns em 28/02 de ano não bissexto, pela data local do aparelho (teste em Task 7).
- Usuário com `birth_month` legado inválido ou ausente tentando `PUT /legal/me/birth-day`: 422, nada gravado (teste em Task 6).

---

## PR 1 — `Seletor` (branch `pb-seletor-aniversario-entrada`, já contém o spec)

### Task 1: lógica pura do Seletor

**Files:**
- Create: `apps/web/lib/discipulei/seletor.ts` (sem imports, como `legal.ts`)
- Test: `apps/web/tests/seletor.test.mjs`

**Interfaces:**
- Produces:
  - `type OpcaoSeletor = { valor: string; rotulo: string; grupo?: string; desativada?: boolean; detalhe?: string }`
  - `normalizarBusca(s: string): string` — minúsculas, sem acento (NFD sem marcas), trim.
  - `filtrarOpcoes(opcoes: OpcaoSeletor[], termo: string): OpcaoSeletor[]` — contém, sobre `rotulo` normalizado; termo vazio devolve tudo.
  - `agruparOpcoes(opcoes: OpcaoSeletor[]): { grupo: string | null; opcoes: OpcaoSeletor[] }[]` — mantém a ordem de primeira aparição.
  - `proximoIndice(atual: number, tecla: 'ArrowUp'|'ArrowDown'|'ArrowLeft'|'ArrowRight'|'Home'|'End', total: number, colunas: number, desativadas: Set<number>, rtl?: boolean): number` — pula desativadas; não passa das pontas; em lista `colunas = 1` e esquerda/direita não mexem; em `rtl` esquerda/direita invertem.
  - `indicePorDigitacao(opcoes: OpcaoSeletor[], prefixo: string, desde: number): number` — primeira opção (a partir de `desde + 1`, circular) cujo rótulo normalizado começa com o prefixo normalizado; `-1` se nenhuma.

- [ ] **Step 1: Write the failing tests** — `tests/seletor.test.mjs`:
  - `normalizarBusca('  Gênesis ') === 'genesis'`
  - `filtrarOpcoes([{valor:'gn',rotulo:'Gênesis'},{valor:'ex',rotulo:'Êxodo'}], 'gen')` → só `gn`; termo `''` → as duas.
  - `agruparOpcoes` com grupos `AT, AT, NT` → dois grupos na ordem `AT`, `NT`; sem grupo → um item `{grupo:null}`.
  - `proximoIndice(0,'ArrowDown',5,1,new Set([1]))=== 2`; `proximoIndice(4,'ArrowDown',5,1,new Set())===4`; `proximoIndice(0,'ArrowRight',30,7,new Set())===1`; `proximoIndice(0,'ArrowDown',30,7,new Set())===7`; `proximoIndice(1,'ArrowRight',30,7,new Set(),true)===0`; `proximoIndice(3,'End',5,1,new Set([4]))===3`.
  - `indicePorDigitacao([{rotulo:'Juízes'},{rotulo:'Jó'},{rotulo:'Joel'}].map((o,i)=>({valor:String(i),...o})), 'jo', 1) === 2`.
- [ ] **Step 2:** `node --test tests/seletor.test.mjs` → FAIL (módulo não existe).
- [ ] **Step 3:** Implementar as funções acima em `lib/discipulei/seletor.ts`.
- [ ] **Step 4:** `node --test tests/seletor.test.mjs` → PASS.
- [ ] **Step 5:** Commit `feat(web): lógica pura do Seletor (busca, grupos, teclado)`.

### Task 2: componente `Seletor`

**Files:**
- Create: `apps/web/components/Discipulei/Seletor/Seletor.tsx`
- Modify: `apps/web/locales/{pt,en,es,ar}.json` — chaves `seletor.buscar` ("Buscar"), `seletor.nada_encontrado` ("Nada encontrado"), `seletor.fechar` ("Fechar"), `seletor.escolher` ("Escolher")
- Test: captura visual (página descartável `app/examples/seletor/page.tsx`)

**Interfaces:**
- Consumes: Task 1 (`OpcaoSeletor`, `filtrarOpcoes`, `agruparOpcoes`, `proximoIndice`, `indicePorDigitacao`); `Z_INDEX` de `lib/z-index.ts`.
- Produces: `export default function Seletor(props: SeletorProps)` com `SeletorProps` exatamente como no spec §5.1 (`rotulo, valor, opcoes, onMudar, disposicao?: 'lista'|'grade', busca?, marcador?, id?, name?, obrigatorio?, erro?, desativado?, className?`); reexporta `OpcaoSeletor`.

- [ ] **Step 1:** Implementar seguindo o spec §5.2 inteiro: gatilho (`aria-haspopup="listbox"`, `aria-expanded`, `aria-invalid`/`aria-describedby` com `erro`, chevron Lucide em `end`, ≥ 44px); `matchMedia('(min-width: 640px)')` decide Popover (`--panel`, raio 16px, `max-h-[min(60vh,26rem)]`) ou Dialog-folha (raio 24px no topo, alça, título em `SERIF`, botão fechar, `max-h-[85dvh]`, `pb-[env(safe-area-inset-bottom)]`, z acima de `Z_INDEX.NAV`); lista com `cmdk` quando `busca`, senão `role="listbox"` próprio; grade com botões redondos 44px, atual com `--cta-bg`/`--cta-fg`; abre rolado na opção atual; fecha ao escolher; foco volta ao gatilho; `name` → `<input type="hidden">`.
- [ ] **Step 2:** Página `app/examples/seletor/page.tsx` com: lista de 66 livros em 2 grupos com busca; grade de 150 capítulos; lista curta de 3 itens com uma desativada; um com `erro`; um com `dir="rtl"`.
- [ ] **Step 3:** Capturar 390×844 e 1280×800, escuro e claro, fechado e aberto; conferir: folha acima da barra inferior, AT/NT com cabeçalho, "genesis" acha Gênesis, RTL espelhado, teclado (setas, Home/End, digitação) no computador. Expected: tudo conforme; nenhuma cor fora dos tokens.
- [ ] **Step 4:** Typecheck → 0 erros novos.
- [ ] **Step 5:** Mover página de teste para o scratchpad; commit `feat(web): componente Seletor P&B (lista flutuante e folha no celular)`.

### Task 3: Seletor na Bíblia

**Files:**
- Modify: `components/Biblia/LeitorBiblia.tsx` (livro: `disposicao='lista'`, `busca`, `grupo` AT/NT com rótulos i18n existentes ou `biblia.antigo_testamento`/`biblia.novo_testamento`; capítulo: `disposicao='grade'`), `components/Biblia/SeletorVersao.tsx` (lista, `busca` se > 12 versões), `components/Busca/BuscaBiblia.tsx`
- Test: captura visual em `/biblia` local

**Interfaces:**
- Consumes: Task 2 `Seletor`.

- [ ] **Step 1:** Trocar cada `<select>` por `Seletor` mantendo o mesmo estado/handlers e o mesmo valor emitido.
- [ ] **Step 2:** `node --test lib/biblia/*.test.mjs` → mesmas falhas pré-existentes (`consulta`, `creditos`, `selecao`), nenhuma nova.
- [ ] **Step 3:** Captura de Gênesis 1 → trocar para João 3 pelo Seletor (celular e computador). Expected: navega para João 3; versão troca.
- [ ] **Step 4:** Typecheck; commit `feat(web): Seletor P&B na Bíblia (livro, capítulo, versão, busca)`.

### Task 4: Seletor no resto do app do membro

**Files:**
- Modify: `components/Caderno/{ArvoreColecoes,DialogoCompartilhar,Importar,ListaNotas}.tsx`, `components/Discipulei/Batepapos/{Agenda,FormularioEvento}.tsx`, `components/Objects/Communities/DiscussionList.tsx`, `components/Objects/Modals/Communities/CreateDiscussionModal.tsx`, `components/Auth/{CompleteSignupFields,CustomSignupFields}.tsx`, `components/Objects/Activities/Video/CaptionsSettings.tsx`, `app/orgs/[orgslug]/(withmenu)/communities/communities.tsx`, `app/orgs/[orgslug]/(withmenu)/courses/courses.tsx`
- Não mexer: `CamposLegais.tsx`, `AvisoAceite.tsx` (Task 8).

**Interfaces:**
- Consumes: Task 2 `Seletor`.

- [ ] **Step 1:** Para cada arquivo, confirmar que a tela é vista por membro (não admin); se for só admin, deixar nativo e anotar no relatório. Trocar mantendo valores e handlers; selects dentro de `<form>` usam `name`.
- [ ] **Step 2:** Captura do Seletor dentro de `CreateDiscussionModal` e de `DialogoCompartilhar` (Review Focus 2). Expected: abre por cima do modal; Esc fecha só o Seletor; foco volta.
- [ ] **Step 3:** `bun test tests` (suíte web) → sem falhas novas; typecheck.
- [ ] **Step 4:** Commit `feat(web): Seletor P&B no Caderno, bate-papos, comunidade e cadastro`.
- [ ] **Step 5:** **Parar e pedir ao dono** ok para push e PR 1 (base `discipulei`).

## PR 2 — data completa e parabéns (branch `data-nascimento-completa`, a partir do PR 1)

### Task 5: `birth_day` no modelo e regras de idade exatas

**Files:**
- Create: `apps/api/migrations/versions/f2a4c6e8b0d1_birth_day.py` (`revision='f2a4c6e8b0d1'`, `down_revision='c3e5a7b9d1f2'`; add/drop coluna `user.birth_day` `SmallInteger`, nula)
- Modify: `apps/api/src/db/users.py` (`User.birth_day: Optional[int] = Field(default=None, sa_column=Column(SmallInteger, nullable=True))`, fora de `UserBase`), `apps/api/src/services/communities/consentimento.py`
- Test: `apps/api/src/tests/services/test_legal_regras.py`

**Interfaces:**
- Produces (em `consentimento.py`):
  - `parse_birth_date(birth_month: str, birth_day: int, today: Optional[date] = None) -> date` — `ValueError` se mês inválido, dia não forma data real, ou data no futuro.
  - `meets_min_age(birth_month: Optional[str], today: date, birth_day: Optional[int] = None) -> bool`
  - `is_adult(birth_month: Optional[str], today: date, birth_day: Optional[int] = None) -> bool`
  - Com `birth_day` válido: idade exata (completa no próprio dia). Sem dia ou dia inválido: regra do mês atual, inalterada.

- [ ] **Step 1: Write the failing tests:**
  - `parse_birth_date('2007-02', 29, date(2026,12,23))` → `ValueError`; `parse_birth_date('2004-02', 29, date(2026,12,23)) == date(2004,2,29)`; `('2010-04', 31)` → `ValueError`; `('2026-12', 24, date(2026,12,23))` → `ValueError`.
  - `meets_min_age('2010-12', date(2026,12,23), 23) is True`; `('2010-12', date(2026,12,23), 24) is False`; `('2010-12', date(2026,12,23)) is False` (regra do mês, inalterada).
  - `is_adult('2008-12', date(2026,12,23), 23) is True`; `('2008-12', date(2026,12,23), None) is False`.
  - Nascido 29/02/2008: `is_adult('2008-02', date(2026,2,28), 29) is False`, `date(2026,3,1)` → `True`.
- [ ] **Step 2:** pytest `src/tests/services/test_legal_regras.py` → FAIL.
- [ ] **Step 3:** Implementar; repassar `birth_day` em todas as chamadas atuais (`consentimento.py` ~104–216, `publicacao.py` ~269 selecionando `User.birth_day`, `services/legal/aceite.py`).
- [ ] **Step 4:** pytest `test_legal_regras.py test_legal_aceite.py test_legal_cadastro.py test_legal_portao.py test_comunidade_social.py` → PASS (sem novas falhas).
- [ ] **Step 5:** Commit `feat(api): birth_day e idade exata quando há dia`.

### Task 6: API pede e devolve o dia

**Files:**
- Modify: `apps/api/src/db/users.py` (`UserCreate.birth_day`), `apps/api/src/db/legal.py` (`TermsAccept.birth_day: Optional[int] = None`; `LegalStatusRead.birth_day_known: bool = False`, `LegalStatusRead.birthday: Optional[str] = None`; novo `BirthDayUpdate(BaseModel): birth_day: int`), `apps/api/src/db/communities/social.py` (`ConsentAccept.birth_day`), `apps/api/src/services/legal/aceite.py`, `apps/api/src/services/communities/consentimento.py`, `apps/api/src/routers/legal.py`, `apps/api/src/services/admin/admin.py` (~2462: `user.birth_day = None`)
- Test: `apps/api/src/tests/services/test_legal_aceite.py`, `test_legal_cadastro.py`, novo `test_legal_dia_nascimento.py`

**Interfaces:**
- Consumes: Task 5.
- Produces:
  - `PUT /api/v1/legal/me/birth-day` body `{birth_day: int}` → `LegalStatusRead`; serviço `set_birth_day(db, user_id: int, birth_day: int, today: Optional[date] = None) -> LegalStatusRead`.
  - `LegalStatusRead.birthday` = `f"{mes:02d}-{dia:02d}"` quando há `birth_month` e `birth_day` válidos; senão `None`.
  - Mensagem 422 `BIRTH_MONTH_REQUIRED`: "Informe o dia, o mês e o ano de nascimento." / inválido: "Data de nascimento inválida."

- [ ] **Step 1: Write the failing tests:**
  - cadastro por e-mail sem `birth_day` → 422 `BIRTH_MONTH_REQUIRED`; com `birth_month='2000-05', birth_day=10` → cria e grava o dia.
  - aceite de usuário sem data: sem `birth_day` → 422; com data completa → aceita e grava.
  - aceite de usuário que já tem `birth_month` e sem dia: aceita sem pedir dia.
  - `set_birth_day` com `birth_month='2000-02'` e `30` → 422, nada gravado; com `birth_month=None` → 422; com `'abc'` legado → 422 (Review Focus 5); com `'2000-02', 29` → grava; chamar de novo com `28` → corrige.
  - `get_status` devolve `birth_day_known=True, birthday='02-28'` após a correção.
  - Não-vazamento: serializar `UserRead`, `UserReadPublic`, `UserReadAuthor`, `PublicUser` de um usuário com dia → nenhum contém `birth_day`/`birthday`; idem resposta da lista de usuários do admin, do perfil de Pessoas (funções de serviço já testadas em `test_comunidade_social.py`) e das ferramentas do MCP que devolvem usuários (`grep -rn "User" src/services/mcp*` para achá-las).
  - Anonimização zera `birth_day`.
- [ ] **Step 2:** pytest desses arquivos → FAIL.
- [ ] **Step 3:** Implementar (rota no `routers/legal.py` com o mesmo `Depends` de usuário das rotas existentes).
- [ ] **Step 4:** pytest `src/tests/services/test_legal_*.py src/tests/services/test_comunidade_social.py` → PASS.
- [ ] **Step 5:** Commit `feat(api): data de nascimento completa no cadastro e endpoint do dia`.

### Task 7: regras puras do front (dia, aniversário)

**Files:**
- Modify: `apps/web/lib/discipulei/legal.ts`
- Test: `apps/web/tests/legal.test.mjs`

**Interfaces:**
- Produces:
  - `temIdadeMinima(valor: string | null | undefined, hoje: Date, dia?: number | null): boolean` — mesma regra da Task 5.
  - `diasNoMes(ano: number, mes: number): number` (mês 1–12).
  - `ajustarDia(dia: number | null, ano: number | null, mes: number | null): number | null` — devolve `null` se o dia não existe naquele mês/ano; ano nulo conta como bissexto.
  - `aniversarioHoje(birthday: string | null | undefined, hoje: Date): boolean` — compara `MM-DD` com a data local; `02-29` vale em 28/02 de ano não bissexto.
  - `validarCamposLegais(v: { birth_month: string; birth_day: number | null; aceitou_termos: boolean; consentiu_fe: boolean }, …)` — sem dia: `erros.birth_month = 'legal.erros.data_obrigatoria'`.

- [ ] **Step 1: Write the failing tests:** `temIdadeMinima('2010-12', new Date(2026,11,23), 23) === true`, `…24) === false`; `diasNoMes(2026,2)===28`, `diasNoMes(2024,2)===29`; `ajustarDia(31,2026,2)===null`, `ajustarDia(29,null,2)===29`, `ajustarDia(30,2026,4)===30`; `aniversarioHoje('02-29', new Date(2026,1,28))===true`, `(…'02-29', new Date(2028,1,28))===false`, `('12-23', new Date(2026,11,23,23,59))===true`; validação sem dia → `'legal.erros.data_obrigatoria'`.
- [ ] **Step 2:** `node --test tests/legal.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** `node --test tests/legal.test.mjs tests/consentimento.test.mjs` → PASS.
- [ ] **Step 5:** Commit `feat(web): regras de data completa e aniversário`.

### Task 8: campos de data no cadastro e nos aceites

**Files:**
- Modify: `components/Discipulei/Legal/CamposLegais.tsx` (três `Seletor`: Dia grade 1–31 com dias inexistentes `desativada`, Mês lista de 12 nomes via `Intl.DateTimeFormat(idioma,{month:'long'})`, Ano lista de `ano atual − 16` até 1900 decrescente com `busca`; remove o quadro `amber`; usa `ajustarDia` ao trocar mês/ano), `components/Discipulei/Legal/TelaAceite.tsx`, `components/Discipulei/Social/AvisoAceite.tsx`, `app/api/signup/route.ts`, `app/auth/signup/{OpenSignup,InviteOnlySignUp}.tsx`, `services/auth/auth.ts`, `services/legal/legal.ts` (`AceiteBody.birth_day?: number`; `SituacaoLegal.birth_day_known`, `birthday`; `salvarDiaNascimento(dia: number, token: string): Promise<SituacaoLegal>` → `PUT legal/me/birth-day`), `services/communities/social.ts`, locales
- Locales: `legal.campos.nascimento` → "Data de nascimento"; `legal.campos.nascimento_ajuda` → "Para confirmar a idade mínima e te dar parabéns no seu dia. Só você vê."; novas `legal.campos.dia`/`mes`/`ano` ("Dia"/"Mês"/"Ano"); `legal.erros.data_obrigatoria` → "Informe o dia, o mês e o ano de nascimento."; remover `legal.erros.mes_obrigatorio` só se não houver mais uso. `mesesDeNascimento` sai se ficar sem uso (e o teste correspondente).

**Interfaces:**
- Consumes: Tasks 2, 6, 7.

- [ ] **Step 1:** Implementar; o corpo enviado leva `birth_month: 'AAAA-MM'` e `birth_day: number`.
- [ ] **Step 2:** `bun test tests` → sem falhas novas; typecheck.
- [ ] **Step 3:** Captura do cadastro (celular, escuro e claro): escolher 31, trocar para fevereiro → Dia volta a "Dia" com erro ao enviar (Review Focus 1).
- [ ] **Step 4:** Commit `feat(web): data de nascimento com dia, mês e ano separados`.

### Task 9: cartões em Hoje (pedido do dia e parabéns)

**Files:**
- Create: `components/Discipulei/Aniversario/PedidoDia.tsx`, `components/Discipulei/Aniversario/CartaoParabens.tsx`
- Modify: `app/orgs/[orgslug]/(withmenu)/hoje/hoje.tsx` (no topo, nesta ordem: `CartaoParabens`, depois `PedidoDia`), locales
- Locales: `aniversario.pedido_titulo` "Quer receber parabéns no seu aniversário?", `aniversario.pedido_texto` "Informe o dia. Só você vê.", `aniversario.salvar` "Salvar", `aniversario.agora_nao` "Agora não", `aniversario.parabens_titulo` "Feliz {{nome}} aniversário" (palavra-chave "aniversário" em itálico no render), `aniversario.parabens_texto` "[DONO: texto final] Que este novo ano seja de caminhar perto de Deus.", `aniversario.fechar` "Fechar"

**Interfaces:**
- Consumes: Task 7 (`aniversarioHoje`, `diasNoMes`), Task 8 (`obterSituacaoLegal`, `salvarDiaNascimento`, `SituacaoLegal`).
- Produces: `localStorage` chaves `discipulei:pedido-dia-fechado` = `'1'` e `discipulei:parabens-fechado` = ano (`'2026'`).

- [ ] **Step 1:** `PedidoDia`: aparece se `birth_day_known === false` e não fechado; `Seletor` em grade com dias 1–31 (o status não traz o mês; a API valida o dia contra o `birth_month`; erro 422 mostra "Data de nascimento inválida."); "Salvar" chama `salvarDiaNascimento` e some; "Agora não" grava a chave e some.
- [ ] **Step 2:** `CartaoParabens`: aparece se `aniversarioHoje(status.birthday, new Date())` e a chave ≠ ano atual; título em `SERIF`; primeiro nome do usuário da sessão; fechar grava o ano.
- [ ] **Step 3:** Captura com status simulado na página descartável (aniversário hoje; sem dia) em celular e computador.
- [ ] **Step 4:** typecheck; `bun test tests`; commit `feat(web): pedido do dia e parabéns em Hoje`.

### Task 10: textos legais v2

**Files:**
- Modify: `apps/web/content/legal/privacidade.md` (`versao: 2`, `vigente_desde` = data do deploy marcada `[DONO: data]`; item de dados conforme spec §6.7; linha de finalidade ~58), `apps/web/content/legal/termos.md` (`versao: 2`; linha ~14), `apps/api/src/services/legal/versoes.py` (`TERMS_VERSION = 2`, `PRIVACY_VERSION = 2`), `apps/web/lib/discipulei/legal.ts` (`VERSOES_LEGAIS = { termos: 2, privacidade: 2 }`)
- Test: `test_legal_regras.py::test_versions_match_web_texts`, `tests/legal.test.mjs`

- [ ] **Step 1:** Subir só `versoes.py` para 2 e rodar `test_versions_match_web_texts` → FAIL (md ainda v1).
- [ ] **Step 2:** Atualizar os dois `.md` e `VERSOES_LEGAIS`; manter "PROPOSTA — o dono revisa e decide" e os tópicos exigidos.
- [ ] **Step 3:** pytest `src/tests/services/test_legal_*.py` e `node --test tests/legal.test.mjs` → PASS.
- [ ] **Step 4:** Commit `docs(legal): termos e privacidade v2 (data de nascimento completa)`.
- [ ] **Step 5:** **Parar e pedir ao dono** ok no texto e ok para push e PR 2 (base: PR 1 mergeado em `discipulei`). Lembrar no PR: backup do banco antes do deploy (migration).

### Task 10b: caixas de aceite no visual P&B

Pedido do dono (23/12): as caixas de seleção do cadastro e dos aceites saem do visual nativo do navegador.

**Files:**
- Create: `apps/web/components/Discipulei/Legal/CaixaMarcar.tsx`
- Modify: `components/Discipulei/Legal/CamposLegais.tsx` (as 2 caixas: termos e fé), `components/Auth/CompleteSignupFields.tsx` e `components/Auth/CustomSignupFields.tsx` (só o campo `type === 'checkbox'`)
- Test: `apps/web/tests/caixaMarcar.test.mjs`

**Interfaces:**
- Produces: `CaixaMarcar` = `React.forwardRef<HTMLInputElement, Omit<React.InputHTMLAttributes<HTMLInputElement>, 'type'>>`, default export; repassa todas as props e o `ref` ao `<input type="checkbox">` (precisa funcionar dentro de `<Form.Control asChild>` em `CustomSignupFields`).

**Decisões:**
- Continua um `<input type="checkbox">` nativo (Formik, `name`, `checked`, `onChange`, `onBlur`, teclado e leitor de tela iguais); só o desenho muda: `appearance-none`, quadrado 20×20, raio 6px, borda 2px `currentColor`; marcada = fundo `currentColor` com ícone de visto (phosphor `Check`, `weight="bold"`) branco por cima, `pointer-events-none`; foco com `FOCO` de `estilos.ts`; `disabled` com opacidade 40%.
- As telas que usam a caixa são claras fixas (`bg-white`, `text-black`), então `currentColor` vem do texto ao redor; nenhum `amber`, `accent-*` ou cor fora dos tokens.
- O `<label>` em volta ganha `min-h-11` (alvo de toque ≥ 44px) e `cursor-pointer`; o texto e os links continuam como estão.
- Caixas de admin/painel e do Caderno não mudam.

- [ ] **Step 1:** Escrever `tests/caixaMarcar.test.mjs` que lê o fonte de `CaixaMarcar.tsx` e dos 4 pontos de uso e afirma: `type="checkbox"` e `appearance-none` em `CaixaMarcar`; `forwardRef`; nenhum `type="checkbox"` sobrando em `CamposLegais.tsx`, `CompleteSignupFields.tsx`, `CustomSignupFields.tsx` (todos importam `CaixaMarcar`); nenhum `accent-` nesses arquivos.
- [ ] **Step 2:** `node --test tests/caixaMarcar.test.mjs` → FAIL (arquivo não existe).
- [ ] **Step 3:** Criar `CaixaMarcar` e trocar os 4 pontos.
- [ ] **Step 4:** `node --test tests/caixaMarcar.test.mjs tests/legal.test.mjs` → PASS; `bun test tests` sem falhas novas; typecheck.
- [ ] **Step 5:** Captura do cadastro em 390×844 e 1280×800: caixa vazia, marcada e com foco de teclado.
- [ ] **Step 6:** Commit `feat(web): caixas de aceite no visual P&B`.

## PR 3 — entrada do visitante (branch `entrada-visitante-pb`, a partir de `discipulei`)

### Task 11: porta curta P&B

**Files:**
- Create: `apps/web/public/discipulei/entrada.jpg` e `entrada-celular.jpg` (cópias de `C:/Users/thele/Desktop/Desktop/03. Perfis/04. Discipulei/discipulei-site/assets/img/hero-discipulado-pb.jpg` e `hero-discipulado-mobile-pb.jpg`)
- Modify: `apps/web/components/Discipulei/Entrada/EntradaVisitante.tsx`, `apps/web/app/orgs/[orgslug]/(withmenu)/page.tsx` (ramo sem sessão retorna só `<EntradaVisitante …/>`), locales (`entrada.rotulo` "Comunidade cristã", `entrada.titulo` "Ler a Bíblia de {{destaque}}, junto com outros discípulos." com `destaque` = "perto" em itálico, `entrada.descricao` "As conversas da comunidade são para quem tem conta. Entre ou crie a sua — é de graça.", `entrada.trilha_titulo` "Trilha do Discipulado", `entrada.trilha_texto` "Estudos no seu ritmo para começar a caminhar com Jesus.", `entrada.trilha_link` "Conhecer a Trilha"); remover chaves `entrada.convite*` sem uso
- Test: `apps/web/tests/entrada-visitante.test.mjs`

- [ ] **Step 1: Write the failing test** (lê o código-fonte como texto):
  - no ramo após `if (session) return …` de `page.tsx`, não aparece `HomeClient`;
  - `EntradaVisitante.tsx` não contém `amber`, `yellow`, `#ddb46a`, `gradient`, `entrada-convite`;
  - `EntradaVisitante.tsx` contém `grayscale` e `/discipulei/entrada`;
  - os dois `.jpg` existem em `public/discipulei/`.
- [ ] **Step 2:** `node --test tests/entrada-visitante.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar conforme spec §7.1: abertura com `<picture>` (celular/computador), véu `--page` para contraste AA, título `SERIF`; botões pílula; áreas com foto `grayscale` e `CapaArea` sem `cor`; bloco Trilha com link `https://discipulei.com.br/` e "→"; seções com espaço de 56–72px no celular e 112px no computador.
- [ ] **Step 4:** `node --test tests/entrada-visitante.test.mjs lib/discipulei/entrada.test.mjs` → PASS; typecheck.
- [ ] **Step 5:** Captura da home sem sessão local (390 e 1280, escuro e claro). Expected: nenhum dourado; nenhuma `lp-*.jpg`; nenhuma lista de cursos.
- [ ] **Step 6:** Commit `feat(web): entrada do visitante P&B (porta curta)`; **parar e pedir ao dono** ok para push e PR 3.

## PR 4 — leitura imersiva (branch `leitura-imersiva`, a partir do PR 1)

Spec §11.

### Task 12: lógica pura de quando esconder

**Files:**
- Create: `apps/web/lib/discipulei/leituraImersiva.ts` (sem imports)
- Test: `apps/web/tests/leituraImersiva.test.mjs`

**Interfaces:**
- Produces:
  - `type EstadoImersivo = { oculto: boolean; ultimoY: number; acumulado: number }`
  - `const LIMITES = { topo: 80, descer: 24, subir: 12, fim: 48 }`
  - `ESTADO_INICIAL: EstadoImersivo = { oculto: false, ultimoY: 0, acumulado: 0 }`
  - `proximoEstado(e: EstadoImersivo, y: number, alturaVisivel: number, alturaTotal: number): EstadoImersivo` — `acumulado` soma deslocamentos na mesma direção e zera ao inverter; esconde quando `y > topo` e descida acumulada ≥ `descer`; mostra quando subida acumulada ≥ `subir`, ou `y ≤ topo`, ou `alturaTotal − (y + alturaVisivel) ≤ fim`.

- [ ] **Step 1: Write the failing tests:** de `ESTADO_INICIAL`, `y` 0→100 (visível 800, total 5000) → `oculto true`; 0→60 → `false` (ainda no topo); oculto em 1000 → 990 → `false` após acumular 12 (995 ainda `true`); oculto em 4150 com total 5000 e visível 800 → `false` (fim); descida 1000→1010→1005→1030: a inversão zera o acumulado (oculta só quando a nova descida acumular 24).
- [ ] **Step 2:** `node --test tests/leituraImersiva.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar.
- [ ] **Step 4:** → PASS.
- [ ] **Step 5:** Commit `feat(web): lógica da leitura imersiva`.

### Task 13: provedor, barras do shell e telas

**Files:**
- Create: `apps/web/components/Discipulei/Navegacao/LeituraImersiva.tsx`
- Modify: `components/Discipulei/Navegacao/ShellDiscipulei.tsx` (envolve com o provedor; raiz recebe `data-interface-oculta` quando oculto), `components/Discipulei/Navegacao/BarrasCelular.tsx` (classes de transição nas duas barras), `styles/discipulei-dark.css` (abaixo de 1024px, com `[data-interface-oculta]`: `--altura-barra-inferior: 0px`, `.barra-inferior` `translateY(100%)`, barra superior `translateY(-100%)`; `transition: transform 200ms ease`; `@media (prefers-reduced-motion: reduce)` sem transição), `components/Biblia/LeitorBiblia.tsx`, `app/orgs/[orgslug]/(withmenu)/community/[communityuuid]/discussion/[discussionuuid]/discussion.tsx`, `components/Caderno/EditorNota.tsx` (rolagem `#caderno-rolagem`)

**Interfaces:**
- Consumes: Task 12 (`proximoEstado`, `ESTADO_INICIAL`).
- Produces:
  - `LeituraImersivaProvider({ children })`
  - `useLeituraImersiva(rolagem?: React.RefObject<HTMLElement | null>): void` — liga enquanto montado; sem `rolagem` usa `window`; ao desmontar mostra as barras.
  - `useInterfaceOculta(): boolean`
  - Bloqueios (não esconde e, se oculto, mostra): existe `[data-seletor-conteudo]` no documento, existe `[role="dialog"][data-state="open"]`, ou `document.activeElement` está dentro da barra superior/inferior (`focusin` nas barras mostra). Escuta `scroll` com `passive: true` e `requestAnimationFrame`.

- [ ] **Step 1:** Implementar o provedor e o hook; ligar nas três telas; CSS.
- [ ] **Step 2:** Página descartável `app/examples/leitura/page.tsx` com o shell (ou réplica das duas barras com as mesmas classes) e texto longo, em janela e em contêiner com rolagem própria.
- [ ] **Step 3:** Capturas 390×844: topo da página (barras visíveis) → rolar 400px para baixo (barras fora, `--altura-barra-inferior` = 0) → rolar 20px para cima (barras de volta) → fim da página (visíveis). Com um Seletor aberto, rolar não esconde. Com `prefers-reduced-motion` emulado, sem transição. 1280×800: nada muda.
- [ ] **Step 4:** `node --test tests/leituraImersiva.test.mjs`; typecheck; `C:/Users/thele/.bun/bin/bun.exe test tests` sem falhas novas.
- [ ] **Step 5:** Commit `feat(web): leitura imersiva na Bíblia, posts e Caderno`.

### Task 14: barra de seleção compacta e navegação flutuante

**Files:**
- Modify: `components/Biblia/BarraVersiculos.tsx`, `components/Biblia/LeitorBiblia.tsx` (botões ‹ › flutuantes, a partir de `anterior`/`proximo` já calculados ~346), `apps/web/locales/{pt,en,es,ar}.json` (`biblia.mais_acoes` "Mais ações", `biblia.abrir_acoes` "Abrir ações da seleção")

**Interfaces:**
- Consumes: Task 13 (`useInterfaceOculta`).
- Produces: `PropsBarraVersiculos` inalterado (mesmas ações e callbacks).

- [ ] **Step 1:** Barra em uma linha no celular: rótulo truncado + contagem, botão "Destacar" que abre as 4 cores e "remover" numa linha acima (fecha ao escolher ou tocar fora, ignorando `[data-seletor-conteudo]`), copiar, compartilhar, anotar (menu atual), "⋯" com favoritar/comparar/original, ✕. Altura total ≤ 64px + área segura. Computador: barra flutuante atual, sem regressão.
- [ ] **Step 2:** Com `useInterfaceOculta()` verdadeiro, a barra vira pílula (referência · contagem; botão com `aria-label` `biblia.abrir_acoes`); tocar na pílula reabre a barra completa até a próxima descida.
- [ ] **Step 3:** ‹ › redondos de 44px, `fixed`, `bottom: calc(var(--altura-barra-inferior,0px) + 1rem)`, `start-4`/`end-4`, só abaixo de 1024px, somem (opacidade + `pointer-events-none`) quando oculto ou quando há seleção; `aria-label` igual aos links atuais. RTL: ‹ › trocam de lado.
- [ ] **Step 4:** Capturas 390×844 com 2 versículos selecionados: barra completa (≤ 64px), rolando para baixo (pílula), toque na pílula (barra), "Destacar" (cores), "⋯" (menu); `lng=ar`; 1280 sem mudança. Typecheck; `bun test tests`.
- [ ] **Step 5:** Commit `feat(web): barra de seleção compacta e capítulos flutuantes na Bíblia`; **parar e pedir ao dono** ok para push e PR 4.
