/**
 * A pílula de capítulo do leitor publica em `--altura-pilula` (na raiz do
 * documento) o espaço que ocupa acima das abas. Os avisos do canto inferior
 * somam esse valor ao `bottom` e ficam acima dela; fora do leitor a variável
 * não existe e vale 0px.
 */

const VARIAVEL = '--altura-pilula'
// Os avisos já sobem 12px sobre as abas e a pílula fica a 16px delas: somando
// a pílula mais 12px, sobram 8px entre os dois.
const FOLGA_PX = 12

interface Raiz {
  style: { setProperty(nome: string, valor: string): void; removeProperty(nome: string): void }
}

/** `altura` 0 (oculta, desmontada ou `display: none`) retira a variável. */
export function publicarAlturaPilula(raiz: Raiz, altura: number) {
  if (altura > 0) raiz.style.setProperty(VARIAVEL, `${altura + FOLGA_PX}px`)
  else raiz.style.removeProperty(VARIAVEL)
}
