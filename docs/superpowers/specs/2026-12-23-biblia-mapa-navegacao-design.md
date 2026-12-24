# Bíblia com o mapa da YouVersion — Onda 1: navegação (design)

> Aprovado pelo dono em 23/12/2026 (livro e capítulo na pílula de baixo no celular).

## 1. Intenção

O dono quer que a Bíblia do Discipulei **funcione** o mais parecido possível com a da YouVersion,
o app de Bíblia mais usado do mundo: as pessoas já conhecem aquele jeito de usar e não precisam
aprender nada novo [DONO, 23/12].

Decisão do dono (23/12): **mesmo mapa, visual próprio**. Copiar *onde* cada coisa fica, *a ordem*
das ações e *os gestos*; manter o visual do Discipulei (preto e branco, Newsreader, ícones `lucide`,
textos próprios).

Decisão do dono (23/12): fazer **em ondas**, um PR por onda, testado no celular antes da próxima.
Esta é a Onda 1, **navegação**.

## 2. Objetivos, não-objetivos e antiobjetivos

**Objetivos (Onda 1)**
- Quem já usou a YouVersion abre o leitor do Discipulei e sabe, sem pensar, onde trocar livro,
  capítulo e versão, onde buscar e como ir ao próximo capítulo.
- Trocar de capítulo no mesmo livro em 2 toques (abrir o seletor → número); ir a outro livro em 3
  (abrir → livro → número).

**Não-objetivos (ficam para depois)**
- Onda 2: painel do versículo em dois níveis (no lugar da `BarraVersiculos` de uma linha).
- Onda 3: menu "Aa" (tamanho do texto, espaçamento, tema) e busca com recentes antes de digitar.
- Áudio: não existe no Discipulei e depende de áudio licenciado [DONO].
- Computador: o computador ganha a mesma barra do leitor (seção 4.1), mas a barra lateral do app
  continua; não há pílula de capítulo nem modo imersivo no computador (como hoje).

**Antiobjetivos (falha mesmo funcionando)**
- Parecer uma cópia: nenhum ícone, cor, ilustração ou texto da YouVersion. Nada de vermelho para as
  falas de Jesus, nada de "dias seguidos".
- Perder o que só o Discipulei tem: original/interlinear, comparar versões, "Meus destaques" e
  anotar no Tempo com Deus continuam a um ou dois toques.
- Esconder o texto: a barra nova não pode ocupar mais altura do que o cabeçalho de hoje no celular.

## 3. Como é hoje (origem: `origin/discipulei` b5cd0b1)

- `components/Biblia/LeitorBiblia.tsx` (858 linhas). No topo do conteúdo, **sem fixar**: título
  "João 3", campo "Buscar na Bíblia" (`Busca/CampoBuscaBiblia.tsx`), uma fileira com 4 `Seletor`
  (livro, capítulo, versão, comparar com), botão "Mostrar original", botão "Meus destaques",
  "Ler em outra tradução ▾" (`OutrasTraducoes.tsx`) e linhas de dica.
- Livro e capítulo são **dois** `Seletor` separados (`Discipulei/Seletor/Seletor.tsx`: folha no
  celular < 640px, popover acima). Escolher um livro leva direto ao capítulo 1.
- Embaixo, no celular: dois botões redondos flutuantes ‹ › (`LeitorBiblia.tsx:~815`), acima das abas
  do app (`Navegacao/BarrasCelular.tsx`, `BarraInferior`). Somem com versículo selecionado e no modo
  imersivo (`Navegacao/LeituraImersiva.tsx`).
- No fim do texto: botões "‹ Jo 2" / "Jo 4 ›".
- Barra de cima do app (`BarraSuperior`): logo, busca global, avatar. Não mostra livro nem versão.
- Lembra só o último capítulo e a versão (`localStorage`). Não há recentes.

## 4. Como fica (o mapa)

Esboço no celular:

```
┌──────────────────────────────┐
│ NVI ▾                 🔍  ⋯ │  barra do leitor (fixa; some ao rolar)
├──────────────────────────────┤
│ João                         │  nome do livro
│ 3                            │  número grande do capítulo
│ ¹Havia um fariseu chamado... │
│                              │
│        ‹   João 3   ›        │  pílula: livro e capítulo
│ Início Bíblia ✎ Caderno Com. │  abas do app
└──────────────────────────────┘
```

