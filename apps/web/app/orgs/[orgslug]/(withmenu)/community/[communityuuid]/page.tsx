import { getOrganizationContextInfo } from '@services/organizations/orgs'
import { Metadata } from 'next'
import { notFound } from 'next/navigation'
import { exigirLogin, tituloParaMembro } from '@/lib/discipulei/entrada.server'
import RenovarSessao from '@components/Discipulei/Entrada/RenovarSessao'
import { getCommunity } from '@services/communities/communities'
import { getDiscussions, DiscussionWithAuthor } from '@services/communities/discussions'
import { getOrgSeoConfig, buildPageTitle, buildBreadcrumbJsonLd } from '@/lib/seo/utils'
import { getServerCanonicalUrl } from '@/lib/seo/utils.server'
import { imagensOg } from '@/lib/discipulei/og.server'
import { JsonLd } from '@components/SEO/JsonLd'
import CommunityClient from './community'
import SemAcessoComunidade from '@components/Discipulei/Aprender/SemAcessoComunidade'

type MetadataProps = {
  params: Promise<{ orgslug: string; communityuuid: string }>
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>
}

export async function generateMetadata(props: MetadataProps): Promise<Metadata> {
  const params = await props.params
  const org = await getOrganizationContextInfo(params.orgslug, {
    revalidate: 120,
    tags: ['organizations'],
  })

  const communityUuid = `community_${params.communityuuid}`
  const seoConfig = getOrgSeoConfig(org)

  // N59: sem leitura da comunidade nos metadados (o visitante não lê nada).
  // Título e descrição genéricos; a imagem de prévia só mostra o nome da
  // área se ela estiver na vitrine pública (/api/og, tipo=espaco).
  const title = buildPageTitle('Comunidade', org.name, seoConfig)
  const description = seoConfig.default_meta_description || `Conversas da comunidade ${org.name}`
  // Só a aba do membro logado ganha o nome da área (lido com o token dele).
  const tituloAba = await tituloParaMembro(
    title,
    async (token) => (await getCommunity(communityUuid, { revalidate: 120, tags: ['communities'] }, token))?.name,
    (nome) => buildPageTitle(nome, org.name, seoConfig)
  )

  const canonical = await getServerCanonicalUrl(params.orgslug, `/community/${params.communityuuid}`)

  const og = await imagensOg(params.orgslug, { tipo: 'espaco', comunidade: communityUuid }, org.name)

  return {
    title: tituloAba,
    description,
    robots: {
      index: false,
      follow: false,
      nocache: true,
      googleBot: { index: false, follow: false },
    },
    alternates: {
      canonical,
    },
    openGraph: {
      title,
      description,
      type: 'website',
      siteName: org.name,
      images: og.openGraph.images,
    },
    twitter: {
      card: 'summary_large_image',
      title,
      description,
      images: og.twitter.images,
      ...(seoConfig.twitter_handle && { site: seoConfig.twitter_handle }),
    },
  }
}

const CommunityPage = async (params: any) => {
  const { orgslug, communityuuid } = await params.params
  // N59: visitante vai para o login e volta para esta área.
  const acesso = await exigirLogin(`/community/${encodeURIComponent(communityuuid)}`)
  // Membro com o token vencido: renova no cliente e recarrega (nunca 404).
  if (acesso.situacao === 'renovando') return <RenovarSessao />
  const access_token = acesso.token
  const communityUuid = `community_${communityuuid}`

  const org = await getOrganizationContextInfo(orgslug, {
    revalidate: 120,
    tags: ['organizations'],
  })
  const org_id = org.id

  let community = null
  let communityError: { status?: number } | null = null
  let discussions: DiscussionWithAuthor[] = []

  try {
    community = await getCommunity(
      communityUuid,
      { revalidate: 120, tags: ['communities'] },
      access_token ? access_token : undefined
    )
  } catch (error: any) {
    communityError = { status: error?.status }
    console.error('Failed to fetch community:', error)
  }

  if (community) {
    try {
      discussions = await getDiscussions(
        communityUuid,
        'recent',
        1,
        10,
        { revalidate: 120, tags: ['discussions'] },
        access_token ? access_token : undefined
      )
    } catch (error) {
      console.error('Failed to fetch discussions:', error)
      discussions = []
    }
  }

  // Missing, or denied-to-anon: 404 so non-public communities aren't enumerable.
  if (!community && (!communityError || !access_token)) {
    notFound()
  }

  // Discipulei: tela traduzida; na comunidade de um desafio, oferece a
  // inscrição (só inscritos leem as conversas do desafio).
  if (!community) {
    return <SemAcessoComunidade communityUuid={communityUuid} orgslug={orgslug} />
  }

  const communityJsonLd = {
    '@context': 'https://schema.org',
    '@type': 'DiscussionForumPosting',
    headline: community.name,
    description: community.description,
    author: {
      '@type': 'Organization',
      name: org.name,
    },
    url: await getServerCanonicalUrl(orgslug, `/community/${communityuuid}`),
  }

  const breadcrumbJsonLd = buildBreadcrumbJsonLd([
    { name: 'Home', url: await getServerCanonicalUrl(orgslug, '/') },
    { name: 'Communities', url: await getServerCanonicalUrl(orgslug, '/communities') },
    { name: community.name || 'Community', url: await getServerCanonicalUrl(orgslug, `/community/${communityuuid}`) },
  ])

  return (
    <>
      <JsonLd data={breadcrumbJsonLd} />
      <JsonLd data={communityJsonLd} />
      {/* Discipulei: a faixa "Agendar estudo" saiu daqui (21/11/2026); o convite
          fica no menu e nos momentos certos (devocional publicado, fim do
          capítulo). */}
      <CommunityClient
        community={community}
        initialDiscussions={discussions || []}
        orgslug={orgslug}
        org_id={org_id}
      />
    </>
  )
}

export default CommunityPage
