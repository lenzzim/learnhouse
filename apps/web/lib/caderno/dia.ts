/**
 * Página do dia do Caderno: utilitários puros (sem React), testados em
 * dia.test.mjs.
 */

/**
 * O que a linha do Tempo com Deus oferece: abrir o que já tem texto ou
 * começar. TCD vazio no servidor conta como inexistente.
 */
export function acaoTcd(tcd: { excerpt: string } | null): 'abrir' | 'comecar' {
  return tcd && tcd.excerpt.trim() ? 'abrir' : 'comecar'
}

/** "segunda-feira, 14 de dezembro" (pt-BR) a partir de AAAA-MM-DD, no fuso local. */
export function tituloDoDia(data: string, local: string): string {
  const [a, m, d] = data.split('-').map(Number)
  return new Date(a, m - 1, d).toLocaleDateString(local, { weekday: 'long', day: 'numeric', month: 'long' })
}

/**
 * Dia do calendário que abre a página do dia: hoje, o passado e qualquer dia
 * futuro que já tenha notas (ex.: preparo de culto com data marcada).
 */
export function diaNavegavel(data: string, hoje: string, temNotas: boolean): boolean {
  return data <= hoje || temNotas
}
