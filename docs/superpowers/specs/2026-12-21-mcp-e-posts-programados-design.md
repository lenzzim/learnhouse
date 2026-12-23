# MCP do Discipulei e posts programados — design

Pedido do dono em 21/12/2026 (N58). Status: rascunho para aprovação do dono.

## 1. Intenção

Cada pessoa adulta do Discipulei pode conectar o **próprio** assistente de IA (Claude, Muse ou qualquer
cliente compatível com MCP) à **própria** conta. O assistente passa a ler e escrever no Discipulei em nome
dela, com as permissões que ela já tem no app e só nas áreas que ela liberou.

Exemplo do dono: *"use o meu Tempo com Deus de hoje para criar uma imagem, fazer a verificação ortográfica,
melhorar o texto e as referências bíblicas, edite o post do Discipulei e prepare um post de Instagram para
mim"*. A revisão do texto, a imagem e o post de Instagram são trabalho do assistente da pessoa; o Discipulei
entrega o texto do Caderno, recebe o texto revisado (e a imagem) e atualiza o post.

Junto vem o **agendamento de posts dentro do app**: qualquer pessoa programa um post pela tela, sem
assistente; e o **aviso**: líder publica no espaço, o post fica fixado no topo e todos os membros do espaço
são notificados.

## 2. Objetivos, não objetivos, antiobjetivos

**Objetivos**
- Programar posts (pela tela e pela MCP): sai no horário marcado, editável e cancelável até sair.
- Aviso: post fixado no topo do espaço + notificação no sininho para todos os membros do espaço.
- Servidor MCP remoto do Discipulei, com login pela conta do Discipulei (OAuth), que funciona como conector
  personalizado do Claude (web, desktop e celular) e em outros clientes MCP com OAuth.
- Permissão área por área, escolhida pela pessoa na hora de conectar; tela "Assistentes conectados" para ver
  e desconectar.

**Não objetivos (agora)**
- Publicar no Instagram ou em qualquer rede externa: o assistente só **prepara** o post de Instagram.
- Gerar imagens no Discipulei: a imagem vem pronta do assistente.
- Escrever no Caderno pela MCP: o Caderno é **somente leitura** pelo assistente (decisão da IA, ver §9).
- Notificação push no celular: não existe no app hoje; o aviso usa o sininho. Quando o push existir, o aviso
  passa a usá-lo.
- Notificar seguidores quando sai um post: não existe hoje para nenhum post; o post programado aparece no
  feed de quem segue no momento em que sai, como qualquer post.
- Assistente lendo conteúdo de outras pessoas (comentários, posts alheios, perfis).

**Antiobjetivos (falha mesmo que funcione)**
- Menor de idade, pessoa sem idade informada ou sem aceite vigente conseguir conectar ou continuar usando um
  assistente.
- Assistente fazendo algo que a pessoa não poderia fazer pela tela (furar moderação, bloqueio, limite de
  edições, regra de quem publica no espaço, espaço restrito).
- Assistente excluindo qualquer coisa (nota ou post).
- Post programado aparecendo para outra pessoa antes da hora.
- Conteúdo do Caderno saindo sem que a pessoa tenha marcado, de forma explícita, a área "Caderno".
- Um assistente desgovernado enchendo espaços de posts ou o sininho de todos de avisos.

## 3. Decisões do dono (21/12/2026)

1. Só adultos conectam um assistente.
2. Cada pessoa libera área por área e pode desconectar numa tela.
3. O Caderno entra na MCP (como área própria).
4. Aviso = post fixado no topo do espaço + notificação para todos os membros do espaço.
5. Abordagem A (abaixo): MCP dentro da API atual. Dependência nova `mcp` (SDK oficial em Python) aprovada.

## 4. Abordagens consideradas

