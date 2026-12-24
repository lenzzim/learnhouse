# Passagem do dia — lista de Marcos para revisão

**PROPOSTA — o dono revisa e decide.** A divisão do texto e as perguntas são rascunho feito
por IA. Nada aqui é definitivo e nada é publicado enquanto `inicio` for `null`.

São 84 trechos, um por dia. O arquivo que vale é
`apps/api/src/services/passagem/lista.json`; esta tabela é uma cópia para leitura. Ao mudar um
trecho ou uma pergunta, mude no arquivo.

## Decisão do dono: o final de Marcos (16:9–20)

Marcos 16:9–20 é o chamado "final longo". Manuscritos antigos importantes terminam em 16:8, e
muitas edições marcam o trecho com nota ou colchetes. A escolha é sua.

- **Opção A (como está):** incluir 16:9–20, como um trecho próprio, o último da lista.
- **Opção B:** encerrar em 16:8. Para isso:
  1. em `lista.json`, apague o último item (`MRK.16.9-20`) e a vírgula no fim do item anterior;
  2. em `apps/api/src/tests/services/test_passagem_lista.py`, no teste
     `test_lista_de_marcos_cobre_o_livro_em_ordem`, troque
     `versos = livro_por_id("MRK").versos` por
     `versos = (*livro_por_id("MRK").versos[:-1], 8)`;
  3. apague a última linha da tabela abaixo. A lista passa a ter 83 trechos.

## Ao aprovar

Preencha `inicio` em `lista.json` (formato `AAAA-MM-DD`). O teste da lista exige `inicio` nulo,
para nenhuma data entrar sem a sua decisão: no mesmo commit, apague a linha
`assert lista.inicio is None` do teste.

## Notas sobre a divisão

- 9:1 foi junto com 9:2–13, porque um trecho não passa de um capítulo para outro nem fica com
  um versículo só.
- Episódios curtos foram unidos ao vizinho do mesmo capítulo (por exemplo, 1:9–13 e 12:35–40).

## Tabela