### 4.1 Barra do leitor (topo)
- **Celular:** da esquerda para a direita, **versão ▾** ("NVI ▾"), **busca** (lupa), **⋯** e, só
  para visitante, **Entrar** (9.1). Livro e capítulo **não** ficam aqui: ficam na pílula de baixo
  (4.6), como na YouVersion [DONO, 23/12, após a análise do app].
- **Computador** (sem pílula): **livro e capítulo ▾** ("João 3 ▾") à esquerda, depois versão, busca,
  ⋯ e Entrar.
- No celular, na tela da Bíblia, ela **ocupa o lugar** da `BarraSuperior` do app (logo, busca global
  e avatar saem só nesta tela, como a aba Bíblia da YouVersion). Nas outras telas nada muda.
- É fixa no topo e entra no modo imersivo como a barra de cima atual (some ao rolar para baixo, volta
  ao rolar para cima).
- No computador, a mesma barra fica fixa no topo da coluna do texto; a barra lateral do app
  continua.
- Pílulas: o texto do gatilho em `SERIF`, chevron pequeno; alvos ≥ 44px.
- Com "comparar" ligado, o gatilho de versão mostra as duas siglas ("NVI · ARA ▾").

### 4.2 Seletor de livro e capítulo (um só)
- Tocar em "João 3 ▾" abre uma folha alta no celular (popover grande no computador) com:
  1. **Recentes**: até 5 capítulos lidos por último neste aparelho (`localStorage`), em pílulas no
     topo.
  2. Busca de livro (a mesma do `Seletor`).
  3. Lista de livros por Antigo/Novo Testamento, **já rolada até o livro atual**, que aparece
     marcado.
- Ao abrir, o **livro atual já vem com a grade aberta**, e a lista rola até o nome dele (o topo da
  grade fica visível; em Salmos a grade é longa e continua abaixo) [decisão da IA].
- Tocar num livro **abre a grade de capítulos dele ali mesmo** (acordeão: a grade aparece embaixo do
  livro, empurrando a lista). Tocar num número fecha a folha e abre o capítulo. Tocar no livro aberto
  de novo fecha a grade.
- Movimento: abrir a grade ≈ 250 ms com desaceleração; nada se move com
  `prefers-reduced-motion`.
- Esc, toque fora e "fechar" fecham sem mudar nada (como o `Seletor`).

### 4.3 Seletor de versão
- O mesmo `SeletorVersao` de hoje, aberto pelo gatilho "NVI ▾" da barra (lista por idioma,
  licenciadas por último, busca > 12 itens). Sem mudança de conteúdo nesta onda.

### 4.4 Busca
- A lupa abre a busca bíblica que já existe: digitar referência ("Jo 3:16") vai à passagem; palavras
  vão para `/biblia/buscar`. Na Onda 1, a lupa abre o mesmo `CampoBuscaBiblia` (em folha ou no lugar
  da barra); os recentes ficam para a Onda 3.

### 4.5 Menu ⋯
Leva o que hoje fica solto no cabeçalho, nesta ordem:
1. **Comparar com…** (abre o `SeletorVersao` de comparação; "Não comparar" desliga).
2. **Mostrar original** (liga/desliga, como hoje; com marca de ligado).
3. **Meus destaques** (abre `MeusDestaques`; só com sessão).
4. **Ler em outra tradução** (o conteúdo de `OutrasTraducoes`).
- Folha no celular, popover no computador, com os mesmos estilos do `Seletor`.

### 4.6 Pílula de capítulo (embaixo, celular)
- No lugar dos dois botões redondos: uma pílula `‹  João 3  ›` centralizada logo acima das abas.
  No celular ela é **o caminho para livro e capítulo** [DONO, 23/12].
- ‹ e › vão ao capítulo anterior/seguinte (atravessando livros, como hoje); tocar no nome abre o
  seletor da 4.2.
- Some quando há versículo selecionado (a barra de seleção ocupa o lugar) e no modo imersivo, como os
  botões de hoje.
- Primeiro capítulo de Gênesis: ‹ desativado; último de Apocalipse: › desativado.

