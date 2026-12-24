'use client'

/**
 * Convite para instalar o app do Discipulei, só para quem está logado.
 *
 * Desde 11/12/2026 (dono): com o app nativo, o atalho do navegador (PWA) não é
 * mais divulgado. O convite só aparece quando existe o link da loja da
 * plataforma (NEXT_PUBLIC_DISCIPULEI_PLAY_URL / NEXT_PUBLIC_DISCIPULEI_APP_STORE_URL,
 * no Coolify, lidos em tempo de execução); sem link, nada. O site também não
 * injeta mais o manifesto nem registra o service worker, então o navegador
 * deixa de oferecer "Instalar" (public/app.webmanifest e public/sw.js ficam
 * para os atalhos já instalados). Regra em lib/discipulei/conviteInstalar.ts.
 *
 * - Dentro do app (APK/IPA do Capacitor: `DiscipuleiApp/` no user agent ou
 *   Capacitor nativo) e dentro de iframe: nunca.
 * - "Agora não" (ou tocar numa loja) vale por 30 dias, guardado POR CONTA
 *   (chave com o id do usuário, localStorage, sempre em try/catch).
 * - Nunca aparece nas telas de login/cadastro, no painel (/dash) nem com o
 *   player de podcast aberto.
 * - Divide o canto inferior com o convite de estudo (useCantoInferior): se um
 *   está na tela, o outro espera ele sair.
 *
 * Montado uma vez em app/orgs/[orgslug]/(withmenu)/layout.tsx, dentro do
 * SessionGate e do PodcastPlayerProvider (usePodcastPlayer exige o provider).
 */

import { useCallback, useEffect, useState } from 'react'
import Image from 'next/image'
import { usePathname } from 'next/navigation'
import { useTranslation } from 'react-i18next'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { usePodcastPlayer } from '@components/Contexts/PodcastPlayerContext'
import { getConfig } from '@services/config/config'
import { emAppNativo, escolherConvite, type Loja, type PlataformaLoja } from '@/lib/discipulei/conviteInstalar'
import { useCantoInferior } from './useCantoInferior'

/** Por conta: `discipulei_app_loja_dispensado_em:<id do usuário>`. */
const CHAVE_DISPENSA = 'discipulei_app_loja_dispensado_em:'
const NOME_LOJA: Record<Loja, string> = { play: 'Google Play', app_store: 'App Store' }
const TRINTA_DIAS_MS = 30 * 24 * 60 * 60 * 1000

/** Segmentos de rota onde o convite nunca aparece. */
const SEGMENTOS_BLOQUEADOS = new Set([
  'dash',
  'login',
  'signup',
  'auth',
  'forgot',
  'reset',
  'verify-email',
  'magic',
  'sso',
  'editor',
])

/** Rotas com barra de ações fixa no rodapé (só no mobile, < md). */
const SEGMENTOS_COM_BARRA_INFERIOR = new Set(['account'])

function dispensadoRecentemente(conta: string): boolean {
  try {
    const valor = window.localStorage.getItem(CHAVE_DISPENSA + conta)
    if (!valor) return false
    const quando = Number(valor)
    return Number.isFinite(quando) && Date.now() - quando < TRINTA_DIAS_MS
  } catch {
    return false
  }
}

function registrarDispensa(conta: string) {
  try {
    window.localStorage.setItem(CHAVE_DISPENSA + conta, String(Date.now()))
  } catch {
    // Modo privado ou armazenamento bloqueado: o aviso some só nesta visita.
  }
}

function ehIos(): boolean {
  const ua = window.navigator.userAgent || ''
  // iPadOS 13+ se apresenta como Mac; o toque denuncia.
  const ipadComoMac = window.navigator.platform === 'MacIntel' && window.navigator.maxTouchPoints > 1
  return /iPad|iPhone|iPod/.test(ua) || ipadComoMac
}

/** Plataforma para escolher a loja (Play no Android, App Store no iOS, as duas no computador). */
function plataformaLoja(): PlataformaLoja {
  if (ehIos()) return 'ios'
  if (/Android/i.test(window.navigator.userAgent || '')) return 'android'
  return 'desktop'
}

