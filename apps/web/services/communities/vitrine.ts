/**
 * Vitrine das áreas para a página de entrada (N59, §6.2): GET sem login,
 * só metadados das áreas abertas a todo membro, já filtradas e ordenadas
 * pela API. Nunca manda sessão. Erro, 403 (plano) ou 429 = lista vazia.
 *
 * `visitante` (cabecalhosDoVisitante) repassa o IP de quem pediu, para o
 * limite por IP da API contar o visitante e não o servidor Next. Só faz
 * sentido onde a chamada não é cacheada (o /api/og é force-dynamic): o
 * cache do Next separa as entradas por cabeçalho, então a página de entrada
 * chama sem ele e divide uma cópia de 60 s entre todos (a API vê no máximo
 * uma chamada por minuto por org, longe do limite).
 */
import { getServerAPIUrl } from '@services/config/config'
import { lerVitrine, type AreaVitrine } from '@/lib/discipulei/entrada'

export type { AreaVitrine }

export async function obterVitrine(
  orgId: number | null | undefined,
  visitante: Record<string, string> = {}
): Promise<AreaVitrine[]> {
  if (!Number.isInteger(orgId) || (orgId as number) <= 0) return []
  try {
    const res = await fetch(`${getServerAPIUrl()}communities/org/${orgId}/vitrine`, {
      method: 'GET',
      headers: { ...visitante, 'Content-Type': 'application/json' },
      next: { revalidate: 60, tags: ['communities'] },
    })
    return await lerVitrine(res)
  } catch {
    return []
  }
}
