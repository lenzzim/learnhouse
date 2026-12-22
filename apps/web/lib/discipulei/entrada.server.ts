import { redirect } from 'next/navigation'
import { getServerSession, type Session } from '@/lib/auth/server'
import { destinoLogin } from './entrada'

/**
 * Páginas só com login (N59: comunidade e Agenda). Sem sessão nenhuma, o
 * visitante vai para o login com volta para `caminho` (rota do navegador,
 * sem /orgs/<slug>: o proxy acrescenta). Sem tela de erro.
 *
 * Sessão "unresolved" (cookie de refresh presente, access token vencido) é
 * de quem já entrou: não manda para o login, como nas outras páginas
 * (ver lib/auth/server.ts). Server-only.
 *
 * Chamar fora de try/catch: `redirect` funciona lançando um erro.
 */
export async function exigirLogin(caminho: string): Promise<Session> {
  const session = await getServerSession()
  if (!session) redirect(destinoLogin(caminho))
  return session
}
