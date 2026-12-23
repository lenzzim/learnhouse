# Conectar um assistente de IA ao Discipulei

Você pode usar o Claude para consultar e preparar coisas no Discipulei: ler o seu Caderno (se você liberar), ver e editar os posts que você publicou, ver os seus agendamentos e escrever rascunhos de publicações. O assistente não lê os posts, comentários ou dados de outras pessoas da comunidade. Você decide o que o assistente pode fazer e pode desligar quando quiser.

Só pode conectar um assistente quem é maior de 18 anos, aceitou o termo da comunidade e é membro da comunidade.

## Como conectar

1. No Discipulei, abra o menu do seu perfil e entre em **Assistentes conectados**. Essa página mostra o endereço da conexão, com um botão **Copiar**. O endereço termina em `/api/v1/mcp`.
2. No Claude, abra as configurações e procure **Conectores**. Escolha **Adicionar conector personalizado**.
3. Dê um nome (por exemplo, "Discipulei") e cole o endereço que você copiou.
4. O Claude abre a tela do Discipulei pedindo a sua permissão. Entre na sua conta, se for preciso.
5. Marque, uma por uma, as áreas que o assistente pode usar. Todas começam desmarcadas. Se marcar o **Caderno**, leia o aviso: são anotações pessoais, e o assistente passará a poder ler o que está nelas.
6. Toque em **Permitir**. Você volta para o Claude e a conexão está pronta.

## Limites por dia

- Até 20 publicações por dia.
- Até 10 imagens por dia.

## Imagens

O assistente pode anexar uma imagem (png, jpeg ou webp, até 5 MB) enviando o arquivo ou um link `https://` público. Pelo link, o Discipulei baixa a imagem; links para endereços internos (da rede da própria empresa, do computador etc.) são recusados.

## Despublicar e republicar um post

O assistente pode tirar do ar um post seu com **despublicar_post**. Antes, ele mostra um resumo (título, espaço, data, quantos comentários e reações, o que vai acontecer e como desfazer) e só despublica depois que você confirmar; a confirmação vale para aquele post, uma vez, por 10 minutos.

Despublicado, o post some do feed, do espaço, da busca, do link e das notificações de todo mundo, e fica só para você, no seu Caderno. Os comentários e as reações ficam guardados.

Para desfazer, o assistente usa **republicar_post**: o post volta como estava (mesma data, fixado se estava, com os comentários e as reações), sem notificar ninguém de novo e sem contar como publicação do dia nem como edição. O assistente só republica o que ele mesmo despublicou e nunca mexe em posts de outras pessoas.

## Avisos

Só líderes podem criar avisos pelo assistente. Para os demais membros, essa opção não aparece.

## Os textos são rascunhos

O assistente escreve sugestões. Leia, ajuste e confirme antes de publicar. Você continua responsável pelo que é publicado em seu nome.

## Como desconectar

Abra o menu do seu perfil, entre em **Assistentes conectados** e use o botão para desconectar o assistente. O acesso termina na hora. Você pode conectar de novo quando quiser, escolhendo as áreas outra vez.
