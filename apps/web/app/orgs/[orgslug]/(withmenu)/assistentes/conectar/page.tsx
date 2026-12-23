import React from 'react'
import { Metadata } from 'next'
import { redirect } from 'next/navigation'
import { getOrganizationContextInfo } from '@services/organizations/orgs'
import { getServerSession } from '@/lib/auth/server'
import { urlLoginComRetorno } from '@/lib/discipulei/assistentes'
import Conectar from '@components/Discipulei/Assistentes/Conectar'

export const dynamic = 'force-dynamic'

type Props = {
  params: Promise<{ orgslug: string }>
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>
}

export async function generateMetadata(props: Props): Promise<Metadata> {
  const { orgslug } = await props.params
  const org = await getOrganizationContextInfo(orgslug, { revalidate: 120, tags: ['organizations'] })
  return {
    title: `Conectar assistente — ${org.name}`,
    // O pedido vai na URL: nada de indexar nem de vazar por referrer.
    robots: { index: false, follow: false, nocache: true, googleBot: { index: false, follow: false } },
    referrer: 'no-referrer',
    openGraph: { title: org.name, siteName: org.name },
  }
}

export default async function ConectarPage(props: Props) {
  const sp = await props.searchParams
  const bruto = sp.pedido
  const pedido = typeof bruto === 'string' && /^[A-Za-z0-9_-]{8,200}$/.test(bruto) ? bruto : null

  // Sem sessão: entra e volta para a mesma URL (caminho do navegador; o proxy põe o /orgs/{slug}).
  const session = await getServerSession()
  if (!session && pedido) {
    redirect(urlLoginComRetorno('/assistentes/conectar', `?pedido=${pedido}`))
  }

  return <Conectar pedido={pedido} />
}
