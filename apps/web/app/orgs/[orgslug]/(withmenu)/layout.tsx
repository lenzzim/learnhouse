'use client';
import { use, useEffect, type ReactNode } from "react";
import '@styles/globals.css'
import Watermark from '@components/Objects/Watermark'
import { SessionGate } from '@components/Contexts/LHSessionContext'
import { useOrg } from '@components/Contexts/OrgContext'
import { OrgJoinBanner, OrgJoinBannerProvider } from '@components/Objects/Banners/OrgJoinBanner'
import { OrgMFAPolicyGate } from '@components/Objects/Banners/OrgMFAPolicyGate'
import { PodcastPlayerProvider } from '@components/Contexts/PodcastPlayerContext'
import dynamic from 'next/dynamic'
const PodcastPlayer = dynamic(() => import('@components/Objects/Podcasts/PodcastPlayer'), { ssr: false })
import Image from 'next/image'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { PageViewTracker } from '@components/Analytics/PageViewTracker'
import { usePathname, useSearchParams } from 'next/navigation'
import { usePlan } from '@components/Hooks/usePlan'
import { getGoogleFontUrl, DEFAULT_FONT } from '@/lib/fonts'
import ConviteInstalar from '@components/Discipulei/ConviteInstalar'
import ConvitesEstudoGlobais from '@components/Discipulei/ConvitesEstudoGlobais'
import PassoWhatsapp from '@components/Discipulei/WhatsApp/PassoWhatsapp'
import AvisoAceite from '@components/Discipulei/Social/AvisoAceite'
import PortaoLegal from '@components/Discipulei/Legal/PortaoLegal'
// Discipulei: shell de app (barra lateral / barra de abas) no lugar do OrgMenu.
import ShellDiscipulei from '@components/Discipulei/Navegacao/ShellDiscipulei'
import useAdminStatus from '@components/Hooks/useAdminStatus'
import { MARCA_LEARNHOUSE_SO_ADMIN } from '@/lib/discipulei/nav'
import { LinkDenunciarProblema } from '@components/Discipulei/Moderacao/ContatoModeracao'

// Helper to convert hex to rgba
const hexToRgba = (hex: string, alpha: number): string => {
  if (!hex || hex.length < 7) return 'transparent'
  const r = parseInt(hex.slice(1, 3), 16)
  const g = parseInt(hex.slice(3, 5), 16)
  const b = parseInt(hex.slice(5, 7), 16)
  return `rgba(${r}, ${g}, ${b}, ${alpha})`
}

function OrgFooter() {
  const { t } = useTranslation()
  const org = useOrg() as any
  const footerText = org?.config?.config?.customization?.general?.footer_text || org?.config?.config?.general?.footer_text || ''
  const plan = usePlan()
  const watermarkConfig = org?.config?.config?.customization?.general?.watermark ?? org?.config?.config?.general?.watermark
  const isFree = plan === 'free'
  const { rights } = useAdminStatus()
  // Discipulei: o logo do LearnHouse no rodapé só aparece para admin.
  const marcaPermitida = !MARCA_LEARNHOUSE_SO_ADMIN || !!rights?.dashboard?.action_access
  const showWatermark = (isFree || watermarkConfig !== false) && marcaPermitida

  return (
    <footer className="w-full py-8 mt-12">
      <div className="flex flex-col items-center justify-center space-y-4">
        {footerText && <p className="text-sm text-gray-500 text-center px-4">{footerText}</p>}
        {/* Contato publicado para denúncias (lojas de apps); some sem e-mail configurado. */}
        <LinkDenunciarProblema orgId={org?.id} />
        {/* Discipulei (N60): textos legais próprios. */}
        <nav className="flex items-center gap-x-3 text-xs text-gray-500">
          <Link href="/termos" className="hover:text-gray-700 hover:underline">
            {t('auth.terms_of_service', { defaultValue: 'Termos de uso' })}
          </Link>
          <span aria-hidden="true">·</span>
          <Link href="/privacidade" className="hover:text-gray-700 hover:underline">
            {t('auth.privacy_policy', { defaultValue: 'Política de privacidade' })}
          </Link>
        </nav>
        {showWatermark && (
          <Link href="https://learnhouse.app" target="_blank" rel="noopener noreferrer">
            <Image
              src="/lrn.svg"
              alt="LearnHouse"
              width={24}
              height={24}
              style={{ height: 'auto' }}
              className="opacity-15 hover:opacity-40 transition-opacity duration-300 cursor-pointer"
            />
          </Link>
        )}
      </div>
    </footer>
  )
}

