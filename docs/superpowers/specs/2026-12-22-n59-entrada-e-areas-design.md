# N59 — Entrada para visitantes, áreas organizadas e acesso só com login

**Data:** 22/12/2026 · **Decisão:** N59 (vault, Decisões), aprovada pelo dono em 22/12/2026 · **Branch:** `n59-entrada-areas` (de `discipulei` 0ea90e9b)

## 1. Intenção

Hoje um visitante sem login lista os espaços marcados como públicos e lê os posts deles por inteiro. O dono quer o contrário: a comunidade é para quem tem conta. O visitante vê uma página de entrada que explica o Discipulei e mostra as áreas com capa e frase. Os posts chegam a quem não tem conta só pelo link que alguém compartilhou: leitura parcial por padrão, e o post completo só quando o autor escolher.

O motivo é crescer a comunidade. A pessoa chega pelo link de alguém conhecido, lê o começo e cria a conta para terminar. O conteúdo de alcance (testemunho, estudo, convite para Encontro) pode ser liberado inteiro pelo autor, porque rende mais sendo lido e repassado.

A organização das áreas (seção, ordem, frase, ícone, cor e capa) serve ao site agora e à Rede e ao app Android depois. No app, a área vira um filtro do feed. Por isso esses campos entram já no contrato da API.

## 2. Objetivos

- **O visitante não lê a comunidade.** Sem login, nenhum caminho da API devolve lista de posts, post, comentário ou resultado de busca da comunidade. Isso vale para lista, detalhe, busca, imagem de prévia e sitemap.
- **Página de entrada** em `/` para quem não tem sessão: o que é o Discipulei, as áreas abertas a todo membro com capa e frase, e os botões "Entrar" e "Criar conta".
- **Link compartilhado** (`/p/<post>`, N44) continua com leitura parcial: título, autor, ~280 caracteres e o convite.
- **Leitura completa opcional.** O autor adulto liga "Liberar leitura completa para quem não tem conta" num post compartilhável. O link passa a mostrar o post inteiro, só leitura, sem comentários, com o convite no fim.
- **Áreas organizadas.** Cada área ganha seção, ordem, frase, ícone e cor, editáveis no painel. A lista da comunidade e a página de entrada seguem essa ordem.
- **Capa padrão** em um único molde, desenhada no próprio navegador a partir do nome, da cor e do ícone. Proporção 16:9 com o centro quadrado livre para o app. O admin ainda pode enviar uma imagem própria, que tem prioridade.

## 3. Fora do escopo

- A Rede e o feed do app: abas, "Explorar", mensagens.
- A decisão "Início × Hoje" e a regra N37 de não criar aba nova no celular.
- O resumo escrito pelo autor (N57). A prévia continua usando o começo do texto. Quando a N57 existir, a prévia passa a usar o resumo.
- Indexação em buscadores do post liberado. `/p/` continua `noindex` (ver §6.6).
- Cadastrar a ordem, as frases, os ícones e as cores reais das áreas. Isso é dado de produção: o dono preenche no painel (§9).

## 4. Anti-objetivos

Qualquer um destes torna a entrega um fracasso, mesmo que o resto funcione:

- **Vazar conteúdo para o visitante.** Por exemplo pela busca, pela imagem de prévia (OG), pelo sitemap, pela prévia de Bíblia/passagens ou por contadores de comentários.
- **Abrir por inteiro um post de menor de idade**, uma nota do Caderno, um post de desafio, de Homens/Mulheres ou de Pedidos de oração.
- **Quebrar o que precisa continuar aberto:** login, cadastro, os dados da org usados nessas telas, cursos públicos, a casca do app (Capacitor) carregando `/hoje`, e o MCP e os tokens de API.

## 5. Abordagens consideradas

1. **Fechar na autorização (escolhida).** Mudar a regra de leitura do visitante para o tipo "comunidade" no RBAC, tanto na regra em Python quanto na cláusula SQL gêmea, e nos dois caminhos que não passam por ela. Fecha tudo de uma vez, inclusive caminhos esquecidos que usam o RBAC.
2. **Fechar nas telas** (redirecionar o visitante no Next). Rejeitada: a API continuaria servindo o conteúdo a quem chamasse direto.
3. **Desmarcar `public` em todas as áreas.** Rejeitada: `public` também significa "aberta a todo membro" e "pode ser compartilhada" (N44). Mudar o sentido quebraria o link compartilhado e as etiquetas de público.

