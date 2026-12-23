# Passagem do dia — design

Data: 23/12/2026. Origem: proposta 1 da análise de referência de UI de app de Bíblia
(vault, `Produto e Tecnologia/2026-12-23 - Referência de UI do app de Bíblia (YouVersion).md`).
Inspiração, não cópia: nada de visual, texto ou ícone do app de referência.

## 1. Intenção

Dar a cada pessoa da igreja um ponto de partida diário com a Bíblia, e fazer a igreja
inteira conversar sobre o mesmo texto no mesmo dia. Hoje a tela Hoje mostra o que a
pessoa já estava fazendo ("Continue lendo", rascunho, bate-papo), mas não oferece um
começo comum.

Regra do dono: **cada passagem tem sentido completo em si mesma**. É um trecho com
começo e fim (um episódio, uma parábola, um salmo curto), não um versículo solto.

## 2. Decisões do dono (23/12)

- **Lista fixa**, não escolha diária de um líder. Um trecho por dia, em ordem,
  percorrendo um livro por vez.
- **Um espaço só para a igreja toda**, onde a conversa acontece. Não há um espaço por grupo.
- **Construção:** a lista fica num arquivo do sistema, revisado e aprovado uma vez, e um
  post é criado por dia nesse espaço.

## 3. Objetivos, não objetivos e antiobjetivos

**Objetivos**
- Cartão "Passagem de hoje" na tela Hoje, com:
  - o trecho, na versão da Bíblia da própria pessoa;
  - uma pergunta de discipulado;
  - "Anotar" e "Conversar".
- Um post por dia no espaço "Passagem do dia", publicado sozinho logo depois da meia-noite (00:01).
- "N pessoas da igreja responderam", contando pessoas e não reações.

**Não objetivos** (agora)
- Líder trocar a passagem de um dia (fase C, depois).
- Editor da lista no painel do admin.
- Planos de leitura com progresso por pessoa (proposta 7).
- Áudio, imagem de fundo e compartilhar como imagem.
- Notificação push da passagem: a régua de avisos (nudges) não muda nesta entrega.

**Antiobjetivos** (seria um fracasso, mesmo funcionando)
- Sequência, medalha, contador de dias seguidos ou culpa por ter perdido um dia.
- Curtidas ou números grandes no cartão.
- Versículo solto cortado do contexto.
- Texto licenciado copiado para dentro do post.
- A IA decidir o conteúdo ministerial: a lista e as perguntas são proposta e o dono aprova.

## 4. Restrições

- Sem dependência nova. Schema só por migration Alembic.
- Repositório público: nada de nome de pessoa, IP, IDs ou links de grupos. Sessão de IA não
  toca dado real nem produção.
- i18n do texto de interface em pt/en/es/ar, com RTL usando `ms/me/start/end`.
- Cores só pelos tokens e classes de `estilos.ts` (`SERIF`, `FOCO`, `BOTAO_*`). Alvo de
  toque ≥ 44px; raio de 16px no cartão.
- Versões licenciadas têm limite diário de chamadas (`services/biblia/youversion.py`,
  `apibible.py`). O texto do cartão vem pelo mesmo caminho do leitor, e o post não guarda
  texto bíblico.
- Desligado por padrão: a variável de ambiente `DISCIPULEI_PASSAGEM_DIA=1` liga o
  agendador, como `DISCIPULEI_POSTS_PROGRAMADOS`. Sem configuração na org, nada é publicado.

## 5. Abordagens consideradas

1. **365 posts programados criados de uma vez** (`ScheduledPost`). É o menor trabalho, mas o
   texto fica preso numa versão, a revisão em bloco é ruim e mudar a lista significa editar
   centenas de linhas.
2. **Lista num arquivo + post criado no dia** — **escolhida pelo dono**. A lista é revisável
   num lugar só e o texto respeita a versão de cada pessoa. Custa um endpoint, uma tarefa
   diária e um deploy por mudança na lista.
3. **Lista editável no painel do admin.** É a mais flexível e a mais cara. Fica para a fase C.

## 6. Como funciona

### 6.1 A lista (arquivo)

- `apps/api/src/services/passagem/lista.json`, versionado, com uma entrada por dia, em ordem:
  ```json
  { "versao": 1, "inicio": "AAAA-MM-DD", "itens": [
    { "ref": "MRK.1.1-8", "pergunta": "…" } ] }
  ```
