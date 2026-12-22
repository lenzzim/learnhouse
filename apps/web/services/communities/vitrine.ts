/**
 * Vitrine das áreas para a página de entrada (N59, §6.2): GET sem login,
 * só metadados das áreas abertas a todo membro, já filtradas e ordenadas
 * pela API. Nunca manda sessão. Erro, 403 (plano) ou 429 = lista vazia.
 */
import { getServerAPIUrl } from '@services/config/config'
import { lerVitrine, type AreaVitrine } from '@/lib/discipulei/entrada'

export type { AreaVitrine }

export async function obterVitrine(orgId: number | null | undefined): Promise<AreaVitrine[]> {
  if (!Number.isInteger(orgId) || (orgId as number) <= 0) return []
  try {
    const res = await fetch(`${getServerAPIUrl()}communities/org/${orgId}/vitrine`, {
      method: 'GET',
      headers: { 'Content-Type': 'application/json' },
      next: { revalidate: 60, tags: ['communities'] },
    })
    return await lerVitrine(res)
  } catch {
    return []
  }
}
