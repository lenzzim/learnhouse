# Caderno e Bíblia offline no app: design

- **Data:** 11/12/2026
- **Estado:** pronto para aprovação do dono (revisão de construtor feita em 11/12)
- **Repositórios:** `learnhouse` (branch `discipulei`: API e comunidade) e `discipulei-mobile` (casca Capacitor)
- **Notação:** "[decisão do dono]" marca o que o dono decidiu. "[escolha da IA]" marca o que a IA decidiu e o dono pode corrigir. "[construtor]" marca o que fica para quem implementa.

---

## 1. Intenção

O Discipulei quer ser o app principal do estudo bíblico diário das pessoas. Para isso, o Caderno (Tempo com Deus, devocionais, anotações) e a leitura da Bíblia precisam funcionar **sem internet** no celular. A pessoa escreve, edita e consulta no aparelho, e tudo sobe para a conta dela no Discipulei quando a rede voltar.

O dono também considera importante que as pessoas tenham **os próprios Tempos com Deus e devocionais em `.md`**. Elas devem poder exportá-los para o Obsidian, o Notion ou outras plataformas e importar de lá [decisão do dono].

Os papéis de cada plataforma:
- **Celular:** o app é o canal principal.
- **Computador:** a comunidade é usada pelo navegador, com internet [decisão do dono].

O app vai virar nativo (Expo) no futuro [decisão do dono]. Por isso este trabalho constrói agora, no Capacitor, as partes que seguem para o app nativo: o protocolo de sincronização, o banco local e a lógica em TypeScript. As telas serão refeitas na troca.

## 2. Objetivos, não objetivos e anti-objetivos

### Objetivos

1. **Caderno no app sem internet**, com o app aberto do zero em modo avião:
   - criar, editar, mover para a lixeira e restaurar notas;
   - criar e editar o Tempo com Deus do dia;
   - criar, renomear e mover coleções;
   - buscar nas notas que estão no aparelho.
2. **Sincronização com a conta do Discipulei** [decisão do dono]:
   - as mudanças feitas offline sobem sozinhas quando a rede volta;
   - as mudanças feitas no computador descem para o celular.
3. **Conflitos sem perda:** se a mesma nota mudou nos dois lados, **as duas versões ficam guardadas** [decisão do dono].
4. **Bíblia sem internet no app:** as versões de licença aberta são baixadas quando a pessoa escolhe, e a BLIVRE já vem embutida.
5. **Exportar o Caderno inteiro em `.md`** (um `.zip` com pastas = coleções) e **importar `.md` e `.zip`**, inclusive exportações do Obsidian e do Notion.
6. **Partes portáteis para o Expo:**
   - o motor de sincronização e a conversão `.md` em TypeScript sem dependência de React, Next ou Capacitor;
   - a interface de armazenamento com uma implementação para Capacitor, que depois ganha outra para `expo-sqlite`.

### Não objetivos (nesta fase)

- Offline no navegador do computador.
- Offline do feed da comunidade, comentários, eventos, cursos ou notificações.
- Pasta de arquivos `.md` visível para a pessoa: as notas ficam no armazenamento interno do app, sem acesso direto [decisão do dono].
- Sincronização contínua com o Notion ou o Obsidian. A troca com eles é só por exportar e importar arquivos [decisão do dono].
- O app de iOS. O código vale para os dois sistemas, mas a entrega e o teste desta fase são no Android.
- Destaques e favoritos da Bíblia offline (`/api/v1/biblia/marcas`): continuam só online [escolha da IA].
- Léxico e texto original offline (`lexico/` tem 6,4 MB e `original/` tem 31 MB): ficam para um download opcional futuro [escolha da IA].

### Anti-objetivos (falha mesmo que "funcione")

- **Perder uma nota sem aviso,** ou sobrescrever uma versão sem deixar rastro. É o pior resultado possível.
- Guardar no aparelho texto de Bíblia protegida (NVI pela YouVersion, versões da API.Bible). A licença proíbe.
- O Caderno do app depender da internet para abrir.
- Quebrar ou piorar o Caderno do site para quem usa o computador.
- Notas pessoais legíveis em backup do sistema ou em arquivo sem cifragem no aparelho.
- Dois Cadernos com código separado para manter, um no site e outro no app.

