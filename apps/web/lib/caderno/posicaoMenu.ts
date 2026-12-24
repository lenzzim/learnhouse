/**
 * Onde abrir um menu `position: fixed` preso a um botão, sem sair da área que
 * se vê (celular deitado, teclado aberto). Abre embaixo se couber ou se for o
 * lado maior; senão, para cima. Passou do espaço, o menu rola.
 *
 * Módulo PURO e SEM IMPORTS.
 */

/** 7 linhas de 44 px (seis tons e "sem cor") + respiro e borda. */
export const ALTURA_MENU_CORES = 318

const FOLGA = 6
const MARGEM = 12

export function posicaoMenu(
  botao: { top: number; bottom: number },
  /** topo e base visíveis e a altura da janela, em coordenadas do layout */
  area: { topo: number; base: number; alturaJanela: number },
  altura: number
): { top?: number; bottom?: number; maxHeight: number } {
  const abaixo = area.base - botao.bottom - FOLGA - MARGEM
  const acima = botao.top - area.topo - FOLGA - MARGEM
  if (abaixo >= altura || abaixo >= acima) return { top: botao.bottom + FOLGA, maxHeight: Math.max(44, abaixo) }
  return { bottom: area.alturaJanela - botao.top + FOLGA, maxHeight: Math.max(44, acima) }
}
