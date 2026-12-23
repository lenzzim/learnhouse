'use client'

/**
 * Portão de aceite dos termos (N60). Não renderiza nada no caso comum.
 * - consulta a situação legal uma vez por sessão (só autenticado);
 * - falha aberta em erro de rede: o servidor trava de qualquer jeito;
 * - a API devolvendo um código do portão (evento de window) invalida a
 *   consulta e força a tela de aceite, mesmo para conta legada.
 * Cobre também /account/*: a conta bloqueada pede exclusão pela própria tela.
 */

import React, { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { obterSituacaoLegal, type SituacaoLegal } from '@services/legal/legal'
import { EVENTO_PORTAO_LEGAL } from '@/lib/discipulei/legal'
import TelaAceite from './TelaAceite'
import TelaBloqueioIdade from './TelaBloqueioIdade'

export const CHAVE_SITUACAO_LEGAL = ['legal', 'situacao'] as const

export default function PortaoLegal() {
  const session = useLHSession() as any
  const token: string | undefined = session?.data?.tokens?.access_token
  const queryClient = useQueryClient()
  const [forcarAceite, setForcarAceite] = useState(false)

  const consulta = useQuery<SituacaoLegal>({
    queryKey: CHAVE_SITUACAO_LEGAL,
    queryFn: () => obterSituacaoLegal(token as string),
    enabled: session?.status === 'authenticated' && !!token,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
  })

  useEffect(() => {
    const aoBloquear = () => {
      setForcarAceite(true)
      queryClient.invalidateQueries({ queryKey: CHAVE_SITUACAO_LEGAL })
    }
    window.addEventListener(EVENTO_PORTAO_LEGAL, aoBloquear)
    return () => window.removeEventListener(EVENTO_PORTAO_LEGAL, aoBloquear)
  }, [queryClient])

  const situacao = consulta.data
  if (!situacao) return null // carregando ou erro: falha aberta

  if (situacao.state === 'blocked_age') return <TelaBloqueioIdade />

  if (situacao.state === 'pending' && (!situacao.legacy || forcarAceite)) {
    return (
      <TelaAceite
        situacao={situacao}
        dispensavel={situacao.legacy}
        aoFechar={() => setForcarAceite(false)}
      />
    )
  }
  return null
}
