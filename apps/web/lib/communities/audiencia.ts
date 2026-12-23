/**
 * Para quem o espaço é (`audience`), calculado no servidor a partir do acesso
 * real: `open` (público), `members` (privado sem grupo, só membros logados) e
 * `group` (privado ligado a grupos de usuários). Nunca é configurado à mão.
 *
 * Também agrupa a lista de espaços em seções: "Comunidade" (abertos + só
 * membros) e uma seção por conjunto de grupos (ex.: "Área dos Discípulos").
 * A API só devolve os espaços que a pessoa pode ler, então quem não é do
 * grupo nem recebe a seção.
 */

import { ordenarComFixados } from './fixados.ts'
import { agruparPorSecao, type AreaComSecao } from './areas.ts'

export type TipoAudiencia = 'open' | 'members' | 'group'

export interface Audiencia {
  kind: TipoAudiencia
  groups: string[]
}

type ComAudiencia = {
  public: boolean
  audience?: Audiencia | null
  moderation_settings?: { pinned_at?: string | null } | null
}

/** A audiência do espaço; sem o campo (API antiga), deduz pelo `public`. */
export function audienciaDe(c: ComAudiencia): Audiencia {
  const a = c.audience
  if (a && (a.kind === 'open' || a.kind === 'members' || a.kind === 'group')) {
    if (a.kind === 'group' && (!Array.isArray(a.groups) || a.groups.length === 0)) {
      return { kind: 'members', groups: [] }
    }
    return { kind: a.kind, groups: a.kind === 'group' ? [...a.groups] : [] }
  }
  return { kind: c.public ? 'open' : 'members', groups: [] }
}

export const SECAO_COMUNIDADE = 'comunidade'

export interface Secao<T> {
  /** `comunidade` ou `grupo:<nomes>`. */
  chave: string
  /** Nomes dos grupos da seção (vazio na seção "Comunidade"). */
  grupos: string[]
  itens: T[]
}

/** Nome sem acento e em minúsculas, para reconhecer "Discípulos". */
export function normalizarNome(nome: string): string {
  return nome.normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase()
}

export function ehGrupoDiscipulos(grupos: string[]): boolean {
  return grupos.length === 1 && normalizarNome(grupos[0]) === 'discipulos'
}

/**
 * Seções na ordem de areas.ts (comunidade, discipulos, homens_mulheres,
 * desafios; depois os grupos calculados em ordem alfabética). Área sem `secao`
 * cai na seção calculada como antes: `comunidade` ou `grupo:<nomes>`. Dentro
 * de cada seção: fixados, `ordem` e data de criação. Com `ordenar: false`
 * mantém a ordem recebida (ordenação escolhida na tela), só com fixados no topo.
 */
export function agruparEmSecoes<T extends ComAudiencia & AreaComSecao>(lista: T[], ordenar: boolean = true): Secao<T>[] {
  const gruposDe = (c: T) => {
    const a = audienciaDe(c)
    return a.kind === 'group' ? a.groups : []
  }
  const calculada = (c: T) => {
    const grupos = gruposDe(c)
    return grupos.length ? `grupo:${grupos.join('|')}` : SECAO_COMUNIDADE
  }
  const base = ordenar ? lista : ordenarComFixados(lista, () => 0)
  return agruparPorSecao(base, calculada, ordenar).map(({ secao, areas }) => ({
    chave: secao,
    grupos: secao.startsWith('grupo:') ? gruposDe(areas[0]) : [],
    itens: areas,
  }))
}
