# Seletor P&B, data de nascimento completa e entrada do visitante — design

Data: 23/12/2026 · Status: rascunho para aprovação do dono · Base: `discipulei` em `1af438fe`

## 1. Intenção

O dono acha que três coisas destoam da identidade "Discipulei P&B" (N19: preto e branco quente,
dourado fora de vez, Inter + Newsreader, pílulas, fotografia P&B real):

1. **Caixas de seleção abertas** (livro, capítulo, versão…): hoje são `<select>` nativos; aberta, a
   lista é desenhada pelo Android/navegador e não segue o app.
2. **Data de nascimento**: hoje um único `<select>` com "mês/ano" (lista enorme, difícil). O dono
   quer dia, mês e ano separados e **decidiu guardar a data completa** [DONO, 23/12], para dar
   **parabéns à própria pessoa no aniversário — só ela vê** [DONO, 23/12].
3. **Página inicial do visitante** (sem login): a parte de baixo ainda tem o botão dourado
   `#ddb46a`, fotos `lp-*.jpg` em tom quente e texto antigo ("Quatro espaços": Convívios, Saídas).
   O dono escolheu a **porta curta** [DONO, 23/12]: o site convence; a comunidade é a porta.

Sucesso: um membro abre livro/capítulo/versão e a data de nascimento e vê o mesmo vocabulário
visual do resto do app, no celular e no computador; o visitante vê uma página curta, P&B, sem
nenhum resto da landing antiga.

## 2. Objetivos, não-objetivos, anti-objetivos

**Objetivos**
- Um componente `Seletor` único, usado em todas as seleções que o membro vê.
- Data de nascimento com dia/mês/ano separados (cadastro e telas de aceite), guardando o dia.
- Cartão de parabéns no dia do aniversário, visível só para a pessoa.
- Pedido opcional do dia para quem já tem conta.
- Página do visitante nova, curta, P&B.

**Não-objetivos**
- Telas de admin/painel (`app/admin`, `(hub)`, `Objects/Modals/Dash/*`, `dash/*`): continuam com
  `<select>` nativo.
- Push ou e-mail de aniversário (só o cartão no app nesta versão).
- Apagar ou editar a landing personalizada salva no banco (é dado de produção; só deixa de ser usada
  para o visitante).
- Mudar as cores das áreas (paleta aprovada na N59) fora da página do visitante.

**Anti-objetivos (falha mesmo funcionando)**
- A data de nascimento ou o aniversário aparecer para outra pessoa (perfil público, Pessoas,
  moderação, admin, MCP, exportações para terceiros).
- Bloquear o uso do app de quem já tem conta e não informar o dia.
- Seletor que piora a acessibilidade em relação ao nativo (teclado, leitor de tela, foco, 44px).
- Qualquer dourado/amarelo ou arte gerada por IA voltando à página do visitante.
- Dependência nova (o projeto já tem `@radix-ui/react-popover`, `@radix-ui/react-dialog`,
  `@radix-ui/react-select` e `cmdk`).

## 3. Restrições do projeto

- Schema só por migration Alembic; nenhuma sessão de IA toca dado real ou produção.
- Textos de privacidade/termos: a IA escreve rascunho; o texto final é do dono [DONO].
- i18n: toda chave nova em `pt`, `en`, `es` e `ar` (o `ar` é RTL: usar `ms/me/start/end`).
- Tokens de `styles/discipulei-dark.css` e classes de
  `components/Discipulei/Navegacao/estilos.ts` (`FOCO`, `BOTAO_*`, `SERIF`); tema escuro e claro.
- Celular primeiro; alvos de 44px; barra inferior fixa (`--altura-barra-inferior`).
- Repositório público: sem nome de pessoa, IP, IDs ou links de grupos.

## 4. Abordagens consideradas

| # | Abordagem | Troca | Decisão |
|---|---|---|---|
| 1 | **`Seletor` próprio**: lista flutuante no computador; folha que sobe de baixo no celular; números em grade; livros em lista com busca | Mais trabalho; resolve listas longas no celular | **Escolhida pelo dono** |
| 2 | Só `@radix-ui/react-select` (popover) em toda tela | Menos código; 66 livros / 150 salmos ficam apertados no celular | Descartada |
| 3 | Estilizar só o `<select>` nativo | Barato; aberto continua com cara de Android | Descartada (não atende o pedido) |

