'use client'

/**
 * Aviso de aceite do perfil visível (N55). Não bloqueia o uso: aparece só para
 * quem está logado e ainda não decidiu (needs_age ou pending). "Agora não"
 * dispensa só em memória, então volta no próximo acesso. Quem retirou o aceite
 * (revoked) não é incomodado.
 */

import React, { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { FolhaInferior } from '@components/Discipulei/Navegacao/FolhaInferior'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO, FOCO } from '@components/Discipulei/Navegacao/estilos'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { ABRIR_AVISO_ACEITE, aceitarAceite, chaveAceite, naoRepetirEm4xx, obterAceite, type AceiteSituacao } from '@services/communities/social'
import { CONSENT_TEXT_IS_DRAFT, eMaiorDeIdade, mesesDeNascimento } from '@/lib/discipulei/consentimento'

export function AvisoAceite() {
  const { t } = useTranslation()
  const { autenticado, orgId, token } = useDadosNav()
  const queryClient = useQueryClient()
  const [dispensado, setDispensado] = useState(false)
  const [valor, setValor] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [menor, setMenor] = useState(false)
  // "Corrigir idade" (cartão Seu perfil): abre o formulário mesmo sem estar pendente.
  const [corrigindo, setCorrigindo] = useState(false)

  const chave = chaveAceite(orgId)
  const { data } = useQuery<AceiteSituacao>({
    queryKey: chave,
    queryFn: () => obterAceite(orgId as number, token),
    enabled: autenticado && !!orgId && !!token,
    staleTime: 5 * 60 * 1000,
    retry: naoRepetirEm4xx,
  })

  useEffect(() => {
    const reabrir = (e: Event) => {
      setDispensado(false)
      setMenor(false)
      setCorrigindo(!!(e as CustomEvent<{ corrigir?: boolean } | undefined>).detail?.corrigir)
    }
    window.addEventListener(ABRIR_AVISO_ACEITE, reabrir)
    return () => window.removeEventListener(ABRIR_AVISO_ACEITE, reabrir)
  }, [])

  const meses = useMemo(() => mesesDeNascimento(new Date()), [])

  const precisa = data?.state === 'needs_age' || data?.state === 'pending'
  const aberta = autenticado && !dispensado && (precisa || menor || corrigindo)
  if (!aberta) return null

  const aceitar = async () => {
    if (!orgId || ((data?.state === 'needs_age' || corrigindo) && !valor)) return
    // Menor: o servidor guarda a idade e marca underage, sem aceite.
    setOcupado(true)
    try {
      const nova = await aceitarAceite(orgId, valor || data?.birth_month || null, token)
      queryClient.setQueryData(chave, nova)
      if (nova.state === 'underage') setMenor(true)
      else queryClient.invalidateQueries({ queryKey: ['social'] })
      setCorrigindo(false)
    } catch {
      toast.error(t('social.aceite.erro'))
    } finally {
      setOcupado(false)
    }
  }

  const mudar = (v: boolean) => {
    if (!v) setDispensado(true)
  }

  return (
    <FolhaInferior aberta={aberta} aoMudar={mudar} titulo={t('social.aceite.titulo')}>
      {CONSENT_TEXT_IS_DRAFT && (
        <p className="mb-3 inline-block rounded border border-[var(--line-strong)] px-2 py-0.5 text-xs font-medium text-[var(--text-2)]">
          {t('social.aceite.provisorio')}
        </p>
      )}
      {menor ? (
        <>
          <p className="text-sm leading-snug text-[var(--text-2)]">{t('social.aceite.menor')}</p>
          <div className="mt-5 flex justify-end pb-2">
            <button type="button" onClick={() => setDispensado(true)} className={`${BOTAO_PRIMARIO} min-h-11 px-5 text-sm`}>
              {t('social.aceite.fechar')}
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="text-sm leading-snug text-[var(--text-2)]">{t('social.aceite.corpo')}</p>
          <label htmlFor="aceite-nascimento" className="mt-4 block text-sm font-medium text-[var(--text)]">
            {t('social.aceite.rotulo')}
          </label>
          <select
            id="aceite-nascimento"
            value={valor}
            onChange={(e) => setValor(e.target.value)}
            aria-describedby="aceite-ajuda"
            className={`mt-1 min-h-11 w-full rounded-lg border border-[var(--line-strong)] bg-[var(--surface)] px-3 text-sm text-[var(--text)] ${FOCO}`}
          >
            <option value="">{t('social.aceite.escolha')}</option>
            {meses.map((m) => (
              <option key={m.valor} value={m.valor}>
                {m.rotulo}
              </option>
            ))}
          </select>
          <p id="aceite-ajuda" className="mt-1 text-xs text-[var(--text-2)]">
            {t('social.aceite.ajuda')}
          </p>
          {valor && !eMaiorDeIdade(valor, new Date()) && (
            <p role="status" className="mt-2 text-sm text-[var(--text-2)]">
              {t('social.aceite.menor')}
            </p>
          )}
          <div className="mt-5 flex flex-col-reverse gap-2 pb-2 sm:flex-row sm:justify-end">
            <button type="button" onClick={() => setDispensado(true)} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
              {t('social.aceite.agora')}
            </button>
            <button
              type="button"
              onClick={aceitar}
              disabled={ocupado || ((data?.state === 'needs_age' || corrigindo) && !valor)}
              className={`${BOTAO_PRIMARIO} min-h-11 px-5 text-sm disabled:opacity-60`}
            >
              {t('social.aceite.aceitar')}
            </button>
          </div>
        </>
      )}
    </FolhaInferior>
  )
}

export default AvisoAceite