| | Abordagem | Troca |
|---|---|---|
| **A (escolhida)** | MCP montada dentro da API FastAPI, com o SDK oficial `mcp` em Python, que já traz o servidor MCP (Streamable HTTP) e as peças de servidor de autorização OAuth (cadastro dinâmico de cliente, PKCE, token, revogação, metadados). O Discipulei guarda clientes e tokens no próprio banco e reaproveita o login do site. | Um deploy só; as ferramentas chamam os mesmos serviços das telas, então todas as regras valem sem duplicar. Custo: uma dependência nova. |
| B | Serviço separado em Node (SDK TypeScript) chamando a API pública. | Mais um container no Coolify, login duplicado, cada regra atravessa HTTP. Nada a ganhar: o resto é Python. |
| C | Servidor de autorização terceirizado (Auth0, WorkOS etc.). | Menos código de OAuth, mas serviço pago, conta nova, dados de login em terceiro e tela de login diferente da do Discipulei. |

Descartado: implementar o protocolo MCP à mão sem o SDK (frágil; a especificação muda).

## 5. O que já existe (pontos de apoio)

- Posts: `create_discussion`, `update_discussion` (limite `max_edits = 2` para post público), `pin_discussion`
  (só admin ou mantenedor do espaço), em `apps/api/src/services/communities/discussions.py`.
- Regras de quem publica em cada espaço: `post_policy` / `post_usergroup_uuid` em
  `apps/api/src/services/communities/publicacao.py`.
- Caderno: Tempo com Deus por dia (`GET /notes/tcd/{date}`), notas do dia (`GET /notes/day/{date}`), busca
  e leitura de notas, publicação de nota como cópia num espaço (`publish_note` em
  `apps/api/src/services/notes/notes.py`, que copia as imagens). Conteúdo guardado como JSON do Tiptap;
  existe `tiptap_to_markdown` (parsing.py), mas **não** existe o caminho inverso.
- Sininho: `CommunityNotification` (`apps/api/src/db/communities/social.py`), com `kind` String(20).
- Agendador em processo: padrão de `services/communities/batepapos_scheduler.py` (laço asyncio iniciado em
  `startup_app`, liga/desliga por variável de ambiente, idempotente, "sem fila, sem cron").
- Elegibilidade: `consented_user_ids` (consentimento.py: versão vigente, não revogado, adulto, ainda membro).
- Bloqueios: `relation_ids` (bloqueios.py). Espaços restritos: `UserGroupResource`.
- Auditoria: `record_audit_event` (services/audit/audit.py).

## 6. Parte 1 — Posts programados e avisos (no app)

### 6.1 Modelo
Tabela nova `scheduled_post` (decisão da IA: o post **não** vira `discussion` antes da hora; assim nenhuma
consulta existente — feed, busca, contagens, analytics, webhooks — pode vazá-lo). Campos mínimos:
`id`, `scheduled_uuid`, `org_id`, `author_id`, `community_id`, `publish_at` (UTC), `title`, `content` (JSON
Tiptap), `label`, `source` (`texto` | `nota`), `note_id` (quando `source=nota`), `is_aviso`, `status`
(`pendente` | `publicando` | `publicado` | `cancelado` | `falhou`), `discussion_id` (depois de publicado),
`failure_reason` (curto, sem dados de terceiros), `created_via` (`app` | `mcp`), `connection_id` (quando via
MCP), `created_at`, `updated_at`. Migration nova; backup do banco antes do deploy.

### 6.2 Regras
- Horário digitado e mostrado em **America/Sao_Paulo**; guardado em UTC. Mínimo: 5 minutos à frente;
  máximo: 90 dias.
- Só o autor vê os próprios programados (lista "Programados"). Editar e cancelar livremente até sair; isso
  não consome o limite de edições.
- `source=texto`: o conteúdo é o que foi salvo no agendamento. `source=nota`: o conteúdo da nota é lido **na
  hora da publicação**, pelo mesmo caminho de `publish_note` (copia imagens); se a nota estiver na lixeira, o
  programado falha.