Data: **guardar dia** (escolhido pelo dono) vs. manter só mês/ano com dois seletores (recomendado
pela IA por minimização; descartado pelo dono por causa dos parabéns).

Entrada do visitante: **porta curta** (escolhida) vs. espelhar os quatro blocos do site (duplicaria
texto e manutenção).

## 5. Parte 1 — componente `Seletor` (PR 1)

### 5.1 Onde mora e API

`components/Discipulei/Seletor/Seletor.tsx` (+ testes da lógica pura em `lib/discipulei/seletor.ts`).

```ts
type OpcaoSeletor = { valor: string; rotulo: string; grupo?: string; desativada?: boolean; detalhe?: string }

interface SeletorProps {
  rotulo: string               // título da folha e aria-label do gatilho
  valor: string | null
  opcoes: OpcaoSeletor[]
  onMudar: (valor: string) => void
  disposicao?: 'lista' | 'grade'   // grade: números (capítulo, dia, versículo)
  busca?: boolean                  // campo de busca no topo (livros, versões, listas > 12)
  marcador?: string                // texto quando valor === null ("Mês", "Livro")
  id?: string; name?: string       // name => <input type="hidden"> para formulários
  obrigatorio?: boolean
  erro?: string                    // id da mensagem de erro (aria-describedby / aria-invalid)
  desativado?: boolean
  className?: string               // largura do gatilho
}
```

### 5.2 Comportamento

- **Gatilho** (fechado): botão pílula/`rounded-lg` com `--surface`, borda `--line`, texto
  `--text`, chevron Lucide à direita (`end`), altura ≥ 44px, `aria-haspopup="listbox"`,
  `aria-expanded`. Estado de erro: borda `--text` + mensagem abaixo (sem vermelho novo; usar o
  padrão de erro já existente nos campos legais).
- **Computador (≥ 640px)**: `Popover` do Radix alinhado ao gatilho, `--panel`, raio 16px, sombra
  existente do app, altura máx. `min(60vh, 26rem)`, rolagem interna; abre já rolado na opção atual.
- **Celular (< 640px)**: `Dialog` do Radix como folha inferior: raio 24px no topo, alça, título
  (`rotulo`, Newsreader), botão fechar, altura máx. `85dvh`, respeita `env(safe-area-inset-bottom)`,
  fica acima da barra inferior (z acima de `Z_INDEX.NAV`). Fecha ao escolher, ao tocar fora e com
  "voltar"/Esc.
- **Lista**: itens de 48px, opção atual com marca (check) e `--surface`; `grupo` vira cabeçalho
  ("Antigo Testamento" / "Novo Testamento") — rótulo pequeno em `--text-3`, estilo "01 · …" opcional.
- **Grade**: botões redondos de 44px em grade responsiva (6–8 colunas no celular), atual invertido
  (CTA: `--cta-bg`/`--cta-fg`).
- **Busca**: `cmdk` filtra por rótulo sem acento/maiúscula ("genesis" acha "Gênesis"); vazio mostra
  "Nada encontrado".
- **Teclado/leitor de tela**: setas, Home/End, Enter/Espaço, digitação para pular (typeahead) na
  lista; setas nas quatro direções na grade; `role="listbox"`/`role="option"` + `aria-selected`;
  foco volta ao gatilho ao fechar.
- **Sem JS / formulários**: com `name`, renderiza `<input type="hidden">` com o valor.

### 5.3 Onde trocar