## 3. Como é hoje

### Comunidade (`learnhouse/apps`)

- **Modelo `Note`** (`api/src/db/notes.py`):
  - campos `note_uuid` (gerado no servidor), `content_json` (formato do Tiptap), `content_text`, `kind` (nota ou Tempo com Deus), `tcd_date` e `collection_id`;
  - `properties` é uma lista de chave e valor;
  - `deleted_at` funciona como lixeira de 30 dias;
  - `created_at` e `updated_at` são strings ISO;
  - o Tempo com Deus é **único por usuário, organização e dia** (`uq_note_user_org_tcd_date`).
- **Tabelas ligadas à nota:** `NoteCollection` (árvore com `parent_id`), `NoteTag`/`NoteTagMap`, `NoteLink`, `NoteBibleRef`, `NoteProperty`, `NoteAttachment` (imagens), `NoteShare`, `NoteTemplate`.
- **API** (`api/src/routers/notes.py`, prefixo `/api/v1/notes`):
  - CRUD de notas, Tempo com Deus do dia, coleções, tags, modelos, lixeira, backlinks, exportar uma nota em `.md`, imagens, compartilhar e publicar na comunidade;
  - **o `PUT` faz o parse ao salvar:** o servidor extrai ligações, tags e referências bíblicas do conteúdo.
- **Não existe controle de concorrência:** `NoteUpdate` não leva versão de base, então a última gravação vence. A criação também não aceita `note_uuid` vindo do cliente.
- **Autenticação** (`api/src/security/auth.py`):
  - aceita `Authorization: Bearer`, que tem prioridade sobre o cookie;
  - o refresh (`routers/auth.py`, `refresh`) lê o token **só do cookie** e faz rotação com detecção de reuso: reuso é tratado como roubo e revoga todas as sessões.
- **CORS** (`api/src/core/middleware/cors.py`): uma regex de origens com credenciais liberadas.
- **Caderno no site** (`web/components/Caderno/*`):
  - editor Tiptap com `[[ligações]]`, `#tags`, barra de comandos, propriedades, árvore de coleções, modelos e importação de `.md`, `.txt` e `.docx` (`web/lib/caderno/importar.ts`, com `@tiptap/markdown`, que já é dependência);
  - acoplamentos que o app precisará substituir: `next/navigation` (7 usos), `next/link` (7), `LHSessionContext` (2), `OrgContext` (1), `@services/config/config` (4);
  - o cliente HTTP (`web/services/caderno/notas.ts`) já usa Bearer (`RequestBodyWithAuthHeader`).
- **Bíblia no site:**
  - dados estáticos em `web/public/biblia-dados/` (66 MB no total);
  - versões abertas de cerca de 4 MB cada: `blivre`, `onbv`, `bpm`, `kjv`, `rv1909`, `vbl`, `web`;
  - catálogo com as licenças em `catalogo.json`;
  - leitor em `web/components/Biblia/*` e dados em `web/lib/biblia/dados.ts`;
  - as versões protegidas estão em `api/src/services/biblia/versoes.py`.
- **Exportar em `.md` no servidor:** `tiptap_to_markdown` em `api/src/services/notes/parsing.py`, e o frontmatter é lido por `properties.frontmatter_to_properties`.

### App (`discipulei-mobile`)

- Capacitor 9.1.1 com dois modos em `capacitor.config.js` (`DISCIPULEI_MODO`):
  - **`remoto`**, o atual: `server.url` aponta para a comunidade e `errorPath` para `offline.html` (BLIVRE embutida);
  - **`empacotado`**: início local em `www/` e a comunidade dentro do app por `allowNavigation`.
