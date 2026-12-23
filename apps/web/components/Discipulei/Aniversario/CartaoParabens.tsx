'use client'

/**
 * Parabéns em Hoje, só no dia e só para a própria pessoa. Fechar vale até o
 * ano que vem (neste aparelho).
 */

import React, { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { X } from '@phosphor-icons/react'
import { BOTAO_ICONE, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { primeiroNome } from '@components/Discipulei/Navegacao/useDadosNav'
import { mostrarParabens } from '@/lib/discipulei/legal'
import { useSituacaoLegal } from './useSituacaoLegal'

const CHAVE_FECHADO = 'discipulei:parabens-fechado'

export function CartaoParabens() {
  const { t } = useTranslation()
  const { situacao, usuario } = useSituacaoLegal()
  // undefined = ainda não leu o aparelho.
  const [anoFechado, setAnoFechado] = useState<string | null | undefined>(undefined)

  useEffect(() => {
    try {
      setAnoFechado(window.localStorage.getItem(CHAVE_FECHADO))
    } catch {
      setAnoFechado(null)
    }
  }, [])

  if (anoFechado === undefined || !mostrarParabens(situacao?.birthday, anoFechado, new Date())) return null

  const fechar = () => {
    const ano = String(new Date().getFullYear())
    try {
      window.localStorage.setItem(CHAVE_FECHADO, ano)
    } catch {
      // sem armazenamento: some só até recarregar
    }
    setAnoFechado(ano)
  }

  // A palavra em destaque vai em itálico, onde quer que o idioma a ponha.
  const titulo = t('aniversario.parabens_titulo', { nome: primeiroNome(usuario) })
  const destaque = t('aniversario.parabens_destaque')
  const corte = titulo.lastIndexOf(destaque)

  return (
    <section
      aria-labelledby="hoje-parabens"
      className="mb-6 flex items-start gap-3 rounded-2xl border border-[var(--line-strong)] bg-[var(--panel)] p-5"
    >
      <div className="min-w-0 flex-1">
        <h2 id="hoje-parabens" className="text-2xl leading-tight text-[var(--text)]" style={SERIF}>
          {corte < 0 ? (
            titulo
          ) : (
            <>
              {titulo.slice(0, corte)}
              <em>{destaque}</em>
              {titulo.slice(corte + destaque.length)}
            </>
          )}
        </h2>
        <p className="mt-2 text-sm text-[var(--text-2)]">{t('aniversario.parabens_texto')}</p>
      </div>
      <button type="button" onClick={fechar} aria-label={t('aniversario.fechar')} className={`${BOTAO_ICONE} -me-2 -mt-2`}>
        <X size={20} aria-hidden="true" />
      </button>
    </section>
  )
}

export default CartaoParabens
