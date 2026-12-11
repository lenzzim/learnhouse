import React from 'react'
import { Metadata } from 'next'
import { getOrganizationContextInfo } from '@services/organizations/orgs'
import FilaModeracao from '@components/Discipulei/Moderacao/FilaModeracao'

export const dynamic = 'force-dynamic'

type Props = { params: Promise<{ orgslug: string }> }

export async function generateMetadata(props: Props): Promise<Metadata> {
  const { orgslug } = await props.params
  const org = await getOrganizationContextInfo(orgslug, { revalidate: 120, tags: ['organizations'] })
  return {
    title: `Moderação — ${org.name}`,
    robots: { index: false, follow: false, nocache: true, googleBot: { index: false, follow: false } },
    openGraph: { title: org.name, siteName: org.name },
  }
}

/** Fila de moderação: o servidor só responde para admins e o grupo Equipe. */
export default async function ModeracaoPage(props: Props) {
  const { orgslug } = await props.params
  return <FilaModeracao orgslug={orgslug} />
}
