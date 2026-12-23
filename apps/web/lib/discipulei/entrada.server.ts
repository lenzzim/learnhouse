import { redirect } from 'next/navigation'
import { getServerSession, type Session } from '@/lib/auth/server'
import { destinoLogin, situacaoSessao, tituloDaAba } from './entrada'

export type Acesso =
  | { situacao: 'logado'; session: Session; token: string }
  | { situacao: 'renovando' }

/**
 * Páginas só com login (N59: comunidade e Agenda).
 *
 * - Sem sessão nenhuma: o visitante vai para o login com volta para
 *   `caminho` (rota do navegador, sem /orgs/<slug>: o proxy acrescenta).
 * - Sessão "unresolved" (cookie de refresh, access token vencido): é membro.
 *   Não vai para o login (regra de lib/auth/server.ts, a mesma de
 *   app/board/[boarduuid]/page.tsx) e a página não busca nada sem token:
 *   ela mostra `<RenovarSessao />`, que espera o cliente renovar e recarrega
 *   a rota.
 * - Logado: devolve a sessão e o token.
 *
 * Server-only. Chamar fora de try/catch: `redirect` funciona lançando um erro.
 */
export async function exigirLogin(caminho: string): Promise<Acesso> {
  const session = await getServerSession()
  const situacao = situacaoSessao(session)
  if (situacao === 'visitante') redirect(destinoLogin(caminho))
  if (situacao === 'renovando' || !session?.tokens?.access_token) return { situacao: 'renovando' }
  return { situacao: 'logado', session, token: session.tokens.access_token }
}

/**
 * `tituloDaAba` com a sessão do servidor: o membro logado vê o nome real na
 * aba (buscado com o token dele); visitante e sessão renovando ficam com o
 * genérico, sem chamada à API. Só para `<title>`: OG, descrição e robots
 * continuam genéricos.
 */
export async function tituloParaMembro(
  generico: string,
  buscarNome: (token: string) => Promise<string | null | undefined>,
  formatar: (nome: string) => string
): Promise<string> {
  const session = await getServerSession()
  const token = session?.tokens?.access_token || ''
  return tituloDaAba(situacaoSessao(session), () => buscarNome(token), generico, formatar)
}
