# Hebraico, aramaico e grego explicados em português, inglês e espanhol — Design

Decisão: N56 (vault, `Decisões.md`). Pesquisa de fontes: `2026-12-11 - Pesquisa léxico bíblico em português e espanhol` (vault).

## Por quê

No leitor da Bíblia, cada palavra do texto original mostra a transliteração, uma glosa (o sentido curto daquela palavra no versículo) e, ao tocar, o verbete do léxico com a definição. Hoje glosa e definição estão em inglês (o NT também tem a glosa em espanhol). Quem estuda em português não entende o que lê. O dono quer as três línguas: português, inglês e espanhol.

## Objetivos

- Glosa de cada palavra e verbete do léxico (glosa curta + definição) em **português** e **espanhol**, além do inglês de hoje.
- A tela mostra a língua da pessoa: português para `pt`, espanhol para `es`, inglês para as demais. Quando faltar a tradução de um item, aparece o inglês.
- Fica claro que glosa e definição traduzidas são **tradução automática do inglês, revisada por amostragem**, com o crédito do STEPBible.

## Fora do escopo

- Dicionário da UBS (camada separada em CC BY-SA): adiado; entra depois só se houver procura (N56).
- Outras línguas da interface (francês, árabe…): continuam em inglês.
- A transliteração: é a mesma em qualquer língua e não muda. *(Revisto em 23/12/2026: o esquema do STEPBible segue a leitura do inglês; em português a transliteração passa a ser adaptada na tela, sem mudar os dados. Ver `apps/web/lib/biblia/transliteracao.ts`.)*
- Levar estes dados para o app offline: o design do Caderno offline (N54) já deixa o léxico e o original para um download opcional futuro; quando ele existir, leva também os arquivos traduzidos.

## O que não pode acontecer

- Mostrar tradução de IA como se fosse texto de autoridade, sem aviso.
- Perder marcação da definição (negrito, itálico, quebras), referências bíblicas ("Gn 1:1"), palavras em grego ou hebraico, ou abreviações de obras (ex.: "MM", "VGT", "AS") na tradução.
- Mudar o que quem usa inglês vê hoje.
- Gravar a chave da API em arquivo, commit ou log.

## Situação hoje

- Dados em `apps/web/public/biblia-dados/`, gerados por `apps/web/scripts/stepbible_para_json.py` a partir do STEPBible (Tyndale House, CC BY 4.0):
  - `original/<LIVRO>/<cap>.json`: por versículo, cada palavra = `[original, transliteração, strong, morfologia, glosa_en]` no AT e `[…, glosa_en, glosa_es, marca]` no NT;
  - `lexico/<H|G>/<bloco>.json`: `{strong: {lema, translit, morf, glosa, def}}`, `def` com `<br>`, `<b>`, `<i>`.
- Tela: `components/Biblia/OriginalVerso.tsx` (palavras do versículo) e `components/Biblia/PainelVerbete.tsx` (verbete), carregando por `lib/biblia/dados.ts` e `lib/biblia/original.ts`. Rótulos em `apps/web/locales/*.json` (ex.: "Glosa (inglês)", "Definição (em inglês)").
- Volume a traduzir, medido em 11/12:
  - glosas do AT: 74.740 pares únicos (strong + glosa), ~1,07 milhão de caracteres; muitas diferem só pela pontuação colada ("Word," / "Word.");
  - glosas do NT: 30.038 pares únicos, ~0,32 milhão de caracteres (o espanhol já existe);
  - léxico: 11.412 verbetes hebraicos e 5.578 gregos, ~4,3 milhões de caracteres de definição.

## Abordagens consideradas

1. **Traduzir com IA, uma vez, os dados do STEPBible** — escolhida pelo dono (11/12). A licença CC BY 4.0 permite adaptar com crédito e aviso de mudança; a tradução fica com a licença que o dono escolher. Uma fonte só, no formato que a tela já usa.
2. **Dicionário da UBS em português e espanhol** (CC BY-SA 4.0) — adiado. Exige "compartilhar igual" nos termos do Plus, reagrupar sentidos por Strong, e o hebraico em português também tem muita parte gerada por IA sem revisão.
3. **Traduzir na hora, quando a pessoa abre a palavra** — descartada: custo a cada uso, demora, não funciona offline e o texto mudaria de uma vez para outra.

## Como fica

### Memória de tradução (fonte da verdade)

Arquivos versionados em `apps/web/scripts/originais-traducao/`, um por língua e tipo:

- `glosas.pt.json` e `glosas.es.json`: `{"<strong>|<glosa em inglês sem pontuação final>": "<glosa traduzida>"}`;
- `lexico.pt.json` e `lexico.es.json`: `{"<strong>": {"glosa": "...", "def": "..."}}`.

Tudo que for corrigido à mão (revisão) é corrigido aqui. Os arquivos públicos são gerados a partir deles e nunca editados à mão. A pontuação colada à glosa ("Word," → chave "Word") é tirada antes de traduzir e devolvida depois, o que reduz bastante o número de itens. O espanhol do NT vem do próprio STEPBible, sem tradução.

### Arquivos públicos gerados

- `public/biblia-dados/original-<lang>/<LIVRO>/<cap>.json`: mesma forma do capítulo, mas cada palavra é só a glosa traduzida (`string`), alinhada pela posição com `original/`. Assim a tela carrega o capítulo e, ao lado, as glosas da língua.
- `public/biblia-dados/lexico-<lang>/<H|G>/<bloco>.json`: `{strong: {glosa, def}}`, mesmos blocos de 100 do `lexico/`.
- Item sem tradução: string vazia (glosa) ou verbete ausente (léxico); a tela cai no inglês.
- Gerados por um passo novo do script (ou script irmão), sem rede, a partir da memória de tradução e dos dados atuais.