- `ref` usa o formato de código de referência que o web já usa (`codigoReferencia` /
  `lerCodigoReferencia` em `lib/biblia/referencias.ts`, que aceita só `LIVRO.cap[.v[-v]]`),
  em intervalo contínuo **dentro de um capítulo**. Episódios que cruzam a virada de capítulo
  (por exemplo, Marcos 8:34–9:1) são ajustados na revisão da lista. A API valida cada `ref` ao
  carregar a lista: livro conhecido, capítulo e versículos dentro dos limites
  (`services/biblia/tabela_livros.py`). Uma lista inválida não publica nada e registra um
  erro em log. A validação da API é estrita, porque o leitor descarta versículos inválidos sem avisar.
- A pergunta é em pt. A igreja é de língua portuguesa e o post é um só. Quem usa a
  interface em outro idioma vê a pergunta em pt.
- **`inicio`:** o dono define a data de início quando aprovar a lista, para nenhuma passagem
  ser pulada se a feature ligar depois da data escrita no arquivo.
- **Índice do dia:** `dia_n = (hoje_brasilia − inicio).days`. Se `dia_n < 0` ou
  `dia_n ≥ len(itens)`, não há passagem: nada é publicado e o cartão não aparece. Repetir a
  lista ou continuar com outra é decisão [DONO].
- **Primeiro conteúdo:** o Evangelho de Marcos inteiro, em trechos completos (cerca de 3
  meses). Divisão e perguntas são rascunho da IA, marcado `PROPOSTA — o dono revisa e
  decide`. A feature só é ligada em produção depois do ok do dono no arquivo.

### 6.2 Configuração por org

Colunas novas em `CommunityOrgSettings` (`db/communities/membros.py`), por migration:

- `passagem_community_id` (int, nulo): o espaço "Passagem do dia". O admin cria o espaço
  pela tela normal de espaços e o escolhe aqui.
- `passagem_author_id` (int, nulo): quem assina o post. É um usuário admin da org, de
  preferência uma conta da própria igreja (decisão [DONO] sobre qual conta).

Sem as duas colunas preenchidas, a org fica sem a feature. A tela de configuração da
comunidade (onde já ficam os grupos de homens, mulheres e autores) ganha os dois campos.

### 6.3 O post do dia

- Uma tabela nova, `daily_passage_post`, com `org_id`, `dia` (date, Brasília), `ref`,
  `discussion_id` e `created_at`, e única por `(org_id, dia)`. Ela garante um post por dia
  mesmo com várias réplicas, como o ledger dos nudges.
- **Agendador:** um laço `asyncio` dentro da API, no molde de `programados_scheduler.py`.
  A cada tique (por exemplo, 5 min), para cada org configurada:
  - se já passou das **00:01 de Brasília** (decisão do dono, 23/12), há item para hoje e ainda não há linha em
    `daily_passage_post`, publica;
  - não recupera dias passados: se a API ficou fora, aquele dia fica sem post.
- **Publicação:** `_publicar` em `services/communities/publicador.py` recebe um
  `ScheduledPost` e não serve direto. A tarefa diária repete as mesmas checagens dele
  (aceite legal do autor, autor membro da org, limpeza de cache da sessão, `request_de_sistema`)
  e chama `create_discussion` no espaço e com o autor configurados. Assim a moderação, os
  rótulos, a visibilidade e o cache seguem iguais aos de um post normal. O ideal é extrair
  essas checagens para uma função comum, usada pelos dois.
  - Se o autor não aceitou os termos atuais, o post não sai. A tarefa registra um log claro
    disso, e a nota de configuração avisa que a conta autora precisa estar com o aceite em dia.
- **Conteúdo do post:**
  - título: a referência formatada em pt (por exemplo, "Marcos 1:1–8");
  - corpo: a pergunta e um link "Ler a passagem", que abre o leitor na referência.
  - O corpo não traz texto bíblico. As referências no texto já viram popover
    (`ReferenciasNoTexto`).
- Mudança no arquivo nunca altera um post já publicado. A linha em `daily_passage_post`
  guarda a `ref` publicada.

### 6.4 API para o cartão

`GET /api/v1/passagem/hoje` (membro logado da org):

