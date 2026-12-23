# Pessoas visíveis por padrão, no modelo do Substack (N55) — design

Data: 12/12/2026. Pedido do dono em 11/12/2026; decisões de desenho tomadas em conversa em 12/12/2026.
Branch de origem do código atual: `discipulei` (a base do repositório; não existe `main` no fork).

## Intenção e por quê

Hoje a comunidade tem muitas pessoas cadastradas, mas a página Pessoas mostra só 2, porque o perfil nasce **desligado** (N39/N23). Isso reduz a **prova social** e o **senso de pertencimento**: quem chega acha que a comunidade está vazia. O dono quer que toda pessoa cadastrada apareça, no modelo do **Substack** (referência primária), com poucos elementos úteis do Instagram, respeitando as particularidades do Discipulei (comunidade cristã, dado religioso sensível, ministério com jovens).

## Metas

- Toda pessoa cadastrada tem um **perfil visível** para membros logados da comunidade: foto (ou inicial), nome, bio curta e **número de seguidores**.
- **Busca de pessoas** e **descoberta** (quem você segue segue, novos membros, quem participa dos seus espaços), sem ranking por popularidade e sem anúncios.
- Interruptores do que a pessoa mostra além do cartão básico (ver "Decisões").
- Conformidade: aviso e aceite específicos antes de aparecer; idade no cadastro; menores fora da busca e da descoberta.

## Não metas

- Perfil escondido ou privado, com pedido de seguir (descartado pelo dono: "sem perfil escondido, o mais parecido possível com o Substack"). A única exceção é a **revogação do aceite** (ver "Decisões do dono", 8): escolha ativa da pessoa, nunca padrão. Outras saídas: sair da comunidade ou apagar a conta.
- Perfil visível a visitantes sem login ou indexável no Google.
- Mensagens diretas (A8 da N53, vale quando existir a Rede).
- "Silenciar sem bloquear" (A9 da N53).
- Ranking por popularidade, anúncios, "pessoas mais seguidas".

## Anti-metas (seria falha mesmo funcionando)

- Aparecer alguém sem o aceite registrado.
- Menor de idade, ou pessoa sem idade informada, aparecer na busca ou na descoberta.
- Pessoa bloqueada (N53) aparecer para quem bloqueou, ou o contrário.
- Revelar, sem a pessoa ter escolhido, em quais espaços fechados ela participa.
- A lista parecer vazia porque o aceite trava todos (ver "Subida esperada").

## Restrições

- Só para membros logados da organização. Perfil de uma org nunca aparece em outra.
- LGPD: participar de uma comunidade cristã revela convicção religiosa (dado sensível, art. 5º II e art. 11). Exige **aceite específico e destacado**, com registro. Menores: art. 14 e ECA.
- Segue a N53: bloqueio vale nos dois sentidos (`relation_ids`); perfil oculto pela moderação continua sumindo para todos, menos o dono.
- Contagem de **seguidores** passa a ser pública para logados (revisa a N22 só neste ponto). As contagens de reações (Amém, Orando etc.) continuam **só para o autor**.
- Mudança de schema só por migração; backup do banco antes do deploy, feito pelo dono. Sessão de IA nunca toca dado real nem produção.
- Gênero continua visível só à própria pessoa e aos admins (N31, N42); a busca não filtra por gênero.

## Abordagens consideradas

- **A. Estender `community_profile` e a página Pessoas.** Menor caminho; mexe numa tabela em produção (exige migração e backup).
- **B. Perfil público novo, separado.** Mais seguro para produção, mas cria dois conceitos de perfil e conflita com a N39.
- **C. A em três etapas.** Cada etapa pode ir para produção sozinha; a primeira já resolve "só aparecem 2".

**Escolhida pelo dono: C (A em três etapas).** Status do documento: **fechado em 12/12/2026, aguardando aprovação do dono**.

## Decisões do dono

