'use client'

/**
 * O /p/ quando a API não respondeu a tempo (limite de ritmo, falha): o link
 * pode estar valendo, então nada de 404. Pede para tentar de novo em
 * instantes e recarrega a página no botão.
 */

import React from 'react'
import { useTranslation } from 'react-i18next'
import { BOTAO_PRIMARIO, SERIF } from '@components/Discipulei/Navegacao/estilos'

export default function PostCompartilhadoIndisponivel() {
  const { t } = useTranslation()
  return (
    <div className="min-h-dvh bg-[var(--page)] text-[var(--text)]">
      <main className="mx-auto w-full max-w-[42rem] px-4 pb-24 pt-14 sm:px-8 sm:pt-20">
        <p className="text-xs font-medium uppercase tracking-[0.08em] text-[var(--text-3)]">
          {t('compartilhar.publico.rotulo')}
        </p>
        <h1
          className="mt-3 text-[2rem] font-medium leading-tight tracking-[-0.02em] text-[var(--text)] sm:text-[2.5rem]"
          style={SERIF}
        >
          {t('compartilhar.publico.indisponivel_titulo')}
        </h1>
        <p className="mt-4 text-base leading-relaxed text-[var(--text-2)]" role="status">
          {t('compartilhar.publico.indisponivel_texto')}
        </p>
        <div className="mt-8">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className={`${BOTAO_PRIMARIO} min-h-11 px-5 text-sm`}
          >
            {t('compartilhar.publico.tentar_de_novo')}
          </button>
        </div>
      </main>
    </div>
  )
}
