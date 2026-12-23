import { getOrganizationContextInfo } from '@services/organizations/orgs'
import { Metadata } from 'next'
import { notFound } from 'next/navigation'
import SemAcessoComunidade from '@components/Discipulei/Aprender/SemAcessoComunidade'
import { exigirLogin, tituloParaMembro } from '@/lib/discipulei/entrada.server'
import RenovarSessao from '@components/Discipulei/Entrada/RenovarSessao'
import { getCommunity } from '@services/communities/communities'
import { getDiscussion } from '@services/communities/discussions'
import { imagensOg } from '@/lib/discipulei/og.server'
import DiscussionPageClient from './discussion'

type MetadataProps = {
  params: Promise<{ orgslug: string; communityuuid: string; discussionuuid: string }>
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>
}

export async function generateMetadata(props: MetadataProps): Promise<Metadata> {
  const params = await props.params
  const org = await getOrganizationContextInfo(params.orgslug, {
    revalidate: 120,
    tags: ['organizations'],
  })

  // N59: nada do post nos metadados (o visitante não lê a comunidade).
  // Título e descrição genéricos, fora dos buscadores. A imagem de prévia só
  // mostra o título se o autor compartilhou o post (/api/og usa o
  // /compartilhado, tipo=discussao); senão é a genérica.
  const title = `Conversa — ${org.name}`
  const description = `Uma conversa da comunidade ${org.name}.`
  // Só a aba do membro logado ganha o título do post (lido com o token dele).
  const tituloAba = await tituloParaMembro(
    title,
    async (token) =>
      (await getDiscussion(`discussion_${params.discussionuuid}`, { revalidate: 120, tags: ['discussions'] }, token))
        ?.title,
    (nome) => `${nome} — ${org.name}`
  )
  const og = await imagensOg(
    params.orgslug,
    {
      tipo: 'discussao',
      comunidade: `community_${params.communityuuid}`,
      discussao: `discussion_${params.discussionuuid}`,
    },
    org.name
  )

  return {
    title: tituloAba,
    description,
    robots: {
      index: false,
      follow: false,
      nocache: true,
      googleBot: { index: false, follow: false },
    },
    openGraph: {
      title,
      description,
      type: 'article',
      siteName: org.name,
      images: og.openGraph.images,
    },
    twitter: {
      card: 'summary_large_image',
      title,
      description,
      images: og.twitter.images,
    },
  }
}

const DiscussionPage = async (params: any) => {
  const { orgslug, communityuuid, discussionuuid } = await params.params
  // N59: visitante vai para o login e volta para este post.
  const acesso = await exigirLogin(
    `/community/${encodeURIComponent(communityuuid)}/discussion/${encodeURIComponent(discussionuuid)}`
  )
  // Membro com o token vencido: renova no cliente e recarrega (nunca 404).
  if (acesso.situacao === 'renovando') return <RenovarSessao />
  const access_token = acesso.token
  const communityUuid = `community_${communityuuid}`
  const discussionUuid = `discussion_${discussionuuid}`

  const org = await getOrganizationContextInfo(orgslug, {
    revalidate: 120,
    tags: ['organizations'],
  })

  let community = null
  let discussion = null
  let fetchErrored = false

  try {
    community = await getCommunity(
      communityUuid,
      { revalidate: 120, tags: ['communities'] },
      access_token ? access_token : undefined
    )
  } catch (error) {
    fetchErrored = true
    console.error('Failed to fetch community:', error)
  }

  try {
    discussion = await getDiscussion(
      discussionUuid,
      { revalidate: 120, tags: ['discussions'] },
      access_token ? access_token : undefined
    )
  } catch (error) {
    fetchErrored = true
    console.error('Failed to fetch discussion:', error)
  }

  // Missing or denied-to-anon: 404 so non-public discussions aren't enumerable.
  if ((!community || !discussion) && (!fetchErrored || !access_token)) {
    notFound()
  }

  // Discipulei: tela traduzida; na comunidade de um desafio, oferece a
  // inscrição (só inscritos leem as conversas do desafio).
  if (!community || !discussion) {
    return <SemAcessoComunidade communityUuid={communityUuid} orgslug={orgslug} />
  }

  return (
    <DiscussionPageClient
      discussion={discussion}
      community={community}
      orgslug={orgslug}
    />
  )
}

export default DiscussionPage
