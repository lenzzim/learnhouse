import { redirect } from 'next/navigation'
import { getServerSession, type Session } from '@/lib/auth/server'
import { destinoLogin, situacaoSessao } from './entrada'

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
