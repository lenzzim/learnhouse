# Barra dupla de seleção de versículos — desenho curto

Aprovado pelo dono em 24/12/2026 ("Aprovo").

## Intenção

Quando o estudante seleciona versículos no celular, as ações de estudo ficam
escondidas: destacar pede dois toques (botão + cor) e Comparar, Original,
Favorito e Compartilhar vivem no menu "⋯". O dono pediu uma "barra dupla com
mais opções" à vista. Sucesso: tudo a um toque, sem servidor novo.

## Abordagens

- **A. Duas linhas fixas (escolhida).** Linha "marcar" (6 cores + remover +
  Favorito) e linha "estudar" (Anotar, Copiar, Comparar, Original,
  Compartilhar). O "⋯" deixa de existir no celular. Tudo a um toque; a barra
  cresce (~64 px a mais) e cobre um pouco mais do texto — compensado pela
  rolagem abaixo.
- B. Uma linha com "Mais" que expande a segunda — menos espaço, mantém o toque
  extra que o dono quer tirar.
- C. Painel que sobe (gaveta) — cabe muito, mas tampa metade do capítulo.

## Desenho

- **Celular (< lg):** três faixas na barra presa embaixo.
  1. Cabeçalho compacto: referência curta · contagem, e ✕.
  2. Marcar: as 6 cores de `CORES` como botões redondos; um toque destaca. A
     cor em uso tem anel (`aria-pressed`). "Remover destaque" (⊘) só quando há
     destaque. Favorito no fim da linha. Sem sessão: no lugar das cores, o
     link "Entrar para destacar".
  3. Estudar: cinco botões iguais, ícone com rótulo pequeno embaixo: Anotar
     (mantém o menu nota nova / Tempo com Deus de hoje), Copiar, Comparar,
     Original, Compartilhar.
- **Computador (lg+):** sem mudança — já mostra tudo numa linha, com as cores
  inline. (Decisão do Claude: o pedido é sobre o celular; não mexer no que já
  está à vista.)
- **Leitura imersiva:** a pílula "João 3:16-17 · 2" continua igual.
- **Rolagem:** ao selecionar, se o último versículo selecionado ficar atrás da
  barra, a página rola só o necessário para mostrá-lo acima dela.
- **Acessibilidade:** `role="toolbar"` mantido; cada faixa é um `role="group"`
  com rótulo próprio; alvos de 44 px; RTL com classes lógicas.
- **i18n:** chaves novas `biblia.grupo_marcar` e `biblia.grupo_estudar` nos 4
  idiomas; o resto reaproveita rótulos existentes.

## Fora do escopo

Ações novas de estudo (referências cruzadas, dicionário na barra), mudanças no
computador, servidor ou banco.

## Para quem constrói

Medidas exatas dos círculos de cor, ícones de cada botão (Phosphor, já no
projeto) e o cálculo da rolagem ficam a critério, dentro do plano.
