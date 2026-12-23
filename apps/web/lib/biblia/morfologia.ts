/**
 * Morfologia dos originais por extenso, em português.
 *
 * O STEPBible traz a morfologia em código: no hebraico/aramaico, o esquema do
 * OSHB ("HR/Ncfsa" = hebraico, preposição + substantivo comum feminino
 * singular absoluto, com "/" separando prefixos e sufixos); no grego, o de
 * Robinson ("V-PAI-3S" = verbo presente ativo indicativo, 3ª do singular).
 * Para quem lê, isso vira uma frase; o código continua disponível em letra
 * pequena. Qualquer parte desconhecida devolve null e a tela mostra o código.
 *
 * Funções puras, sem imports de runtime: roda no Node.
 */

const GENERO: Record<string, string> = { m: 'masculino', f: 'feminino', c: 'comum', b: 'ambos os gêneros' }
const NUMERO: Record<string, string> = { s: 'singular', p: 'plural', d: 'dual' }
const ESTADO: Record<string, string> = { a: 'absoluto', c: 'construto', d: 'determinado' }

const TRONCO_HEBRAICO: Record<string, string> = {
  q: 'qal', N: 'nifal', p: 'piel', P: 'pual', h: 'hifil', H: 'hofal', t: 'hitpael', o: 'polel', O: 'polal',
  r: 'hitpolel', m: 'poel', M: 'poal', k: 'palel', K: 'pulal', Q: 'qal passivo', l: 'pilpel', L: 'polpal',
  f: 'hitpalpel', D: 'nitpael', j: 'pealal', i: 'pilel', u: 'hotpaal', c: 'tifil', v: 'hishtafel',
  w: 'nitpalel', y: 'nitpoel', z: 'hitpoel',
}
const TRONCO_ARAMAICO: Record<string, string> = {
  q: 'peal', Q: 'peil', u: 'hitpeel', p: 'pael', P: 'itpaal', M: 'hitpaal', a: 'afel', h: 'hafel',
  s: 'shafel', e: 'shafel', H: 'hofal', i: 'itpeel', t: 'hishtafal', v: 'ishtafal', w: 'hitpaal',
  o: 'polel', z: 'itpoel', r: 'hitpolel', f: 'hitpalpel', b: 'hafel passivo', c: 'tifel', m: 'poel',
  l: 'palpel', L: 'itpalpel', O: 'itpolel', G: 'itafal',
}
/** conjugação -> [nome, o que vem depois: pessoa+gênero+número, gênero+número+estado ou nada] */
const CONJUGACAO: Record<string, [string, 'pgn' | 'gne' | '']> = {
  p: ['perfeito', 'pgn'], q: ['perfeito consecutivo', 'pgn'], i: ['imperfeito', 'pgn'],
  w: ['imperfeito consecutivo', 'pgn'], u: ['imperfeito conjuntivo', 'pgn'], h: ['coortativo', 'pgn'], j: ['jussivo', 'pgn'], v: ['imperativo', 'pgn'],
  r: ['particípio ativo', 'gne'], s: ['particípio passivo', 'gne'],
  a: ['infinitivo absoluto', ''], c: ['infinitivo construto', ''],
}
const PARTICULA: Record<string, string> = {
  a: 'partícula afirmativa', c: 'partícula conjuntiva', d: 'artigo', e: 'partícula exortativa',
  i: 'partícula interrogativa', j: 'interjeição', m: 'partícula demonstrativa', n: 'partícula negativa',
  o: 'marca de objeto direto', r: 'partícula relativa',
}
const PRONOME_HEBRAICO: Record<string, string> = {
  d: 'pronome demonstrativo', f: 'pronome indefinido', i: 'pronome interrogativo', p: 'pronome pessoal',
  r: 'pronome relativo',
}
const SUFIXO: Record<string, string> = {
  d: 'he direcional', h: 'he paragógico', n: 'nun paragógico', p: 'sufixo pronominal',
}
const ADJETIVO: Record<string, string> = { a: 'adjetivo', c: 'numeral cardinal', g: 'adjetivo gentílico', o: 'numeral ordinal' }
const NOME_PROPRIO: Record<string, string> = { m: 'pessoa', f: 'mulher', l: 'lugar', t: 'título' }

function lista(partes: (string | undefined)[]): string | null {
  return partes.every((p) => p !== undefined) ? partes.join(' ') : null
}

