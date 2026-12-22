# Termos de uso, política de privacidade e exclusão de conta (N60) — design

Data: 22/12/2026. O dono pediu em 22/12/2026 e as decisões foram tomadas na mesma conversa.
O código parte da branch `discipulei` (a base do fork; não existe `main`).

## Intenção e por quê

Hoje o login e o cadastro dizem "Ao continuar, concorda com os Termos de serviço e Política de privacidade". Os links apontam para os textos da LearnHouse Inc. (`learnhouse.io/terms`, `/privacy`) e não para os do Discipulei. Quem se cadastra "aceita" um contrato que não é o do serviço que está usando.

A Play Store exige três coisas: termos e política próprios, um endereço público e estável para a política, e um jeito de pedir a exclusão da conta pelo app e pela web. A LGPD trata convicção religiosa como **dado sensível** (art. 5º, II). Para dado sensível, a lei pede consentimento específico e em destaque (art. 11, I). Um app de discipulado trata esse dado o tempo todo: notas, posts e desafios.

O dono decidiu em 22/12 que a idade mínima é **16 anos**. Quem tem 16 ou 17 anos usa o app com as ressalvas que já existem: não aparece em Pessoas e não liga a leitura completa.

## Metas

1. Páginas públicas `/termos` e `/privacidade` com os textos do Discipulei, cada uma com número de versão e data.
2. O cadastro pede **mês e ano de nascimento** e tem a caixa "Li e aceito os Termos de uso e a Política de privacidade". Também tem uma **linha em destaque e separada** de consentimento para o dado de fé (art. 11). Quem tem menos de 16 anos não consegue criar conta.
3. Contas antigas, e contas criadas por outros caminhos (Google e link mágico), aceitam e informam a idade antes de publicar. Quem já informou a idade no aceite das Pessoas visíveis (N55) não precisa informar de novo.
4. Quando o texto muda de versão, todos aceitam de novo.
5. **Conta antiga com menos de 16 anos fica bloqueada.** A pessoa vê uma tela explicando e pode pedir a exclusão. Ela volta a usar o app quando fizer 16 anos, porque a idade fica guardada.
6. **Pedido de exclusão de conta**: um botão nas configurações e uma página pública `/excluir-conta`. Um administrador conclui o pedido.
7. **A exclusão apaga tudo** o que é da pessoa (lista abaixo). Fica só um registro mínimo do pedido.
8. Os links do rodapé legal (login, cadastro e rodapés do app) passam a apontar para os textos do Discipulei. O link "Código-fonte" (AGPL §13) continua.

## Fora do escopo

- **Os textos jurídicos finais.** O builder escreve um **rascunho** dos dois textos e marca no topo de cada um "PROPOSTA — o dono revisa e decide (ideal: revisão de advogado)". Os dados que só o dono tem ficam como marcadores visíveis `[DONO: …]`: quem é o controlador (nome ou CNPJ), o e-mail do encarregado de dados, o foro e o prazo de exclusão.
- Exclusão feita direto pela própria pessoa, sem administrador.
- Edição dos textos pelo painel. Uma nova versão do texto sai por commit e deploy.
- Prova de idade com documento. Vale a idade declarada.
- Consentimento dos pais. A idade mínima de 16 anos dispensa o caso de criança (art. 14, §1º, que vale até 12 anos). Para adolescentes, vale o princípio do melhor interesse, que já é aplicado pelas ressalvas da N48/N55.

## O que não pode acontecer (antimetas)

- Publicar sem aceite atual por **qualquer** caminho: web, app, API ou assistente (MCP).
- A exclusão deixar notas do Caderno, posts, imagens ou o dado de fé no banco ou no armazenamento de arquivos.
- Um texto novo entrar no ar sem forçar o novo aceite.
- O consentimento do dado de fé virar parte invisível do "Li e aceito".
- O bloqueio de menor de 16 apagar a conta sozinho. Apagar só acontece por pedido, que um administrador conclui.