- `www/js/api.js` é um cliente mínimo, preparado para Bearer e CORS a partir de `https://localhost` (Android) e `capacitor://localhost` (iOS).
- `docs/riscos-loja.md`, rota D, já prevê como 2º passo "início local com Bíblia e Caderno locais antes do primeiro envio ao iOS". Este design é esse passo.
- Plugins instalados: app, browser, network, push-notifications, share, splash-screen, status-bar. Não há SQLite, arquivos (filesystem) nem armazenamento seguro.

## 4. Restrições

- **Esquema do banco só por migração Alembic.** A produção aplica as migrações quando o container sobe.
- **Dependência nova exige ok do dono antes de instalar** (lista na seção 9).
- **Segredos nunca em arquivo versionado.** Chaves de API só nas variáveis do Coolify, nunca como `NEXT_PUBLIC`.
- **Licenças da Bíblia:**
  - versões abertas podem ficar no aparelho, com os créditos de `catalogo.json`;
  - a NVI (YouVersion) nunca pode ser guardada;
  - a API.Bible fica para depois (exige proteção do texto, renovação em 30 dias e limite de aparelhos).
- **Loja:** `allowNavigation` é marcado pela documentação do Capacitor como "not intended for use in production". Aceitamos isso como degrau intermediário (rota D). Telas do app passam por revisão de loja.
- **Expo no futuro:** o motor de sincronização e o armazenamento não podem importar React, Next, DOM ou Capacitor.
- O site do computador continua funcionando com a API direto, sem armazenamento local.

## 5. Abordagens consideradas

| | Como seria | Por que sim ou não |
|---|---|---|
| **A1: offline no próprio site** | O service worker guarda as telas do Next e o IndexedDB guarda as notas. O app continua no modo remoto. | Um Caderno só, e o navegador também ficaria offline. Mas todo esse trabalho seria descartado na troca para Expo, depende do cache do WebView e, no iOS, de App-Bound Domains. Descartada porque o futuro é nativo e o computador não precisa de offline. |
| **A2: telas locais no Capacitor (escolhida)** | Caderno e Bíblia empacotados no app (modo `empacotado`), com SQLite e sincronização pela API. A comunidade continua dentro do app. | Constrói a base que segue para o Expo (servidor, banco local, motor). As telas locais aproveitam os componentes do Caderno do site, sem atrasar a publicação na Play. Contra: cada correção de tela passa pela loja até o Expo chegar. |
| **Expo já, com Caderno e Bíblia próprios** | Casca nova em Expo, com a comunidade numa WebView. | As telas seriam feitas uma vez só e haveria atualização pelo ar. Mas exige refazer agora o que já existe no Capacitor (push, deep links, compartilhar, convite, scripts de publicação), adaptar as extensões do editor ao TenTap e atrasar a Play. |
| **App todo nativo agora** | Refazer a comunidade inteira em React Native. | Barreira muito grande: feed, comunidades, comentários, perfis, agenda, cursos, notificações, moderação e logins. Descartada. |

**Escolhida: A2 no Capacitor agora e Expo depois** [decisão do dono, 11/12].

## 6. Desenho

### 6.1 Visão geral

```
App (modo empacotado)
├── Início local ─┬─ Caderno local ──┐
│                 ├─ Bíblia local ───┤── repositório local (SQLite cifrado + arquivos da Bíblia)
│                 └─ Comunidade (WebView, allowNavigation) ── site remoto, como hoje
│                                    │
│                       motor de sincronização (TS puro)
│                                    │  Bearer da sessão do app
└────────────────────────────────────┴──► API /api/v1/notes/sync, /notes, /auth/app/*

Computador: site da comunidade → API (como hoje, agora enviando base_revision)
```

- O app abre no **início local**: Bíblia, Caderno e Comunidade.
- O Caderno e a Bíblia são telas locais que leem e gravam no repositório do aparelho. O motor de sincronização conversa com a API quando há rede.
- A Comunidade abre o site remoto no mesmo WebView, como hoje.
- Links para o Caderno vindos da comunidade dentro do app levam ao Caderno local [construtor: mecanismo de navegação entre o remoto e o local, validado na F0].

### 6.2 Armazenamento local

