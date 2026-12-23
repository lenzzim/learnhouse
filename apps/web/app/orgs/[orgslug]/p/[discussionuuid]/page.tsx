import React, { cache } from 'react'
import { Metadata } from 'next'
import { headers } from 'next/headers'
import { notFound } from 'next/navigation'
import { getOrganizationContextInfo } from '@services/organizations/orgs'
import { lerPostCompartilhado, type LeituraCompartilhado } from '@services/communities/membros'
import { cabecalhosDoVisitante, resultadoCompartilhado } from '@/lib/discipulei/entrada'
import { imagensOg } from '@/lib/discipulei/og.server'
import PostCompartilhadoCliente from '@components/Discipulei/Compartilhar/PostCompartilhado'
import PostCompartilhadoIndisponivel from '@components/Discipulei/Compartilhar/PostCompartilhadoIndisponivel'

// Post compartilhado fora da comunidade (N44): título, autor (nome público) e
// um trecho de ~280 caracteres. O servidor só devolve posts de espaços
// públicos e compartilháveis; para o resto, 404. Fora do (withmenu): sem shell.
// N59: limite de ritmo (429) ou API fora não viram 404, e sim "tente de novo".
export const dynamic = 'force-dynamic'

type Params = { orgslug: string; discussionuuid: string }

// cache() do React: metadados e página dividem UMA leitura por requisição
// (não guarda nada entre visitas; desligou, sumiu).
const carregar = cache(async function carregar(
  orgslug: string,
  discussionuuid: string
): Promise<{ org: any; leitura: LeituraCompartilhado }> {
  let org: any
  try {
    org = await getOrganizationContextInfo(orgslug, { revalidate: 120, tags: ['organizations'] })
  } catch (e: any) {
    // Org inexistente (404) = não encontrado; limite/falha da API = tente de novo.
    const estado = resultadoCompartilhado(typeof e?.status === 'number' ? e.status : null)
    return { org: null, leitura: { estado: estado === 'ok' ? 'tente_de_novo' : estado, post: null } }
  }
  if (!org?.id) return { org: null, leitura: { estado: 'nao_encontrado', post: null } }
  // A API limita por IP: repassa o IP do visitante, não o deste servidor.
  const h = await headers()
  const leitura = await lerPostCompartilhado(org.id, discussionuuid, cabecalhosDoVisitante((n) => h.get(n)))
  return { org, leitura }
})

export async function generateMetadata(props: { params: Promise<Params> }): Promise<Metadata> {
  const { orgslug, discussionuuid } = await props.params
  const { org, leitura } = await carregar(orgslug, discussionuuid)
  const post = leitura.post
  if (!post) return { title: 'Discipulei', robots: { index: false, follow: false } }
  const siteName = org?.name || 'Discipulei'
  // A prévia mostra só o trecho, nunca o post inteiro.
  const og = await imagensOg(
    orgslug,
    { tipo: 'discussao', comunidade: post.community_uuid, discussao: post.discussion_uuid },
    post.title
  )
  return {
    title: post.title,
    description: post.excerpt,
    robots: { index: false, follow: false },
    openGraph: { ...og.openGraph, title: post.title, description: post.excerpt, siteName, type: 'article' },
    twitter: { ...og.twitter, title: post.title, description: post.excerpt },
  }
}

export default async function PostCompartilhadoPage(props: { params: Promise<Params> }) {
  const { orgslug, discussionuuid } = await props.params
  const { leitura } = await carregar(orgslug, discussionuuid)
  if (leitura.estado === 'tente_de_novo') return <PostCompartilhadoIndisponivel />
  if (!leitura.post) notFound()
  return <PostCompartilhadoCliente orgslug={orgslug} post={leitura.post} />
}