/** "3ms" -> "3ª pessoa masculino singular" */
function pgnHebraico(t: string): string | null {
  if (t.length < 3 || !/[123]/.test(t[0])) return null
  const resto = lista([GENERO[t[1]], NUMERO[t[2]]])
  return resto && `${t[0]}ª pessoa ${resto}`
}
/** "fsa" -> "feminino singular, absoluto" (o estado é opcional) */
function gneHebraico(t: string): string | null {
  const gn = lista([GENERO[t[0]], NUMERO[t[1]]])
  if (!gn) return null
  if (t.length < 3) return gn
  const e = ESTADO[t[2]]
  return e ? `${gn}, ${e}` : null
}

function segmentoHebraico(seg: string, aramaico: boolean): string | null {
  const [cl, ...r] = seg
  const resto = r.join('')
  switch (cl) {
    case 'C':
    case 'c':
      return 'conjunção'
    case 'D':
      return 'advérbio'
    case 'R':
      return resto === 'd' ? 'preposição com artigo' : resto === '' ? 'preposição' : null
    case 'T':
      return PARTICULA[resto[0]] ?? null
    case 'N': {
      if (resto[0] === 'p') return NOME_PROPRIO[resto[1]] ? `nome próprio (${NOME_PROPRIO[resto[1]]})` : 'nome próprio'
      const base = { c: 'substantivo', g: 'gentílico', t: 'substantivo (título)' }[resto[0]] ?? null
      if (!base) return null
      if (resto.length === 1) return base
      const gne = gneHebraico(resto.slice(1))
      return gne && `${base}, ${gne}`
    }
    case 'A': {
      const base = ADJETIVO[resto[0]]
      if (!base) return null
      if (resto.length === 1) return base
      const gne = gneHebraico(resto.slice(1))
      return gne && `${base}, ${gne}`
    }
    case 'P': {
      const base = PRONOME_HEBRAICO[resto[0]]
      if (!base) return null
      if (resto.length === 1) return base
      const pgn = /[123]/.test(resto[1]) ? pgnHebraico(resto.slice(1)) : lista([GENERO[resto[1]], NUMERO[resto[2]]])
      return pgn && `${base}, ${pgn}`
    }
    case 'S': {
      const base = SUFIXO[resto[0]]
      if (!base) return null
      if (resto.length === 1) return base
      const pgn = pgnHebraico(resto.slice(1))
      return pgn && `${base}, ${pgn}`
    }
    case 'V': {
      const tronco = (aramaico ? TRONCO_ARAMAICO : TRONCO_HEBRAICO)[resto[0]]
      const conj = CONJUGACAO[resto[1]]
      if (!tronco || !conj) return null
      const [nome, depois] = conj
      const cauda = resto.slice(2)
      if (!cauda || depois === '') return `verbo ${tronco}, ${nome}`
      const d = depois === 'pgn' ? pgnHebraico(cauda) : gneHebraico(cauda)
      return d && `verbo ${tronco}, ${nome}, ${d}`
    }
    default:
      return null
  }
}

function hebraico(codigo: string): string | null {
  const lingua = codigo[0]
  if (lingua !== 'H' && lingua !== 'A') return null
  const segs = codigo.slice(1).split('/')
  const partes = segs.map((s) => (s ? segmentoHebraico(s, lingua === 'A') : null))
  return partes.every(Boolean) ? partes.join(' + ') : null
}

