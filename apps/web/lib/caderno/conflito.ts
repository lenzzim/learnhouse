/**
 * Conflito de edição entre aparelhos (servidor da sincronização, parte 2).
 *
 * O site manda `base_revision` a cada salvamento. Se a nota mudou em outro
 * aparelho, o servidor responde 409 com a versão atual e este módulo decide:
 *  - 'igual': o daqui já está lá (resposta perdida); só adota a revisão;
 *  - 'reenviar': lá mudou só metadado (propriedades, pasta, visibilidade);
 *    reenvia o daqui com a revisão nova;
 *  - 'servidor': aqui mudaram só as propriedades; adota o texto de lá;
 *  - 'copia': título ou texto mudaram nos dois lados; o daqui vira uma
 *    cópia (nada se perde) e a nota fica com a versão de lá.
 *
 * Módulo PURO (sem React, sem Next): roda no Node (conflito.test.mjs).
 */

import { PROPRIEDADES_MAX, mesmasPropriedades, type Propriedade } from './propriedades'

export const TITULO_MAX = 300

export interface LadoConflito {
  titulo: string
  json: string
}

function canonico(v: unknown): unknown {
  if (Array.isArray(v)) return v.map(canonico)
  if (v && typeof v === 'object') {
    const out: Record<string, unknown> = {}
    for (const k of Object.keys(v as Record<string, unknown>).sort()) {
      out[k] = canonico((v as Record<string, unknown>)[k])
    }
    return out
  }
  return v
}

const DOC_VAZIO_CANONICO = JSON.stringify(canonico({ type: 'doc', content: [{ type: 'paragraph' }] }))

function forma(json: string): string {
  const s = (json ?? '').trim()
  if (!s) return DOC_VAZIO_CANONICO
  try {
    return JSON.stringify(canonico(JSON.parse(s)))
  } catch {
    return s
  }
}

/** Dois `content_json` iguais (chaves em qualquer ordem; vazio = doc vazio). */
export function mesmoConteudo(a: string, b: string): boolean {
  return forma(a) === forma(b)
}

function mesmoLado(a: LadoConflito, b: LadoConflito): boolean {
  return (a.titulo ?? '') === (b.titulo ?? '') && mesmoConteudo(a.json, b.json)
}

export function decidirConflito(x: {
  base: LadoConflito
  local: LadoConflito
  servidor: LadoConflito
}): 'igual' | 'reenviar' | 'servidor' | 'copia' {
  if (mesmoLado(x.local, x.servidor)) return 'igual'
  if (mesmoLado(x.servidor, x.base)) return 'reenviar'
  if (mesmoLado(x.local, x.base)) return 'servidor'
  return 'copia'
}

/** O servidor tem título ou texto diferente da base que este aparelho conhece. */
export function divergiuDaBase(base: LadoConflito, servidor: LadoConflito): boolean {
  return !mesmoLado(base, servidor)
}

/**
 * Propriedades depois de um 'reenviar': se aqui não mexeram nelas desde o
 * último salvamento, valem as do servidor (mudadas no outro aparelho).
 */
export function propriedadesAposReenvio(
  enviadas: Propriedade[],
  ultimas: Propriedade[],
  doServidor: Propriedade[] | null | undefined,
): Propriedade[] {
  return mesmasPropriedades(enviadas, ultimas) ? (doServidor ?? []) : enviadas
}

const doisDigitos = (n: number) => String(n).padStart(2, '0')

/** `dd/mm hh:mm` na hora local. */
export function carimbo(d: Date): string {
  return `${doisDigitos(d.getDate())}/${doisDigitos(d.getMonth() + 1)} ${doisDigitos(d.getHours())}:${doisDigitos(d.getMinutes())}`
}

/** `"<título> (<sufixo>)"`, cortando o título para caber em 300. */
export function tituloCopia(titulo: string, sufixo: string, semTitulo: string): string {
  const base = (titulo ?? '').trim() || semTitulo
  const fim = ` (${sufixo})`
  const espaco = Math.max(0, TITULO_MAX - fim.length)
  let corte = base
  if (base.length > espaco) {
    corte = base.slice(0, espaco)
    // não deixa metade de um emoji (surrogate alto solto) no fim
    if (/[\uD800-\uDBFF]$/.test(corte)) corte = corte.slice(0, -1)
    corte = corte.trimEnd()
  }
  return corte + fim
}

const CHAVES_DO_SISTEMA = ['conflito_de', 'tcd_date_original', 'data']

/**
 * Propriedades da cópia: `conflito_de` aponta a nota original; cópia de um
 * Tempo com Deus leva `tcd_date_original` e `data` (para cair na mesma
 * página do dia). As do sistema vêm primeiro; as daqui são cortadas para o
 * total caber em 30 (limite do servidor).
 */
export function propriedadesDaCopia(
  props: Propriedade[],
  uuidOriginal: string,
  tcdDate: string | null,
): Propriedade[] {
  const locais = (props ?? []).filter((p) => p && typeof p.key === 'string')
  const temData = locais.some((p) => ['data', 'date'].includes(p.key.trim().toLowerCase()))
  const sistema: Propriedade[] = [{ key: 'conflito_de', value: uuidOriginal }]
  if (tcdDate) {
    sistema.push({ key: 'tcd_date_original', value: tcdDate })
    if (!temData) sistema.push({ key: 'data', value: tcdDate })
  }
  const trocadas = new Set(sistema.map((p) => p.key))
  const resto = locais.filter((p) => {
    const k = p.key.trim().toLowerCase()
    // conflito_de antigo sai sempre; tcd_date_original/data só se o sistema pôs
    if (k === 'conflito_de') return false
    return !(trocadas.has(k) && CHAVES_DO_SISTEMA.includes(k))
  })
  return [...sistema, ...resto].slice(0, PROPRIEDADES_MAX)
}

/** uuid gerado no aparelho, no formato que a API aceita na criação. */
export function novoUuidNota(): string {
  return `note_${crypto.randomUUID()}`
}