- **SQLite cifrado,** com a chave gerada por instalação e guardada no cofre do sistema (Keystore no Android, Keychain no iOS) [escolha da IA, seguindo o requisito de privacidade da pesquisa de 2026-09]. Fica fora do backup do sistema.
- **Um banco por conta** (`user_id`). Ao entrar com outra conta, o banco da anterior não é lido [escolha da IA].
- Tabelas mínimas [construtor: esquema exato]:
  - `notes`: os mesmos campos da API, mais `revision` (a última conhecida do servidor), `dirty`, `local_updated_at` e `conflict_of` (opcional);
  - `collections`: as mesmas regras;
  - `outbox`: operações pendentes por entidade;
  - `sync_state`: cursor, horário da última sincronização e erro;
  - `templates`: cópia só de leitura dos modelos;
  - `bible_versions`: versões baixadas, tamanho e data.
- O `content_text` é calculado no aparelho a partir do `content_json`, para a busca local.
- **Armazenamento como interface** (`LocalStore`): uma implementação Capacitor SQLite para o app e uma em memória para os testes. O Expo depois implementa com `expo-sqlite`.

### 6.3 Protocolo de sincronização

**No servidor** (migrações novas):

1. **`revision` (inteiro) em `note` e em `note_collection`:** começa em 1 e sobe a cada gravação.
2. **`change_seq` (bigint, de uma sequência Postgres) em `note` e em `note_collection`:** é atualizado a cada mudança, inclusive ao mover para a lixeira e ao restaurar. É o cursor da sincronização. Não usar horários, que sofrem com relógio desalinhado e empates no mesmo milissegundo [escolha da IA].
3. **Tabela de lápides para exclusão definitiva** (`note_tombstone`: uuid, tipo, user, org, `change_seq` e data). Fica guardada por 90 dias. Um aparelho que passar mais tempo que isso sem sincronizar faz uma ressincronização completa [escolha da IA].
4. **Criação idempotente:** `POST /notes` e `POST /notes/collections` aceitam `note_uuid`/`collection_uuid` vindos do cliente.
   - Se o uuid já existir **para o mesmo usuário**, devolve o registro existente.
   - Se for de outro usuário, devolve 409 sem revelar nada.
5. **Gravação condicional:** `PUT /notes/{uuid}` aceita `base_revision`.
   - Se for diferente da revisão atual, devolve **409** com a versão atual do servidor no corpo.
   - Sem `base_revision`, o comportamento continua o de hoje, por compatibilidade.
6. **Feed:** `GET /notes/sync?org_id&since=<cursor>&limit` devolve as notas completas (com propriedades e coleção), as coleções e as lápides com `change_seq > since`, em ordem, mais o próximo cursor e um aviso de que há mais.
7. **O parse ao salvar continua no servidor:** ligações, tags e referências bíblicas são recalculadas quando a nota sobe.

**No aparelho** (motor de sincronização):

- Toda edição grava primeiro no banco local e põe a operação na `outbox`. Várias edições seguidas da mesma nota viram uma só operação: vale o conteúdo mais recente com o `base_revision` da primeira pendente.
- **Ciclo:** enviar a outbox e depois puxar o feed desde o cursor. O ciclo dispara:
  - quando o app abre;
  - quando a rede volta (plugin `network`, já instalado);
  - depois de editar, com intervalo de alguns segundos;
  - ao tocar em "sincronizar agora".
- **Repetição** com espera crescente. Um erro 4xx diferente de 409 deixa a operação marcada com erro, visível, sem travar o resto.
- **Nota criada no aparelho:** `note_uuid` gerado localmente (UUID v4) e enviado na criação.

**Regras de conflito** (as duas versões ficam guardadas) [decisão do dono]:

- **Nota editada nos dois lados** (409 no `PUT`):
  - a versão do servidor fica na nota original;
  - a versão do aparelho vira uma **nota nova** na mesma coleção, com o título "‹título› (cópia do celular, dd/mm hh:mm)" e uma propriedade `conflito_de: <uuid>`;
  - a pessoa vê um aviso com acesso às duas [escolha da IA: qual versão fica na original].
