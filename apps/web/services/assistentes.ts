import { getAPIUrl } from '@services/config/config'
import {
  RequestBodyWithAuthHeader,
  getResponseMetadata,
} from '@services/utils/ts/requests'

/** Espelha PedidoRead da API. `client_name` é escolhido por quem registrou o cliente: não é de confiança. */
export interface PedidoAssistente {
  client_name: string
  redirect_host: string
  elegivel: boolean
  lider: boolean
  escopos_oferecidos: string[]
  texto_e_rascunho: boolean
}

/** Espelha ConexaoRead da API. */
export interface ConexaoAssistente {
  connection_uuid: string
  client_name: string
  escopos: string[]
  created_at: string
  last_used_at?: string | null
  ativa: boolean
  revoked_reason?: string | null
}

async function chamar<T>(url: string, init: RequestInit): Promise<T> {
  const result: any = await fetch(url, init)
  const res = await getResponseMetadata(result)
  if (!res.success) {
    const detail = res.data?.detail || res.data?.message
    const error: any = new Error(typeof detail === 'string' ? detail : `HTTP ${res.status}`)
    error.status = res.status
    throw error
  }
  return res.data as T
}

/** Se a função de assistentes está ligada no servidor (rota sempre disponível, sem dados da pessoa). */
export function lerEstadoAssistentes(): Promise<{ ligado: boolean }> {
  return chamar(`${getAPIUrl()}assistentes/estado`, { method: 'GET' })
}

export function lerPedidoAssistente(
  pedido: string,
  orgId: number,
  token: string
): Promise<PedidoAssistente> {
  return chamar(
    `${getAPIUrl()}assistentes/pedidos/${encodeURIComponent(pedido)}?org_id=${orgId}`,
    RequestBodyWithAuthHeader('GET', null, null, token)
  )
}

export function aprovarPedidoAssistente(
  pedido: string,
  orgId: number,
  escopos: string[],
  token: string
): Promise<{ redirect_url: string }> {
  return chamar(
    `${getAPIUrl()}assistentes/pedidos/${encodeURIComponent(pedido)}/aprovar`,
    RequestBodyWithAuthHeader('POST', { org_id: orgId, escopos }, null, token)
  )
}

export function recusarPedidoAssistente(
  pedido: string,
  token: string
): Promise<{ redirect_url: string }> {
  return chamar(
    `${getAPIUrl()}assistentes/pedidos/${encodeURIComponent(pedido)}/recusar`,
    RequestBodyWithAuthHeader('POST', {}, null, token)
  )
}

export function listarAssistentesConectados(
  orgId: number,
  token: string
): Promise<ConexaoAssistente[]> {
  return chamar(
    `${getAPIUrl()}assistentes?org_id=${orgId}`,
    RequestBodyWithAuthHeader('GET', null, null, token)
  )
}

export function desconectarAssistente(
  connectionUuid: string,
  token: string
): Promise<ConexaoAssistente> {
  return chamar(
    `${getAPIUrl()}assistentes/${encodeURIComponent(connectionUuid)}/desconectar`,
    RequestBodyWithAuthHeader('POST', {}, null, token)
  )
}