## 6. Desenho

### 6.1 Acesso do visitante (API)

- **Regra em Python.** `_check_anonymous_read_access` (`apps/api/src/security/rbac/resource_access.py`) nega a leitura de recurso do tipo comunidade a visitante, qualquer que seja `public`. Cursos e outros tipos não mudam.
- **Cláusula SQL gêmea.** `readable_communities_clause` / `community_read_clause_for_user` devolvem "nenhuma" para `user_id == 0`, mantidas em sincronia com a regra em Python, como o próprio arquivo exige. O caminho de token de API (`APITokenUser`) não muda.
- **Lista de áreas.** `get_communities_by_org`, no ramo de visitante, devolve lista vazia.
- **Direitos.** `get_community_user_rights` devolve `read=False` ao visitante.
- **Busca.** `search_across_org` não devolve comunidades nem posts ao visitante. A busca de passagens já herda a cláusula.
- **Sem mudança:**
  - o endpoint público `GET /compartilhado/{uuid}` (não usa RBAC);
  - `GET /orgs/slug/...`;
  - login e cadastro;
  - cursos.

### 6.2 Vitrine da página de entrada

Endpoint novo, sem login: `GET /communities/org/{org_id}/vitrine`.

- **O que devolve:** para cada área com `public == True` e sem curso, só os metadados da área (`community_uuid`, `name`, `secao`, `ordem`, `frase`, `icone`, `cor`, `thumbnail_image`), na ordem da §6.4.
- **O que nunca devolve:** descrição longa, contagens, nem nada de posts.
- **Proteção:** usa o mesmo limitador do `/compartilhado`.

### 6.3 Campos novos da área

| Campo | Tipo | Regra |
|---|---|---|
| `secao` | texto, nulo | Uma de `comunidade`, `discipulos`, `homens_mulheres`, `desafios`. Nulo = seção calculada como hoje (`audiencia.ts`). |
| `ordem` | inteiro, nulo | Menor vem antes. Nulo vai depois dos ordenados. |
| `frase` | texto, nulo | No máximo 90 caracteres, uma linha, sem HTML. |
| `icone` | texto, nulo | Um nome de uma lista fixa no código (≈20 ícones de traço já usados no app). Nome fora da lista: erro 400. |
| `cor` | texto, nulo | Uma chave de uma paleta fixa no código (≈8 cores de destaque discretas). Hex livre não é aceito. |

- **Onde aparecem:** em `CommunityRead` e `CommunityUpdate`, e na vitrine.
- **Migração:** colunas novas, idempotente e com downgrade.
- **Contrato com a Rede:** esses campos formam o contrato da área que a Rede e o app vão consumir.

### 6.4 Ordem e seções

**Ordem dentro de cada seção:** fixada primeiro (como hoje, `pinned_at`), depois `ordem`, depois a data de criação.

**Ordem das seções:** `comunidade`, `discipulos`, `homens_mulheres`, `desafios`.

**Área sem `secao`:** cai na seção calculada como hoje. O que já funciona continua funcionando sem preenchimento.

**Desafios:** desafio encerrado vai para um grupo "Arquivados" no fim da seção. "Encerrado" usa o que o curso ou desafio já expõe; se nada expõe, fica para depois (ver §8).

A ordenação fica num só lugar no web, `lib/communities/` (função pura e testada), usada pela lista da comunidade e pela página de entrada.

### 6.5 Capa padrão

Componente web que desenha a capa sem rede:
- o nome da área em letra serifada sobre a textura do molde P&B atual;
- uma faixa ou fundo na `cor` da área;
- o `icone` centralizado no quadrado do meio;
- proporção 16:9, e o quadrado central (altura × altura) contém o essencial.

A capa aparece no cartão da lista e na página de entrada. Com `thumbnail_image` preenchida, a imagem enviada tem prioridade. Nenhuma foto de pessoa no molde.

### 6.6 Leitura completa opcional

- **Campo novo no post:** `leitura_completa_publica`, booleano, padrão falso, na mesma migração.
- **Endpoint para ligar e desligar:** `PUT /discussions/{uuid}/leitura-completa` com `{enabled}`. Mesmo molde do `/compartilhamento`.
  - Quem não é o autor recebe 403.
  - Para ligar, o post precisa ser compartilhável (`discussion_is_shareable`) **e** o autor precisa ser adulto (`is_adult(author.birth_month)`). Senão, 400 com mensagem clara.
