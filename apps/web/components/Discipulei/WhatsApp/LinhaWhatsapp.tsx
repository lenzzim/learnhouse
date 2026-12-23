'use client'

/**
 * Convite discreto do grupo do WhatsApp na tela Hoje (N42, convite sutil).
 * Uma linha só, sem cartão. Depois que a pessoa toca no link, a linha pergunta
 * "Entrou no grupo?": "Sim, entrei" grava no servidor e o convite some de vez;
 * "Ainda não" volta para a linha normal. Para abrir o grupo de novo: Conta > Geral.
 */

import React, { useCallback, useEffect, useLayoutEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { WhatsappLogo } from '@phosphor-icons/react'
import { FOCO } from '@components/Discipulei/Navegacao/estilos'
import {
  estadoLinhaWhatsapp,
  guardarDicaEntrouWhatsapp,
  lerAbriuWhatsapp,
  lerDicaEntrouWhatsapp,
  limparAbriuWhatsapp,
} from '@/lib/discipulei/whatsappLinha'
import { EVENTO_ABRIU_WHATSAPP, registrarAbriuWhatsapp, useEscolherWhatsapp, useMeuWhatsapp } from './comum'

const LINHA = 'flex min-h-11 items-center gap-3 border-y border-[var(--line)] text-sm text-[var(--text-2)]'
const ACAO = `inline-flex min-h-11 items-center rounded-full px-3 font-medium text-[var(--text)] hover:bg-[var(--surface)] disabled:opacity-60 ${FOCO}`

export function LinhaWhatsapp({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  const { habilitado, orgId, dados, carregando } = useMeuWhatsapp()
  const { escolher, salvando } = useEscolherWhatsapp()
  const [abriu, setAbriu] = useState(false)
  const [dicaEntrou, setDicaEntrou] = useState(false)

  // Antes da pintura: quem já entrou não vê o espaço reservado aparecer e sumir.
  useLayoutEffect(() => {
    if (orgId) setDicaEntrou(lerDicaEntrouWhatsapp(orgId))
  }, [orgId])

  useEffect(() => {
    if (orgId && dados) guardarDicaEntrouWhatsapp(orgId, !!dados.joined)
  }, [orgId, dados])

  const reler = useCallback(() => {
    if (orgId) setAbriu(lerAbriuWhatsapp(orgId))
  }, [orgId])

  useEffect(() => {
    reler()
    const aoVoltar = () => {
      // Volta da aba do WhatsApp.
      if (document.visibilityState === 'visible') reler()
    }
    window.addEventListener(EVENTO_ABRIU_WHATSAPP, reler)
    document.addEventListener('visibilitychange', aoVoltar)
    return () => {
      window.removeEventListener(EVENTO_ABRIU_WHATSAPP, reler)
      document.removeEventListener('visibilitychange', aoVoltar)
    }
  }, [reler])

  const estado = estadoLinhaWhatsapp({
    habilitado,
    carregando: carregando || (habilitado && !dados),
    group: dados?.group ?? null,
    joined: !!dados?.joined,
    url: dados?.url ?? null,
    abriu,
    dicaEntrou,
  })

  if (estado === 'oculta') return null
  if (estado === 'carregando') return <div aria-hidden="true" className={`min-h-11 border-y border-transparent ${className}`} />

  const naoEntrei = () => {
    if (orgId) limparAbriuWhatsapp(orgId)
    setAbriu(false)
  }

  // Erro: `escolher` já mostra o toast e a pergunta continua na tela.
  const entrei = async () => {
    if (!dados?.group) return
    const r = await escolher({ group: dados.group, joined: true })
    if (r && orgId) limparAbriuWhatsapp(orgId)
  }

  const icone = <WhatsappLogo size={18} aria-hidden="true" className="shrink-0 text-[var(--text-3)]" />

  return (
    <section aria-label={t('whatsapp.cartao_titulo')} className={`${LINHA} ${className}`}>
      {estado === 'confirmar' ? (
        <>
          {icone}
          <span role="status" className="flex-1 text-[var(--text)]">
            {t('whatsapp.confirmar_pergunta')}
          </span>
          <button type="button" onClick={() => void entrei()} disabled={salvando} className={ACAO}>
            {t('whatsapp.sim_entrei')}
          </button>
          <button
            type="button"
            onClick={naoEntrei}
            disabled={salvando}
            className={`${ACAO} font-normal text-[var(--text-2)]`}
          >
            {t('whatsapp.ainda_nao')}
          </button>
        </>
      ) : (
        <>
          {icone}
          <span className="flex-1">{estado === 'em_breve' ? t('whatsapp.em_breve') : t('whatsapp.cartao_titulo')}</span>
          {estado === 'escolher' && (
            <>
              <button
                type="button"
                onClick={() => void escolher({ group: 'homens' })}
                disabled={salvando}
                className={ACAO}
              >
                {t('whatsapp.conta_homens')}
              </button>
              <button
                type="button"
                onClick={() => void escolher({ group: 'mulheres' })}
                disabled={salvando}
                className={ACAO}
              >
                {t('whatsapp.conta_mulheres')}
              </button>
            </>
          )}
          {estado === 'entrar' && dados?.url && (
            <a
              href={dados.url}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => registrarAbriuWhatsapp(orgId)}
              className={ACAO}
            >
              {t('whatsapp.entrar')}
              <span aria-hidden="true" className="ms-1 rtl:-scale-x-100">
                ›
              </span>
              <span className="sr-only"> ({t('whatsapp.nova_aba')})</span>
            </a>
          )}
        </>
      )}
    </section>
  )
}

export default LinhaWhatsapp