| Referência | Pergunta |
|---|---|
| Marcos 1:1–8 | O que você precisa arrumar hoje para abrir espaço para Deus na sua rotina? |
| Marcos 1:9–13 | Como a certeza de ser uma pessoa amada por Deus pode ajudar você a atravessar um tempo difícil? |
| Marcos 1:14–20 | O que você precisaria deixar de lado para seguir Jesus mais de perto nesta semana? |
| Marcos 1:21–28 | Que área da sua vida você quer entregar à autoridade de Jesus? |
| Marcos 1:29–34 | Quem perto de você precisa de ajuda, e como você pode levar essa pessoa até Jesus? |
| Marcos 1:35–39 | Onde e quando você consegue separar um tempo a sós para orar nesta semana? |
| Marcos 1:40–45 | O que você pediria a Jesus hoje, se chegasse até ele sem medo de sofrer rejeição? |
| Marcos 2:1–12 | Quem você poderia carregar em oração ou com um gesto prático nesta semana? |
| Marcos 2:13–17 | Com quem você pode se sentar à mesa, mesmo sendo alguém diferente de você? |
| Marcos 2:18–22 | Que costume antigo pode estar impedindo você de receber algo novo de Deus? |
| Marcos 2:23–28 | Como você pode receber o descanso desta semana como um presente de Deus? |
| Marcos 3:1–6 | Que bem você pode fazer hoje, mesmo que isso cause desconforto? |
| Marcos 3:7–12 | O que leva você a procurar Jesus neste momento da sua vida? |
| Marcos 3:13–19 | Como você pode reservar tempo para estar com Jesus antes de sair para servir? |
| Marcos 3:20–30 | Quando você julga depressa o que não entende, o que poderia ajudar a ouvir com mais calma? |
| Marcos 3:31–35 | Quem tem sido família para você na fé, e como você pode cuidar dessa relação? |
| Marcos 4:1–9 | Que tipo de terreno o seu coração tem sido ultimamente? |
| Marcos 4:10–20 | O que mais tem sufocado em você a palavra que ouve: preocupações, pressa ou distrações? |
| Marcos 4:21–25 | Como a luz que você recebeu pode iluminar alguém dentro da sua casa? |
| Marcos 4:26–29 | Onde você precisa confiar que Deus está fazendo crescer algo que ainda não aparece? |
| Marcos 4:30–34 | Que pequeno gesto de fé você pode plantar hoje? |
| Marcos 4:35–41 | Qual é a tempestade que você está enfrentando, e o que gostaria de dizer a Jesus sobre ela? |
| Marcos 5:1–20 | O que Deus já fez por você que vale a pena contar a alguém próximo? |
| Marcos 5:21–34 | Que dor antiga você gostaria de levar a Jesus hoje, do jeito que ela está? |
| Marcos 5:35–43 | Onde você precisa da companhia de Jesus quando algo parece não ter mais jeito? |
| Marcos 6:1–6 | Em que situações a familiaridade faz você deixar de esperar algo de Deus? |
| Marcos 6:7–13 | De que segurança você poderia abrir mão para depender mais de Deus? |
| Marcos 6:14–29 | Onde você precisa de coragem para manter o que é certo, mesmo com pressão à sua volta? |
| Marcos 6:30–44 | O que de pouco você tem nas mãos e pode oferecer para alimentar outras pessoas? |
| Marcos 6:45–52 | Quando o vento está contra, o que ajuda você a perceber que Jesus está por perto? |
| Marcos 6:53–56 | Como você pode facilitar para que alguém cansado ou doente se aproxime de Jesus? |
| Marcos 7:1–13 | Que hábito religioso seu precisa voltar a ter o coração junto? |
| Marcos 7:14–23 | O que tem saído do seu coração nas palavras e atitudes destes dias? |
| Marcos 7:24–30 | Por quem você quer continuar pedindo, mesmo quando a resposta parece demorar? |
| Marcos 7:31–37 | Em que você precisa que Jesus abra os seus ouvidos ou solte a sua voz? |
| Marcos 8:1–10 | Como lembrar das provisões que já recebeu pode mudar a sua preocupação de hoje? |
| Marcos 8:11–13 | O que ajuda você a dar o próximo passo quando não há um sinal claro? |
| Marcos 8:14–21 | O que você já viu Deus fazer e acaba esquecendo quando a falta aperta? |
| Marcos 8:22–26 | Onde você ainda enxerga de forma embaçada e precisa de um novo toque de Jesus? |
| Marcos 8:27–30 | Se alguém perguntasse hoje quem Jesus é para você, o que você responderia? |
| Marcos 8:31–38 | O que significa, na sua rotina, colocar a vontade de Deus acima do próprio conforto? |
| Marcos 9:1–13 | Como você pode criar silêncio para escutar Jesus em meio a tantas vozes? |
| Marcos 9:14–29 | Que pedido você pode fazer com sinceridade, mesmo com a fé misturada com dúvidas? |
| Marcos 9:30–32 | Que pergunta sobre a fé você tem receio de fazer, e com quem poderia conversar sobre ela? |
| Marcos 9:33–37 | Quem você pode acolher ou servir nesta semana sem esperar reconhecimento? |
| Marcos 9:38–41 | Como você pode reconhecer e incentivar o bem feito por quem não é do seu círculo? |
| Marcos 9:42–50 | O que você precisa cortar da rotina para não ferir a fé de alguém nem a sua própria? |
| Marcos 10:1–12 | Que atitude de cuidado e respeito pode fortalecer hoje um compromisso que você assumiu? |
| Marcos 10:13–16 | O que uma criança poderia ensinar a você sobre receber o que Deus oferece? |
| Marcos 10:17–31 | Qual é a coisa que você mais tem dificuldade de colocar nas mãos de Deus? |
| Marcos 10:32–34 | Como você pode acompanhar alguém que está caminhando em direção a um momento difícil? |
| Marcos 10:35–45 | Onde você pode trocar o desejo de aparecer pela disposição de servir? |
| Marcos 10:46–52 | Se Jesus perguntasse o que você quer que ele faça, qual seria a sua resposta? |
| Marcos 11:1–11 | O que você pode colocar à disposição de Jesus, mesmo que pareça simples? |
| Marcos 11:12–14 | Que fruto você gostaria que as pessoas encontrassem na sua vida? |
| Marcos 11:15–19 | O que tem ocupado o lugar da oração e precisa sair do caminho? |
| Marcos 11:20–26 | Há alguma mágoa que você gostaria de começar a entregar a Deus, no seu tempo? |
| Marcos 11:27–33 | Quando a verdade é incômoda, como você pode responder com honestidade em vez de se esquivar? |
| Marcos 12:1–12 | Como você tem cuidado daquilo que Deus confiou a você? |
| Marcos 12:13–17 | O que na sua vida leva a marca de Deus e precisa ser devolvido a ele? |
| Marcos 12:18–27 | Como a esperança no Deus dos vivos muda a maneira como você encara as perdas? |
| Marcos 12:28–34 | De que forma prática você pode amar hoje a Deus e a quem está ao seu lado? |
| Marcos 12:35–40 | Onde a preocupação com a aparência tem pesado mais do que a sinceridade? |
| Marcos 12:41–44 | Que oferta de tempo, atenção ou recursos custaria algo de verdade para você? |
| Marcos 13:1–8 | Em que você tem apoiado a sua segurança quando tudo ao redor parece instável? |
| Marcos 13:9–13 | O que pode sustentar você quando viver a fé se torna difícil? |
| Marcos 13:14–23 | Como você pode buscar discernimento antes de acreditar em tudo o que ouve? |
| Marcos 13:24–31 | Que palavra de Jesus você quer guardar como firme quando as coisas mudam? |
| Marcos 13:32–37 | O que ajudaria você a viver o dia de hoje com mais atenção à presença de Deus? |
| Marcos 14:1–11 | Que gesto generoso de amor a Jesus você pode fazer sem calcular demais? |
| Marcos 14:12–21 | Que pergunta sincera sobre si mesmo você precisa levar à presença de Jesus? |
| Marcos 14:22–26 | Como a entrega de Jesus por você pode virar gratidão no dia de hoje? |
| Marcos 14:27–31 | Onde a autoconfiança precisa dar lugar a um pedido de ajuda? |
| Marcos 14:32–42 | O que você precisa dizer a Deus com toda a franqueza antes de dizer “seja feita a tua vontade”? |
| Marcos 14:43–52 | Quando o medo aperta, o que ajuda você a não se afastar de quem precisa de você? |
| Marcos 14:53–65 | Como você pode permanecer fiel e sereno quando sofrer uma acusação injusta? |
| Marcos 14:66–72 | Que falha sua você pode levar a Deus, confiando que ainda há recomeço? |
| Marcos 15:1–15 | O que ajuda você a ouvir a consciência quando a maioria pensa diferente? |
| Marcos 15:16–20 | Como lembrar do que Jesus suportou muda o seu olhar sobre quem sofre humilhação? |
| Marcos 15:21–32 | Que peso de outra pessoa você pode ajudar a carregar nesta semana? |
| Marcos 15:33–41 | O que você faz quando Deus parece distante, e a quem pode pedir companhia? |
| Marcos 15:42–47 | Que ato discreto de coragem e cuidado está ao seu alcance hoje? |
| Marcos 16:1–8 | Qual é a pedra que parece grande demais e que você quer entregar a Deus? |
| Marcos 16:9–20 | A quem você pode levar, com palavras e atitudes, uma boa notícia nesta semana? |
