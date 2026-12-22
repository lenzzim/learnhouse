import { redirect } from 'next/navigation'
import { exigirLogin } from '@/lib/discipulei/entrada.server'

/**
 * "Bate-papos" virou "Agenda": links antigos continuam funcionando.
 * N59: visitante vai direto para o login com volta para a Agenda.
 */
export default async function BatePaposPage() {
  await exigirLogin('/agenda')
  redirect('/agenda')
}