- **Tempo com Deus do mesmo dia criado em dois lugares:** o do servidor continua sendo o Tempo com Deus do dia, e o do aparelho vira uma nota comum com a mesma regra de cópia e a propriedade `tcd_date_original`. A sequência de dias não é afetada.
- **Nota editada num lado e apagada no outro:** a edição vence e a nota é restaurada. Perder texto é pior que ressuscitar uma nota.
- **Mescla por campo antes de declarar conflito** [escolha da IA]: se o servidor mudou só campos que o aparelho não mexeu (coleção, propriedades, tag renomeada), as mudanças são juntadas sem cópia. A cópia de conflito só nasce quando título ou conteúdo mudaram nos dois lados.
- **Tempo com Deus vazio no servidor conta como inexistente** [escolha da IA]: abrir o dia no site já cria um Tempo com Deus vazio. Se o do servidor estiver vazio, o do aparelho ocupa o lugar dele, sem cópia.
- **Versão do esquema do editor** [escolha da IA]: cada nota leva a versão do conjunto de blocos do editor que a gravou, e o app declara a versão que entende. Nota com bloco que o app não conhece abre **só para leitura**, com o aviso "atualize o app para editar esta nota". Nada é salvo por cima. O site pode lançar recursos novos no editor sem esperar a loja.
- **Coleções:** a última gravação vence, porque o valor de conflito é baixo. Coleção apagada manda as notas para a raiz, como hoje.
- **Exclusão definitiva feita offline:** fica na fila. Se a nota foi editada em outro lado depois disso, a edição vence.

**Site do computador:** o autosave do Caderno passa a enviar `base_revision`. No 409, aplica a mesma regra (cópia mais aviso). Sem isso o site sobrescreveria as mudanças vindas do celular.

### 6.4 Autenticação do app

As telas locais não estão na origem da comunidade, então não usam o cookie. Fluxo [escolha da IA, construtor detalha]:

1. A pessoa entra pela Comunidade, dentro do app. Hoje só o login por e-mail funciona dentro do app: o Google bloqueia o login dentro do WebView e o fluxo pelo navegador do sistema ainda não existe (`/auth/token-exchange` está dormente; `discipulei-mobile/docs/ponte-web.md` §5 o lista como pendente). **Esse fluxo entra no plano como a fase F0a** (já atribuído à IA na N48, item 4). Quando o login acontece pelo navegador do sistema, o retorno ao app pode entregar direto a sessão do app (passo 2), sem passar pela página da Comunidade [construtor]. Login com Apple fica para a fase do iOS.
2. Logada e dentro do app, a página da comunidade chama `POST /api/v1/auth/app/sessions` (autenticada pela sessão atual) e recebe um **par de tokens de uma família nova,** separada da sessão de cookie, porque a rotação e a detecção de reuso não podem misturar as duas.
3. Pela ponte do Capacitor, a comunidade entrega o refresh token ao nativo, que o guarda no **cofre do sistema**.
4. As telas locais pedem access tokens em `POST /api/v1/auth/app/refresh`, com o refresh token **no corpo**. A rotação e a detecção de reuso são as mesmas, só que por família.
5. **Revogação.** Hoje o logout e a detecção de reuso gravam um corte único por usuário (`jwt_revoked_before:{user_id}` no Redis), que derruba todos os aparelhos. Não existe "família".
   - **Sessão por aparelho** [decisão do dono, 11/12]: sair num computador não tira o celular; existe "sair de todos os aparelhos"; troca de senha continua derrubando tudo. Reuso de refresh token derruba só a família onde aconteceu [escolha da IA]. Exige guardar a revogação por família (chave ou tabela de sessões do app) e manter o corte por usuário para "sair de todos" e troca de senha.
   - **Sair dentro do app** (pela Comunidade ou pelo Caderno) passa pela ponte nativa e dispara o fluxo da §6.8: avisa das pendências, oferece sincronizar ou exportar e só então apaga os dados locais [escolha da IA].
   - Sessão derrubada por fora: o app **não apaga** nada. As edições ficam na fila e sobem quando a pessoa entrar de novo.

