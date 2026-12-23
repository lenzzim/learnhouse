/**
 * Imagem de prévia de link (Open Graph) da comunidade (Discipulei, item 3.4).
 *
 * P&B, tipográfica: marca, título e espaço. O título e o espaço NUNCA vêm da
 * URL nem da sessão. N59: o visitante não lê a comunidade, então a imagem só
 * usa rotas públicas que não mostram conteúdo (ver `fonteOg`):
 *
 *   /api/og                                  genérica
 *   /api/og?tipo=comunidades                 frase fixa
 *   /api/og?tipo=espaco&o=<org>&c=<id>       nome da área, se está na vitrine
 *   /api/og?tipo=discussao&o=<org>&d=<id>    título do post, se o autor o
 *                                            compartilhou (/compartilhado);
 *                                            o espaço só se está na vitrine
 *
 * Qualquer outra coisa (área fora da vitrine, post não compartilhável,
 * inexistente, org desconhecida, erro) cai na imagem genérica.
 */

import { ImageResponse } from 'next/og'
import type { NextRequest } from 'next/server'
import { getOrganizationContextInfo } from '@services/organizations/orgs'
import { obterPostCompartilhado } from '@services/communities/membros'
import { obterVitrine } from '@services/communities/vitrine'
import { cabecalhosDoVisitante, fonteOg } from '@/lib/discipulei/entrada'

export const dynamic = 'force-dynamic'

const LARGURA = 1200
const ALTURA = 630
const ID_VALIDO = /^[A-Za-z0-9-]{8,64}$/
const ORG_VALIDA = /^[A-Za-z0-9_-]{1,64}$/

function cortar(texto: string, max: number): string {
  const t = texto.replace(/\s+/g, ' ').trim()
  // "..." em ASCII: a fonte padrão do next/og pode não ter o caractere de reticências.
  return t.length > max ? `${t.slice(0, max - 3).trimEnd()}...` : t
}

type Dados = { titulo: string | null; espaco: string | null }
const NADA: Dados = { titulo: null, espaco: null }

async function idDaOrg(slug: string | null): Promise<number | null> {
  if (!slug || !ORG_VALIDA.test(slug)) return null
  const org = await getOrganizationContextInfo(slug, { revalidate: 120, tags: ['organizations'] })
  return Number.isInteger(org?.id) ? org.id : null
}

async function dadosPublicos(req: NextRequest): Promise<Dados> {
  const p = req.nextUrl.searchParams
  const fonte = fonteOg(p.get('tipo'))
  // Limite por IP da API conta quem pediu a imagem, não este servidor. Limite
  // estourado (429) ou API fora caem na imagem genérica, como o resto.
  const visitante = cabecalhosDoVisitante((n) => req.headers.get(n))
  try {
    if (fonte === 'fixa') return { titulo: 'Espaços da comunidade', espaco: null }
    if (fonte === 'vitrine') {
      const id = p.get('c') || ''
      if (!ID_VALIDO.test(id)) return NADA
      const orgId = await idDaOrg(p.get('o'))
      if (!orgId) return NADA
      const area = (await obterVitrine(orgId, visitante)).find((a) => a.community_uuid === `community_${id}`)
      return area ? { titulo: cortar(area.name, 80), espaco: null } : NADA
    }
    if (fonte === 'compartilhado') {
      const id = p.get('d') || ''
      if (!ID_VALIDO.test(id)) return NADA
      const orgId = await idDaOrg(p.get('o'))
      if (!orgId) return NADA
      const post = await obterPostCompartilhado(orgId, `discussion_${id}`, visitante)
      if (!post?.title) return NADA
      const area = (await obterVitrine(orgId, visitante)).find((a) => a.community_uuid === post.community_uuid)
      return { titulo: cortar(post.title, 110), espaco: area ? cortar(area.name, 60) : null }
    }
  } catch {
    // Negado, inexistente ou API fora: genérica.
  }
  return NADA
}

export async function GET(req: NextRequest) {
  const { titulo, espaco } = await dadosPublicos(req)

  return new ImageResponse(
    (
      <div
        style={{
          width: '100%',
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          padding: '64px 72px',
          background: '#121211',
          color: '#ecebe7',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', fontSize: 30, letterSpacing: 1, color: '#a3a19c' }}>
          <div style={{ display: 'flex', width: 14, height: 14, borderRadius: 7, background: '#ecebe7', marginRight: 16 }} />
          Discipulei
        </div>
        <div style={{ display: 'flex', flexDirection: 'column' }}>
          {espaco && (
            <div style={{ display: 'flex', fontSize: 30, color: '#a3a19c', marginBottom: 20 }}>{espaco}</div>
          )}
          <div
            style={{
              display: 'flex',
              fontSize: titulo && titulo.length > 60 ? 60 : 76,
              lineHeight: 1.12,
              maxWidth: 1000,
            }}
          >
            {titulo || 'Leia a Bíblia, escreva e partilhe com a comunidade.'}
          </div>
        </div>
        <div style={{ display: 'flex', height: 2, background: 'rgba(236,235,231,0.25)' }} />
      </div>
    ),
    {
      width: LARGURA,
      height: ALTURA,
      headers: { 'Cache-Control': 'public, max-age=600, s-maxage=600' },
    }
  )
}
