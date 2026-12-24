# Versículo do dia — desenho

Aprovado pelo dono em 24/12/2026 (conversa). Desenho curto.

## Por quê

Quem chega da Bíblia da YouVersion espera abrir o app e ver um versículo solto, diferente a cada dia.
O pedido é familiaridade: o mesmo hábito, e de preferência o mesmo versículo do app que a pessoa já usa.
A passagem de Marcos com pergunta (PR #23) continua como um segundo momento, logo abaixo.

## O que é

- Um cartão "Versículo do dia" no topo da tela Hoje, antes do cartão da passagem.
- Mostra o texto do versículo na versão que a pessoa usa no leitor, a referência, "Ler o capítulo" e "Anotar".
- "Anotar" abre o Tempo com Deus do dia com a citação, pelo mesmo caminho do cartão da passagem.

## Abordagens consideradas

1. **Só o versículo do dia da YouVersion.**
   - Vantagem: é o mesmo versículo do app deles.
   - Problema: depende da chave e da API. Se falharem, o dia fica vazio.
2. **Só uma lista própria de 365.**
   - Vantagem: independe de terceiros.
   - Problema: perde a familiaridade e alguém precisa manter a lista.
3. **Os dois, escolhida pelo dono.** A referência vem da YouVersion e a lista própria é a reserva.

## Como funciona

- **A referência do dia.** O servidor consulta `GET /v1/verse-of-the-days/{dia}` da YouVersion Platform API.
  - `dia` é o dia do ano, de 1 a 366, contado em America/Sao_Paulo.
  - Usa a chave `YOUVERSION_API_KEY` que já existe.
  - Da resposta só se usa `passage_id`. A imagem (`image_id`) não é usada: o visual é próprio.
- **A reserva.** Quando não dá para usar a resposta da YouVersion, vale o item do dia na lista própria `versiculos_do_dia.json`. Isso inclui:
  - chave ausente;
  - erro HTTP ou rede;
  - teto diário atingido;
  - `passage_id` que não seja um versículo ou um trecho curto de um capítulo só.
- **Cache no servidor, por dia.**
  - Resultado da YouVersion: vale até o fim do dia.
  - Reserva por falha: vale 30 min, depois tenta a YouVersion de novo.
  - Nada vai para disco ou banco.
- **O texto.** Nunca vem do endpoint novo. O navegador lê o texto pelo mesmo caminho do leitor e do cartão da passagem:
  - o proxy da API, com o cache, as regras de licença e o crédito da versão já existentes;
  - "Anotar" com versão licenciada guarda só a referência.
- **Endpoint.** `GET /api/v1/biblia/versiculo-do-dia` devolve `{ dia: "AAAA-MM-DD", ref: "JHN.3.16", fonte: "youversion" | "lista" }`.
  - É público, como as outras rotas de `/biblia`.
  - Não leva texto bíblico, nome de pessoa nem a chave.
- **Lista de reserva.**
  - 366 referências, uma por dia do ano.
  - Cada uma é um versículo, ou até 3 seguidos do mesmo capítulo.
  - Sem repetição.
  - Montada a partir de listas públicas de versículos populares e dos versículos mais conhecidos.
  - A ordem é própria. A sequência do versículo do dia da YouVersion não é copiada, porque é curadoria deles.
  - Entra como **proposta**, com uma tabela de revisão para o dono. A escolha ministerial é dele.

## Fora do escopo

- Imagem do versículo.
- Compartilhar.
- Notificação.
- Versículo para quem não está logado.
- Escolher o versículo pelo painel do admin.

## Limites conhecidos

- A chamada real à YouVersion não é testada nesta sessão: a IA não lê a chave. Os testes usam respostas simuladas.
- Depois do deploy, o dono confere se aparece o mesmo versículo do app da YouVersion.
- Não se sabe se o versículo do dia da YouVersion varia por idioma. A chamada vai sem parâmetro de idioma.
