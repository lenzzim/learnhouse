# Busca ampla na Bíblia — desenho

Aprovado pelo dono em 24/12/2026 ("Aprovo, pode escrever a especificação e o plano da busca").

## Intenção

O dono quer achar um versículo por uma frase ou por termos, **mesmo que a frase
esteja em outra língua** ("mesmo que eu esteja lendo a Bíblia em português, se
eu buscar por um trecho em espanhol… ser capaz de achar, em português também")
e **mesmo que não seja exata** ("ou que se aproxime… seja na sequência ou não").

Hoje a busca (`apps/api/src/services/biblia/busca.py`) só procura na versão
escolhida e exige **todas** as palavras. "Deus amou **tanto** o mundo" não acha
João 3:16 na BLIVRE ("de tal maneira").

Sucesso: digitar um trecho em pt, en ou es, em qualquer ordem e com uma ou
outra palavra diferente, e ver o versículo na versão que se está lendo.

## Objetivos

- Buscar de uma vez nas 7 versões abertas já indexadas em `bible_verse`
  (pt: blivre, onbv, bpm; en: kjv, web; es: rv1909, vbl), cada uma com o
  dicionário do seu idioma.
- Aceitar resultados aproximados: todas as palavras primeiro, depois os que
  têm a maioria.
- Mostrar o texto na versão do leitor e dizer onde o versículo foi achado
  quando foi em outra versão.

## Não-objetivos

- Busca por sentido / paráfrase livre (embeddings, IA). É o caminho B, adiado.
- Árabe: não há versão árabe aberta no índice.
- Buscar nas versões licenciadas pelos provedores (YouVersion, API.Bible) no
  modo amplo: gastaria cota a cada busca.
- Mudar o índice, o comando `indexar-biblia` ou o banco.

## Anti-objetivos

- Uma busca que derruba a página (500) quando o SQL novo falha.
- Resultado aproximado na frente de um exato.
- Gastar cota da YouVersion/API.Bible a cada busca.

## Abordagens

- **A. Busca ampla sem IA (escolhida, caminho C fase 1).** Consulta em todas as
  versões abertas, mínimo de palavras, texto na versão do leitor. Sem
  dependência nova, custo zero.
- B. Busca por sentido com embeddings multilíngues (pgvector + provedor):
  acha paráfrases; exige extensão no banco de produção, provedor pago ou
  modelo local. Adiada; decisão do dono.
- C. A agora e B só se A não bastar — o que o dono escolheu.

## Desenho

### Regra de correspondência

- **Palavras vazias** (artigos, preposições: "o", "de", "al", "the") não
  contam. Saem antes do limite: `MAX_TERMOS` = 8 vale para as palavras que
  sobram, então uma frase longa colada não perde as palavras do fim por causa
  das vazias do começo. *(Decisão minha.)*
- `n` = palavras que contam **naquela versão**: termos simples da consulta
  que o dicionário da versão não reduz a nada. Por isso `n` (e o "{total}")
  pode variar de uma versão para outra. *(Decisão minha.)*
- **Frases entre aspas** continuam obrigatórias, na mesma versão que dá a
  contagem de palavras.
- **`-exclusão` vale por versículo**, não por versão: se qualquer versão
  aberta daquele versículo tem a palavra excluída, ele sai. Assim o leitor
  nunca vê a palavra que pediu para tirar. Total e páginas contam depois desse
  corte. *(Decisão minha.)*
- **Mínimo de palavras:** `n` se `n ≤ 2`; senão `ceil(0,6 × n)`.
- Um termo bate num versículo se a palavra **ou** qualquer variação/sinônimo
  dele bate (regra de hoje, por idioma).
- Cada versículo (livro, capítulo, verso) entra uma vez: vale a versão onde
  ele bateu mais palavras; empate pela maior relevância (`ts_rank_cd`), depois
  pela ordem de `VERSOES_ABERTAS`.
- **Ordem:** relevância = mais palavras primeiro, depois relevância, depois
  ordem canônica. `ordem=canonica` = Gênesis a Apocalipse, já filtrado pelo
  mínimo.
- Consulta que é referência ("Jo 3:16") segue indo direto ao leitor.

### Texto mostrado

- Leitor numa versão aberta → texto dessa versão.
- Leitor numa licenciada (NVI, ARA…) → texto da aberta do idioma
  (`ABERTA_DO_IDIOMA`), rotulado como hoje (`versao_texto`), clique abre na
  licenciada. Idioma sem aberta (árabe) → texto da versão onde foi achado.
- Se a versão de exibição não tem aquele versículo (numeração diferente) →
  texto da versão onde foi achado, rotulado com ela.
- Achado em outra versão que não a exibida → linha "Achado na {VERSÃO}: «…»"
  com o trecho dessa versão e as palavras marcadas.
- Quando bateu menos que todas as palavras → "{n} de {total} palavras".
- Destaques: no texto exibido, com a consulta interpretada no idioma dele; no
  trecho achado, no idioma da versão achada.

### API

- `GET /api/v1/search/biblia` ganha `escopo` (`todas` | `versao`, padrão
  `todas`). `versao` = comportamento exato de hoje (`buscar_biblia`).
- `VersiculoEncontrado` ganha campos opcionais: `versao_texto` (só quando o
  texto deste versículo veio de outra versão que a do resultado),
  `achado_em`, `trecho_achado`, `destaques_achado`, `palavras`,
  `total_palavras`. Os campos atuais não mudam.
- No modo amplo, `provedor` é `None` e `recuo` é `False`.
- **Falha do SQL amplo** (qualquer erro do banco nesse caminho): registra um
  aviso sem a consulta do usuário e devolve o resultado de `buscar_biblia`
  (busca de hoje). Nunca 500 por causa do modo amplo.

### Front

- `/biblia/buscar` e a busca geral passam a pedir o modo amplo por padrão.
- Caixa "Só na {VERSÃO}" na busca da Bíblia → `escopo=versao`, guardada na URL
  (`e=versao`).
- Cada resultado mostra, quando houver, "Achado na …" e "{n} de {total}
  palavras".
- Dica da busca atualizada para dizer que procura também em inglês e espanhol.

- No caminho SQLite (testes), as palavras vazias saem por uma lista curta
  por idioma (pt, en, es), a mesma usada para o limite de 8, para os testes e
  a produção concordarem.

## Restrições

- Sem dependência nova; sem migração; sem chave nova.
- SQL só com parâmetros; dicionários da lista fechada `DICIONARIOS`.
- A consulta do usuário nunca vai para log.
- i18n nos 4 idiomas (pt, en, es, ar); RTL com `<bdi>` em texto misto.
- Sem Postgres local: o SQL amplo sai de uma função pura cujo formato é
  testado; o caminho SQLite dos testes reproduz a mesma regra em Python.

## O que fica com quem constrói

Nomes internos, formato exato das linhas do front e o desenho do SQL, dentro
da regra acima.
