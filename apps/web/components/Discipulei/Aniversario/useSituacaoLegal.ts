'use client'

import { useQuery } from '@tanstack/react-query'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { CHAVE_SITUACAO_LEGAL } from '@components/Discipulei/Legal/PortaoLegal'
import { obterSituacaoLegal, type SituacaoLegal } from '@services/legal/legal'

/** A mesma consulta (e o mesmo cache) do portão legal, para os cartões de Hoje. */
export function useSituacaoLegal() {
  const session = useLHSession() as any
  const token: string | undefined = session?.data?.tokens?.access_token
  const { data } = useQuery<SituacaoLegal>({
    queryKey: CHAVE_SITUACAO_LEGAL,
    queryFn: () => obterSituacaoLegal(token as string),
    enabled: session?.status === 'authenticated' && !!token,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    retry: false,
  })
  return { situacao: data, token, usuario: session?.data?.user }
}
