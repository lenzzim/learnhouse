# Convite do WhatsApp mais sutil, com "Entrei no grupo" — design curto

**Data:** 2026-12-23 · **Branch:** `whatsapp-sutil` (de `discipulei` 0740f7ed)

## Intenção

Na tela Hoje, o cartão fixo "Grupo do WhatsApp" (`CartaoWhatsapp`, `min-h-[10.5rem]`) ocupa espaço
demais. O dono quer:

- um convite discreto;
- uma confirmação de que a pessoa entrou, para o convite sumir de vez;
- um link discreto nas configurações do perfil para quem quiser abrir o grupo de novo.

## Metas, não-metas, anti-metas

- **Meta:**
  - uma linha fina no lugar do cartão;
  - a pergunta "Entrou no grupo?" depois de a pessoa tocar no link;
  - "Sim, entrei" esconde o convite em todos os aparelhos (fica no servidor);
  - "Abrir o grupo" em Conta → Geral.
- **Não-meta:**
  - conferir no WhatsApp se a pessoa entrou de fato (não há API para isso; vale a palavra dela);
  - mudar o passo único do primeiro acesso (`PassoWhatsapp`);
  - o efeito glass (fica para a próxima etapa).
- **Anti-meta:** o link do grupo aparecer em página pública ou em código versionado (N31-b); o convite
  voltar para quem já disse "Sim, entrei".

## Abordagens

- **A — tocar no link já conta como "entrou".** Mais simples, mas some o convite de quem abriu o
  link e desistiu.
- **B — perguntar na volta (escolhida pelo dono).** Depois do toque no link, a linha vira
  "Entrou no grupo? **Sim, entrei** · **Ainda não**". Só o "Sim" grava no servidor.

## Como fica

**Banco:** nova coluna `community_member_pref.whatsapp_joined`:
- Boolean, `server_default false`;
- migration nova, com `down_revision = 'c3e5a7b9d1f2'`.

**API:**
- `MyWhatsappRead.joined: bool`.
- `MyWhatsappUpdate.joined: Optional[bool] = None`:
  - `True` grava;
  - `None` não mexe.
- `PUT /whatsapp` continua sendo a rota.

**Hoje:** `LinhaWhatsapp` substitui `CartaoWhatsapp`. É uma linha só, sem painel, com cerca de 44px
de altura e área de toque de 44px. Estados:

| Estado | Quando | O que mostra |
|---|---|---|
| oculta | WhatsApp desligado, ou `joined` | nada |
| escolher | sem grupo escolhido | ícone · "Grupo do WhatsApp" · "Homens" · "Mulheres" |
| entrar | grupo escolhido, sem toque recente | ícone · "Grupo do WhatsApp" · "Entrar ›" |
| confirmar | tocou em "Entrar" (marca no `localStorage`) | "Entrou no grupo?" · "Sim, entrei" · "Ainda não" |

- "Ainda não" apaga a marca e volta para "entrar".
- A marca vale só no aparelho. O que vale para sempre é o "Sim", que fica no servidor.
- Se o grupo não tem link configurado, a linha mostra o texto "em breve" que já existe.

**Primeiro acesso:** o botão do grupo no `PassoWhatsapp` também grava a marca. Assim a pergunta
aparece no Hoje quando a pessoa volta.

**Menu do avatar:** o item do WhatsApp sai (`MenuAvatar.tsx:178-183`).

**Conta → Geral:** `SecaoWhatsappConta` continua com a troca de grupo e ganha um link discreto
"Abrir o grupo" que aparece sempre, mesmo com `joined`.

## Testes

- **API (pytest):**
  - grava `joined`;
  - `joined=None` não apaga;
  - o GET devolve `joined`;
  - continua só para membro.
- **Web (node test):** a função pura `estadoLinhaWhatsapp({ habilitado, group, joined, abriu })`
  devolve o estado da tabela.
- **Typecheck** do web.

## Decisões minhas (pode corrigir)

- **Ordem das migrations:** esta sai antes do PR 2 (o PR 2 espera o texto jurídico). Quem fizer o
  merge por último aponta o `down_revision` para a outra. Se errar, aparecem duas heads no
  Alembic; o teste `test_single_alembic_head` pega isso antes do merge.
- **O admin não vê `joined` agora (YAGNI).** Dá para pôr na lista `/admin/whatsapp` depois, se os
  líderes pedirem.
- **Deploy:** tem migration, então o dono faz backup do banco antes do Redeploy.