**CORS:**
- liberar `https://localhost` e `capacitor://localhost` **sem credenciais** (só Bearer);
- não incluir essas origens na regex com credenciais: isso deixaria qualquer página servida em `localhost` no computador de alguém fazer chamadas com o cookie dessa pessoa;
- **problema que já existe:** no modo de organização única, a regex com credenciais já aceita `localhost` e `127.0.0.1` em produção (`_single_tenancy_origin_regex`, herdado do LearnHouse). A F1 restringe isso ao ambiente de desenvolvimento.

### 6.5 Um só Caderno, dois pontos de entrada

- **Os componentes do Caderno continuam em `web/components/Caderno`.** O site segue como está. O app ganha um **segundo ponto de entrada** que monta os mesmos componentes num pacote estático copiado para `discipulei-mobile/www/` [construtor: ferramenta de build e script de cópia entre os repositórios].
- **Acoplamentos maiores que a primeira contagem:** além dos listados na seção 3, o Caderno usa `Navegacao/*`, `communities`, `Biblia/*` e react-query. Os adaptadores cobrem todos; a F0 mede o tamanho real.
- **Adaptadores injetados**, para tirar os componentes da dependência do Next:
  - navegação e link (hoje `next/navigation` e `next/link`);
  - sessão e token (hoje `LHSessionContext`);
  - organização (hoje `OrgContext`);
  - URL base (hoje `@services/config/config`);
  - **fonte de dados:** no site a API direto; no app o repositório local.
- **Recursos que exigem rede ficam desligados no app sem rede,** com explicação curta: compartilhar, publicar na comunidade, enviar imagem e editar modelos.
- **Imagens:** as já vistas ficam em cache para ver offline. Enviar imagem nova exige rede [escolha da IA].
- **Ligações e tags offline:** aparecem no editor (as decorações já são do cliente). Backlinks, a árvore de tags e a lista de propriedades atualizam depois da sincronização [escolha da IA].
- **Modelos:** cópia só de leitura, para criar o Tempo com Deus offline a partir do modelo.

### 6.6 Bíblia offline

- **BLIVRE** já vem no app (`discipulei-mobile/dados/blivre`), num arquivo único. O leitor do site espera um arquivo por livro: o build do app reparte o arquivo ou o adaptador lê os dois formatos [construtor].
- **As outras versões abertas** do `catalogo.json` têm um botão "baixar para ler sem internet":
  - o app baixa os 66 arquivos de livro de `/biblia-dados/<id>/` para a área de dados do app, com progresso e retomada, pelo HTTP nativo (sem depender de CORS nos arquivos estáticos do site);
  - não usa `.zip`, para não precisar de mais uma dependência [escolha da IA];
  - os créditos e a licença vão junto;
  - a pessoa pode apagar a versão para liberar espaço.
- **Versões protegidas** (NVI e API.Bible) aparecem com o aviso "precisa de internet" e nunca são guardadas.
- **Leitor:** reaproveita `web/components/Biblia/*` pelo mesmo esquema de ponto de entrada. `lib/biblia/dados.ts` ganha um adaptador de fonte (URL no site, arquivo local no app).
- O popover de versículo dentro das notas usa as versões baixadas.

### 6.7 Exportar e importar `.md`

- **Exportar o Caderno inteiro** (no app, também offline, e no site):
  - um `.zip` com pastas iguais às coleções e um `.md` por nota;
  - frontmatter YAML com propriedades, tags, data do Tempo com Deus e tipo;
  - imagens entram se estiverem no aparelho; as que não estiverem viram o texto `[imagem não incluída]` [escolha da IA];
  - no app, o `.zip` sai pelo compartilhar do sistema (plugin `share`, já instalado), e a pessoa salva no Drive, nos Arquivos ou onde quiser.
