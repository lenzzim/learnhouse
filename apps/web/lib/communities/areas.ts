/**
 * Organização das áreas da comunidade (N59): seções, ordem e paleta.
 * Fonte da verdade das listas: apps/api/src/services/communities/areas.py
 * (um teste confere a paridade). Funções puras, usadas pela lista da
 * comunidade, pela barra lateral e pela página de entrada.
 */

import { fixadoEm } from './fixados.ts'

export const SECOES = ['comunidade', 'discipulos', 'homens_mulheres', 'desafios'] as const
export type Secao = (typeof SECOES)[number]

export const ICONES: readonly string[] = ['book-open', 'heart-handshake', 'message-circle-question', 'sun', 'users', 'calendar', 'pen-line', 'church', 'flame', 'sprout', 'compass', 'library', 'scroll-text', 'mountain', 'star', 'trophy', 'flag', 'hand-heart', 'lightbulb', 'megaphone']

/** Chave da paleta -> cor CSS. Todas têm contraste AA com texto branco. */
export const CORES: Record<string, string> = {
  areia: '#7d5f3c',
  oliva: '#5a6628',
  ceu: '#2c6288',
  terra: '#9c4a28',
  vinho: '#86303f',
  mel: '#7c5800',
  pedra: '#4f5963',
  musgo: '#38664a',
}

export interface AreaOrdenavel {
  ordem?: number | null
  creation_date?: string | null
  moderation_settings?: { pinned_at?: string | null } | null
}

export interface AreaComSecao extends AreaOrdenavel {
  secao?: string | null
}

function tempo(iso?: string | null): number {
  const v = iso ? new Date(iso).getTime() : NaN
  return Number.isNaN(v) ? 0 : v
}

/** Fixadas primeiro, depois `ordem` (nulos no fim), depois data de criação. */
export function ordenarAreas<T extends AreaOrdenavel>(areas: T[]): T[] {
  return [...areas].sort((a, b) => {
    const fa = fixadoEm(a)
    const fb = fixadoEm(b)
    if (fa && fb) return tempo(fa) - tempo(fb)
    if (fa) return -1
    if (fb) return 1
    const oa = a.ordem ?? null
    const ob = b.ordem ?? null
    if (oa !== null && ob !== null && oa !== ob) return oa - ob
    if (oa !== null && ob === null) return -1
    if (oa === null && ob !== null) return 1
    return tempo(a.creation_date) - tempo(b.creation_date)
  })
}

/**
 * Agrupa por seção. Seções fixas na ordem de `SECOES`; chaves calculadas fora
 * da lista (ex.: `grupo:<nomes>`) vêm depois, em ordem alfabética. Área sem
 * `secao` usa `secaoCalculada`. Seção vazia não aparece.
 */
export function agruparPorSecao<T extends AreaComSecao>(
  areas: T[],
  secaoCalculada: (a: T) => string,
  /** `false` mantém a ordem recebida dentro de cada seção (ordenação escolhida na tela). */
  ordenar: boolean = true
): { secao: string; areas: T[] }[] {
  const grupos = new Map<string, T[]>()
  for (const a of ordenar ? ordenarAreas(areas) : areas) {
    const chave = a.secao || secaoCalculada(a)
    const lista = grupos.get(chave)
    if (lista) lista.push(a)
    else grupos.set(chave, [a])
  }
  const indice = (s: string) => (SECOES as readonly string[]).indexOf(s)
  return [...grupos.entries()]
    .sort(([x], [y]) => {
      const ix = indice(x)
      const iy = indice(y)
      if (ix >= 0 && iy >= 0) return ix - iy
      if (ix >= 0) return -1
      if (iy >= 0) return 1
      return x.localeCompare(y)
    })
    .map(([secao, itens]) => ({ secao, areas: itens }))
}

function luminancia(hex: string): number {
  const canal = (i: number) => {
    const c = parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * canal(0) + 0.7152 * canal(1) + 0.0722 * canal(2)
}

/** Razão de contraste WCAG entre o branco e a cor (#rrggbb). */
export function contrasteComBranco(hex: string): number {
  return 1.05 / (luminancia(hex) + 0.05)
}