1. Modelo Substack: perfil sempre existe e é visível a logados; sem perfil escondido.
2. Sempre visíveis: foto (ou inicial), nome, bio, número de seguidores (seguidores públicos para logados; reações seguem só para o autor).
3. Interruptores da pessoa: "Espaços e grupos em que participo" (padrão: **ligado** para espaços abertos, **desligado** para os fechados), "O que reagi" (padrão **desligado**), "Quem eu sigo" (padrão aprovado pelo dono em 12/12; ver "Decisões minhas" para o valor).
4. Descoberta: quem você segue segue, novos membros, quem participa dos seus espaços; sem ranking nem anúncios. Do Instagram, só "sugerido para você".
5. Aceite específico no cadastro; quem já está cadastrado vê o aviso no próximo acesso e passa a aparecer ao aceitar.
6. Menores fora da busca e da descoberta; o perfil existe, mas só aparece para quem já o conhece.
7. Seguir continua sem pedido de aprovação.
8. **Revogação do aceite (decidido em 12/12, opção b):** a pessoa pode "retirar meu aceite" a qualquer momento. O perfil volta a ficar invisível (some da lista, da busca e das sugestões; quem já o seguia continua seguindo), os dados são mantidos, e ela pode aceitar de novo. A tabela de aceite guarda `revoked_at`; só vale o último estado. É a única forma de esconder o perfil.
9. **Menores (decidido em 12/12, opção a):** menor de 18 anos, ou sem idade informada, **não aceita** o aviso e **não tem perfil na lista**, na busca nem na descoberta. O perfil só abre por link direto de quem já o conhece. O fluxo de consentimento do responsável (art. 14) fica fora desta entrega, para tratar com o jurídico depois.

## Decisões minhas (o dono pode mudar)

- **"Quem eu sigo": padrão ligado.** O Substack mostra isso; o aviso de aceite avisa. É a leitura mais fiel do pedido, mas revela quem a pessoa acompanha.
- **Idade guardada como mês e ano de nascimento** (`birth_month`, formato `AAAA-MM`), não a data completa, por minimização. Maior de idade = 18 anos completos, calculado de forma conservadora (na dúvida, trata como menor).
- **Pessoa sem idade informada** é tratada como menor para busca e descoberta, até informar. O aviso do primeiro acesso pede a idade junto com o aceite.
- **O aceite é por organização** (uma linha por pessoa e org), com versão do texto aceito. Mudar o texto pede novo aceite.
- **Visibilidade = aceite registrado.** Antes do aceite, o perfil não aparece, e a página Pessoas só mostra quem já aceitou.
- **Quem aparece na lista "Todas":** quem aceitou e é adulto. Menores e sem idade não entram em Todas, na busca nem em sugestões; seu perfil abre por link direto e por quem já os segue.
- **Mínimo para mostrar contagem:** a contagem de seguidores é mostrada sempre (decisão do dono: opção 1, número real).

## Respostas da checagem do construtor (decisões minhas, o dono pode mudar)