- Na hora de publicar, **tudo é revalidado** como se a pessoa estivesse publicando agora: membro da org,
  regra de publicação do espaço, espaço ainda legível, moderação/suspensão; para aviso, ainda ser admin ou
  mantenedor do espaço. Se falhar: `status=falhou` e notificação no sininho do autor ("Seu post programado
  não foi publicado"), sem detalhes de terceiros.
- Publicação usa o mesmo serviço da tela (`create_discussion` e, para aviso, `pin_discussion`), para que
  rastreio, webhooks, menções e regras sejam as mesmas.

### 6.3 Agendador
Laço no padrão do `batepapos_scheduler`: tique de 30 s, liga por variável de ambiente, atraso inicial.
Pega pendentes com `publish_at <= agora`, faz a transição `pendente → publicando` com UPDATE condicional
(só um processo vence), publica e marca `publicado` ou `falhou`. Atraso aceitável: até 1 minuto. Se a API
estiver fora do ar na hora, publica assim que voltar (sem limite de atraso), na ordem de `publish_at`.

### 6.4 Aviso
- Só quem é admin ou mantenedor daquele espaço (mesma checagem de `pin_discussion`) vê a opção "Publicar
  como aviso".
- Ao sair (imediato ou programado): cria o post, fixa e notifica.
- Destinatários = quem consegue ler o espaço: espaço fechado por grupo → membros dos grupos ligados;
  espaço ligado a curso → inscritos; espaço aberto → membros da org. Sempre menos o autor e menos quem tem
  bloqueio com o autor (qualquer sentido). Menores **recebem** o aviso (são membros do espaço).
- Notificação nova no sininho, `kind="aviso"`, apontando para o post. Inserção em lote.
- O aviso fica fixado até um líder desafixar (comportamento atual de fixar).
- Limite: 3 avisos por espaço por dia (somando app e MCP).

### 6.5 Telas
- Composer de post: opção "Programar" com data e hora (horário de Brasília); para líder, caixa "Publicar
  como aviso" (fixa e notifica todos os membros).
- Lista "Programados" (acessível do perfil/menu e dentro do espaço): título, espaço, data e hora, status,
  editar, cancelar. Falhas aparecem com o motivo genérico.
- Sininho: item de aviso ("Novo aviso em {espaço}").
- i18n pt, en, es; celular primeiro.

## 7. Parte 2 — Conexão de assistentes e MCP

### 7.1 Onde roda
O app ASGI do SDK é montado na API FastAPI. Endpoint MCP (Streamable HTTP) em `/mcp`; rotas OAuth do SDK
(metadados `.well-known`, `/authorize`, `/token`, `/register`, `/revoke`). A URL pública precisa ficar sob o
domínio público do Discipulei e os metadados `.well-known` precisam ser alcançáveis onde o padrão exige
(raiz do domínio do emissor e do recurso) — ver §10, item a verificar pelo builder.
Versão do SDK: a estável mais recente compatível com o Python do projeto, fixada em `pyproject.toml`.

### 7.2 Autorização (OAuth)
- Implementação do provedor de autorização do SDK guardando no banco: clientes registrados, códigos de
  autorização, tokens de acesso e de renovação (tokens **só como hash**), cada um ligado a uma **conexão**.
- PKCE obrigatório; cadastro dinâmico de cliente ligado (o Claude usa).
- `/authorize` leva à tela do site **"Conectar assistente"** (exige login normal do Discipulei).
- Token de acesso: 1 hora. Token de renovação: 30 dias, trocado a cada uso.
- A conexão fica presa à organização do site em que a pessoa autorizou (em produção há uma só, a do
  Discipulei). Toda ferramenta opera nessa org; não há parâmetro de org.
- O nome do assistente vem do cadastro do cliente e é **não confiável**: a tela mostra "se apresenta como
  {nome}" e o domínio de retorno.

### 7.3 Áreas (escopos)
| Área (na tela) | Escopo | Permite |
|---|---|---|
| Ler o Caderno | `caderno.ler` | Tempo com Deus por dia, notas do dia, buscar e ler notas (não lixeira). |
| Ler e editar meus posts | `posts.meus` | Listar e ler os próprios posts publicados e os programados; editar os próprios posts publicados (conta no limite de edições). |
| Publicar e agendar | `posts.publicar` | Listar espaços onde a pessoa pode publicar; publicar agora ou programar (texto ou nota do Caderno); editar e cancelar programados; anexar imagem. |
| Avisos | `avisos.publicar` | Publicar ou programar aviso nos espaços em que a pessoa é admin ou mantenedora. Só aparece na tela para quem é líder de algum espaço. |

Nenhuma área permite excluir nada.

### 7.4 Elegibilidade
- Na tela de conectar: só quem está em `consented_user_ids` (adulto, aceite vigente, membro). Os demais veem
  uma mensagem explicando que a conexão de assistentes é para adultos com o aceite em dia, sem opção.
- **A cada chamada** da MCP: conexão ativa + pessoa ainda elegível + não suspensa. Se deixou de ser
  elegível, a chamada é recusada e a conexão é desativada (aparece como "desconectada" na tela).

### 7.5 Tela "Assistentes conectados"
Nas configurações do perfil: para cada conexão, nome com que o assistente se apresenta, áreas liberadas,
conectado em, último uso. Botão **Desconectar**: revoga todos os tokens da conexão na hora. Mudar áreas =
desconectar e conectar de novo (decisão da IA, mais simples).

### 7.6 Ferramentas MCP
Nomes e descrições em português. Entradas de texto em **Markdown**, convertidas para o JSON do Tiptap no
servidor (conversor novo; subconjunto: parágrafos, títulos, negrito, itálico, listas, citações, links). Saídas
de texto em Markdown (`tiptap_to_markdown`).

| Ferramenta | Escopo |
|---|---|
| `caderno_tempo_com_deus(data)` | caderno.ler |
| `caderno_notas_do_dia(data)` | caderno.ler |
| `caderno_buscar(texto)` | caderno.ler |
| `caderno_ler_nota(nota)` | caderno.ler |
| `meus_posts(espaco?, limite?)` | posts.meus |
| `ler_post(post)` (só os próprios) | posts.meus |
| `editar_post(post, titulo?, texto?, imagem_base64?, tipo?)` | posts.meus |
| `meus_programados()` | posts.meus |
| `espacos_onde_posso_publicar()` | posts.publicar |
| `publicar_post(espaco, titulo, texto, quando?)` | posts.publicar |
| `publicar_nota_do_caderno(nota, espaco, quando?)` | posts.publicar **e** caderno.ler |
| `editar_programado(programado, titulo?, texto?, quando?)` | posts.publicar |
| `cancelar_programado(programado)` | posts.publicar |
| `anexar_imagem(programado, imagem_base64, tipo)` | posts.publicar |
| `publicar_aviso(espaco, titulo, texto, quando?)` | avisos.publicar |

- `quando` ausente = publica agora; presente = programa (horário de Brasília, ISO 8601).
- As ferramentas só devolvem dados da própria pessoa e nomes de espaços; nunca conteúdo ou nomes de
  terceiros (comentários, outros autores). Reduz exposição de privacidade e injeção de instruções via conteúdo
  alheio.
- `editar_post` com texto e/ou imagem na mesma chamada conta **uma** edição no limite de edições: revisar o
  texto e pôr a imagem num post já publicado gasta uma edição, não duas.
- `editar_programado(texto=...)` num programado de `source=nota` troca para `source=texto` (o conteúdo
  passa a ser o texto revisado e deixa de seguir a nota); a resposta da ferramenta avisa isso.
- Imagem de programado: guardada no armazenamento de anexos que já existe, ligada ao programado, e copiada
  para o post na publicação (mesmo caminho de `publish_note`). Cancelado ou falhou: a imagem é apagada por
  uma limpeza periódica de órfãos.
- `publicar_nota_do_caderno` nunca devolve o texto da nota; devolve só o identificador do post/programado.
- Imagem: só base64 (sem buscar URL, para não abrir SSRF), png/jpg/webp, até 5 MB, mesma regra de anexos.
- Erros em português, curtos e acionáveis ("Você não pode publicar neste espaço", "Limite de edições atingido").

### 7.7 Limites (decisão da IA; o builder pode ajustar com justificativa)
- Por pessoa, via MCP, por dia: 20 publicações/programações, 10 imagens.
- "Dia" = dia civil em America/Sao_Paulo. Publicações/programações e imagens contam no momento da chamada
  (ao programar, não ao sair); avisos contam pelo dia em que **saem**.
- Avisos: 3 por espaço por dia (§6.4).
- 60 chamadas por minuto por conexão.

### 7.8 Auditoria e transparência
- Toda escrita via MCP gera `record_audit_event` com a conexão.
- Sem marca pública "via assistente" no post (decisão da IA: a pessoa é a autora e autorizou).

## 8. Privacidade e segurança
- Liberar "Ler o Caderno" envia anotações devocionais privadas para o serviço de IA escolhido pela pessoa,
  fora do Discipulei. A tela de conectar diz isso com clareza antes do botão "Permitir".
- Tokens só como hash; nada de token em log.
- Proteção contra DNS rebinding e hosts permitidos configurados para o domínio de produção.
- Repositório público: nenhum segredo, domínio interno, IP ou ID real no código ou nos testes.

## 9. Decisões da IA (o dono pode mudar)
1. Post programado em tabela própria, não como `discussion` escondida.
2. Caderno só leitura pela MCP.
3. Nenhuma exclusão pela MCP.
4. Mudar áreas = reconectar.
5. Limites numéricos de §6.4 e §7.7.
6. Sem marca "via assistente".
7. Nota programada (`source=nota`) usa o conteúdo da nota na hora de publicar.
8. Ferramentas não devolvem conteúdo de terceiros.
9. Conexão presa à org em que foi autorizada.
10. `publicar_nota_do_caderno` exige também a área do Caderno.
11. Editar o texto de uma nota programada a congela como texto.
12. Texto + imagem numa edição de post publicado = uma edição só.
13. Contagem dos limites por dia civil de Brasília (§7.7).

## 10. Para o builder decidir ou verificar
- Como o tráfego público chega à API (domínio próprio ou proxy do Next/Coolify) e como expor `/mcp` e os
  `.well-known` exigidos pelo padrão OAuth/MCP.
- Como `create_discussion`/`pin_discussion` são chamados sem `Request` real no agendador (seguir o que o
  `batepapos_scheduler` já faz).
- Conversor Markdown → Tiptap sem dependência nova (se for inevitável, perguntar ao dono antes).
- Teste de ponta a ponta com o cliente do próprio SDK `mcp` (sem Claude real); MCP Inspector é ferramenta
  externa e só com ok do dono.
- Plano em duas partes: Parte 1 (§6) entregável sozinha; Parte 2 (§7) depois.

## 11. Pendências do dono [DONO]
- Texto da tela "Conectar assistente", especialmente o aviso do Caderno: revisão jurídica.
- Atualizar política de privacidade mencionando assistentes conectados.
- Backup do banco antes do deploy de cada parte (migrations novas).
Parte 1 implementada em 2026-12-21 na branch mcp-posts-programados; aguardando backup e deploy; ligar `DISCIPULEI_POSTS_PROGRAMADOS=1` no Coolify.

## Antes do deploy da Parte 2 [DONO]
- Backup do banco antes da migration c3e5a7b9d1f2.
- Rodar a migration (upgrade e downgrade) uma vez em uma cópia do Postgres.
- Conferir à mão, em um ambiente local, as telas de conectar e de assistentes: pessoa não elegível, líder, não líder, redirecionamento ao tocar em Permitir, lista de conexões e desconectar.
- Definir as variáveis `DISCIPULEI_MCP=1` e `DISCIPULEI_PUBLIC_URL`.
- nginx, antes de ligar a flag: `location = /api/v1/mcp` com `proxy_buffering off; proxy_http_version 1.1; proxy_set_header Connection "";`. O bloco já está em `docker/nginx.conf` (copiado para a imagem pelo `Dockerfile`); se a produção usar outro proxy na frente (Coolify/Traefik ou nginx próprio), aplicar o mesmo lá.
- `DISCIPULEI_PUBLIC_URL` precisa ser só a origem https, sem caminho e sem barra no fim (ex.: `https://exemplo.test`).
- O endereço da MCP só funciona no host de `DISCIPULEI_PUBLIC_URL` (um host só; outros domínios ou apelidos são recusados).
- Revisão jurídica do texto da tela de conectar e da política de privacidade.

Parte 2 implementada em 2026-12-22; ligar `DISCIPULEI_MCP=1` e `DISCIPULEI_PUBLIC_URL` no Coolify após backup; texto da tela de conectar aguarda jurídico.
