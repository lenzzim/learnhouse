/**
 * Utilitários puros do estudo dos originais (dados STEPBible em
 * public/biblia-dados/original e /lexico). Sem imports: roda no Node.
 */

/** Palavra do AT: [hebraico, transliteração, strong, morfologia, glosa_en] */
export type PalavraHeb = [string, string, string, string, string]
/** Palavra do NT: [grego, transliteração, strong, morfologia, glosa_en, glosa_es, marca ''|'N'|'K'] */
export type PalavraGrc = [string, string, string, string, string, string, string]
export type PalavraOriginal = PalavraHeb | PalavraGrc
/** Capítulo: índice = versículo (0 = título dos Salmos) */
export type CapituloOriginal = PalavraOriginal[][]

export interface Verbete {
  lema: string
  translit: string
  morf: string
  glosa: string
  /** definição em inglês; só <br>, <b>, <i> (o resto vem escapado) */
  def: string
}

export const CREDITO_STEPBIBLE = 'Dados do STEPBible.org (Tyndale House, Cambridge), CC BY 4.0'
export const URL_STEPBIBLE = 'https://www.stepbible.org'

/** "H7225G" -> "biblia-dados/lexico/H/72.json"; "G21501" -> ".../G/215.json". null se inválido. */
export function caminhoLexico(strong: string): string | null {
  const m = /^([HG])(\d{1,5})[A-Za-z]?$/.exec(strong)
  if (!m) return null
  const bloco = String(Math.floor(Number(m[2]) / 100)).padStart(2, '0')
  return `/biblia-dados/lexico/${m[1]}/${bloco}.json`
}

export function ehNovoTestamento(palavra: PalavraOriginal): palavra is PalavraGrc {
  return palavra.length >= 7
}

export type ParteDef =
  | { tipo: 'texto'; texto: string; negrito: boolean; italico: boolean }
  | { tipo: 'quebra' }

const ENTIDADES: Record<string, string> = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&#39;': "'" }

/**
 * Converte a definição sanitizada em partes para renderizar como texto React
 * (nada de innerHTML). Tags desbalanceadas não quebram: o estado só liga/desliga.
 */
export function partesDefinicao(def: string): ParteDef[] {
  const partes: ParteDef[] = []
  let negrito = false
  let italico = false
  for (const pedaco of def.split(/(<br>|<\/?[bi]>)/)) {
    if (!pedaco) continue
    if (pedaco === '<br>') partes.push({ tipo: 'quebra' })
    else if (pedaco === '<b>') negrito = true
    else if (pedaco === '</b>') negrito = false
    else if (pedaco === '<i>') italico = true
    else if (pedaco === '</i>') italico = false
    else partes.push({ tipo: 'texto', texto: pedaco.replace(/&(amp|lt|gt|quot|#39);/g, (e) => ENTIDADES[e]), negrito, italico })
  }
  return partes
}

/* ---------------------------------------------- traduções (pt / es) */

/** Língua das glosas e definições: pt, es ou o inglês original. */
export type IdiomaOriginal = 'pt' | 'es' | 'en'
/** Glosas traduzidas de um capítulo, alinhadas por posição com o original ('' = sem tradução). */
export type GlosasCapitulo = string[][]
export interface VerbeteTraduzido {
  glosa: string
  def: string
}

/** Passa a true depois da revisão humana por amostragem (muda o aviso). */
export const REVISADA_POR_AMOSTRAGEM = false

/** Língua da interface -> língua do original: pt* -> pt, es* -> es, resto -> en. */
export function idiomaOriginal(lang: string | undefined | null): IdiomaOriginal {
  const l = (lang ?? '').toLowerCase()
  if (l.startsWith('pt')) return 'pt'
  if (l.startsWith('es')) return 'es'
  return 'en'
}

/** A tradução quando tem texto; senão a glosa em inglês. */
export function glosaNaLingua(glosaEn: string, traduzida: string | undefined): string {
  return traduzida && traduzida.trim() ? traduzida : glosaEn
}

/** "/biblia-dados/original-pt/RUT/1.json"; null em inglês. */
export function caminhoGlosas(livroId: string, capitulo: number, idioma: IdiomaOriginal): string | null {
  if (idioma === 'en') return null
  return `/biblia-dados/original-${idioma}/${livroId}/${capitulo}.json`
}

/** Como caminhoLexico, em lexico-<idioma>; null em inglês ou strong inválido. */
export function caminhoLexicoTraduzido(strong: string, idioma: IdiomaOriginal): string | null {
  if (idioma === 'en') return null
  const caminho = caminhoLexico(strong)
  return caminho ? caminho.replace('/biblia-dados/lexico/', `/biblia-dados/lexico-${idioma}/`) : null
}

/** Há texto traduzido por IA na tela? (glosas do capítulo, glosa da palavra ou definição) */
export function haTextoTraduzido(p: { glosasCapitulo?: boolean; glosaTraduzida?: string; verbeteTraduzido?: boolean }): boolean {
  return !!p.glosasCapitulo || !!p.glosaTraduzida?.trim() || !!p.verbeteTraduzido
}

/** Rótulo da definição: com tradução (rótulo + aviso) ou onde já existia o rótulo em inglês. */
export function mostrarRotuloDefinicao(temTraducao: boolean, rotuloSemTraducao: boolean): boolean {
  return temTraducao || rotuloSemTraducao
}

export function chaveAvisoTraducao(): 'biblia.aviso_traducao_ia' | 'biblia.aviso_traducao_ia_revisada' {
  return REVISADA_POR_AMOSTRAGEM ? 'biblia.aviso_traducao_ia_revisada' : 'biblia.aviso_traducao_ia'
}