- Resposta: `{ ref, pergunta, discussion_uuid, respostas }` ou `204` sem passagem.
  `respostas` é o número de autores distintos de comentários no post, excluindo o autor do
  post.
- Só devolve a passagem depois de o post do dia existir. Antes das 00:01, ou se a
  publicação falhou, o cartão não aparece. A fonte de verdade é `daily_passage_post`, não o
  arquivo.
- Cache curto (por exemplo, 60 s) por org, porque é o mesmo para todos.

### 6.5 O cartão na tela Hoje

```
Passagem de hoje · Marcos 1:1–8
[texto em serifa, até ~6 linhas, com esmaecimento; "Continuar no leitor ›"]
Pergunta de discipulado em destaque discreto
[Anotar]  [Conversar]        3 pessoas da igreja responderam
```

- **Posição:** logo abaixo do cabeçalho e dos cartões pessoais do topo (parabéns e pedido
  do dia, da branch `data-nascimento-completa`), antes de "Continue lendo". Para pessoa
  nova (`pessoaNova`), fica acima dos dois começos.
- **Texto:** pelo mesmo caminho do `PopoverVersiculo.tsx` (`getVersesComRecuo`, mais
  `useAcessoBiblia` / `useFums` e o crédito da versão), na versão que a pessoa usa no leitor.
  `versiculosDaReferencia` (`lib/biblia/dados.ts`) só lê os arquivos estáticos das versões
  abertas e não serve para versões licenciadas como a NVI, que é a padrão em pt. Se a versão licenciada falhar (limite ou rede), cai para a versão
  aberta padrão, com o nome da versão visível. Se tudo falhar, o cartão mostra só a
  referência, a pergunta e "Ler a passagem".
- **Trecho longo:** mostra até cerca de 6 linhas com esmaecimento e o link "Continuar no
  leitor", que abre `/biblia?ref=…`. Trecho curto aparece inteiro.
- **Anotar:** abre `/caderno/tcd/<hoje>` (o Tempo com Deus do dia, que abre ou cria) com
  a passagem já citada no início, se o TCD estiver vazio. Se o TCD já tiver conteúdo, só
  abre, sem inserir de novo. Como passar a citação é escolha do builder: parâmetro de URL
  lido pelo editor, ou o mesmo mecanismo de `citarNoEditor`.
- **Conversar:** abre o post do dia no espaço, com o foco no campo de comentário.
- **Linha de respostas:** com `respostas ≥ 1`, "N pessoas da igreja responderam" (singular
  e plural corretos). Com 0, "Seja a primeira pessoa a responder". Nada de avatar nem de
  nome.
- **Carregando:** reservar a altura do cartão para não empurrar a página, a mesma lição da
  linha do WhatsApp. Com `204`, nada aparece.
- Sem botão de fechar: o cartão é o começo do dia, e ignorar é só rolar.

### 6.6 Textos de interface (i18n)

Chaves `passagem.*` em pt/en/es/ar:

- título "Passagem de hoje";
- "Continuar no leitor", "Ler a passagem", "Anotar", "Conversar";
- respostas no singular e no plural, e "Seja a primeira pessoa a responder";
- o aviso de queda de versão.

## 7. O que fica para o builder

- O tique do agendador, desde que publique em até cerca de 10 min depois das 00:01.
- Como o editor recebe a citação inicial do TCD.
- Onde exatamente ficam os dois campos na tela de configuração da comunidade.
- A forma do erro de lista inválida no log.
- A divisão de Marcos em trechos e o rascunho das perguntas, que entram como proposta.

## 8. Riscos e cuidados

- **Migration:** a cadeia Alembic tem outras duas branches abertas, cada uma acrescentando
  uma revisão depois de `c3e5a7b9d1f2`. Quem mergear por último reaponta o `down_revision`;
  `test_single_alembic_head` pega cabeça dupla.
- **Fuso:** o "dia" é sempre o de Brasília (`America/Sao_Paulo`), no servidor e no cartão.
- **A tela Hoje está mudando** em outras branches (linha do WhatsApp, cartões de
  aniversário) e há um redesenho minimalista pendente. O cartão deve entrar como componente
  próprio (`components/Discipulei/Passagem/CartaoPassagem.tsx`), para o merge ser simples.
- **Deploy:** com migration, o dono faz o backup do banco antes. A feature só liga depois
  do ok do dono na lista.