function LayoutContent({ children, orgslug }: { children: ReactNode; orgslug: string }) {
  const org = useOrg() as any
  const primaryColor = org?.config?.config?.customization?.general?.color || org?.config?.config?.general?.color || ''
  const customFont = org?.config?.config?.customization?.general?.font || org?.config?.config?.general?.font || ''
  const pathname = usePathname()
  const searchParams = useSearchParams()
  // chrome=none strips the org navigation/footer so this route can be embedded
  // inside another view (e.g. a Resource activity iframe) without duplicate chrome.
  const chromeless = searchParams?.get('chrome') === 'none'

  // Inject Google Font stylesheet into document head
  useEffect(() => {
    if (!customFont || customFont === DEFAULT_FONT) return

    const fontId = `gfont-${customFont.replace(/\s/g, '-')}`
    if (document.getElementById(fontId)) return

    // Add preconnect hints
    const preconnect1 = document.createElement('link')
    preconnect1.rel = 'preconnect'
    preconnect1.href = 'https://fonts.googleapis.com'
    document.head.appendChild(preconnect1)

    const preconnect2 = document.createElement('link')
    preconnect2.rel = 'preconnect'
    preconnect2.href = 'https://fonts.gstatic.com'
    preconnect2.crossOrigin = 'anonymous'
    document.head.appendChild(preconnect2)

    // Add font stylesheet
    const link = document.createElement('link')
    link.id = fontId
    link.rel = 'stylesheet'
    link.href = getGoogleFontUrl(customFont)
    document.head.appendChild(link)

    return () => {
      document.head.removeChild(preconnect1)
      document.head.removeChild(preconnect2)
      const existing = document.getElementById(fontId)
      if (existing) document.head.removeChild(existing)
    }
  }, [customFont])

  const pathParts = pathname?.split('/').filter(Boolean) || []
  const { rights } = useAdminStatus()
  // Discipulei: o selo "Feito com LearnHouse" só aparece para admin (e só no
  // desktop, para não cobrir a barra de abas).
  const mostrarSelo = !MARCA_LEARNHOUSE_SO_ADMIN || !!rights?.dashboard?.action_access

  // Pages that use a full-bleed layout (no footer/watermark)
  const noFooterPaths = ['copilot', 'caderno']
  const isFullBleedPage = noFooterPaths.some((p) => pathParts.includes(p))

  return (
    <div
      // lh-org-font-root gives globals.css a hook to override this inline
      // font-family in Arabic, where Tajawal replaces the org's custom face
      // outright. An inline style beats any normal rule, so the override has to
      // target this element specifically.
      className="lh-org-font-root discipulei-app flex flex-col min-h-screen"
      style={{
        backgroundColor: primaryColor ? hexToRgba(primaryColor, 0.05) : 'transparent',
        ...(customFont ? { fontFamily: `'${customFont}', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif` } : {}),
      }}
    >
      <PageViewTracker />
      {!chromeless && <OrgJoinBanner />}
      {chromeless ? (
        <div className="flex-1 relative" style={{ zIndex: 'var(--z-content)' }}>
          {children}
        </div>
      ) : (
        <ShellDiscipulei orgslug={orgslug}>
          {/* Org-wide 2FA policy: renders nothing unless this user is non-compliant. */}
          <OrgMFAPolicyGate />
          <div className="flex-1 relative" style={{ zIndex: 'var(--z-content)' }}>
            {children}
          </div>
          {!isFullBleedPage && <OrgFooter />}
        </ShellDiscipulei>
      )}
      {!isFullBleedPage && !chromeless && mostrarSelo && (
        <div className="hidden lg:block">
          <Watermark />
        </div>
      )}
      {/* Discipulei: convite para instalar o app, só para quem está logado. */}
      {!chromeless && <ConviteInstalar />}
      {/* Discipulei (N40): convites de estudo do fim do TCD e da 1ª nota publicada. */}
      {!chromeless && <ConvitesEstudoGlobais />}
      {/* Discipulei (N42): passo único do grupo do WhatsApp na primeira entrada. */}
      {!chromeless && <PassoWhatsapp />}
      {/* Discipulei (N55): aviso de aceite do perfil visível; não bloqueia o uso. */}
      {!chromeless && <AvisoAceite />}
      {/* Discipulei (N60): aceite dos termos e bloqueio por idade; cobre também /account/*. */}
      {!chromeless && <PortaoLegal />}
    </div>
  )
}

export default function RootLayout(
  props: {
    children: ReactNode
    params: Promise<any>
  }
) {
  const params = use(props.params);

  const {
    children
  } = props;

  return (
    <>
      <SessionGate>
      <OrgJoinBannerProvider>
        <PodcastPlayerProvider>
          <LayoutContent orgslug={params?.orgslug}>
            {children}
          </LayoutContent>
          <PodcastPlayer />
        </PodcastPlayerProvider>
      </OrgJoinBannerProvider>
      </SessionGate>
    </>
  )
}
