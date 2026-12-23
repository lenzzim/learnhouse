/**
 * Cliente da API legal (N60): aceite dos termos, idade e exclusão de conta.
 * Rotas em /api/v1/legal. Erros chegam como `error.detail = { code, message }`.
 */
import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader, errorHandling } from '@services/utils/ts/requests'

export type EstadoLegal = 'ok' | 'pending' | 'blocked_age'

export interface SituacaoLegal {
  state: EstadoLegal
  needs_age: boolean
  legacy: boolean
  terms_version: number
  privacy_version: number
  accepted_terms_version: number | null
  accepted_privacy_version: number | null
  /** Falso para quem tem mês de nascimento mas ainda não informou o dia. */
  birth_day_known: boolean
  /** "MM-DD"; só na situação do próprio usuário. */
  birthday: string | null
  /** Dias do mês de nascimento guardado; null sem mês válido. */
  birth_month_days: number | null
}

export interface AceiteBody {
  terms_version: number
  privacy_version: number
  faith_consent: boolean
  /** AAAA-MM; só quando a conta ainda não tem. */
  birth_month?: string
  /** Dia do mês; vai junto com birth_month. */
  birth_day?: number
}

export type SituacaoExclusao = 'pending' | 'done' | 'canceled'

export interface PedidoExclusao {
  request_uuid: string
  status: SituacaoExclusao
  requested_at: string
  canceled_at: string | null
  concluded_at: string | null
}

export interface PedidoExclusaoAdmin extends PedidoExclusao {
  user_uuid: string
  username: string
  display_name: string | null
  email: string | null
  can_conclude: boolean
}

const base = () => `${getAPIUrl()}legal`

async function chamar(method: string, caminho: string, body: any, token: string) {
  const res = await fetch(`${base()}${caminho}`, RequestBodyWithAuthHeader(method, body, null, token))
  return errorHandling(res)
}

export async function obterSituacaoLegal(token: string): Promise<SituacaoLegal> {
  return chamar('GET', '/status', null, token)
}

export async function aceitarTermos(body: AceiteBody, token: string): Promise<SituacaoLegal> {
  return chamar('POST', '/accept', body, token)
}

/** Guarda o dia de quem já tem o mês de nascimento válido. */
export async function salvarDiaNascimento(dia: number, token: string): Promise<SituacaoLegal> {
  return chamar('PUT', '/me/birth-day', { birth_day: dia }, token)
}

/** null quando a pessoa não tem pedido. */
export async function obterPedidoExclusao(token: string): Promise<PedidoExclusao | null> {
  return chamar('GET', '/deletion-request', null, token)
}

export async function pedirExclusao(token: string): Promise<PedidoExclusao> {
  return chamar('POST', '/deletion-request', null, token)
}

export async function cancelarPedidoExclusao(token: string): Promise<PedidoExclusao> {
  return chamar('DELETE', '/deletion-request', null, token)
}

export async function listarPedidosExclusao(
  orgId: number,
  situacao: SituacaoExclusao,
  pagina: number,
  token: string,
): Promise<PedidoExclusaoAdmin[]> {
  const q = new URLSearchParams({ org_id: String(orgId), status: situacao, page: String(pagina) })
  return chamar('GET', `/admin/deletion-requests?${q.toString()}`, null, token)
}

export async function concluirExclusao(
  requestUuid: string,
  confirmacao: string,
  token: string,
): Promise<PedidoExclusao> {
  return chamar(
    'POST',
    `/admin/deletion-requests/${encodeURIComponent(requestUuid)}/conclude`,
    { confirmation: confirmacao },
    token,
  )
}
