'use client'

import { useQuery } from '@tanstack/react-query'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { obterConfigComunidade, type ConfigComunidade } from '@services/communities/membros'
import { contarPendentes } from '@services/communities/moderacao'

export const ROTA_MODERACAO = '/moderacao'
export const CHAVE_PENDENTES = (orgId: number | undefined) => ['moderacao', 'pendentes', orgId ?? 0]

/** Admin ou Equipe: mostra "Moderação" no menu, com o número de casos abertos. */
export function useModeracaoNav(): { podeModerar: boolean; pendentes: number } {
  const { autenticado, orgId, token } = useDadosNav()
  const config = useQuery<ConfigComunidade>({
    queryKey: ['social', 'config', orgId ?? 0],
    queryFn: () => obterConfigComunidade(orgId as number, token),
    enabled: autenticado && !!orgId && !!token,
    staleTime: 5 * 60_000,
  })
  const podeModerar = !!config.data?.can_moderate
  const pendentes = useQuery<{ count: number }>({
    queryKey: CHAVE_PENDENTES(orgId),
    queryFn: () => contarPendentes(orgId as number, token),
    enabled: podeModerar && !!orgId && !!token,
    staleTime: 60_000,
    refetchInterval: 5 * 60_000,
  })
  return { podeModerar, pendentes: pendentes.data?.count ?? 0 }
}