## Decisões do dono (22/12)

| Tema | Decisão |
|---|---|
| Idade no cadastro | Pedir mês e ano de nascimento; menor de 16 não entra |
| Conta antiga com menos de 16 | Bloquear, com opção de pedir exclusão |
| Exclusão | Pedido que um administrador conclui |
| Conteúdo publicado na exclusão | Apagar tudo (posts, comentários, reações) |
| Onde fica o texto | No código, com versão |
| Contas antigas | Aceitam antes do primeiro post |

## Formas de construir consideradas

- **A) Texto no código, com versão (escolhida).** Arquivos markdown no repositório, exibidos em `/termos` e `/privacidade`. Cada versão tem número e data. O aceite, a idade e os pedidos ficam no banco, e a trava fica no servidor. Ganhos: dá para provar qual texto estava valendo em cada data (pelo histórico do git), cada mudança passa por revisão e há menos para construir. Custo: o dono não edita o texto sozinho.
- **B) Texto editável no painel.** O dono edita sem desenvolvedor, mas é preciso construir editor, histórico e publicação. Termo muda raramente e cada mudança é um ato jurídico, então a facilidade de editar aumenta o risco de uma mudança sem revisão. Descartada.
- **C) Texto hospedado fora (Notion ou Docs).** É a mais barata, mas o aceite não fica preso à versão lida, o link pode mudar e a Play pede um endereço estável. Descartada.

## Como funciona

### Textos e versões

- `apps/web/content/legal/termos.md` e `privacidade.md`. Cada arquivo tem `versao` (número inteiro) e `vigente_desde` (data) no cabeçalho.
- A versão vigente de cada texto também fica numa constante na API. Um teste confere que a API e o web estão em sincronia. É o mesmo padrão da paridade de ícones da N59.
- As páginas `/termos` e `/privacidade` são públicas, renderizadas no servidor e indexáveis. Elas existem em toda organização ou domínio (passam pelo proxy multi-tenant). O texto é o mesmo para toda a plataforma.

### Aceite

- Uma tabela nova de aceite, criada por migration. Cada linha guarda o usuário, a versão dos termos, a versão da privacidade, se a pessoa consentiu com o dado de fé e a data e hora. Cada novo aceite gera uma linha nova; nenhuma é sobrescrita, para manter o histórico.
- O aceite é **por usuário**, não por organização, porque o operador é um só.
- "Aceite atual" significa as duas versões iguais às vigentes **e** o consentimento do dado de fé marcado. Sem esse consentimento não há uso, porque o app trata dado de fé o tempo todo. O texto explica isso.
- A idade usa o campo `user.birth_month` (AAAA-MM), que já existe. A regra dos 16 anos é uma função pura, ao lado de `is_adult` em `consentimento.py`, com a mesma lógica conservadora do mês. Mês desconhecido conta como "não informado", e a pessoa precisa informar.
- **Cadastro por e-mail**: a rota de criação de usuário passa a exigir o aceite atual e o `birth_month`. Com menos de 16 anos, a rota devolve 422 com mensagem própria e não cria a conta. A tela de cadastro ganha os campos de mês e ano, a caixa "Li e aceito", com links que abrem os textos, e a linha do dado de fé.
- **Google e link mágico**: a conta nasce sem aceite. Contas criadas depois do deploy veem a tela de aceite logo no primeiro acesso, antes de qualquer coisa. Decisão do builder, aprovada no design: sem isso, uma pessoa de 14 anos entraria pelo Google e leria a comunidade.
- **Contas antigas** (criadas antes do deploy): leem normalmente. Na primeira tentativa de escrever, a trava as leva à tela de aceite.

### A trava (no servidor)

