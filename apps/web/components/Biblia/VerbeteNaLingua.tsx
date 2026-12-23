'use client'
import React, { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'
import {
  CREDITO_STEPBIBLE,
  chaveAvisoTraducao,
  glosaNaLingua,
  idiomaOriginal,
  mostrarRotuloDefinicao,
  partesDefinicao,
  type IdiomaOriginal,
  type PalavraOriginal,
} from '@/lib/biblia/original'
import { carregarVerbeteNaLingua, type VerbeteNaLingua } from '@/lib/biblia/dados'
import { limparDefinicao } from '@/lib/biblia/definicao'

/**
 * Partes do verbete na língua de quem lê, usadas pelo PainelVerbete (leitor) e
 * pelo VerbeteInline (Caderno): carregamento, glosa e definição (com "ver em
 * inglês") e o crédito. Sem tradução, tudo fica como antes, em inglês.
 */

export type EstadoVerbete = { tipo: 'carregando' } | { tipo: 'erro' } | ({ tipo: 'pronto' } & VerbeteNaLingua)

export function useVerbeteNaLingua(strong: string): { estado: EstadoVerbete; idioma: IdiomaOriginal } {
  const { i18n } = useTranslation()
  const idioma = idiomaOriginal(i18n.language)
  const [estado, setEstado] = useState<EstadoVerbete>({ tipo: 'carregando' })
  useEffect(() => {
    let vivo = true
    setEstado({ tipo: 'carregando' })
    carregarVerbeteNaLingua(strong, idioma)
      .then((r) => vivo && setEstado({ tipo: 'pronto', ...r }))
      .catch(() => vivo && setEstado({ tipo: 'erro' }))
    return () => {
      vivo = false
    }
  }, [strong, idioma])
  return { estado, idioma }
}

/** Crédito do STEPBible; com texto traduzido na tela, acrescenta o aviso da tradução por IA. */
export function textoCredito(t: TFunction, traduzido: boolean): string {
  const base = t('biblia.credito_stepbible', { defaultValue: CREDITO_STEPBIBLE })
  return traduzido ? `${base}. ${t('biblia.credito_traducao_ia')}` : base
}

/** Há algum texto traduzido no verbete? (glosa do versículo ou verbete traduzido) */
export function temTraducao(estado: EstadoVerbete, glosaTraduzida?: string): boolean {
  return !!glosaTraduzida?.trim() || (estado.tipo === 'pronto' && estado.traducao !== null)
}

/** Linhas <dt>/<dd> da glosa (para dentro de um <dl>). */
export function GlosaNaLingua({
  palavra,
  glosaTraduzida,
  estado,
  classeDt,
  classeDd,
}: {
  palavra: PalavraOriginal
  glosaTraduzida?: string
  estado: EstadoVerbete
  classeDt: string
  classeDd: string
}) {
  const { t } = useTranslation()
  const verbete = estado.tipo === 'pronto' ? estado.verbete : null
  const traducao = estado.tipo === 'pronto' ? estado.traducao : null
  const traduzida = !!glosaTraduzida?.trim()
  const glosa = glosaNaLingua(palavra[4], glosaTraduzida)
  const glosaLexico = traducao?.glosa || verbete?.glosa
  return (
    <>
      <dt className={classeDt}>{t(traduzida ? 'biblia.glosa_traduzida' : 'biblia.glosa')}</dt>
      <dd className={classeDd}>
        {glosa}
        {glosaLexico && glosaLexico !== glosa ? <span className="text-[var(--text-3)]"> · {glosaLexico}</span> : null}
        {traduzida && glosa !== palavra[4] ? (
          <span className="block text-xs text-[var(--text-3)]">{t('biblia.em_ingles', { texto: palavra[4] })}</span>
        ) : null}
      </dd>
    </>
  )
}

/** Rótulo + definição; com tradução, mostra o aviso e o botão "ver em inglês". */
export function DefinicaoNaLingua({
  estado,
  idioma,
  classeRotulo,
  classeTexto,
  rotuloSemTraducao = true,
  novoTestamento = false,
}: {
  estado: EstadoVerbete
  idioma: IdiomaOriginal
  classeRotulo: string
  classeTexto: string
  /** false = sem tradução não mostra rótulo (Caderno, que nunca teve) */
  rotuloSemTraducao?: boolean
  /** grego (NT) ou hebraico/aramaico (AT): muda a adaptação da transliteração na definição */
  novoTestamento?: boolean
}) {
  const { t } = useTranslation()
  const [ingles, setIngles] = useState(false)
  const verbete = estado.tipo === 'pronto' ? estado.verbete : null
  const traducao = estado.tipo === 'pronto' ? estado.traducao : null
  const usarTraducao = traducao !== null && !ingles
  const bruta = usarTraducao ? traducao.def : verbete?.def
  const def = bruta ? limparDefinicao(bruta, idioma, novoTestamento) : bruta
  return (
    <>
      <div className="mb-1 flex flex-wrap items-baseline justify-between gap-x-3">
        {mostrarRotuloDefinicao(traducao !== null, rotuloSemTraducao) && (
          <p className={classeRotulo}>
            {usarTraducao ? (
              <>
                {t('biblia.definicao')}
                <span className="font-normal text-[var(--text-3)]"> · {t(chaveAvisoTraducao())}</span>
              </>
            ) : (
              t('biblia.definicao_ingles')
            )}
          </p>
        )}
        {traducao !== null && (
          <button
            type="button"
            onClick={() => setIngles((v) => !v)}
            aria-pressed={ingles}
            className="rounded text-xs text-[var(--text-2)] underline decoration-dotted underline-offset-2 hover:text-[var(--text)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
          >
            {ingles ? t('biblia.ver_traducao') : t('biblia.ver_em_ingles')}
          </button>
        )}
      </div>
      {estado.tipo === 'carregando' && <p className="text-sm text-[var(--text-3)]">{t('biblia.carregando')}</p>}
      {estado.tipo === 'erro' && <p className="text-sm text-[var(--text-2)]">{t('biblia.erro_carregar')}</p>}
      {estado.tipo === 'pronto' && (
        <p lang={usarTraducao ? idioma : 'en'} className={classeTexto}>
          {def
            ? partesDefinicao(def).map((p, i) =>
                p.tipo === 'quebra' ? (
                  <br key={i} />
                ) : (
                  <span key={i} className={`${p.negrito ? 'font-semibold' : ''} ${p.italico ? 'italic' : ''}`}>
                    {p.texto}
                  </span>
                )
              )
            : t('biblia.original_indisponivel')}
        </p>
      )}
    </>
  )
}
