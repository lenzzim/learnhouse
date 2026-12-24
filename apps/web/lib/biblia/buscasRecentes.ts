/* Buscas recentes da Bíblia, guardadas só neste aparelho (nada vai ao servidor).
   Funções puras + três invólucros do localStorage que nunca lançam
   (modo privado, armazenamento cheio, ou fora do navegador). */

export const CHAVE_BUSCAS = 'discipulei_biblia_buscas'
export const MAX_BUSCAS = 5
const MAX_CARACTERES = 200 // o mesmo limite da API de busca

const limpar = (busca: string) => busca.replace(/\s+/g, ' ').trim().slice(0, MAX_CARACTERES)
const chave = (busca: string) => busca.toLocaleLowerCase()

/** Põe a busca no topo, sem repetir (maiúsculas e espaços não contam), e corta em `max`. */
export function adicionarBusca(lista: string[], busca: string, max = MAX_BUSCAS): string[] {
  const nova = limpar(busca)
  if (nova.length < 2) return lista
  return [nova, ...lista.filter((b) => chave(b) !== chave(nova))].slice(0, max)
}

/** Lê o que foi gravado; texto quebrado ou item inválido é ignorado. */
export function lerBuscas(bruto: string | null): string[] {
  try {
    const dados: unknown = JSON.parse(bruto ?? '[]')
    if (!Array.isArray(dados)) return []
    return dados
      .filter((b): b is string => typeof b === 'string' && limpar(b).length >= 2)
      .map(limpar)
      .filter((b, i, todas) => todas.findIndex((x) => chave(x) === chave(b)) === i)
      .slice(0, MAX_BUSCAS)
  } catch {
    return []
  }
}

export function buscasDoAparelho(): string[] {
  try {
    return lerBuscas(window.localStorage.getItem(CHAVE_BUSCAS))
  } catch {
    return []
  }
}

export function gravarBuscaNoAparelho(busca: string): void {
  try {
    window.localStorage.setItem(CHAVE_BUSCAS, JSON.stringify(adicionarBusca(buscasDoAparelho(), busca)))
  } catch {
    // armazenamento bloqueado: segue sem lembrar
  }
}

export function limparBuscasDoAparelho(): void {
  try {
    window.localStorage.removeItem(CHAVE_BUSCAS)
  } catch {
    // armazenamento bloqueado: nada a apagar
  }
}