- **Na leitura (`get_shared_post`), sempre conferido de novo:** devolve o conteúdo completo só se o post está ligado, ainda é compartilhável e o autor ainda é adulto. Senão, devolve a prévia de sempre.
  - O conteúdo sai como o JSON do editor já salvo no post.
  - A página `/p/` usa o leitor só-leitura que o app já usa para posts.
  - Sem comentários, reações ou nomes de quem comentou.
  - Termina com o convite "Entre ou crie sua conta para comentar".
- **Busca:** `/p/` continua `noindex`. Escolha minha: liberar o link para quem recebe não é o mesmo que publicar em buscador, e é texto de fé (dado sensível).
- **Onde o autor liga:** a opção fica no mesmo menu do post onde ele liga e desliga o compartilhamento.
  - Texto da tela: "Liberar leitura completa para quem não tem conta. Qualquer pessoa com o link vai ler o post inteiro."
  - Desligar o compartilhamento esconde a opção. Ela não vale sem compartilhamento.

### 6.7 Telas do site

- **`/` sem sessão:** página de entrada nova, com chamada curta, seções e áreas da vitrine com capa e frase, "Entrar" e "Criar conta".
  - O bloco de cursos que já existe fica abaixo.
  - Os dados estruturados (JSON-LD) da org continuam.
  - O redirecionamento de quem tem sessão para `/hoje` (`proxy.ts`) não muda.
- **Visitante em `/communities`, `/community/...` ou `/community/.../discussion/...`:** vai para o login com volta para a página pedida (`next=`). Não aparece tela de erro.
- **Lista da comunidade** (logado): agrupada e ordenada pela §6.4, com a capa da §6.5 e a frase sob o nome.
- **Painel da área** (`CommunityEditGeneral`): campos seção, ordem, frase, ícone (escolha visual na lista) e cor (amostras da paleta).
- **Textos:** pt, en e es, nas chaves já usadas por essas telas.

### 6.8 Imagem de prévia (OG) e sitemap

- **`/api/og`:**
  - `tipo=espaco` usa a vitrine.
  - `tipo=discussao` usa o `/compartilhado`.
  - Sem acesso, cai na imagem genérica. Nunca usa sessão.
- **Sitemap:** deixa de listar comunidades e posts.
- **Páginas da comunidade:** ficam `noindex`.

## 7. Restrições

- Repositório público: nada de nomes de pessoas, IPs, IDs ou domínio de produção no código e nos testes.
- Esquema só por migração idempotente, com downgrade. `down_revision` = a cabeça real (`alembic heads`). Se houver mais de uma cabeça, parar e registrar.
- As PRs #4 e #5 trazem migrações. Se entrarem antes, esta migração é rebaseada para a cabeça nova.
- Sem dependência nova.
- Testes da API: um arquivo por comando, com o Python da `learnhouse-fase1`. Web: `node --test` com junction temporária de `node_modules`.
- A IA nunca toca dado real nem produção. Valores reais das áreas: o dono preenche (§9).
- Testes que hoje fixam o acesso de visitante (`test_comunidade_v5.py`, `test_search_restricted_communities.py`) são reescritos para o comportamento novo, não apagados.

## 8. Fica a critério de quem implementa

- O desenho visual da página de entrada e da capa, dentro do molde P&B atual.
- A lista exata de ícones e a paleta: ≈20 ícones de traço já presentes no app e ≈8 cores discretas com contraste AA sobre o fundo do molde.
- Como detectar "desafio encerrado". Se o curso não expõe data de fim, a parte "Arquivados" fica para depois, com registro.

## 9. Para o dono, depois do deploy

