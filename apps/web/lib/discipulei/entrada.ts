/**
 * Entrada do visitante (N59): funções puras, sem React nem next/*.
 *
 * - `destinoLogin`: para onde mandar quem chega sem sessão a uma página que
 *   exige login (comunidade, Agenda). Usa o `?next=` que a tela de login já
 *   aceita. Só caminho interno sobrevive; o resto cai em `/`. A tela de login
 *   e o /redirect_from_auth (proxy.ts) conferem de novo: três barreiras.
 * - `fonteOg`: de onde a imagem de prévia (/api/og) pode tirar o título.
 *   Nunca da sessão nem da leitura da comunidade, só de rotas públicas que
 *   não mostram conteúdo: a vitrine (nome da área) e o compartilhado (título
 *   do post que o autor liberou para fora).
 */

import { safeInternalPath } from '../../services/security/url.ts'

/** Login com volta para `caminho` (rota do navegador, sem /orgs/<slug>). */
export function destinoLogin(caminho: string | null | undefined): string {
  const seguro = caminho ? safeInternalPath(caminho, '/') : '/'
  return `/login?next=${encodeURIComponent(seguro || '/')}`
}

export type SituacaoSessao = 'visitante' | 'renovando' | 'logado'

/**
 * Quem pede a página, pela sessão do servidor (`getServerSession`):
 * - `visitante`: nenhuma sessão -> login com volta;
 * - `renovando`: membro com o access token vencido e o cookie de refresh
 *   ainda lá (`unresolved`). O servidor não pode renovar sem queimar o token
 *   (ver lib/auth/server.ts); o cliente renova e recarrega a rota. Nunca
 *   login nem 404 nem lista vazia;
 * - `logado`: tem access token.
 */
export function situacaoSessao(
  session: { unresolved?: boolean; tokens?: { access_token?: string } | null } | null | undefined
): SituacaoSessao {
  if (!session) return 'visitante'
  if (session.unresolved || !session.tokens?.access_token) return 'renovando'
  return 'logado'
}

/** Uma área da vitrine: só metadados, nunca conteúdo (Task 3, §6.2). */
export interface AreaVitrine {
  community_uuid: string
  name: string
  secao: string | null
  ordem: number | null
  frase: string | null
  icone: string | null
  cor: string | null
  thumbnail_image: string | null
}

type RespostaHttp = { ok: boolean; json: () => Promise<unknown> }

const textoOuNulo = (v: unknown) => (typeof v === 'string' && v ? v : null)

/**
 * Lê a resposta de GET /communities/org/{id}/vitrine. Qualquer coisa que não
 * seja 2xx com uma lista vira lista vazia: org abaixo do plano Standard
 * responde 403, o limitador responde 429, e a página de entrada tem de abrir
 * mesmo assim (chamada + Entrar/Criar conta, sem áreas). Só os campos da
 * vitrine passam adiante.
 */
export async function lerVitrine(res: RespostaHttp | null | undefined): Promise<AreaVitrine[]> {
  if (!res || !res.ok) return []
  let dados: unknown
  try {
    dados = await res.json()
  } catch {
    return []
  }
  if (!Array.isArray(dados)) return []
  const areas: AreaVitrine[] = []
  for (const a of dados) {
    if (!a || typeof a !== 'object') continue
    const r = a as Record<string, unknown>
    if (typeof r.community_uuid !== 'string' || typeof r.name !== 'string') continue
    areas.push({
      community_uuid: r.community_uuid,
      name: r.name,
      secao: textoOuNulo(r.secao),
      ordem: typeof r.ordem === 'number' ? r.ordem : null,
      frase: textoOuNulo(r.frase),
      icone: textoOuNulo(r.icone),
      cor: textoOuNulo(r.cor),
      thumbnail_image: textoOuNulo(r.thumbnail_image),
    })
  }
  return areas
}

export type FonteOg = 'vitrine' | 'compartilhado' | 'fixa' | 'generica'

/**
 * `espaco` -> vitrine (só áreas abertas a todo membro, só o nome);
 * `discussao` -> compartilhado (só post compartilhável, só o título);
 * `comunidades` -> texto fixo; qualquer outra coisa -> imagem genérica.
 */
export function fonteOg(tipo: string | null | undefined): FonteOg {
  if (tipo === 'espaco') return 'vitrine'
  if (tipo === 'discussao') return 'compartilhado'
  if (tipo === 'comunidades') return 'fixa'
  return 'generica'
}