- Uma dependência ou função única, chamada em toda ação de escrita **da comunidade**: criar ou editar post, comentar, reagir, votar, confirmar presença na Agenda, seguir, denunciar e publicar pelo MCP.
- Sem aceite atual, a resposta é um erro com código próprio (por exemplo, 403 com `detail.code = "aceite_pendente"`). O web reconhece o código e abre a tela de aceite. Depois do aceite, a pessoa refaz a ação.
- O Caderno (notas privadas) **não** é travado para contas antigas. As notas são da própria pessoa, e travar arriscaria perda de trabalho offline. Contas novas já passam pela tela de aceite no primeiro acesso.
- Conta com idade informada abaixo de 16 anos fica em **estado bloqueado**. A API recusa leitura e escrita da comunidade e do Caderno com o código `conta_bloqueada_idade`. O web mostra uma tela fixa, com a explicação, o botão "Pedir exclusão da minha conta" e "Sair". Quando a idade passa de 16, a trava libera sozinha, porque a regra é calculada e não guardada.

### Pedido de exclusão

- Uma tabela nova de pedidos, criada por migration, com o usuário, a data do pedido, o estado (pendente, concluído ou cancelado), a data da conclusão e quem concluiu.
- **Pedir**: um botão nas configurações da conta e na tela de bloqueio. Uma página `/excluir-conta`, pública e sem login, explica o processo. Com login, ela mostra o botão; sem login, mostra o caminho de entrar ou o e-mail de contato `[DONO]`. A Play exige um link web. O pedido pede confirmação e é idempotente, então um segundo pedido devolve o que já existe. A pessoa pode cancelar enquanto o pedido estiver pendente.
- **Avisar**: os administradores da organização recebem um e-mail (Resend, como os e-mails da comunidade) e veem o pedido numa lista no painel.
- **Concluir**: um administrador clica em "Concluir exclusão", com confirmação forte, e roda a **exclusão completa** abaixo. O texto promete um prazo (proposta: 15 dias, `[DONO]` confirma).

### Exclusão completa ("apagar tudo")

- É um serviço novo. Ele não reaproveita `anonymize_user` como está: hoje essa função troca nome, e-mail e foto, mas mantém posts, comentários e notas.
- Ele apaga tudo o que pertence à pessoa:
  - posts, comentários, reações e votos;
  - notas, coleções, marcas na Bíblia e anexos do Caderno;
  - imagens e arquivos enviados, no armazenamento de arquivos;
  - presença confirmada na Agenda, notificações, quem ela segue e quem a segue, bloqueios e preferências;
  - perfil e aceite da N55, tokens de API e MCP, sessões e MFA.
- Por fim, ele apaga ou anonimiza a linha do usuário.
- **Regra de segurança (teste obrigatório)**: um teste percorre o metadata do SQLModel. Toda tabela com chave estrangeira para `user.id` precisa ter uma regra registrada no serviço (apagar, cascata do banco ou anonimizar, com o motivo). Uma tabela nova sem regra faz o teste falhar. Assim, nenhuma tabela futura escapa da exclusão.
- **Fica só**: o registro do pedido (datas e estado, sem conteúdo) e o registro de auditoria `user_anonymized`, que já existe. Eles provam que a exclusão foi feita. Denúncias feitas por outras pessoas contra essa conta ficam, sem o nome dela.
- **Respostas de outras pessoas a um post apagado**: somem junto com o post, porque fazem parte dele. Comentários de outras pessoas em posts alheios continuam.

### Rodapé legal

- `LegalFooters.tsx` passa a usar `/termos` e `/privacidade` do próprio domínio. Os textos pt-BR do rodapé mudam para "Ao continuar, você concorda com os Termos de uso e a Política de privacidade do Discipulei".
- Os outros idiomas usam o texto em inglês, com Discipulei no lugar de LearnHouse. Traduzir os demais idiomas fica para o builder.

### Decisões do design (revisão do builder, 22/12)

Estas decisões são do design, não do dono, e o dono pode mudar qualquer uma.

