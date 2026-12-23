'use client'
import React, { useEffect, useRef, useState } from 'react'
import { useCantoInferior } from '@components/Discipulei/useCantoInferior'
import { useTranslation } from 'react-i18next'
import { ChevronDown, X } from 'lucide-react'
import { URL_STEPBIBLE, ehNovoTestamento, type PalavraOriginal } from '@/lib/biblia/original'
import { transliteracaoNaLingua } from '@/lib/biblia/transliteracao'
import { morfologiaPorExtenso, strongVisivel } from '@/lib/biblia/morfologia'
import { Z_INDEX } from '@/lib/z-index'
import { FONTE_GREGO, FONTE_HEBRAICO } from './OriginalVerso'
import { DefinicaoNaLingua, GlosaNaLingua, temTraducao, textoCredito, useVerbeteNaLingua } from './VerbeteNaLingua'

/**
 * Verbete de uma palavra do original: lema e transliteração em destaque,
 * glosa e classe gramatical (por extenso em português), a forma no texto e,
 * fechada por padrão, a definição completa (na língua de quem lê quando há
 * tradução; senão em inglês). Strong e o código da morfologia ficam em letra
 * pequena no rodapé, com o crédito do STEPBible.
 * Folha inferior no celular, acima da barra de abas; cartão à direita no
 * desktop. Escape fecha.
 */
export function PainelVerbete({
  palavra,
  glosaTraduzida,
  onFechar,
}: {
  palavra: PalavraOriginal
  /** glosa do versículo já traduzida ('' ou ausente = inglês) */
  glosaTraduzida?: string
  onFechar: () => void
}) {
  const { t } = useTranslation()
  // Aberto, o painel ocupa o canto inferior: o convite de instalar sai.
  useCantoInferior('verbete', true)
  const fecharRef = useRef<HTMLButtonElement | null>(null)
  const strong = palavra[2]
  // narrowing explícito: só o NT tem glosa em espanhol [5] e marca [6]
  const grc = ehNovoTestamento(palavra) ? palavra : null
  const nt = grc !== null
  const { estado, idioma } = useVerbeteNaLingua(strong)
  // A definição longa fica fechada: quem toca numa palavra quer o sentido, não o verbete inteiro.
  const [definicaoAberta, setDefinicaoAberta] = useState(false)

  useEffect(() => {
    const anterior = document.activeElement as HTMLElement | null
    fecharRef.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onFechar()
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      anterior?.focus?.()
    }
  }, [onFechar])

  const verbete = estado.tipo === 'pronto' ? estado.verbete : null
  const fonte = nt ? FONTE_GREGO : FONTE_HEBRAICO

  const extenso = idioma === 'pt' ? morfologiaPorExtenso(palavra[3], nt) : null
  const codigos = `${strongVisivel(strong)} · ${palavra[3]}`

  return (
    <div
      role="dialog"
      aria-modal="false"
      aria-label={`${t('biblia.strong')} ${strongVisivel(strong)}`}
      style={{ zIndex: Z_INDEX.POPOVER, boxShadow: 'var(--sombra-lg)' }}
      className="fixed inset-x-0 bottom-[var(--altura-barra-inferior,0px)] max-h-[min(75vh,calc(100dvh_-_var(--altura-barra-inferior,0px)_-_4rem))] overflow-y-auto rounded-t-2xl border border-[var(--line-strong)] bg-[var(--panel)] p-5 text-[var(--text)] sm:inset-x-auto sm:bottom-[calc(var(--altura-barra-inferior,0px)_+_1.5rem)] sm:end-6 sm:w-[26rem] sm:rounded-2xl"
    >
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-3xl leading-tight" dir={nt ? 'ltr' : 'rtl'} style={{ fontFamily: fonte }}>
            {verbete?.lema || palavra[0]}
          </p>
          <p className="mt-1 text-base text-[var(--text-2)]">{transliteracaoNaLingua(verbete?.translit || palavra[1], idioma, nt)}</p>
        </div>
        <button
          ref={fecharRef}
          type="button"
          onClick={onFechar}
          aria-label={t('biblia.fechar')}
          className="-me-1.5 -mt-1 rounded-lg p-2.5 text-[var(--text-3)] hover:bg-[var(--surface)] hover:text-[var(--text)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
        >
          <X size={18} />
        </button>
      </div>

      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        <GlosaNaLingua palavra={palavra} glosaTraduzida={glosaTraduzida} estado={estado} classeDt="text-[var(--text-3)]" classeDd="text-[var(--text)]" />
        <dt className="text-[var(--text-3)]">{t(extenso ? 'biblia.classe_gramatical' : 'biblia.morfologia')}</dt>
        <dd className={extenso ? 'text-[var(--text)]' : 'font-mono text-xs leading-5'}>
          {extenso ?? palavra[3]}
        </dd>
        <dt className="text-[var(--text-3)]">{t('biblia.no_texto')}</dt>
        <dd>
          <span dir={nt ? 'ltr' : 'rtl'} className="text-base" style={{ fontFamily: fonte }}>
            {palavra[0]}
          </span>
        </dd>
        {grc?.[5] && idioma === 'en' ? (
          <>
            <dt className="text-[var(--text-3)]">{t('biblia.glosa_espanhol')}</dt>
            <dd lang="es">{grc[5]}</dd>
          </>
        ) : null}
        {grc?.[6] ? (
          <>
            <dt className="text-[var(--text-3)]">{t('biblia.texto_base')}</dt>
            <dd>{grc[6] === 'N' ? t('biblia.so_na') : t('biblia.so_tr')}</dd>
          </>
        ) : null}
      </dl>

      <div className="mt-4 border-t border-[var(--line)] pt-3">
        <button
          type="button"
          onClick={() => setDefinicaoAberta((v) => !v)}
          aria-expanded={definicaoAberta}
          className="flex w-full items-center justify-between gap-2 rounded-lg py-1.5 text-start text-sm font-medium text-[var(--text-2)] hover:text-[var(--text)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
        >
          {t(definicaoAberta ? 'biblia.ocultar_definicao' : 'biblia.ver_definicao_completa')}
          <ChevronDown size={16} aria-hidden="true" className={`shrink-0 transition-transform ${definicaoAberta ? 'rotate-180' : ''}`} />
        </button>
        {definicaoAberta && (
          <div className="mt-2">
            <DefinicaoNaLingua
              key={strong}
              estado={estado}
              idioma={idioma}
              novoTestamento={nt}
              classeRotulo="text-xs font-medium text-[var(--text-2)]"
              classeTexto="text-sm leading-relaxed text-[var(--text)]"
            />
          </div>
        )}
      </div>

      <p className="mt-4 text-[0.7rem] text-[var(--text-3)]">
        <span className="font-mono">{codigos}</span>
        {' · '}
        <a href={URL_STEPBIBLE} target="_blank" rel="noopener noreferrer" className="underline decoration-dotted underline-offset-2 hover:text-[var(--text-2)]">
          {textoCredito(t, temTraducao(estado, glosaTraduzida))}
        </a>
      </p>
    </div>
  )
}

export default PainelVerbete
