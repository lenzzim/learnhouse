import { getAPIUrl } from '@services/config/config'
import { errorHandling } from '@services/utils/ts/requests'

export interface VersiculoDoDia {
  dia: string
  ref: string
  fonte: 'youversion' | 'lista'
}

/** A referência do dia (rota pública, sem token); o texto vem do leitor. */
export async function obterVersiculoDoDia(): Promise<VersiculoDoDia> {
  const res = await fetch(`${getAPIUrl()}biblia/versiculo-do-dia`)
  return errorHandling(res)
}
