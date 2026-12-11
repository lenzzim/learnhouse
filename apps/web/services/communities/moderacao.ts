/**
 * Cliente de denunciar, bloquear e moderar (requisito das lojas para conteúdo
 * gerado por usuário). Rotas em /api/v1/social; o servidor checa org, leitura
 * e papel em todas. Nenhuma resposta traz quem denunciou.
 */
import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader, errorHandling } from '@services/utils/ts/requests'

export type TipoAlvo = 'discussion' | 'comment' | 'profile'

export type MotivoDenuncia =
  | 'spam'
  | 'scam'
  | 'offensive'
  | 'disrespect'
  | 'harassment'
  | 'threat'
  | 'sexual'
  | 'child_safety'
  | 'self_harm'
  | 'personal_data'
  | 'proselytism'
  | 'other'
/** Mesma ordem do servidor. Os de comunidade cristã vêm do ajuste A1 da N53. */
export const MOTIVOS_DENUNCIA: MotivoDenuncia[] = [
  'spam',
  'scam',
  'offensive',
  'disrespect',
  'harassment',
  'threat',
  'sexual',
  'child_safety',
  'self_harm',
  'personal_data',
  'proselytism',
  'other',
]
/** Casos graves (A2): topo da fila, meta de 24 h. */
export const MOTIVOS_GRAVES: MotivoDenuncia[] = ['child_safety', 'self_harm', 'threat']
export const DETALHES_MAX = 500

/** Estado de moderação de um item: null = no ar. */
export type EstadoModeracao = 'review' | 'auto_hidden' | 'hidden' | null

export type SituacaoCaso = 'open' | 'hidden' | 'dismissed'
export type AcaoModeracao = 'hide' | 'dismiss' | 'restore'
/** Sobre a pessoa (A6, mínimo): aviso ou remoção da comunidade. */
export type AcaoPessoa = 'warn' | 'remove'

export interface PessoaRef {
  user_uuid: string
  username: string
  first_name: string
  last_name: string
  avatar_image: string | null
}

export interface PessoaBloqueada extends PessoaRef {
  creation_date: string
}

export interface CasoModeracao {
  case_uuid: string
  target_type: TipoAlvo
  status: SituacaoCaso
  content_state: EstadoModeracao
  flagged_by_filter: boolean
  filter_term: string
  auto_hidden: boolean
  pending_reports: number
  total_reports: number
  reasons: Partial<Record<MotivoDenuncia, number>>
  /** Textos livres, sem identificação de quem escreveu. */
  details: string[]
  title: string
  excerpt: string
  author: PessoaRef | null
  community_uuid: string
  community_name: string
  discussion_uuid: string
  comment_uuid: string
  decision: AcaoModeracao | null
  decided_by: PessoaRef | null
  decided_at: string | null
  /** A2: grave, prazo da meta de análise (24 h graves, 72 h demais) e atraso. */
  severe: boolean
  due_at: string | null
  overdue: boolean
  /** A7: conteúdo retido como evidência. */
  evidence_retained: boolean
  creation_date: string
  update_date: string
}

export interface ListaCasos {
  cases: CasoModeracao[]
  total: number
  open_count: number
}

export interface ConfigModeracao {
  contact_email: string
  auto_hide_threshold: number
  filter_terms: string[]
  /** Grupo de moderadores (null = só admins moderam). */
  moderators_usergroup: { usergroup_uuid: string; name: string } | null
}

export interface ConfigModeracaoSalvar {
  contact_email?: string
  auto_hide_threshold?: number
  filter_terms?: string[]
  /** "" tira o grupo. */
  moderators_usergroup_uuid?: string
}

const base = () => `${getAPIUrl()}social`

async function chamar<T>(url: string, metodo: string, corpo: unknown, token?: string): Promise<T> {
  const res = await fetch(url, RequestBodyWithAuthHeader(metodo, corpo ?? null, null, token))
  return errorHandling(res)
}

// Denunciar -------------------------------------------------------------------

export function denunciar(
  orgId: number,
  dados: { target_type: TipoAlvo; target_uuid: string; reason: MotivoDenuncia; details?: string | null },
  token?: string
) {
  return chamar<{ received: boolean }>(`${base()}/denuncias?org_id=${orgId}`, 'POST', dados, token)
}

// Bloquear --------------------------------------------------------------------

export function bloquear(orgId: number, userUuid: string, token?: string) {
  return chamar<{ blocked: boolean }>(
    `${base()}/bloqueios/${encodeURIComponent(userUuid)}?org_id=${orgId}`,
    'POST',
    null,
    token
  )
}

export function desbloquear(orgId: number, userUuid: string, token?: string) {
  return chamar<{ blocked: boolean }>(
    `${base()}/bloqueios/${encodeURIComponent(userUuid)}?org_id=${orgId}`,
    'DELETE',
    null,
    token
  )
}

export function listarBloqueados(orgId: number, token?: string) {
  return chamar<PessoaBloqueada[]>(`${base()}/bloqueios?org_id=${orgId}`, 'GET', null, token)
}

// Fila (admins e moderadores) -------------------------------------------------

export function listarFila(orgId: number, status: SituacaoCaso, page: number, token?: string) {
  return chamar<ListaCasos>(
    `${base()}/moderacao/fila?org_id=${orgId}&status=${status}&page=${page}&limit=20`,
    'GET',
    null,
    token
  )
}

export function contarPendentes(orgId: number, token?: string) {
  return chamar<{ count: number }>(`${base()}/moderacao/pendentes?org_id=${orgId}`, 'GET', null, token)
}

export function agirNoCaso(orgId: number, caseUuid: string, acao: AcaoModeracao, token?: string) {
  return chamar<CasoModeracao>(
    `${base()}/moderacao/casos/${encodeURIComponent(caseUuid)}?org_id=${orgId}`,
    'POST',
    { action: acao },
    token
  )
}

export function agirSobrePessoa(orgId: number, caseUuid: string, acao: AcaoPessoa, token?: string) {
  return chamar<CasoModeracao>(
    `${base()}/moderacao/casos/${encodeURIComponent(caseUuid)}/pessoa?org_id=${orgId}`,
    'POST',
    { action: acao },
    token
  )
}

// Configuração (admin) e contato publicado -----------------------------------

export function obterConfigModeracao(orgId: number, token?: string) {
  return chamar<ConfigModeracao>(`${base()}/moderacao/config?org_id=${orgId}`, 'GET', null, token)
}

export function salvarConfigModeracao(orgId: number, dados: ConfigModeracaoSalvar, token?: string) {
  return chamar<ConfigModeracao>(`${base()}/moderacao/config?org_id=${orgId}`, 'PUT', dados, token)
}

/** Contato publicado da moderação (público, sem login). */
export async function obterContatoModeracao(orgId: number): Promise<{ email: string | null }> {
  const res = await fetch(`${base()}/moderacao/contato?org_id=${orgId}`, {
    method: 'GET',
    headers: { 'Content-Type': 'application/json' },
  })
  if (!res.ok) return { email: null }
  return (await res.json()) as { email: string | null }
}
