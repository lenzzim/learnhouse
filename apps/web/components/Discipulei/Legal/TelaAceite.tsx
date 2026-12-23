'use client'

/**
 * Tela cheia de aceite dos termos (N60). Bloqueia o fundo; "Agora não" só
 * existe para conta legada (`dispensavel`). Sem os seletores de nascimento
 * quando a conta já tem a data (`needs_age` falso).
 */

import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { signOut } from '@components/Contexts/AuthContext'
import { aceitarTermos, type SituacaoLegal } from '@services/legal/legal'
import { VERSOES_LEGAIS, chaveErroLegal, validarCamposLegais } from '@/lib/discipulei/legal'
import CamposLegais, { type ValoresLegais } from './CamposLegais'

const CHAVE_SITUACAO = ['legal', 'situacao'] as const

export default function TelaAceite({
  situacao,
  dispensavel,
  aoFechar,
}: {
  situacao: SituacaoLegal
  dispensavel: boolean
  /** "Agora não" ou aceite concluído. */
  aoFechar?: () => void
}) {
  const { t } = useTranslation()
  const session = useLHSession() as any
  const token: string | undefined = session?.data?.tokens?.access_token
  const queryClient = useQueryClient()
  const [valores, setValores] = useState<ValoresLegais>({ birth_month: '', birth_day: null, aceitou_termos: false, consentiu_fe: false })
  const [tocado, setTocado] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [erroApi, setErroApi] = useState<string | null>(null)
  const [dispensado, setDispensado] = useState(false)

  if (dispensado) return null

  const erros = validarCamposLegais(valores, new Date(), situacao.needs_age, false)

  const aceitar = async () => {
    setTocado(true)
    if (!token || ocupado || Object.keys(erros).length > 0) return
    setOcupado(true)
    setErroApi(null)
    try {
      await aceitarTermos(
        {
          terms_version: VERSOES_LEGAIS.termos,
          privacy_version: VERSOES_LEGAIS.privacidade,
          faith_consent: valores.consentiu_fe,
          ...(situacao.needs_age && valores.birth_day !== null
            ? { birth_month: valores.birth_month, birth_day: valores.birth_day }
            : {}),
        },
        token,
      )
      await queryClient.invalidateQueries({ queryKey: CHAVE_SITUACAO })
      aoFechar?.()
    } catch (e: any) {
      const chave = chaveErroLegal(String(e?.detail?.code ?? ''))
      setErroApi(t(chave ?? 'legal.portao.erro'))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="portao-legal-titulo"
      className="fixed inset-0 flex items-center justify-center overflow-y-auto bg-white p-4"
      style={{ zIndex: 'var(--z-overlay)' as any }}
    >
      <div className="my-auto w-full max-w-md py-8">
        <h1 id="portao-legal-titulo" className="text-2xl font-bold text-black">
          {t('legal.portao.titulo')}
        </h1>
        <p className="mt-2 mb-6 text-sm text-black/70">{t('legal.portao.corpo')}</p>

        <CamposLegais
          valores={valores}
          erros={tocado ? erros : {}}
          mostrarNascimento={situacao.needs_age}
          onChange={(campo, valor) => setValores((v) => ({ ...v, [campo]: valor }))}
        />

        {erroApi && (
          <p role="alert" className="mt-4 text-sm text-red-600">
            {erroApi}
          </p>
        )}

        <div className="mt-6 flex flex-col gap-2">
          <button
            type="button"
            onClick={aceitar}
            disabled={ocupado}
            className="h-[44px] rounded-lg bg-black text-sm font-semibold text-white hover:bg-black/90 disabled:opacity-50"
          >
            {ocupado ? t('legal.portao.enviando') : t('legal.portao.aceitar')}
          </button>
          {dispensavel && (
            <button
              type="button"
              onClick={() => {
                setDispensado(true)
                aoFechar?.()
              }}
              disabled={ocupado}
              className="h-[44px] rounded-lg bg-black/[0.05] text-sm font-semibold text-black/70 hover:bg-black/[0.08] disabled:opacity-50"
            >
              {t('legal.portao.agora_nao')}
            </button>
          )}
          <button
            type="button"
            onClick={() => signOut({ redirect: true, callbackUrl: '/' })}
            className="h-[40px] text-sm font-medium text-black/60 hover:text-black"
          >
            {t('legal.portao.sair')}
          </button>
        </div>
      </div>
    </div>
  )
}