1. **Quem conclui a exclusão.** O usuário é global e os papéis são por organização. O pedido é global e não tem `org_id`. O aviso, por e-mail e na lista do painel, vai para os administradores de todas as organizações de que a pessoa faz parte. Quando a pessoa está em **uma** organização só, que é o caso do Discipulei hoje, qualquer administrador dela conclui. Quando está em mais de uma, só o superadmin da plataforma conclui. Assim, um administrador nunca apaga alguém de outra organização.
2. **Conteúdo do LearnHouse que outras pessoas usam** (cursos, trilhas, desafios, grupos, boards compartilhados, `resource_authors`). Esse conteúdo **não é apagado**: a autoria passa para a organização ou fica anônima. É apagado tudo que é **pessoal ou publicado pela pessoa na comunidade**: posts, comentários, reações, Caderno, arquivos, perfil, gerações de IA pessoais e progresso em cursos. O registro de regras do teste de metadata diz, tabela por tabela, se a linha é apagada ou anonimizada, com o motivo.
3. **A linha `user` é anonimizada, não apagada.** Os dados pessoais são limpos como em `anonymize_user`, e o e-mail original fica livre para um novo cadastro. Assim o pedido, a auditoria e as denúncias de terceiros continuam com chave válida.
4. **Arquivos.** O serviço apaga do armazenamento todo arquivo apontado pelos registros que ele apaga (anexos, imagens de posts, avatar). Os backups do banco seguem o próprio ciclo de retenção. A política diz isso, com o prazo `[DONO: retenção dos backups]`.
5. **O que a trava cobre.** **Todo endpoint de escrita da comunidade** (routers de communities, social, batepapos/Agenda, moderação do lado do membro, upload de mídia da comunidade) e o MCP. A trava entra no nível do router, para que um endpoint novo nasça já travado. Tokens de API e MCP de uma conta sem aceite também são barrados, porque agem em nome da pessoa.
6. **Fonte da idade.** Vale só `User.birth_month`. O aceite N55 já grava a idade ali.
7. **Conta nova (Google ou link mágico) sem aceite** não lê nem escreve nada da comunidade nem do Caderno até aceitar e informar a idade. O app Android é o próprio web dentro do Capacitor, então o fluxo é o mesmo. Conta antiga continua lendo e só cai na tela ao escrever.
8. **Nova versão do texto** pede o aceite completo de novo, incluindo a linha do dado de fé. A idade já informada não é pedida outra vez.

## Restrições

- Mudança de schema só por migration (Alembic), com `down_revision` encadeado na base `discipulei` no momento do plano. Se outros PRs entrarem antes, o plano faz rebase.
- Nenhum segredo em arquivo versionado. Repositório público: sem nome de pessoa, IP ou IDs.
- Nada de dependência nova sem perguntar ao dono. Para o markdown, usar o renderizador que o web já tem.
- Uma sessão de IA nunca toca dado real nem produção.
- Antes do deploy, o dono faz o backup do banco (há migration nova).
- A **exclusão completa é irreversível**. O botão de concluir exige confirmação digitada no painel e só administradores da organização podem usá-lo.

## Fica com o builder

- Nomes de tabelas, colunas e rotas, e o formato exato dos códigos de erro.
- A lista concreta de tabelas da exclusão, com o teste de metadata como garantia.
- O desenho das telas (aceite, bloqueio, pedido), seguindo os componentes que já existem e o tom do app.
- O rascunho dos dois textos jurídicos, com os marcadores `[DONO: …]`, cobrindo: quem trata os dados; quais dados; para quê; a base legal de cada finalidade (inclusive o art. 11 para o dado de fé); com quem são compartilhados (hospedagem, e-mail, provedores de IA do Plus quando houver); os direitos do titular (art. 18) e como exercê-los; idade mínima de 16 anos e regras para 16 e 17; retenção e exclusão; cookies; e como as versões mudam.
