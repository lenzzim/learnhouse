'use client'

/**
 * Membro com o access token vencido e o cookie de refresh ainda válido
 * (sessão "unresolved" no servidor). O servidor não renova (queimaria o
 * token, ver lib/auth/server.ts); o AuthContext renova no cliente por
 * /api/auth/refresh, que grava o cookie novo. Quando o status do cliente
 * assenta, `router.refresh()` refaz a página no servidor:
 * - renovou -> o servidor vê o token e mostra o conteúdo;
 * - o refresh foi recusado (cookies limpos) -> o servidor vê visitante e
 *   manda para o login com volta;
 * - falha passageira (status volta a 'unauthenticated' sem limpar cookies)
 *   -> continua aqui; quando o AuthContext se recuperar, o status muda e
 *   recarrega de novo.
 * Só recarrega quando o status muda: sem laço.
 */

import { useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import PageLoading from '@components/Objects/Loaders/PageLoading'

export default function RenovarSessao() {
  const router = useRouter()
  const session = useLHSession() as any
  const status: string = session?.status ?? 'loading'
  const ultimo = useRef<string | null>(null)

  useEffect(() => {
    if (status === 'loading' || ultimo.current === status) return
    ultimo.current = status
    router.refresh()
  }, [status, router])

  return <PageLoading />
}