- **Conversão:** fica em TypeScript, com `@tiptap/markdown` (já é dependência) e o `markdownExtra` atual. O resultado precisa ser equivalente ao `tiptap_to_markdown` do servidor e ao `frontmatter_to_properties`, para que ida e volta não percam nada. Testes com arquivos de referência [construtor].
- **Imagens na importação** [escolha da IA]:
  - imagem com `caderno:anexo/<uuid>` que já existe na conta é religada ao anexo (ida e volta do próprio export);
  - imagem de fora (Obsidian `![[x.png]]`, Notion) é enviada como anexo quando há rede, dentro da cota atual (5 MB por arquivo, 100 MB por pessoa);
  - sem rede, acima da cota ou formato não aceito: vira o texto `[imagem não importada: nome]`, e o fim da importação mostra a lista.
- **Importar:** o `importar.ts` atual (um arquivo `.md`, `.txt` ou `.docx`) passa a aceitar **vários arquivos e `.zip`** (cofre do Obsidian, exportação do Notion). Pastas viram coleções. No app funciona offline e sobe na sincronização.

### 6.9 Página do dia (adendo aprovado em 11/12)

- **Clicar num dia do calendário abre a página do dia,** não mais direto o Tempo com Deus [decisão do dono]. A página lista todas as notas daquele dia: o Tempo com Deus no topo ("abrir", ou "começar" se não existir ou estiver vazio) e depois as outras notas (Culto, Estudo…), em ordem de criação. O botão "Nova nota neste dia" cria a nota com a propriedade **data** já preenchida.
- **O dia de uma nota** [decisão do dono]: o Tempo com Deus pertence ao seu `tcd_date`. As outras notas pertencem ao dia da propriedade **data** (chave `data` ou `date`, valor `AAAA-MM-DD` válido) quando houver; senão, ao **dia local em que foram criadas**.
- **Dia local da criação:** o cliente envia a data local ao criar. Sem ela, vale a data de `created_at` no fuso `America/Sao_Paulo` [escolha da IA].
- **Calendário:** a marca do Tempo com Deus e a sequência continuam como hoje (só Tempo com Deus com texto). Uma marca discreta indica os dias com outras notas.
- **Correção junto:** a propriedade data passa a ser preenchida com a data local, não com a UTC.
- **Offline:** o banco do aparelho guarda o dia de cada nota, então calendário e página do dia funcionam sem internet (entra na F3).
- Feita primeiro no Caderno do site; o Caderno do app herda a mesma tela.

### 6.8 Segurança e privacidade

- Banco local cifrado, com a chave no cofre do sistema e fora do backup do sistema.
- **Sair da conta:** se houver mudanças ainda não enviadas, avisa e oferece sincronizar ou exportar antes. Depois apaga o banco, a chave e o refresh token.
- **Excluir a conta** (já obrigatório pelas lojas): apaga os dados locais.
- Logs sem conteúdo de nota e sem token.
- O refresh token só existe no cofre do sistema, nunca no `localStorage`.

## 7. Entregas e verificação

| Fase | Entrega | Como se prova |
|---|---|---|
| **F0a: login Google pelo navegador do sistema** | Fluxo pelo navegador do sistema com volta ao app (deep link), reaproveitando o `/auth/token-exchange` | No aparelho: entrar com Google no APK atual e voltar logado. Pré-requisito da F0, e útil já para o teste fechado na Play. |
| **F0: teste descartável no Android** | APK `empacotado` com uma tela local que usa o editor do Caderno, gravação em SQLite e a ponte de token vinda da comunidade | No aparelho: logar pela comunidade, ligar o modo avião, fechar o app, reabrir, escrever, desligar o modo avião e ver a nota subir. Navegar do remoto para o local e de volta. Sai daqui a decisão sobre plugins e build. |
| **F1: servidor** | Migrações (`revision`, `change_seq`, lápides), criação idempotente, `PUT` condicional, feed `/notes/sync`, `/auth/app/*`, CORS sem credenciais para as origens locais | Testes pytest das regras (409, idempotência, feed com lápides, família de token separada, reuso revoga só a família). Suíte da API sem falha nova. |
| **F2: motor de sincronização** | Pacote TS puro com a `LocalStore` em memória | Testes `node --test`: conflito, Tempo com Deus duplicado, editado contra apagado, repetição, idempotência e ressincronização completa |
| **F3: Caderno local** | Adaptadores, ponto de entrada do app, implementação SQLite da `LocalStore`, site enviando `base_revision` com a tela de conflito | Testes do site passando. Cenário em modo avião no aparelho. Conflito celular contra computador gera duas notas, sem perda. |
| **F4: Bíblia offline** | Baixar e apagar versão, adaptador do leitor, popover nas notas | Em modo avião: ler uma versão baixada e ver o aviso de "precisa de internet" na NVI |
| **F5: exportar e importar** | `.zip` do Caderno inteiro e importação de `.zip` | Ida e volta com arquivos de referência. Importar uma exportação real do Obsidian e outra do Notion. |
| **F6: endurecimento** | Cifragem, exclusão do backup, limpeza ao sair, itens de loja | Checklist de privacidade. Teste fechado na Play. |