Componentes que o membro vê (lista do levantamento em 23/12):
`Biblia/LeitorBiblia.tsx` (livro: lista + busca + grupos; capítulo: grade), `Biblia/SeletorVersao.tsx`,
`Busca/BuscaBiblia.tsx`, `Caderno/{ArvoreColecoes,DialogoCompartilhar,Importar,ListaNotas}.tsx`,
`Discipulei/Batepapos/{Agenda,FormularioEvento}.tsx`, `Discipulei/Legal/CamposLegais.tsx`,
`Discipulei/Social/AvisoAceite.tsx`, `Objects/Communities/DiscussionList.tsx`,
`Objects/Modals/Communities/CreateDiscussionModal.tsx`, `Auth/{CompleteSignupFields,CustomSignupFields}.tsx`,
`Objects/Activities/Video/CaptionsSettings.tsx`, `communities/communities.tsx`, `courses/courses.tsx`.
Fica a cargo do construtor confirmar, arquivo a arquivo, se o `<select>` é mesmo visto por membro.

## 6. Parte 2 — data de nascimento completa e parabéns (PR 2)

### 6.1 Modelo de dados (decisão da IA, para o dono conferir)

- **Manter** `User.birth_month` (`AAAA-MM`) e **acrescentar** `User.birth_day` (`SmallInteger`,
  nulo). Migration nova com `upgrade` (add column) e `downgrade` (drop column).
- Motivo: toda a lógica atual (16+, 18+, Pessoas visíveis, publicação) continua valendo para quem
  só tem mês/ano; nenhum dado existente precisa ser convertido.
- `birth_day` só é aceito junto de um `birth_month` válido e precisa formar data real
  (31/04 e 29/02 em ano não bissexto são recusados); data no futuro é recusada.

### 6.2 Regras de idade

- Com dia: idade exata (16 anos completos no próprio dia do 16º aniversário; idem 18).
- Sem dia: regra atual (só no mês seguinte ao aniversário), sem mudança.
- Atualizar `consentimento.parse_birth_month/is_adult/meets_min_age`, a consulta de adultos
  (`consentimento.py` ~198) e `publicacao.py` ~269 para receber o dia quando houver.
- Espelho no front: `lib/discipulei/legal.ts` (`temIdadeMinima`, `validarCamposLegais`).

### 6.3 API

- `UserCreate`, `TermsAccept`, `ConsentAccept`: campo novo `birth_day: Optional[int]`.
- **Cadastro por e-mail e aceite de quem ainda não tem data**: dia, mês e ano obrigatórios.
  Mensagem nova: "Informe o dia, o mês e o ano de nascimento." (código de erro atual
  `BIRTH_MONTH_REQUIRED` mantido para não quebrar o front; o texto muda).
- **Quem já tem mês/ano**: endpoint novo `PUT /api/v1/legal/me/birth-day` `{birth_day}` — só o
  próprio usuário; valida contra o `birth_month` dele; não altera mês/ano.
- `LegalStatusRead` ganha `birth_day_known: bool` e `birthday: Optional[str]` (`"MM-DD"`, sem ano),
  devolvidos **só** na rota do próprio usuário. Nenhuma outra resposta (perfil, Pessoas, admin,
  moderação, MCP) expõe dia ou aniversário.
- Exclusão/anonimização (`admin.py` ~2462): zerar também `birth_day`.

### 6.4 Front

- `CamposLegais.tsx`: três `Seletor` lado a lado — **Dia** (grade 1–31; ao escolher mês/ano, dias
  inexistentes ficam desativados e um dia inválido é limpo), **Mês** (lista de 12 nomes no idioma),
  **Ano** (lista do ano atual − 16 até 1900, decrescente, com busca). Rótulo "Data de nascimento",
  ajuda "Para confirmar a idade mínima e te dar parabéns no seu dia. Só você vê." Remove o quadro
  `amber` atual do componente (cores P&B).
- Mesmo trio em `AvisoAceite.tsx`/`TelaAceite.tsx` quando a data é pedida.
- Fluxos `app/api/signup/route.ts`, `OpenSignup.tsx`, `InviteOnlySignUp.tsx`, `services/auth/auth.ts`,
  `services/legal/legal.ts`, `services/communities/social.ts`: enviam `birth_day`.

### 6.5 Pedido do dia para quem já tem conta

