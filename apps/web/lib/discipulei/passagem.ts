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

/** O dia do cartão é o de Brasília, como o do post. */
export function diaBrasilia(agora: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'America/Sao_Paulo' }).format(agora)
}

/** `() => window.localStorage`: o próprio acesso pode lançar. */
type Guarda = () => Pick<Storage, 'getItem' | 'setItem' | 'removeItem'>

// Uma chave por org, com o dia como valor: não acumula chave a cada dia.
const chaveDoCartao = (orgId: number) => `discipulei:passagem:${orgId}`

/** Lembra se o último resultado do dia teve cartão. */
export function lembrarCartao(guarda: Guarda, orgId: number, dia: string, tinha: boolean): void {
  try {
    if (tinha) guarda().setItem(chaveDoCartao(orgId), dia)
    else guarda().removeItem(chaveDoCartao(orgId))
  } catch {
    // sem armazenamento: sem lugar reservado na próxima abertura
  }
}

export function esperaCartao(guarda: Guarda, orgId: number, dia: string): boolean {
  try {
    return guarda().getItem(chaveDoCartao(orgId)) === dia
  } catch {
    return false
  }
}

/**
 * O que o Hoje mostra. O lugar só é reservado quando há razão para esperar o
 * cartão (o comum é não haver: 204). Um cartão já carregado continua na tela se
 * a atualização falhar.
 */
export function estadoDoCartao(
  passagem: object | null | undefined,
  isError: boolean,
  esperado: boolean
): 'nada' | 'esqueleto' | 'cartao' {
  if (passagem) return 'cartao'
  if (passagem === null || isError) return 'nada'
  return esperado ? 'esqueleto' : 'nada'
}

/** Prazo de cada leitura do texto ou dos nomes: rede parada não prende a tela. */
export const PRAZO_FONTE_MS = 5000

export function comPrazo<T>(promessa: Promise<T>, ms: number): Promise<T> {
  return new Promise((resolve, reject) => {
    const relogio = setTimeout(() => reject(new Error('prazo_esgotado')), ms)
    promessa.then(resolve, reject).finally(() => clearTimeout(relogio))
  })
}
