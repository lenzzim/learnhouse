import { redirect } from 'next/navigation'
import { exigirLogin } from '@/lib/discipulei/entrada.server'

type Props = { params: Promise<{ eventuuid: string }> }

/**
 * Links antigos /batepapos/<id> (posts de divulgação, notificações) -> /agenda/<id>.
 * N59: visitante vai direto para o login com volta para o evento. Membro
 * com o token vencido segue para /agenda/<id>, que renova a sessão.
 */
export default async function BatePapoPage(props: Props) {
  const { eventuuid } = await props.params
  const destino = `/agenda/${encodeURIComponent(eventuuid)}`
  await exigirLogin(destino)
  redirect(destino)
}
