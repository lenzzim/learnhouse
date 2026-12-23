/**
 * Limpeza das definições do léxico do STEPBible antes de ir para a tela.
 *
 * As definições trazem marcas de edição que não são para leitura: um ":" solto
 * no começo (": beginning") e "__" no início das seções do Abbott-Smith
 * ("__I. Of place"). Em português, a transliteração hebraica em itálico
 * ("Também significa: <i>re.shit</i>") recebe a mesma adaptação da tela.
 *
 * Funções puras, sem imports de runtime além de ./transliteracao: roda no Node.
 */
import type { IdiomaOriginal } from './original'
import { hebraicoParaPt } from './transliteracao.ts'

/** Só letras latinas, ponto, apóstrofo e hífen, com ponto entre letras: é transliteração. */
const TRANSLIT_HEBRAICA = /^[A-Za-z'’-]+(\.[A-Za-z'’-]+)+$/

export function limparDefinicao(def: string, idioma: IdiomaOriginal, novoTestamento: boolean): string {
  let d = def.replace(/^\s*:\s*/, '').replace(/(^|<br>\s*)__/g, '$1')
  if (idioma === 'pt' && !novoTestamento) {
    d = d.replace(/<i>([^<]*)<\/i>/g, (todo, dentro: string) =>
      TRANSLIT_HEBRAICA.test(dentro) ? `<i>${hebraicoParaPt(dentro)}</i>` : todo
    )
  }
  return d
}