const CASO: Record<string, string> = { N: 'nominativo', G: 'genitivo', D: 'dativo', A: 'acusativo', V: 'vocativo' }
const NUM_G: Record<string, string> = { S: 'singular', P: 'plural' }
const GEN_G: Record<string, string> = { M: 'masculino', F: 'feminino', N: 'neutro' }
const CLASSE_DECLINADA: Record<string, string> = {
  N: 'substantivo', A: 'adjetivo', T: 'artigo', P: 'pronome pessoal', R: 'pronome relativo',
  C: 'pronome recíproco', D: 'pronome demonstrativo', K: 'pronome correlativo', I: 'pronome interrogativo',
  X: 'pronome indefinido', Q: 'pronome correlativo ou interrogativo', F: 'pronome reflexivo', S: 'pronome possessivo',
}
const INVARIAVEL: Record<string, string> = {
  ADV: 'advérbio', CONJ: 'conjunção', COND: 'conjunção condicional', PRT: 'partícula', PREP: 'preposição',
  INJ: 'interjeição', ARAM: 'palavra aramaica', HEB: 'palavra hebraica',
}
const SUFIXO_INVARIAVEL: Record<string, string> = {
  N: 'negativa', I: 'interrogativa', C: 'comparativo', S: 'superlativo', K: 'em crase',
}
const SUFIXO_NOME: Record<string, string> = {
  T: 'título', P: 'nome de pessoa', L: 'nome de lugar', G: 'gentílico', LG: 'gentílico de lugar',
  PG: 'gentílico de pessoa', C: 'comparativo', S: 'superlativo', K: 'em crase', ATT: 'forma ática',
  ABB: 'abreviado', N: 'negativo', I: 'interrogativo',
}
const TEMPO: Record<string, string> = {
  P: 'presente', I: 'imperfeito', F: 'futuro', A: 'aoristo', R: 'perfeito', L: 'mais-que-perfeito',
}
const VOZ: Record<string, string> = {
  A: 'ativo', M: 'médio', P: 'passivo', E: 'médio ou passivo', D: 'médio depoente', O: 'passivo depoente',
  N: 'médio ou passivo depoente', Q: 'ativo impessoal', X: 'sem voz',
}
const MODO: Record<string, string> = {
  I: 'indicativo', S: 'subjuntivo', O: 'optativo', M: 'imperativo', N: 'infinitivo', P: 'particípio',
  R: 'particípio imperativo',
}

/** "ASF" -> "acusativo feminino singular" */
function cng(t: string): string | null {
  if (t.length !== 3) return null
  return lista([CASO[t[0]], GEN_G[t[2]], NUM_G[t[1]]])
}

function parteGrega(codigo: string): string | null {
  const [cabeca, ...rest] = codigo.split('-')
  if (INVARIAVEL[cabeca]) {
    if (!rest.length) return INVARIAVEL[cabeca]
    const s = SUFIXO_INVARIAVEL[rest[0]]
    return s ? `${INVARIAVEL[cabeca]} ${s}` : INVARIAVEL[cabeca]
  }
  if (cabeca === 'V') {
    const m = /^(2?)([PIFARL])([AMPEDONQX])([ISOMNPR])$/.exec(rest[0] ?? '')
    if (!m) return null
    const tempo = `${TEMPO[m[2]]}${m[1] ? ' (2º)' : ''}`
    const base = `verbo, ${tempo} ${VOZ[m[3]]} ${MODO[m[4]]}`
    const cauda = rest[1]
    if (!cauda) return base
    const pn = /^([123])([SP])$/.exec(cauda)
    if (pn) return `${base}, ${pn[1]}ª pessoa do ${NUM_G[pn[2]]}`
    const d = cng(cauda)
    return d && `${base}, ${d}`
  }
  const classe = CLASSE_DECLINADA[cabeca]
  if (!classe) return null
  const flex = rest[0]
  if (!flex) return classe
  // pronomes de 1ª e 2ª pessoa: pessoa + caso + número ("1GS")
  const pcn = /^([12])([NGDAV])([SP])$/.exec(flex)
  let d: string | null
  if (pcn) d = `${pcn[1]}ª pessoa, ${CASO[pcn[2]]} ${NUM_G[pcn[3]]}`
  else if (/^[NGDAV][SP][MFN]$/.test(flex)) d = cng(flex)
  else if (/^\d?[A-Z]{2,}$/.test(flex) && cng(flex.slice(-3))) d = cng(flex.slice(-3))
  else return classe
  if (!d) return null
  const extra = rest[1] ? SUFIXO_NOME[rest[1]] : undefined
  return extra ? `${classe}, ${d} (${extra})` : `${classe}, ${d}`
}

function grego(codigo: string): string | null {
  const partes = codigo.split(' + ').map((p) => parteGrega(p.includes('=') ? p.slice(p.indexOf('=') + 1) : p.trim()))
  return partes.every(Boolean) ? partes.join(' + ') : null
}

/** Morfologia por extenso em português; null quando o código não é reconhecido. */
export function morfologiaPorExtenso(codigo: string, novoTestamento: boolean): string | null {
  const c = (codigo ?? '').trim()
  if (!c) return null
  return novoTestamento ? grego(c) : hebraico(c)
}

/** "H7225G" -> "H7225": a letra final do STEPBible só desambigua os dados. */
export function strongVisivel(strong: string): string {
  return strong.replace(/^([HG]\d+)[A-Za-z]$/, '$1')
}
