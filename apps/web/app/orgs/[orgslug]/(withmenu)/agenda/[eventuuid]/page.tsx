import React from 'react'
import { Metadata } from 'next'
import { getOrganizationContextInfo } from '@services/organizations/orgs'
import { obterBatePapo } from '@services/communities/batepapos'
import { exigirLogin, tituloParaMembro } from '@/lib/discipulei/entrada.server'
import RenovarSessao from '@components/Discipulei/Entrada/RenovarSessao'
import DetalheEvento from '@components/Discipulei/Batepapos/DetalheEvento'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ orgslug: string; eventuuid: string }> }

/**
 * N59: a Agenda fecha junto com a comunidade (dono, 22/12). Os metadados
 * públicos não buscam o evento: título, data e cidade não saem para quem não
 * entrou (nem para a prévia do WhatsApp). Genéricos e fora dos buscadores.
 * Só a aba do membro logado ganha o título do evento (lido com o token dele).
 */
export async function generateMetadata(props: Props): Promise<Metadata> {
  const { orgslug, eventuuid } = await props.params
  const org = await getOrganizationContextInfo(orgslug, { revalidate: 120, tags: ['organizations'] })
  const generico = `Agenda — ${org.name}`
  const title = await tituloParaMembro(
    generico,
    async (token) => (await obterBatePapo(eventuuid, token))?.title,
    (nome) => `${nome} — ${org.name}`
  )
  return {
    title,
    robots: { index: false, follow: false },
    openGraph: { title: org.name, siteName: org.name },
  }
}

export default async function EventoPage(props: Props) {
  const { orgslug, eventuuid } = await props.params
  // N59: visitante vai para o login e volta para este evento.
  // Membro com o token vencido: renova no cliente e recarrega.
  if ((await exigirLogin(`/agenda/${encodeURIComponent(eventuuid)}`)).situacao === 'renovando') return <RenovarSessao />
  return <DetalheEvento id={eventuuid} orgslug={orgslug} />
}
