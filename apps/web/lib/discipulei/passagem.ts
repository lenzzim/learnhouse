/**
 * Regras puras do cartão "Passagem de hoje" (tela Hoje) e do link #comentar.
 * Módulo sem React: roda direto no Node (`node --test`).
 */
import { versaoPorId } from '../biblia/versoes.ts'

/** A versão que a pessoa usa no leitor; sem uma válida, a padrão. */
export function versaoDoCartao(salva: string | null, padrao: string): string {
  return salva && versaoPorId(salva) ? salva : padrao
}

/** Com 0 respostas o cartão convida; a partir de 1 ele conta pessoas. */
export function chaveRespostas(n: number): { chave: 'passagem.respostas' | 'passagem.primeira'; count: number } {
  return { chave: n > 0 ? 'passagem.respostas' : 'passagem.primeira', count: n }
}

export function urlLeitor(ref: string): string {
  return `/biblia?ref=${ref}`
}

/** TCD do dia, já com a passagem a citar (quem cita é o editor do Caderno). */
export function urlTcdComCitacao(dia: string, ref: string, versao: string): string {
  return `/caderno/tcd/${dia}?citar=${ref}&versao=${versao}`
}

/** "Conversar": com #comentar na URL, leva o foco ao campo de comentário. */
export function focarComentarioPeloHash(
  hash: string,
  campo: Pick<HTMLElement, 'focus' | 'scrollIntoView'> | null
): boolean {
  if (hash !== '#comentar' || !campo) return false
  campo.focus({ preventScroll: true })
  campo.scrollIntoView({ block: 'center' })
  return true
}

/** Nota sem nada escrito: só aí a citação entra. Conteúdo ilegível não é vazio. */
export function conteudoVazio(contentJson: string | null | undefined): boolean {
  if (!contentJson) return true
  try {
    const blocos = JSON.parse(contentJson)?.content
    if (!Array.isArray(blocos)) return false
    return blocos.length === 0 || (blocos.length === 1 && blocos[0]?.type === 'paragraph' && !blocos[0].content?.length)
  } catch {
    return false
  }
}
