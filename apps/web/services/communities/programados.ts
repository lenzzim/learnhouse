import { getAPIUrl } from '@services/config/config'
import {
  RequestBodyWithAuthHeader,
  getResponseMetadata,
} from '@services/utils/ts/requests'
import type { StatusProgramado } from '@/lib/discipulei/programados'

/** Espelha ScheduledPostRead da API. */
export interface Programado {
  scheduled_uuid: string
  community_uuid: string
  community_name: string
  title: string
  label: string
  /** UTC ISO 8601 com Z. */
  publish_at: string
  /** "AAAA-MM-DDTHH:MM" em Brasília. */
  publish_at_local: string
  status: StatusProgramado
  is_aviso: boolean
  source: 'texto' | 'nota'
  discussion_uuid?: string | null
  failure_reason?: string | null
  created_via: 'app' | 'mcp'
}

export interface ProgramadoCreate {
  title: string
  /** Tiptap JSON serializado, igual ao create-discussion. */
  content: string | null
  label: string
  /** "AAAA-MM-DDTHH:MM" em Brasília; ausente/null = publica agora. */
  publish_at_local?: string | null
  is_aviso?: boolean
}

export interface ProgramadoUpdate {
  title?: string
  content?: string | null
  label?: string
  publish_at_local?: string
}

async function chamar<T>(url: string, init: RequestInit): Promise<T> {
  const result: any = await fetch(url, init)
  const res = await getResponseMetadata(result)
  if (!res.success) {
    const detail = res.data?.detail || res.data?.message || res.data
    let message: string
    if (typeof detail === 'string') {
      message = detail
    } else if (detail && typeof detail === 'object' && typeof detail.message === 'string') {
      message = detail.message
    } else {
      message = JSON.stringify(detail)
    }
    const error: any = new Error(message)
    error.status = res.status
    error.detail = detail
    throw error
  }
  return res.data as T
}

export function agendarPost(
  communityUuid: string,
  body: ProgramadoCreate,
  token: string
): Promise<Programado> {
  return chamar(
    `${getAPIUrl()}communities/${communityUuid}/scheduled`,
    RequestBodyWithAuthHeader('POST', body, null, token)
  )
}

export function listarMeusProgramados(
  orgId: number,
  token: string,
  incluirEncerrados = false
): Promise<Programado[]> {
  const q = new URLSearchParams({ org_id: String(orgId), incluir_encerrados: String(incluirEncerrados) })
  return chamar(
    `${getAPIUrl()}communities/scheduled/mine?${q.toString()}`,
    RequestBodyWithAuthHeader('GET', null, null, token)
  )
}

export function editarProgramado(
  uuid: string,
  body: ProgramadoUpdate,
  token: string
): Promise<Programado> {
  return chamar(
    `${getAPIUrl()}communities/scheduled/${uuid}`,
    RequestBodyWithAuthHeader('PUT', body, null, token)
  )
}

export function cancelarProgramado(uuid: string, token: string): Promise<Programado> {
  return chamar(
    `${getAPIUrl()}communities/scheduled/${uuid}/cancel`,
    RequestBodyWithAuthHeader('POST', {}, null, token)
  )
}
