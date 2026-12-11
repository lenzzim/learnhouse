# Caderno e Bíblia offline: roteiro dos planos

**Design aprovado:** `docs/superpowers/specs/2026-12-11-caderno-offline-design.md` (11/12/2026).

O design cobre vários subsistemas. Cada parte abaixo vira um plano próprio, que entrega software funcionando e testado por conta própria. Os planos detalhados são escritos um de cada vez, quando a parte anterior fecha, porque o teste no aparelho (parte 4) decide ferramentas que as partes 6 a 8 usam.

| # | Parte | Fase do design | Depende de | Repositório | Plano |
|---|---|---|---|---|---|
| 1 | Página do dia (servidor + site) | §6.9 | — | learnhouse | `2026-12-11-pagina-do-dia.md` (detalhado) |
| 2 | Servidor da sincronização: `revision`, `change_seq`, lápides, criação idempotente, `PUT` condicional, feed `/notes/sync`, versão do esquema do editor; site enviando `base_revision` com cópia de conflito | F1 (§6.3) | 1 | learnhouse | `2026-12-11-servidor-sincronizacao.md` (detalhado) |
| 3 | Sessões por aparelho: família de tokens, `/auth/app/*`, logout por aparelho, "sair de todos", CORS das origens do app sem credenciais e `localhost` só no desenvolvimento | F1 (§6.4) | — | learnhouse | a escrever |
| 4 | Teste descartável no Android: tela local com o editor, SQLite, ponte de token, navegação local ↔ remoto | F0 | 3 (pode usar token atual) | ambos | sem plano (descartável); resultado registrado no design |
| 5 | Login com Google pelo navegador do sistema | F0a | 3 | ambos | a escrever |
| 6 | Motor de sincronização em TypeScript puro + `LocalStore` | F2 | 2 | learnhouse | a escrever |
| 7 | Caderno local no app: adaptadores, ponto de entrada, `LocalStore` em SQLite, página do dia offline | F3 | 4, 6 | ambos | a escrever |
| 8 | Bíblia offline | F4 | 4 | ambos | a escrever |
| 9 | Exportar e importar `.zip` | F5 | 6 | learnhouse | a escrever |
| 10 | Endurecimento e loja | F6 | 7 | ambos | a escrever |

**Ordem de execução proposta:** 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8 → 9 → 10. As partes 2 e 3 não dependem uma da outra e podem trocar de lugar.

**Publicação:** cada parte do learnhouse vai para produção só com autorização do dono (push na `discipulei` e Redeploy no Coolify, com backup do banco antes de migração). Cada versão do app vai para a loja só com autorização do dono.