- Cartão discreto no topo de **Hoje** (`app/orgs/[orgslug]/(withmenu)/hoje/hoje.tsx`) quando
  `birth_day_known === false` e há `birth_month`: "Quer receber parabéns no seu aniversário?
  Informe o dia." + `Seletor` em grade (dias do mês já conhecido) + "Salvar" / "Agora não".
- "Agora não" esconde para sempre naquele aparelho (`localStorage`); salvar chama o endpoint 6.3.
- Nunca bloqueia nada.

### 6.6 Parabéns

- No dia (`birthday` = data local do aparelho, `MM-DD`), cartão no topo de **Hoje**, só para a
  pessoa: título em Newsreader com a palavra-chave em itálico ("Feliz *aniversário*, {primeiro
  nome}") e uma linha curta; botão fechar (esconde até o ano seguinte, `localStorage` com o ano).
- Nascido em 29/02: em ano não bissexto, o cartão aparece em 28/02.
- Texto final do cartão (e se leva versículo): rascunho da IA, aprovação do dono [DONO].

### 6.7 Textos legais [DONO]

- `content/legal/privacidade.md`: trocar o item "Mês e ano de nascimento… Não pedimos o dia." por
  "Data de nascimento: para confirmar a idade mínima e para te dar parabéns no seu dia. Só você vê."
  e ajustar a linha 58; `termos.md:14` idem. Rascunho em PR; texto final do dono.
- Versões: ver pergunta 9.1.

## 7. Parte 3 — entrada do visitante (PR 3)

### 7.1 Estrutura (de cima para baixo)

1. **Abertura**: foto P&B do site (`discipulei-site/assets/img/hero-discipulado-pb.jpg` e
   `-mobile-pb.jpg`, copiadas para `apps/web/public/discipulei/`), com véu `--page` para contraste
   AA; rótulo pequeno, título Newsreader com palavra-chave em itálico, uma frase, botões
   **Entrar** (CTA invertido) e **Criar conta** (contorno), pílulas, ≥ 44px.
2. **Áreas da comunidade** (vitrine atual, `obterVitrine`): cartões 16px; fotos de capa em
   **preto e branco** (`grayscale`); área sem foto usa `CapaArea` **sem cor** (neutra com ícone) —
   só nesta página.
3. **Trilha do Discipulado**: bloco curto (título, uma frase, link "Conhecer a Trilha →" para o
   site `https://discipulei.com.br/`).
4. Rodapé atual (termos, privacidade).

### 7.2 O que sai

- Para quem não tem sessão, `app/orgs/[orgslug]/(withmenu)/page.tsx` deixa de renderizar
  `HomeClient` (e com ele `LandingCustom`/`LandingClassic` e a lista de cursos). O bloco final
  "Pronto para participar?" (`entrada-convite`) sai também (os botões já estão no topo).
- Nada é apagado do banco; a landing personalizada só deixa de ser usada aqui. Usuário logado não
  muda (o proxy já leva para `/hoje`).

### 7.3 Texto

Rascunho (o construtor põe em `entrada.*`, nos 4 idiomas; o dono aprova):
- Rótulo: "Comunidade cristã"
- Título: "Ler a Bíblia de *perto*, junto com outros discípulos."
- Frase: "As conversas da comunidade são para quem tem conta. Entre ou crie a sua — é de graça."
- Trilha: "Trilha do Discipulado" / "Estudos no seu ritmo para começar a caminhar com Jesus."

## 8. O que fica para o construtor

- Estrutura interna do `Seletor` (quantos arquivos, hooks), desde que a API 5.1 e o comportamento
  5.2 valham.
- Ordem dos commits dentro de cada PR; testes (`node --test` para lógica pura do front; `pytest`
  para regras de idade, validação de data, endpoint e o não-vazamento de `birth_day`).
- Medidas finas (espaçamentos, colunas da grade) dentro dos tokens.
- Verificação visual: página de teste em `app/examples/<x>/page.tsx` (fora do proxy) + capturas
  celular 390px e computador 1280px, tema escuro e claro; apagar a página de teste antes do commit.

## 9. Perguntas em aberto

