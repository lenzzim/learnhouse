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
