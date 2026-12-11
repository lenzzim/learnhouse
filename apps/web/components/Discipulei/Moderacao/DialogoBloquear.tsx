'use client'

/**
 * Confirmação de bloqueio. Silencioso: a pessoa bloqueada não é avisada.
 * Depois de bloquear, quem chamou some com o conteúdo dela da tela.
 */

import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { FolhaInferior } from '@components/Discipulei/Navegacao/FolhaInferior'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO } from '@components/Discipulei/Navegacao/estilos'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { bloquear } from '@services/communities/moderacao'

export interface PessoaParaBloquear {
  user_uuid: string
  nome: string
}

interface Props {
  aberta: boolean
  aoMudar: (aberta: boolean) => void
  pessoa: PessoaParaBloquear | null
  aoBloquear?: (userUuid: string) => void
}

export function DialogoBloquear({ aberta, aoMudar, pessoa, aoBloquear }: Props) {
  const { t } = useTranslation()
  const { orgId, token } = useDadosNav()
  const queryClient = useQueryClient()
  const [ocupado, setOcupado] = useState(false)

  const confirmar = async () => {
    if (!pessoa || !orgId) return
    setOcupado(true)
    try {
      await bloquear(orgId, pessoa.user_uuid, token)
      // Listas que mostram gente ou posts passam a esconder essa pessoa.
      queryClient.invalidateQueries({ queryKey: ['social'] })
      queryClient.invalidateQueries({ queryKey: ['moderacao', 'bloqueados'] })
      toast.success(t('moderacao.bloqueio.feito'))
      aoMudar(false)
      aoBloquear?.(pessoa.user_uuid)
    } catch (err: any) {
      toast.error(err?.status === 429 ? t('moderacao.denuncia.devagar') : t('moderacao.bloqueio.erro'))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <FolhaInferior
      aberta={aberta}
      aoMudar={aoMudar}
      titulo={t('moderacao.bloqueio.titulo', { nome: pessoa?.nome ?? '' })}
    >
      <ul className="flex list-disc flex-col gap-2 ps-5 text-sm leading-snug text-[var(--text-2)]">
        <li>{t('moderacao.bloqueio.explica_1')}</li>
        <li>{t('moderacao.bloqueio.explica_2')}</li>
        <li>{t('moderacao.bloqueio.explica_3')}</li>
      </ul>
      <div className="mt-5 flex flex-col-reverse gap-2 pb-2 sm:flex-row sm:justify-end">
        <button type="button" onClick={() => aoMudar(false)} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
          {t('moderacao.bloqueio.cancelar')}
        </button>
        <button
          type="button"
          onClick={confirmar}
          disabled={ocupado}
          className={`${BOTAO_PRIMARIO} min-h-11 px-5 text-sm disabled:opacity-60`}
        >
          {t('moderacao.bloqueio.confirmar')}
        </button>
      </div>
    </FolhaInferior>
  )
}

export default DialogoBloquear
