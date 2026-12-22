import { useQuery } from '@tanstack/react-query'
import { lerEstadoAssistentes } from '@services/assistentes'
import { estaLigado } from '@/lib/discipulei/assistentes'

/**
 * Se os assistentes conectados (MCP) estão ligados no servidor.
 * `undefined` enquanto carrega; falha na consulta conta como desligado.
 */
export function useAssistentesLigados(): boolean | undefined {
  const consulta = useQuery({
    queryKey: ['assistentes', 'estado'],
    queryFn: lerEstadoAssistentes,
    staleTime: 10 * 60_000,
    retry: false,
    refetchOnWindowFocus: false,
  })
  if (consulta.isError) return false
  return consulta.data === undefined ? undefined : estaLigado(consulta.data)
}
