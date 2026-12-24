import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader, errorHandling } from '@services/utils/ts/requests'

export interface PassagemHoje {
  ref: string
  referencia: string
  pergunta: string
  community_uuid: string
  discussion_uuid: string
  respostas: number
}

/** A passagem publicada hoje; null quando não há (204). */
export async function obterPassagemHoje(orgId: number, token: string): Promise<PassagemHoje | null> {
  const res = await fetch(`${getAPIUrl()}passagem/hoje?org_id=${orgId}`, RequestBodyWithAuthHeader('GET', null, null, token))
  if (res.status === 204) return null
  return errorHandling(res)
}