### 4.7 Texto
- **Nome do livro** pequeno (`SERIF`, `--text-2`) e, abaixo, o **número grande do capítulo**
  (`SERIF`, grande, `--text-3`) no começo do texto, no lugar do título "João 3" do cabeçalho.
- O resto do texto (versículos, subtítulos, original) não muda nesta onda.
- Os botões "‹ Jo 2 / Jo 4 ›" do fim do texto continuam (úteis no computador e no fim da leitura).

### 4.8 O que sai do cabeçalho
- Título H1 visível (vira o número grande; o H1 continua para leitores de tela, visualmente oculto).
- A fileira de 4 seletores, o campo de busca, "Mostrar original", "Meus destaques" e "Ler em outra
  tradução" (todos foram para a barra ou o ⋯).
- As linhas de dica continuam abaixo da barra, como hoje.

## 5. Abordagens consideradas

1. **Em ondas (escolhida pelo dono)**: navegação → versículo → acabamento; PRs pequenos, teste no
   celular entre um e outro.
2. Tudo de uma vez: entrega mais cedo, mas PR grande e qualquer ajuste segura o pacote.
3. Protótipo clicável antes: menos retrabalho, meio passo a mais. Não escolhido; a verificação visual
   do PR faz esse papel.

## 6. Restrições

- Nenhuma dependência nova (Radix Popover/Dialog e `lucide` já instalados).
- Cores só por tokens de `styles/discipulei-dark.css` e classes de `Navegacao/estilos.ts`
  (`FOCO`, `BOTAO_ICONE`, `SERIF` …); nada de dourado/gradiente. Tema escuro e claro.
- i18n: toda chave nova em `locales/{pt,en,es,ar}.json`; `ar` é RTL (‹ › e a pílula espelham; usar
  `ms/me/ps/pe/start/end`).
- Alvos de toque ≥ 44px; raio pílula nos gatilhos.
- A URL continua a mesma (`?ref=JHN.3&v=…&c=…`); links antigos funcionam.
- Convidado (sem sessão) vê a mesma barra; "Meus destaques" some do ⋯. Onde fica o "Entrar" do
  convidado: ver 9.1.
- Quem tem sessão chega ao avatar (conta, idioma, sair) pelas outras abas; na tela da Bíblia ele sai
  junto com a `BarraSuperior` [decisão da IA].
- Acessibilidade: gatilhos com nome acessível ("Livro e capítulo: João 3", "Versão: NVI"); foco volta
  ao gatilho ao fechar; Esc fecha só a folha de cima.
- Nada visual, textual ou icônico copiado da YouVersion; as medições de tempo do emulador são só
  referência de ritmo.

## 7. O que fica para o construtor

- Se a barra do leitor é um componente novo em `components/Biblia/` ou uma variante da
  `BarraSuperior`; como a `BarraSuperior` sabe que deve ceder o lugar na tela da Bíblia.
- Se o seletor de livro→capítulo é um componente novo ou um modo do `Seletor`; o acordeão pode
  reaproveitar a grade do `Seletor`.
- Como quebrar `LeitorBiblia.tsx` (858 linhas) para tirar o cabeçalho dele.
- Testes: `node --test` para a lógica pura (recentes: inserir no topo, sem repetidos, máximo 5;
  capítulo anterior/seguinte nos extremos); captura 390×844 e 1280×800, escuro e claro, e `ar`.

## 8. Decisões da IA após a revisão do construtor (o dono pode mudar)

- O livro atual abre com a grade expandida (4.2), para trocar de capítulo no mesmo livro em 2 toques.
- "Celular" é < 1024px, como o resto do shell (`LeituraImersiva`, abas).
- O avatar de quem tem sessão não aparece na tela da Bíblia no celular; continua nas outras telas.

## 9. Perguntas em aberto

### 9.1 "Entrar" do convidado [DONO]
Hoje o botão "Entrar" do visitante fica só na `BarraSuperior`, que sai da tela da Bíblia no celular.
Quem chega por um link compartilhado precisa de um caminho para entrar ou criar conta.

Resposta do dono (23/12): **"Entrar" na própria barra do leitor, só para visitantes**, à direita
do ⋯ (pílula de contorno, ≥ 44px; leva à tela de entrar, que já oferece criar conta). Quem tem sessão
não vê o botão.