- **Quem já tem `visible`:** a escolha antiga é ignorada. O dono decidiu que quem já está cadastrado passa a aparecer; `visible` deixa de ser lido para decidir a aparição (a coluna fica, sem uso, até uma limpeza futura) e a visibilidade vem do aceite. Os 2 perfis que já estão ligados também passam pelo aviso e pelo aceite.
- **Maioridade:** adulto a partir do mês seguinte ao do aniversário de 18 anos (com `AAAA-MM`, na dúvida trata como menor). A idade é declarada pela própria pessoa e não é verificada; ela pode corrigi-la depois, e a mudança vale na hora.
- **E-mail único aos cadastrados:** fora do escopo de construção. É só pendência do dono; a etapa 1 sai sabendo que a lista cresce conforme as pessoas voltam.
- **"Espaços e grupos":** só **comunidades** (espaços), nunca grupos de usuários; grupos restritos de gênero nunca são listados (N31, N42). "Espaço aberto" = comunidade sem grupo restrito vinculado. A checagem de leitura é **por espaço e por visualizador**.
- **Regra de grupo restrito:** o filtro `_Visibility` / `can_see` continua valendo na lista "Todas", na busca, nas sugestões e na descoberta.
- **Aviso e aceite:** tela que não bloqueia o uso da comunidade, mas que volta a cada acesso até a pessoa aceitar. Sem aceite, a pessoa continua usando o app e não aparece. A idade é pedida no cadastro por e-mail e no convite, e no aviso do primeiro acesso para quem entrou por OAuth ou já existe.
- **Texto do aviso:** a etapa 1 é construída com **texto provisório marcado como rascunho**; só vai para produção depois do texto final do dono e do jurídico.
- **Contagem de seguidores:** exclui quem tem relação de bloqueio com quem vê e quem a moderação ocultou; inclui os demais. Mostra só o número, nunca a lista.
- **"Novos membros":** quem aceitou nos últimos 30 dias (data do aceite).
- **"O que reagi":** lista os posts que a pessoa reagiu em espaços abertos que quem vê também pode ler, com o tipo da reação. Não muda a regra de contagem de reações só para o autor. Padrão desligado.

## Subida esperada (importante)

Como o aceite é obrigatório, **ninguém "liga" sozinho**: a lista cresce conforme as pessoas voltam e aceitam. Isso é correto do ponto de vista da LGPD, mas **não resolve de imediato o "só aparecem 2"**. Para acelerar, proposta (precisa de ok do dono, pois envia mensagem a pessoas): um e-mail único aos cadastrados avisando da mudança e pedindo para abrir o app. Sem isso a subida depende de quem abre o app.

## Etapas (cada uma pode ir para produção)

**Etapa 1: base legal e visibilidade.**
- Idade no cadastro e no primeiro acesso de quem já existe (`user.birth_month`, migração).
- Tabela de aceite (`community_profile_consent`: user_id, org_id, texto/versão, aceito em).
- Tela de aviso e aceite no próximo acesso, com idade.
- `community_profile.visible` passa a ser decidido pelo aceite: perfil visível por padrão para quem aceitou; página Pessoas lista quem aceitou e é adulto.
- Seguidores públicos para logados em `PersonRead`.
- "Retirar meu aceite" (e aceitar de novo) nas configurações do perfil; `revoked_at` na tabela de aceite.

**Etapa 2: busca e descoberta.**
- Busca por nome e usuário (hoje já existe em `/social/people?q=`; manter e reforçar).
- Sugestões: quem você segue segue, novos membros, quem participa dos seus espaços abertos. Sem ranking. Menores e sem idade fora; bloqueados fora.
- "Sugerido para você" na página Pessoas.

**Etapa 3: interruptores.**
- Colunas em `community_profile` para os três interruptores, com os padrões acima.
- O perfil mostra "Espaços e grupos", "O que reagi" e "Quem eu sigo" conforme os interruptores.
- Espaços fechados nunca aparecem sem o interruptor; mesmo ligado, só os espaços que quem vê também pode ler.

## O que sobra para o construtor

Nomes de colunas e rotas, texto exato do aviso (revisado pelo dono e pelo jurídico), design visual do cartão e da tela de aviso, ordem das sugestões dentro das regras acima, testes.

## Pendências do dono e do jurídico

- **[DONO, com apoio jurídico]** Texto do aviso e do aceite; base legal final; consentimento do responsável para menores (fora desta entrega); confirmar que a revogação do aceite basta.
- **[DONO]** Enviar ou não o e-mail único aos cadastrados.
- **[DONO]** Backup do banco antes de cada etapa com migração (etapas 1 e 3).
- Decidido pelo dono em 12/12: seguidores públicos para logados (revisa a N22 só para seguidores).

Etapa 1 implementada em 14/12/2026 na branch pessoas-etapa1 (commit 50292af5); aguardando texto final do aviso, backup e deploy.

Etapa 2 implementada em 14/12/2026 na branch pessoas-etapa2; aguardando backup e deploy.