**Critério de sucesso:** num Android em modo avião, abrir o app do zero, escrever o Tempo com Deus do dia, editar uma nota antiga, ler a Bíblia numa versão baixada e fechar. Ao reconectar, as mudanças aparecem no site do computador. Uma edição simultânea nos dois lados termina em duas versões guardadas e nada perdido.

## 8. Deixado para o construtor

- Esquema exato do SQLite e das migrações. Nomes de rotas e campos podem mudar, desde que as regras da seção 6 valham.
- Ferramenta de build do segundo ponto de entrada e o processo de copiar o pacote para `discipulei-mobile`.
- O mecanismo de navegação entre a comunidade remota e as telas locais, e o comportamento do botão voltar do Android (validar na F0).
- Os intervalos de sincronização e a política de espera entre tentativas.
- O texto dos avisos (conflito, precisa de internet, sair com pendências), revisado pelo dono antes de publicar.
- A escolha exata de cada plugin e biblioteca, entre as aprovadas, conferindo compatibilidade com o Capacitor 9 na documentação atual.

## 9. Dependências novas (aprovadas pelo dono em 11/12)

Instaladas em 11/12 nas branches `caderno-offline` (`discipulei-mobile` e worktree `C:\dev\learnhouse-offline`): `@capacitor-community/sqlite` 8.1.1 (aceita Capacitor ≥ 8), `@capacitor/filesystem` 9.0.0, `capacitor-secure-storage-plugin` 0.15.0 (Capacitor ≥ 9), `fflate` 0.8.4 e `vite` 8.4.2 (dependência de desenvolvimento). Todas MIT. O APK de debug compilou com os três plugins (11/12).

| Para quê | Candidata | Onde |
|---|---|---|
| Banco local cifrado | plugin SQLite do Capacitor com SQLCipher (por exemplo `@capacitor-community/sqlite`) | app |
| Cofre do sistema para chave e token | plugin de armazenamento seguro (Keystore/Keychain) | app |
| Arquivos da Bíblia e do `.zip` | `@capacitor/filesystem` (oficial) | app |
| Montar e ler `.zip` | `fflate` | comunidade (site e pacote do app) |
| Build do ponto de entrada do app | bundler (por exemplo Vite) como dependência de desenvolvimento | comunidade |

## 10. Riscos

- **`allowNavigation` em produção:** aceito como degrau. Mitigação: a rota D já prevê tirá-lo tela por tela.
- **Acoplamento do Caderno ao Next** maior do que o levantado: aparece na F0 e na F3. A saída é ampliar os adaptadores, nunca duplicar o componente.
- **Ida e volta do `.md`:** recursos do editor sem representação em Markdown. Mitigação: testes de referência e uma marcação explícita do que se perde, na exportação.
- **Primeira sincronização de quem tem muitas notas:** o feed é paginado.
- **Versões antigas do app na rua:** a API mantém o comportamento sem `base_revision` e as rotas antigas enquanto houver app que as use.
