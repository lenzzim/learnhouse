/* Capítulos abertos há pouco no leitor, guardados no aparelho.
   Sem React nem navegador: quem chama lê e grava o localStorage. */
import { livroPorId } from './referencias.ts'

export const CHAVE_RECENTES = 'discipulei_biblia_recentes'
export const MAX_RECENTES = 5

export type Recente = { livroId: string; capitulo: number }

/** Põe o item no topo, sem repetir livro e capítulo, e corta em `max`. */
export function adicionarRecente(lista: Recente[], item: Recente, max = MAX_RECENTES): Recente[] {
  const outros = lista.filter((r) => r.livroId !== item.livroId || r.capitulo !== item.capitulo)
  return [item, ...outros].slice(0, max)
}

function recenteValido(item: unknown): item is Recente {
  const { livroId, capitulo } = (item ?? {}) as Partial<Recente>
  if (typeof livroId !== 'string' || !Number.isInteger(capitulo)) return false
  const livro = livroPorId(livroId)
  return !!livro && capitulo! >= 1 && capitulo! <= livro.versos.length
}

/** Lê o que foi gravado; texto quebrado ou item inválido é ignorado. */
export function lerRecentes(bruto: string | null): Recente[] {
  try {
    const dados: unknown = JSON.parse(bruto ?? '[]')
    if (!Array.isArray(dados)) return []
    return dados
      .filter(recenteValido)
      // Sem repetidos (fica o primeiro): a tela usa livro e capítulo como chave.
      .filter((r, i, todos) => todos.findIndex((x) => x.livroId === r.livroId && x.capitulo === r.capitulo) === i)
      .slice(0, MAX_RECENTES)
      .map(({ livroId, capitulo }) => ({ livroId, capitulo }))
  } catch {
    return []
  }
}
