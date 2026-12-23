'use client'

/**
 * Tela de consentimento do assistente (N58). O nome vem de quem registrou o
 * cliente OAuth e não é de confiança: aparece só como texto, ao lado do
 * endereço de retorno, sem nenhum selo de "verificado".
 */

import React, { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { Robot, Warning } from '@phosphor-icons/react'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO, FOCO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { PAINEL } from '@components/Discipulei/Social/comum'
import {
  aprovarPedidoAssistente,
  lerPedidoAssistente,
  recusarPedidoAssistente,
  type PedidoAssistente,
} from '@services/assistentes'
import { areasVisiveis, destinoSeguro, podeEnviar, urlLoginComRetorno } from '@/lib/discipulei/assistentes'
import { useAssistentesLigados } from './useAssistentesLigados'

const ESCOPO_CADERNO = 'caderno.ler'

export default function Conectar({ pedido }: { pedido: string | null }) {
  const { t } = useTranslation()
  const { autenticado, status, orgId, token } = useDadosNav()
  const [marcados, setMarcados] = useState<string[]>([])
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const ligado = useAssistentesLigados()

  // Sem sessão: entra e volta para esta mesma URL.
  useEffect(() => {
    if (status === 'unauthenticated' && pedido) {
      window.location.replace(urlLoginComRetorno('/assistentes/conectar', `?pedido=${encodeURIComponent(pedido)}`))
    }
  }, [status, pedido])

  const consulta = useQuery<PedidoAssistente>({
    queryKey: ['assistentes', 'pedido', pedido, orgId ?? 0],
    queryFn: () => lerPedidoAssistente(pedido as string, orgId as number, token as string),
    enabled: ligado === true && !!pedido && autenticado && !!orgId && !!token,
    retry: false,
    refetchOnWindowFocus: false,
  })

  const alternar = (escopo: string) =>
    setMarcados((atual) => (atual.includes(escopo) ? atual.filter((e) => e !== escopo) : [...atual, escopo]))

  const concluir = async (acao: 'aprovar' | 'recusar') => {
    if (!pedido || !orgId || !token || ocupado) return
    setOcupado(true)
    setErro(null)
    try {
      const r =
        acao === 'aprovar'
          ? await aprovarPedidoAssistente(pedido, orgId, marcados, token)
          : await recusarPedidoAssistente(pedido, token)
      // Só navega para o endereço que a pessoa viu (nunca javascript:, data: etc.).
      const destino = destinoSeguro(r.redirect_url, consulta.data?.redirect_host ?? '')
      if (!destino) {
        setErro(t('assistentes.conectar.erro_destino'))
        setOcupado(false)
        return
      }
      window.location.assign(destino)
    } catch (e: any) {
      setErro(e?.message && e.status ? e.message : t('assistentes.conectar.erro_aprovar'))
      setOcupado(false)
    }
  }

  const moldura = (corpo: React.ReactNode) => (
    <main className="mx-auto w-full max-w-xl px-4 pb-16 pt-6 sm:pt-10">{corpo}</main>
  )

  if (ligado === false) {
    return moldura(<p className="text-[var(--text-2)]">{t('assistentes.indisponivel')}</p>)
  }
  if (!pedido) {
    return moldura(<p className="text-[var(--text-2)]">{t('assistentes.conectar.sem_pedido')}</p>)
  }
  if (status === 'loading' || status === 'unauthenticated') {
    return moldura(<p className="text-[var(--text-2)]">{t('assistentes.conectar.entrar')}</p>)
  }
  if (consulta.isError) {
    return moldura(<p className="text-[var(--text)]" role="alert">{t('assistentes.conectar.erro_pedido')}</p>)
  }
  if (consulta.isLoading || !consulta.data) {
    return moldura(<div className={`${PAINEL} h-48 animate-pulse`} aria-hidden="true" />)
  }

  const dados = consulta.data
  const areas = areasVisiveis(dados.escopos_oferecidos)
  const cadernoMarcado = marcados.includes(ESCOPO_CADERNO)

  if (!dados.elegivel) {
    return moldura(
      <>
        <h1 className="text-3xl leading-tight text-[var(--text)]" style={SERIF}>
          {t('assistentes.conectar.titulo')}
        </h1>
        <p className={`${PAINEL} mt-4 p-4 text-[var(--text)]`} role="alert">
          {t('assistentes.inelegivel')}
        </p>
      </>
    )
  }

  return moldura(
    <>
      <h1 className="flex items-start gap-3 text-2xl leading-snug text-[var(--text)] sm:text-3xl" style={SERIF}>
        <Robot size={28} aria-hidden="true" className="mt-1 shrink-0 text-[var(--text-2)]" />
        <span className="min-w-0 break-words" dir="auto">
          {t('assistentes.conectar.apresenta', { nome: dados.client_name })}
        </span>
      </h1>
      {dados.texto_e_rascunho && (
        <p className="mt-3 inline-flex rounded-full border border-[var(--line-strong)] px-2.5 py-0.5 text-xs font-semibold text-[var(--text-2)]">
          {t('assistentes.conectar.rascunho')}
        </p>
      )}

      <section className={`${PAINEL} mt-5 p-4`} aria-labelledby="ass-retorno">
        <h2 id="ass-retorno" className="text-sm font-semibold text-[var(--text-2)]">
          {t('assistentes.conectar.retorno')}
        </h2>
        <p className="mt-1 break-all font-mono text-lg font-semibold text-[var(--text)]" dir="ltr">
          {dados.redirect_host || '—'}
        </p>
        <p className="mt-2 text-sm text-[var(--text-2)]">{t('assistentes.conectar.retorno_dica')}</p>
        <p className="mt-1 text-sm text-[var(--text-2)]">{t('assistentes.conectar.aviso_nome')}</p>
      </section>

      <fieldset className="mt-5">
        <legend className="text-base font-semibold text-[var(--text)]">{t('assistentes.conectar.escolha')}</legend>
        <p className="mt-1 text-sm text-[var(--text-2)]">{t('assistentes.conectar.escolha_dica')}</p>
        <ul className="mt-3 flex flex-col gap-2">
          {areas.map((a) => (
            <li key={a.escopo}>
              <label className={`${PAINEL} flex min-h-11 cursor-pointer items-center gap-3 px-4 py-2.5 text-[var(--text)]`}>
                <input
                  type="checkbox"
                  checked={marcados.includes(a.escopo)}
                  onChange={() => alternar(a.escopo)}
                  className="h-5 w-5 shrink-0"
                />
                <span>{t(a.chave)}</span>
              </label>
            </li>
          ))}
        </ul>
      </fieldset>

      {cadernoMarcado && (
        <p
          className="mt-4 flex items-start gap-2 rounded-xl border-2 border-[var(--text)] p-3 text-sm font-medium text-[var(--text)]"
          role="status"
        >
          <Warning size={20} weight="fill" aria-hidden="true" className="mt-0.5 shrink-0" />
          <span>{t('assistentes.aviso_caderno')}</span>
        </p>
      )}

      {erro && (
        <p className="mt-4 text-sm text-[var(--text)]" role="alert">
          {erro}
        </p>
      )}

      <div className="mt-6 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => concluir('aprovar')}
          disabled={ocupado || !podeEnviar(marcados)}
          className={`${BOTAO_PRIMARIO} min-h-11 px-6 text-sm disabled:opacity-50`}
        >
          {ocupado ? t('assistentes.conectar.enviando') : t('assistentes.conectar.permitir')}
        </button>
        <button
          type="button"
          onClick={() => concluir('recusar')}
          disabled={ocupado}
          className={`${BOTAO_SECUNDARIO} min-h-11 px-5 text-sm disabled:opacity-60 ${FOCO}`}
        >
          {t('assistentes.conectar.cancelar')}
        </button>
      </div>
    </>
  )
}
