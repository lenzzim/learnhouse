'use client'
// Shared legal/footer bits, ported from the platform's look.
//
// AuthFooter   — the "By continuing, you agree to … Terms of Service and
//                Privacy Policy." line shown under the auth forms.
// CopyrightFooter — the "© {year} LearnHouse, Inc." line for app surfaces
//                (the apex /home hub, the onboarding page, …).
//
// Discipulei (N60): os links apontam para os textos do próprio Discipulei
// (/termos e /privacidade), abertos na mesma aba.
import React from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'

const TERMS_URL = '/termos'
const PRIVACY_URL = '/privacidade'
// Discipulei: AGPL-3.0, seção 13 — quem usa pela rede tem acesso ao
// código-fonte desta versão modificada. Link discreto na linha legal do login.
const SOURCE_URL = 'https://github.com/lenzzim/learnhouse'

export function AuthFooter({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  // "do Discipulei" em pt/es; vazio em inglês (já vem no terms_text).
  const sufixo = t('auth.terms_suffix', { defaultValue: '' })
  return (
    <div className={`pb-8 pt-6 text-center px-6 ${className}`}>
      <p className="text-[13px] text-black/30 font-medium">
        {t('auth.terms_text', { defaultValue: "By continuing, you agree to Discipulei's" })}{' '}
        <Link
          href={TERMS_URL}
          className="text-black/50 hover:text-black/70 transition-colors"
        >
          {t('auth.terms_of_service', { defaultValue: 'Terms of use' })}
        </Link>{' '}
        {t('auth.and', { defaultValue: 'and' })}{' '}
        <Link
          href={PRIVACY_URL}
          className="text-black/50 hover:text-black/70 transition-colors"
        >
          {t('auth.privacy_policy', { defaultValue: 'Privacy policy' })}
        </Link>
        {sufixo ? ` ${sufixo}` : ''}
        .{' · '}
        <a
          href={SOURCE_URL}
          target="_blank"
          rel="noopener"
          className="text-black/50 hover:text-black/70 transition-colors"
        >
          {t('auth.source_code', { defaultValue: 'Source code' })}
        </a>
      </p>
    </div>
  )
}

export function CopyrightFooter({
  year,
  className = '',
  tone = 'light',
}: {
  year: number
  className?: string
  // `light` → dark text on light bg; `dark` → light text on dark bg.
  tone?: 'light' | 'dark'
}) {
  const { t } = useTranslation()
  const base = tone === 'dark' ? 'text-white/40' : 'text-black/35'
  const link = tone === 'dark' ? 'text-white/60 hover:text-white/80' : 'text-black/55 hover:text-black/75'
  return (
    <footer className={`w-full py-6 px-6 ${className}`}>
      <div className="flex flex-col sm:flex-row items-center justify-center gap-x-5 gap-y-2 text-[13px] font-medium">
        <p className={base}>
          {t('common.copyright', { defaultValue: '© {{year}} LearnHouse, Inc.', year })}
        </p>
        <nav className="flex items-center gap-x-5">
          <Link
            href={TERMS_URL}
            className={`${link} transition-colors`}
          >
            {t('auth.terms_of_service', { defaultValue: 'Terms of use' })}
          </Link>
          <Link
            href={PRIVACY_URL}
            className={`${link} transition-colors`}
          >
            {t('auth.privacy_policy', { defaultValue: 'Privacy Policy' })}
          </Link>
        </nav>
      </div>
    </footer>
  )
}
