# Buscas recentes na Bíblia — desenho curto

Backlog B04 (vault: "2026-12-23 - Análise do app YouVersion e backlog"). Aprovado pelo dono em 24/12.

## Intenção

Quem lê quer repetir uma busca recente para voltar rápido ao texto que procurava, sem redigitar.

## Desenho

- Com o campo vazio, a folha de busca do leitor mostra até **5** buscas recentes deste aparelho, a mais nova em cima.
- Um toque refaz a busca na versão aberta; se ela é uma referência ("Jo 3:16"), vai direto à passagem (regra de hoje do campo).
- Botão **"Limpar"** apaga a lista do aparelho, sem confirmação (a lista se refaz com o uso).
- Grava a busca **enviada** pela folha do leitor e pela tela `/biblia/buscar`. Abrir `/biblia/buscar` por um link não grava. Repetida sobe para o topo (comparação sem diferença de maiúsculas e espaços). Menos de 2 letras não entra. Cada busca é guardada com no máximo 200 caracteres (o limite da API).
- **Só no aparelho** (`localStorage`); nada vai ao servidor. Funciona sem sessão.
- Armazenamento bloqueado (modo privado) ou dado quebrado: sem lista, sem erro.

## Abordagens

- **Lista no aparelho, mesmo padrão de `lib/biblia/recentes.ts`** (escolhida): sem servidor, sem migração, privada por padrão.
- Histórico no servidor, por conta: segue a pessoa entre aparelhos, mas guarda assunto sensível no banco. Fora.
- Sugestões automáticas enquanto digita: outra função, pede servidor. Fora.

## Restrições

- Sem dependência nova; i18n nos 4 idiomas (pt, en, es, ar); texto da busca em `<bdi>`; alvos de 44 px.

## Fica com quem constrói

Ícone, espaçamento e nomes internos.
