'use client'

import React, { useEffect, useRef } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { cn } from '@/lib/utils'
import { publicarAlturaPilula } from '@/lib/discipulei/alturaPilula'
import { FOCO, SERIF } from '@components/Discipulei/Navegacao/estilos'

/**
 * Pílula `‹ João 3 ›` do leitor, acima das abas (celular e tablet): as setas
 * trocam de capítulo e o nome abre o seletor de livro e capítulo.
 */

export interface PilulaCapituloProps {
  /** "João 3". */
  rotulo: string
  /** null nas pontas (Gênesis 1, Apocalipse 22): a seta fica desativada. */
  hrefAnterior: string | null
  hrefProximo: string | null
  rotuloAnterior?: string
  rotuloProximo?: string
  aoAbrir: () => void
  /** O seletor de livro e capítulo está aberto. */
  aberto: boolean
  /** Leitura imersiva, versículo selecionado ou painel do verbete. */
  oculta: boolean
}

const SETA = 'flex size-11 shrink-0 items-center justify-center rounded-full'

function Seta({ href, rotulo, Icone }: { href: string | null; rotulo: string; Icone: typeof ChevronLeft }) {
  const icone = <Icone size={20} aria-hidden="true" className="rtl:-scale-x-100" />
  if (!href) {
    return (
      <span role="link" aria-disabled="true" aria-label={rotulo} className={cn(SETA, 'text-[var(--text-3)] opacity-40')}>
        {icone}
      </span>
    )
  }
  return (
    <Link href={href} aria-label={rotulo} className={cn(SETA, 'hover:bg-[var(--surface)]', FOCO)}>
      {icone}
    </Link>
  )
}

export function PilulaCapitulo({
  rotulo,
  hrefAnterior,
  hrefProximo,
  rotuloAnterior,
  rotuloProximo,
  aoAbrir,
  aberto,
  oculta,
}: PilulaCapituloProps) {
  const { t } = useTranslation()
  const pilulaRef = useRef<HTMLDivElement | null>(null)

  // Enquanto visível, diz aos avisos do canto quanto subir.
  useEffect(() => {
    if (oculta) return
    const pilula = pilulaRef.current
    if (!pilula) return
    const raiz = document.documentElement
    // O observador também dispara quando ela vira display:none (≥ 1024px).
    const observador = new ResizeObserver(() => publicarAlturaPilula(raiz, pilula.offsetHeight))
    observador.observe(pilula)
    return () => {
      observador.disconnect()
      publicarAlturaPilula(raiz, 0)
    }
  }, [oculta])
  return (
    // A faixa não pega toques: só a pílula, para não tapar o texto dos lados.
    <div
      inert={oculta}
      className={cn(
        'pointer-events-none fixed inset-x-0 z-30 flex justify-center px-4 transition-[bottom,opacity] duration-200 ease-in-out motion-reduce:transition-none lg:hidden',
        oculta ? 'opacity-0' : 'opacity-100',
      )}
      style={{ bottom: 'calc(var(--altura-barra-inferior, 0px) + 1rem)' }}
    >
      <div
        ref={pilulaRef}
        className={cn(
          'flex min-w-0 items-center gap-1 rounded-full border border-[var(--line-strong)] bg-[var(--panel)] p-0.5 text-[var(--text)]',
          oculta ? 'pointer-events-none' : 'pointer-events-auto',
        )}
        style={{ boxShadow: 'var(--sombra-md)' }}
      >
        <Seta href={hrefAnterior} rotulo={rotuloAnterior ?? t('biblia.anterior')} Icone={ChevronLeft} />
        <button
          type="button"
          onClick={(e) => {
            // O Safari não foca botão no clique; sem isto o foco não voltaria
            // para a pílula quando a folha fecha.
            e.currentTarget.focus({ preventScroll: true })
            aoAbrir()
          }}
          aria-haspopup="dialog"
          aria-expanded={aberto}
          aria-label={`${t('biblia.livro_capitulo')}: ${rotulo}`}
          className={cn('min-h-11 min-w-24 max-w-52 rounded-full px-3 text-base hover:bg-[var(--surface)]', FOCO)}
          style={SERIF}
        >
          <bdi className="block truncate">{rotulo}</bdi>
        </button>
        <Seta href={hrefProximo} rotulo={rotuloProximo ?? t('biblia.proximo')} Icone={ChevronRight} />
      </div>
    </div>
  )
}

export default PilulaCapitulo
