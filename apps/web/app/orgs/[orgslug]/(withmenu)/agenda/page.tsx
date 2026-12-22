import React from 'react'
import { Metadata } from 'next'
import { getOrganizationContextInfo } from '@services/organizations/orgs'
import { exigirLogin } from '@/lib/discipulei/entrada.server'
import Agenda from '@components/Discipulei/Batepapos/Agenda'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ orgslug: string }> }

// N59: a Agenda fecha junto com a comunidade (dono, 22/12). Metadados
// genéricos e fora dos buscadores.
export async function generateMetadata(props: Props): Promise<Metadata> {
  const { orgslug } = await props.params
  const org = await getOrganizationContextInfo(orgslug, { revalidate: 120, tags: ['organizations'] })
  return {
    title: `Agenda — ${org.name}`,
    description: 'Rodas de conversa, cultos e encontros, online e presenciais.',
    robots: { index: false, follow: false },
    openGraph: { title: `Agenda — ${org.name}`, siteName: org.name },
  }
}

export default async function AgendaPage(props: Props) {
  const { orgslug } = await props.params
  // N59: visitante vai para o login e volta para a Agenda.
  await exigirLogin('/agenda')
  return <Agenda orgslug={orgslug} />
}
