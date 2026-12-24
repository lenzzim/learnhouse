/**
 * Guarda dos menus "⋯": o gatilho do Radix abre no pointerdown, o menu nasce
 * sob o dedo e o pointerup (ou um toque duplo) escolhe o primeiro item sem
 * ninguém querer. Nos primeiros instantes depois de abrir, o clique é ignorado.
 *
 * Módulo PURO e SEM IMPORTS.
 */

export const GUARDA_MENU_MS = 400

/** `abertoEm`: quando o menu abriu (ms), ou null se não se sabe. */
export function podeAcionarMenu(abertoEm: number | null, agora: number): boolean {
  return abertoEm === null || agora - abertoEm >= GUARDA_MENU_MS
}