### Tradução por IA

- Script em `apps/web/scripts/` que lê os dados atuais, monta os itens que ainda faltam na memória de tradução e os envia em lote (Message Batches da API da Anthropic, metade do preço). Retomável: rodar de novo só pede o que falta.
- Instruções ao modelo: português do Brasil (ou espanhol latino-americano); glosa curta, no mesmo número e pessoa do inglês; manter `<…>` e `[…]` com o mesmo papel; na definição, manter exatamente as tags `<br>`, `<b>`, `<i>`, as referências bíblicas, as palavras em grego/hebraico e as abreviações de obras. Para dar contexto, a glosa leva o Strong e a glosa do léxico daquele Strong.
- **Validação automática** de cada resposta antes de entrar na memória: mesmas tags na mesma ordem, mesmas referências, mesmos trechos em grego/hebraico, nada vazio, nada igual ao inglês quando o inglês tem mais de uma palavra comum. O que falhar é pedido de novo uma vez; se falhar de novo, fica sem tradução (a tela mostra inglês) e entra num relatório.
- **Piloto antes do lote inteiro:** um livro do AT (Rute), um do NT (Filipenses) e 200 verbetes de cada léxico, nas duas línguas. Mostra o custo real e amostras para o dono aprovar antes do resto.
- A chave da API fica só numa variável de ambiente do Windows na hora de rodar; nunca em arquivo, commit ou saída do script.

### Revisão humana por amostragem

- Depois do lote, o script gera uma amostra sorteada (100 glosas e 50 verbetes por língua, AT e NT misturados) numa tabela em `docs/` para alguém que conheça as línguas bíblicas revisar.
- Correções voltam à memória de tradução; os arquivos públicos são gerados de novo.
- O aviso na tela diz "tradução automática, revisada por amostragem" só depois dessa revisão; antes dela, "tradução automática do inglês".

### Tela

- `OriginalVerso`: embaixo de cada palavra, a glosa na língua da pessoa (inglês quando faltar).
- `PainelVerbete`:
  - glosa do versículo e glosa do léxico na língua da pessoa; o inglês aparece pequeno ao lado ("em inglês: …") quando a pessoa não lê em inglês;
  - definição na língua da pessoa, com um botão "ver em inglês" que troca para a original;
  - o rótulo deixa de dizer "(em inglês)" quando a definição está traduzida;
  - a linha "glosa em espanhol" que já existe no NT some quando a língua da pessoa é espanhol (seria repetida) e continua para as demais.
- Crédito: "Dados do STEPBible.org (Tyndale House, Cambridge), CC BY 4.0. Glosas e definições traduzidas do inglês por IA pelo Discipulei." (em cada língua).
- Língua da pessoa: a mesma língua da interface (`i18n.language`), normalizada: `pt*` → pt, `es*` → es, o resto → en.
- O Caderno (`components/Caderno/PainelDireito.tsx`), que também mostra o original, segue a mesma regra.

### Custo estimado (a confirmar no piloto)

Preços de tabela de 11/2026, em lote (metade do preço normal), para português e espanhol juntos:

- **Sonnet 5.5:** cerca de **US$ 25 a 35** no total, pago uma vez.
- Haiku 5.5: cerca de US$ 2 a 4, com risco maior de erro em definição de léxico.

Recomendação da IA: Sonnet 5.5 para tudo, porque a definição do léxico é texto técnico e a revisão é só por amostragem. O piloto mede o custo real antes de gastar o resto.

## Decisões do dono antes de executar

1. **Conta e chave da API da Anthropic:** criar a conta na Console (é do dono) e colocar a chave numa variável de ambiente do Windows na hora de rodar. A IA roda o script sem ler nem imprimir a chave.
2. **Modelo e teto de gasto:** Sonnet 5.5 (recomendado, ~US$ 25–35) ou Haiku 5.5 (~US$ 2–4). O piloto vem antes; o lote inteiro só roda com o ok do dono depois de ver o piloto.
3. **Dependência nova só para o script:** o SDK oficial `anthropic` para Python, usado só na máquina de quem roda a tradução; não entra no app nem no servidor.
4. **Quem revisa a amostra:** alguém que conheça hebraico e grego bíblicos (o dono indica).

## Chamadas da IA depois da verificação do design [o dono pode corrigir]

- **Licença da tradução:** glosas e definições traduzidas (e a memória de tradução) saem em **CC BY 4.0**, a mesma do STEPBible, com o aviso de mudança: "traduzido do inglês por IA pelo Discipulei". O README de `public/biblia-dados/` passa a dizer isso. Mudar depois é só trocar o texto do README e do crédito.
- **Referências nas definições em espanhol:** a IA mantém as referências como estão ("Gn 1:1", com a abreviação em português) e a validação confere o texto literal. Depois, o gerador troca as abreviações do português pelas do espanhol ("Gn" → "Gén", "Êx" → "Éx", "Jó" → "Job"…) por uma tabela, só nos arquivos `-es`.
- **Crédito para quem lê em inglês:** não muda. A frase "Glosas e definições traduzidas do inglês por IA pelo Discipulei" só aparece quando algum texto traduzido está na tela.

## O que fica com quem implementa

- Nome exato dos scripts e se o gerador é um passo novo do script atual ou um script irmão.
- Formato do relatório de falhas e da tabela de amostra.
- Tamanho dos lotes enviados à API.
- Detalhes visuais do botão "ver em inglês" e do aviso, seguindo os componentes atuais.