### 9.1 Versão da política [DONO]
Mudar o texto de privacidade/termos com finalidade nova (parabéns) pede informar os usuários.
O mecanismo atual é subir `PRIVACY_VERSION`/`TERMS_VERSION` (`services/legal/versoes.py`), o que faz
**todo mundo** ver a tela de aceite de novo.
Resposta do dono (23/12): **subir as duas versões juntas** (`TERMS_VERSION` e `PRIVACY_VERSION` → 2),
uma tela de aceite só, no mesmo deploy da Parte 2. O PR 2 só vai para produção depois que o dono
aprovar o texto final dos dois documentos.

## 10. Decisões da IA após a revisão do construtor (o dono pode mudar)

- **Dia informado depois (6.5)**: o endpoint aceita gravar e **corrigir** o dia (não apagar). A regra
  exata só antecipa a idade em relação à regra do mês (no máximo um mês), nunca bloqueia quem já
  passou; aceito como está.
- **Caminhos de cadastro (6.3)**: todo caminho que hoje pede `birth_month` (e-mail, convite,
  `CompleteSignupFields`, `CustomSignupFields`, telas de aceite) passa a pedir dia, mês e ano. Quem
  não tem data nenhuma e aceita agora preenche os três.
- **Relógio (6.6)**: a comparação com `MM-DD` roda num componente cliente, com a data local do
  aparelho. "Fechar" vale por aparelho; reaparecer em outro aparelho é aceitável.
- **Vazamento (6.3)**: `birth_month` vive só na tabela `User` (fora de `UserBase`), então `UserRead`,
  `UserReadPublic`, `UserReadAuthor` e `PublicUser` não o serializam; `birth_day` vai no mesmo lugar.
  O construtor confere admin, MCP e exportação com teste de não-vazamento.
- **`HomeClient`/`LandingCustom` (7.2)**: também são usados em `app/home` e `(hub)/organizations`;
  a mudança é só no ramo sem sessão de `app/orgs/[orgslug]/(withmenu)/page.tsx`, nada é removido.
- **Fotos (7.1)**: origem no repositório do site, na máquina do dono
  (`…/04. Discipulei/discipulei-site/assets/img/hero-discipulado-pb.jpg` e `-mobile-pb.jpg`);
  copiar para `apps/web/public/discipulei/` (pasta nova).

## 11. Parte 4 — leitura imersiva (PR 4, aprovado pelo dono em 23/12)

**Pedido:** na Bíblia, a barra de seleção (3 linhas, ~150px) e as barras fixas (topo 56px, abas 64px) cobrem ~1/3 da tela e nunca somem. O dono quer que se retraiam com a rolagem, como em apps de leitura, **na Bíblia, nos posts e nas notas do Caderno** [DONO, 23/12].

**Design aprovado:**
1. `useLeituraImersiva(rolagem?)`: cada tela liga; marca o app com `data-interface-oculta`; topo e abas deslizam para fora no celular/tablet (< 1024px). Esconde ao rolar > ~24px para baixo depois dos primeiros 80px; mostra ao rolar ~12px para cima, perto do topo ou a ≤ 48px do fim. `prefers-reduced-motion`: sem animação. Não esconde com menu, Seletor (`[data-seletor-conteudo]`) ou modal aberto, nem com foco do teclado numa das barras. Computador: nada muda.
2. Com as abas ocultas, `--altura-barra-inferior` vale 0 e o que é fixo embaixo desce junto.
3. Barra de seleção da Bíblia em uma linha (referência · Destacar → cores · copiar · compartilhar · anotar · "⋯" com favoritar/comparar/original · ✕); rolando para baixo vira pílula "João 3:16-17 · 2"; toque reabre.
4. Bíblia: capítulo anterior/próximo em botões redondos flutuantes (‹ ›) nos cantos de baixo, que somem junto.
5. Telas: Bíblia (janela), post na comunidade (`community/[communityuuid]/discussion/[discussionuuid]`, janela), nota e TCD do Caderno (`#caderno-rolagem`). O link público `/p/` só se renderizar dentro do shell com barras.

**Descartadas:** cada tela esconder as próprias barras (lógica triplicada); esconder por toque no texto (o toque já seleciona versículo e escreve na nota).
