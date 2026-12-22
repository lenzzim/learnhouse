// Regras puras das telas de assistentes conectados (sem imports: roda em node --test).

/** Áreas que um assistente pode receber, na ordem em que aparecem na tela. */
export const AREAS = [
  { escopo: 'caderno.ler', chave: 'assistentes.area.caderno' },
  { escopo: 'posts.meus', chave: 'assistentes.area.meus_posts' },
  { escopo: 'posts.publicar', chave: 'assistentes.area.publicar' },
  { escopo: 'avisos.publicar', chave: 'assistentes.area.avisos' },
] as const

export type Area = (typeof AREAS)[number]

/** Só as áreas que o servidor oferece a esta pessoa (avisos: só líderes). */
export function areasVisiveis(oferecidos: string[]): Area[] {
  return AREAS.filter((a) => oferecidos.includes(a.escopo))
}

/** Resposta de `GET /assistentes/estado`: só `{ ligado: true }` liga a função. */
export function estaLigado(estado: unknown): boolean {
  return typeof estado === 'object' && estado !== null && (estado as { ligado?: unknown }).ligado === true
}

/** Permitir só com ao menos uma área marcada. */
export function podeEnviar(marcados: string[]): boolean {
  return marcados.length >= 1
}

/** Endereço que a pessoa cola no assistente: `{origem}/api/v1/mcp`. */
export function enderecoMcp(origem: string): string {
  return `${origem.replace(/\/+$/, '')}/api/v1/mcp`
}

/** Login que volta para a mesma tela (caminho interno + busca, sem origem). */
export function urlLoginComRetorno(caminho: string, busca: string): string {
  return `/login?redirect=${encodeURIComponent(`${caminho}${busca}`)}`
}

/** Chave de i18n do estado de uma conexão. */
export function rotuloDoEstado(ativa: boolean): string {
  return ativa ? 'assistentes.estado.ativa' : 'assistentes.estado.desconectada'
}

const LOOPBACK = ['localhost', '127.0.0.1', '::1']
const ESQUEMA_PRIVADO = /^[a-z][a-z0-9+-]*(\.[a-z0-9+-]+)+$/
const ESQUEMAS_PROIBIDOS = ['javascript', 'data', 'vbscript', 'file', 'about', 'blob']
const CONTROLE_OU_ESPACO = /[\u0000-\u0020\u007f-\u009f]/

/**
 * Único endereço para onde a tela pode navegar depois de aprovar ou recusar.
 * https: o host tem de ser o mostrado à pessoa (`redirectHost`); http: só
 * loopback e também o mesmo host; esquema privado de domínio invertido
 * (RFC 8252): permitido. Qualquer outra coisa (javascript:, data:, ...) é `null`.
 */
export function destinoSeguro(url: string, redirectHost: string): string | null {
  if (typeof url !== 'string' || !url || CONTROLE_OU_ESPACO.test(url)) return null
  let u: URL
  try {
    u = new URL(url)
  } catch {
    return null
  }
  const esquema = u.protocol.replace(/:$/, '').toLowerCase()
  const host = u.hostname.replace(/^\[|\]$/g, '').toLowerCase()
  if (esquema === 'https' || esquema === 'http') {
    if (!host || host !== (redirectHost || '').toLowerCase()) return null
    if (esquema === 'http' && !LOOPBACK.includes(host)) return null
    return url
  }
  if (ESQUEMAS_PROIBIDOS.includes(esquema)) return null
  return ESQUEMA_PRIVADO.test(esquema) ? url : null
}