- **Backup do banco antes do deploy:** a migração é nova.
- **Preencher no painel** a ordem, a seção e a frase aprovadas (N59):

  | Ordem | Área | Seção | Frase |
  |---|---|---|---|
  | 1 | Devocionais | Comunidade | "O que Deus falou com você hoje." |
  | 2 | Blog | Comunidade | "Textos e estudos da equipe do Discipulei." |
  | 3 | Testemunhos | Comunidade | "O que Deus tem feito na sua vida." |
  | 4 | Dúvidas | Comunidade | "Pergunte sobre a fé e a Bíblia; a comunidade responde." |
  | 5 | Pedidos de oração | Comunidade | "Peça oração e ore pelos outros." |
  | 6 | Anotações de culto | Comunidade | "O que você ouviu no culto ou na pregação." |
  | 7 | Estudos Bíblicos | Discípulos | — |
  | 8 | Encontros | Discípulos | — |
  | 9 | Convívios | Discípulos | — |
  | 10 | Homens | Homens e Mulheres | — |
  | 11 | Mulheres | Homens e Mulheres | — |
  | — | Desafios | Desafios | — |

  Escolher também o ícone e a cor de cada área. Opções disponíveis (proposta; o dono confirma no painel):
  - Ícones: `book-open`, `heart-handshake`, `message-circle-question`, `sun`, `users`, `calendar`, `pen-line`, `church`, `flame`, `sprout`, `compass`, `library`, `scroll-text`, `mountain`, `star`, `trophy`, `flag`, `hand-heart`, `lightbulb`, `megaphone`.
  - Cores: `areia`, `oliva`, `ceu`, `terra`, `vinho`, `mel`, `pedra`, `musgo`.
- **Conferir, logado e deslogado,** que a página de entrada mostra as áreas e que um link de post compartilhado abre a prévia.
- **Comunicar aos autores** a nova opção de leitura completa.

## 10. Respostas à checagem do design (escolhas minhas, 22/12)

1. **O que a vitrine mostra.** Só as áreas com `public == True`, sem curso e **sem vínculo com grupo de usuários**: são as abertas a todo membro. Homens/Mulheres e as áreas dos Discípulos não aparecem para o visitante. `not_shareable` não tira a área da vitrine, porque essa marca trata do link de post, não do nome da área. A vitrine nunca mostra conteúdo.
2. **Quem é "quem tem login".** Qualquer conta logada, como hoje. Só o ramo do visitante (`user_id == 0`) muda. É o pedido do dono: "somente a quem tem login".
3. **Quem chama sem sessão.** O plano tem uma tarefa que procura, antes de fechar o acesso, todo chamador sem sessão de endpoints da comunidade: `/api/og`, sitemap, `/hoje`, `proxy.ts` e as páginas. Cada um é ajustado ou registrado. O caminho de token de API e o MCP ficam como estão: o teste confirma que o token continua lendo o que lia.
4. **O que a leitura completa devolve.** O conteúdo salvo do post como está (JSON do editor ou HTML antigo).
   - A página `/p/` usa o mesmo leitor só-leitura das páginas de post, que já trata os dois formatos.
   - Menções viram texto simples, sem link para perfil.
   - Imagens e arquivos do post aparecem se a URL deles abre sem sessão. Senão, o leitor mostra o espaço vazio sem erro.
   - Passagens bíblicas aparecem como o texto salvo.
   - `SharedPostRead` ganha `content` (opcional, só com a leitura completa valendo) e `leitura_completa: bool`.
5. **Autor menor.** O autor sem mês de nascimento conta como menor e não pode ligar a opção (regra da N55: desconhecido = menor). O erro tem código próprio: `AUTOR_NAO_ADULTO` ou `POST_NAO_COMPARTILHAVEL`, no `detail`. A tela esconde a opção e mostra o motivo numa linha.
6. **Valores reais das áreas.** A migração não preenche nada: nomes reais não entram no repositório público. Até o dono preencher, a ordem usa o cálculo de hoje (fixadas, depois data de criação). O dono preenche no painel logo depois do deploy (§9).
7. **Limitador da vitrine.** Reaproveita o limitador do `/compartilhado`. Se ele não puder ser reaproveitado, usa o mesmo molde, em memória, por IP. Produção roda um processo só.
8. **Nomes nos testes.** Neutros ("Área A", "Área B"), nunca os nomes reais.
9. Agenda (N45): fecha junto com a comunidade (decisão do dono 22/12) — visitante recebe lista vazia e 404 no evento/.ics; regiões e feed pessoal por token seguem como estão.
10. Prévia de evento compartilhado fica genérica (dono, 22/12).
11. **"Arquivados" dos desafios fica para depois** (registro pedido em §6.4 e §8). O curso não expõe data de fim (só `creation_date`/`update_date`) e o desafio não tem outro marcador de "encerrado", então não há como separar o desafio encerrado sem campo novo. Os desafios seguem na seção deles, na ordem de sempre. Entra quando o curso ganhar data de fim.

Implementado em 22/12/2026; ver plano `docs/superpowers/plans/2026-12-22-n59-entrada-e-areas.md`.
