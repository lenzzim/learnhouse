/**
 * Regra do convite para instalar o Discipulei (sem DOM, testável).
 *
 * - Dentro do app nativo (APK/IPA do Capacitor) nunca há convite: a pessoa já
 *   está no app. Sem esta trava, o WebView do Android mostrava o convite de
 *   atalho (PWA) com a instrução "No menu ⋮ do navegador…" dentro do app.
 * - No navegador, o convite aponta para a loja da plataforma quando o link
 *   existe (NEXT_PUBLIC_DISCIPULEI_PLAY_URL / NEXT_PUBLIC_DISCIPULEI_APP_STORE_URL,
 *   lidos em tempo de execução). Sem link, continua o atalho (PWA) até a loja
 *   daquela plataforma existir; o componente decide qual instrução de atalho.
 * - No computador, mostra as lojas que existirem (para instalar no celular);
 *   sem nenhuma, o atalho.
 */

/** Marca acrescentada ao user agent pelo app (capacitor.config: appendUserAgent). */
export const MARCA_APP = 'DiscipuleiApp/'

export type PlataformaLoja = 'android' | 'ios' | 'desktop'
export type Loja = 'play' | 'app_store'

export type Convite =
  | { tipo: 'nenhum' }
  | { tipo: 'atalho' }
  | { tipo: 'loja'; lojas: { loja: Loja; url: string }[] }

export function emAppNativo(opts: { userAgent: string; capacitorNativo?: boolean }): boolean {
  return opts.capacitorNativo === true || (opts.userAgent || '').includes(MARCA_APP)
}

/** Só aceita https: o valor vira href de um botão. */
function linkValido(valor: string | undefined | null): string {
  const url = (valor || '').trim()
  return /^https:\/\/\S+$/i.test(url) ? url : ''
}

export function escolherConvite(opts: {
  nativo: boolean
  plataforma: PlataformaLoja
  linkPlay?: string | null
  linkAppStore?: string | null
}): Convite {
  if (opts.nativo) return { tipo: 'nenhum' }

  const play = linkValido(opts.linkPlay)
  const appStore = linkValido(opts.linkAppStore)

  const lojas: { loja: Loja; url: string }[] = []
  if (play && opts.plataforma !== 'ios') lojas.push({ loja: 'play', url: play })
  if (appStore && opts.plataforma !== 'android') lojas.push({ loja: 'app_store', url: appStore })

  return lojas.length ? { tipo: 'loja', lojas } : { tipo: 'atalho' }
}
