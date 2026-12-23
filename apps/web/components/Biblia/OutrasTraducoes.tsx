'use client'
import React, { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { ExternalLink } from 'lucide-react'
import type { Referencia } from '@/lib/biblia/referencias'
import { VERSOES_EXTERNAS, urlYouVersion } from '@/lib/biblia/versoes'

/**
 * "Ler em outra tradução": links para a mesma passagem na YouVersion
 * (hoje só a NAA). Essas versões são protegidas, sem licença aqui, e NÃO são
 * embutidas — só o link, em nova aba. ARA, ARC e NTLH (API.Bible) e a NVI
 * (YouVersion Platform) agora são lidas no próprio app.
 * `flutuante`: a lista abre sobre o conteúdo (leitor); senão empurra para
 * baixo (popover, onde não há espaço para outra camada). `emLista`: seção já
 * aberta, com uma linha de toque por versão (menu ⋯ do leitor).
 */
export function OutrasTraducoes({
  referencia,
  flutuante = false,
  emLista = false,
}: {
  referencia: Referencia
  flutuante?: boolean
  emLista?: boolean
}) {
  const { t } = useTranslation()
  const ref = useRef<HTMLDetailsElement | null>(null)

  // clique fora fecha (o <details> nativo não fecha sozinho)
  useEffect(() => {
    const onFora = (e: PointerEvent) => {
      const el = ref.current
      if (el?.open && !el.contains(e.target as Node)) el.open = false
    }
    document.addEventListener('pointerdown', onFora)
    return () => document.removeEventListener('pointerdown', onFora)
  }, [])

  if (emLista) {
    return (
      <div>
        <p className="px-3 pb-1 pt-3 text-xs font-semibold uppercase tracking-wide text-[var(--text-3)]">
          {t('biblia.outras_traducoes')}
        </p>
        <ul>
          {VERSOES_EXTERNAS.map((v) => (
            <li key={v.sigla}>
              <a
                href={urlYouVersion(referencia, v)}
                target="_blank"
                rel="noopener noreferrer"
                className="flex min-h-12 items-center gap-3 rounded-lg px-3 text-[15px] text-[var(--text)] hover:bg-[var(--surface)] focus-visible:outline-2 focus-visible:outline-[var(--text)]"
              >
                <span className="min-w-0 flex-1 truncate">
                  {v.sigla} <span className="text-[var(--text-3)]">{v.nome}</span>
                </span>
                <ExternalLink size={16} aria-hidden="true" className="shrink-0 text-[var(--text-3)]" />
              </a>
            </li>
          ))}
        </ul>
        <p className="px-3 pb-2 pt-1 text-xs text-[var(--text-3)]">{t('biblia.abre_youversion')}</p>
      </div>
    )
  }

  return (
    <details ref={ref} className={`group ${flutuante ? 'relative' : ''}`}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1 text-xs text-[var(--text-2)] underline decoration-dotted decoration-[var(--link-underline)] underline-offset-2 hover:text-[var(--text)] [&::-webkit-details-marker]:hidden">
        {t('biblia.outras_traducoes')}
        <span aria-hidden="true" className="transition-transform group-open:rotate-180">▾</span>
      </summary>
      <ul
        className={
          flutuante
            ? 'absolute end-0 z-20 mt-2 w-64 rounded-xl border border-[var(--line-strong)] bg-[var(--panel)] p-1.5 shadow-[var(--sombra-md)]'
            : 'mt-1.5 flex flex-wrap gap-x-3 gap-y-1'
        }
      >
        {VERSOES_EXTERNAS.map((v) => (
          <li key={v.sigla}>
            <a
              href={urlYouVersion(referencia, v)}
              target="_blank"
              rel="noopener noreferrer"
              title={`${v.nome} — ${t('biblia.abre_youversion')}`}
              className={
                flutuante
                  ? 'flex items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-sm text-[var(--text)] hover:bg-[var(--surface)]'
                  : 'inline-flex items-center gap-1 text-xs text-[var(--text)] underline decoration-[var(--link-underline)] underline-offset-2'
              }
            >
              <span>
                {flutuante ? (
                  <>
                    <span className="font-medium">{v.sigla}</span>{' '}
                    <span className="text-[var(--text-3)]">{v.nome}</span>
                  </>
                ) : (
                  v.sigla
                )}
              </span>
              <ExternalLink size={12} aria-hidden="true" className="shrink-0 text-[var(--text-3)]" />
            </a>
          </li>
        ))}
        {flutuante && (
          <li className="px-2.5 pb-1 pt-1.5 text-[0.7rem] text-[var(--text-3)]">{t('biblia.abre_youversion')}</li>
        )}
      </ul>
    </details>
  )
}

export default OutrasTraducoes