/** Rodando dentro do app nativo (Capacitor), não num navegador. */
function estaNoApp(): boolean {
  const capacitor = (window as Window & { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor
  return emAppNativo({
    userAgent: window.navigator.userAgent || '',
    capacitorNativo: capacitor?.isNativePlatform?.() === true,
  })
}

export default function ConviteInstalar() {
  const { t } = useTranslation()
  const session = useLHSession()
  const pathname = usePathname()
  const { state: podcast } = usePodcastPlayer()
  const autenticado = session?.status === 'authenticated'

  const conta: string | null = autenticado ? String((session as any)?.data?.user?.id ?? '') || null : null
  // Plataforma de quem está no navegador (null: servidor, app nativo ou iframe).
  const [plataforma, setPlataforma] = useState<PlataformaLoja | null>(null)
  const [dispensado, setDispensado] = useState(true)
  const [telaPequena, setTelaPequena] = useState(false)

  useEffect(() => {
    if (!conta) return
    // Dentro de iframe (embeds) ou do app nativo: nada a oferecer.
    if (window.self !== window.top || estaNoApp()) return
    setPlataforma(plataformaLoja())
    setDispensado(dispensadoRecentemente(conta))
    return () => setPlataforma(null)
  }, [conta])

  // Largura < md: as barras fixas de comunidade/conta só existem aí.
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const mq = window.matchMedia('(max-width: 767px)')
    const atualizar = () => setTelaPequena(mq.matches)
    atualizar()
    mq.addEventListener('change', atualizar)
    return () => mq.removeEventListener('change', atualizar)
  }, [])

  // Os links são lidos a cada render porque o runtime-config.js pode chegar
  // depois da hidratação.
  const convite = plataforma
    ? escolherConvite({
        nativo: false,
        plataforma,
        linkPlay: getConfig('NEXT_PUBLIC_DISCIPULEI_PLAY_URL'),
        linkAppStore: getConfig('NEXT_PUBLIC_DISCIPULEI_APP_STORE_URL'),
      })
    : null
  const lojas = convite?.tipo === 'loja' ? convite.lojas : null

  const dispensar = useCallback(() => {
    if (conta) registrarDispensa(conta)
    setDispensado(true)
  }, [conta])

  const segmentos = pathname?.split('/').filter(Boolean) ?? []
  const rotaBloqueada = segmentos.some((s) => SEGMENTOS_BLOQUEADOS.has(s))
  const temBarraInferior = telaPequena && segmentos.some((s) => SEGMENTOS_COM_BARRA_INFERIOR.has(s))
  const podcastAberto = podcast.isVisible && !!podcast.currentEpisode

  const quer = autenticado && !rotaBloqueada && !podcastAberto && !!lojas && !dispensado
  // Divide o canto com o convite de estudo: nunca aparecem juntos.
  const minhaVez = useCantoInferior('instalar', quer)
  if (!quer || !minhaVez || !lojas) return null

  // Barra de ações mobile: ~76px de altura + margem; o aviso fica acima dela.
  // Fica sempre acima da barra de abas do shell (--altura-barra-inferior,
  // que já inclui a área segura) e, na conta, também acima da barra de ações.
  const recuoExtra = temBarraInferior ? '5.5rem' : '0px'

  return (
    <aside
      aria-label={t('instalar.rotulo')}
      // No computador (auditoria v4): encostado no canto e menor, para não
      // cobrir o centro inferior da tela.
      className="fixed inset-x-0 mx-auto w-auto max-w-md lg:inset-x-auto lg:end-4 lg:mx-0 lg:max-w-xs"
      style={{
        bottom: `calc(max(var(--altura-barra-inferior, 0px), env(safe-area-inset-bottom, 0px)) + ${recuoExtra} + var(--altura-pilula, 0px) + 12px)`,
        // Físico de propósito (rtl-ok): os recuos de área segura são físicos.
        paddingLeft: 'calc(12px + env(safe-area-inset-left, 0px))',
        paddingRight: 'calc(12px + env(safe-area-inset-right, 0px))',
        zIndex: 'var(--z-interactive)',
      }}
    >
      <div
        className="flex flex-wrap items-center gap-3 rounded-2xl p-3"
        style={{
          background: 'var(--panel)',
          border: '1px solid var(--line)',
          boxShadow: 'var(--sombra-md)',
        }}
      >
        <Image
          src="/icons/icone-192.png"
          alt=""
          width={40}
          height={40}
          className="flex-shrink-0 rounded-xl lg:hidden"
        />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold leading-tight" style={{ color: 'var(--text)' }}>
            {t('instalar.loja_titulo')}
          </p>
          <p className="mt-0.5 text-xs leading-snug" style={{ color: 'var(--text-2)' }}>
            {plataforma === 'desktop' ? t('instalar.loja_descricao_desktop') : t('instalar.loja_descricao')}
          </p>
        </div>
        <div
          className={`flex flex-shrink-0 items-center gap-2 ${lojas.length > 1 ? 'w-full justify-end' : ''}`}
        >
          <button
            type="button"
            onClick={dispensar}
            className="min-h-11 rounded-full px-3 text-xs font-medium transition-opacity hover:opacity-80 outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--text)]"
            style={{ color: 'var(--text-2)', border: '1px solid var(--line)' }}
          >
            {t('instalar.agora_nao')}
          </button>
          {lojas.map(({ loja, url }) => (
            <a
              key={loja}
              href={url}
              target="_blank"
              rel="noopener noreferrer"
              onClick={dispensar}
              className="inline-flex min-h-11 items-center rounded-full px-3 text-xs font-semibold transition-opacity hover:opacity-90 outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--text)]"
              style={{ background: 'var(--cta-bg)', color: 'var(--cta-fg)' }}
            >
              {NOME_LOJA[loja]}
            </a>
          ))}
        </div>
      </div>
    </aside>
  )
}
