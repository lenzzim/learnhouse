/**
 * Traz para a tela um bloco que acabou de abrir. Espera as animações dele
 * (a grade cresce de 0fr): antes disso ele ainda não tem a altura final.
 */

interface Revelavel {
  isConnected: boolean
  getAnimations(opcoes?: { subtree?: boolean }): { finished: Promise<unknown> }[]
  scrollIntoView(opcoes: { block: 'nearest'; behavior: 'auto' | 'smooth' }): void
}

export async function revelar(el: Revelavel, reduzirMovimento: boolean): Promise<void> {
  try {
    await Promise.all(el.getAnimations({ subtree: true }).map((a) => a.finished))
  } catch {
    // Animação cancelada: a pessoa fechou ou trocou de livro no meio.
    return
  }
  if (el.isConnected) el.scrollIntoView({ block: 'nearest', behavior: reduzirMovimento ? 'auto' : 'smooth' })
}
