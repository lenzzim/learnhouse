/**
 * Transliteração dos originais adaptada à leitura em português.
 *
 * Os dados do STEPBible seguem a leitura do inglês. No hebraico das palavras
 * do texto, as sílabas vêm separadas por ponto e a tônica vem com maiúscula
 * ("ha.sha.Ma.yim"); no léxico, só os pontos ("o.khel"). Em português:
 * - tiramos os pontos e as maiúsculas;
 * - marcamos a tônica com acento agudo só quando o português não a leria
 *   sozinho (regras de acentuação: oxítonas em a/e/o, paroxítonas em
 *   i/u/consoante, proparoxítonas sempre) — "hashamáyim", "bará", "elohim";
 * - o h final mudo cai quando a palavra tem tônica marcada, como em "Torá";
 * - o apóstrofo (álef/áyin) fica só no meio da palavra;
 * - mantemos sh, ch, kh, tz e y, como no uso corrente em português
 *   (Shalom, Pessach, Tzedaká, Yom Kipur); "ph" do léxico vira "f".
 * No grego: ch -> kh (senão se lê "x"), ph -> f, rh -> r; as vogais longas
 * ē e ō (eta e ômega) viram ê e ô, acento que o português conhece. No léxico,
 * o espírito áspero de um ditongo às vezes vem no meio ("ohutos", "uhios"): vai
 * para o começo, como no texto ("houtos", "huios").
 *
 * Funções puras, sem imports de runtime: roda no Node.
 */
import type { IdiomaOriginal } from './original'

const AGUDO: Record<string, string> = { a: 'á', e: 'é', i: 'í', o: 'ó', u: 'ú' }

/** Terminações que o português lê como paroxítonas sem acento. */
const PAROXITONA_PADRAO = /(a|e|o|as|es|os|am|em|ens)$/

function palavraHebraico(palavra: string): string {
  if (!palavra) return palavra
  const silabas = palavra.split('.').filter((s) => s !== '')
  if (!silabas.length) return palavra
  let tonica = -1
  silabas.forEach((s, i) => {
    if (/[A-Z]/.test(s)) tonica = i
  })
  const s = silabas.map((x) => x.toLowerCase().replace(/ph/g, 'f'))
  const ultima = s.length - 1
  s[0] = s[0].replace(/^'+/, '')
  s[ultima] = s[ultima].replace(/'+$/, '')
  if (tonica >= 0) s[ultima] = s[ultima].replace(/([aeiou])h$/, '$1')
  if (tonica >= 0 && s.length >= 2) {
    const junta = s.join('')
    const padrao = PAROXITONA_PADRAO.test(junta) ? s.length - 2 : s.length - 1
    if (tonica !== padrao) s[tonica] = s[tonica].replace(/[aeiou]/, (v) => AGUDO[v])
  }
  return s.join('')
}

/** "ha.sha.Ma.yim" -> "hashamáyim"; preserva espaços e o maqaf (-). */
export function hebraicoParaPt(t: string): string {
  return t
    .split(/(\s+|-)/)
    .map((parte) => (parte === '-' || /^\s+$/.test(parte) ? parte : palavraHebraico(parte)))
    .join('')
}

const LONGA: Record<string, string> = { ē: 'ê', ō: 'ô', Ē: 'Ê', Ō: 'Ô' }

/** "archē" -> "arkhê", "Alpha" -> "Alfa", "Rhōmaiōn" -> "Rômaiôn". */
export function gregoParaPt(t: string): string {
  return t
    .replace(/(^|[\s,])([aeiouēō])h([aeiouēō])/g, '$1h$2$3')
    .replace(/([Cc])h/g, (_, c: string) => (c === 'C' ? 'Kh' : 'kh'))
    .replace(/([Pp])h/g, (_, p: string) => (p === 'P' ? 'F' : 'f'))
    .replace(/([Rr])h/g, '$1')
    .replace(/[ēōĒŌ]/g, (v) => LONGA[v])
}

/** Em português, a transliteração adaptada; nas outras línguas, a do STEPBible. */
export function transliteracaoNaLingua(t: string, idioma: IdiomaOriginal, novoTestamento: boolean): string {
  if (idioma !== 'pt' || !t) return t
  return novoTestamento ? gregoParaPt(t) : hebraicoParaPt(t)
}
