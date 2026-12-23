'use client'

/** Assistentes conectados da pessoa (N58): lista, desconectar e como conectar. */

import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { Copy, Robot } from '@phosphor-icons/react'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { BOTAO_SECUNDARIO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { PAINEL } from '@components/Discipulei/Social/comum'
import {
  desconectarAssistente,
  listarAssistentesConectados,
  type ConexaoAssistente,
} from '@services/assistentes'
import { AREAS, enderecoMcp, rotuloDoEstado } from '@/lib/discipulei/assistentes'
import { useAssistentesLigados } from './useAssistentesLigados'

const chave = (orgId: number | undefined) => ['assistentes', 'conexoes', orgId ?? 0] as const

function formatar(iso: string | null | undefined, idioma: string): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return new Intl.DateTimeFormat(idioma, { dateStyle: 'medium', timeStyle: 'short' }).format(d)
}

function Item({ item, token, aoMudar }: { item: ConexaoAssistente; token: string | undefined; aoMudar: () => void }) {
  const { t, i18n } = useTranslation()
  const [confirmando, setConfirmando] = useState(false)
  const [ocupado, setOcupado] = useState(false)

  const desconectar = async () => {
    if (!token) return
    setOcupado(true)
    try {
      await desconectarAssistente(item.connection_uuid, token)
      toast.success(t('assistentes.lista.desconectado'))
      setConfirmando(false)
      aoMudar()
    } catch {
      toast.error(t('assistentes.lista.erro_desconectar'))
    } finally {
      setOcupado(false)
    }
  }

  const rotulos = item.escopos.map((e) => {
    const area = AREAS.find((a) => a.escopo === e)
    return area ? t(area.chave) : e
  })

  return (
    <li className="px-4 py-3.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <p className="min-w-0 break-words text-base font-medium text-[var(--text)]" dir="auto">
          {item.client_name}
        </p>
        <span className="rounded-full border border-[var(--line-strong)] px-2 py-0.5 text-xs font-semibold text-[var(--text-2)]">
          {t(rotuloDoEstado(item.ativa))}
        </span>
      </div>
      <p className="mt-1 text-sm text-[var(--text-2)]">
        {t('assistentes.lista.areas')}: {rotulos.join(' · ')}
      </p>
      <p className="mt-1 text-xs text-[var(--text-3)]">
        {t('assistentes.lista.conectado_em', { data: formatar(item.created_at, i18n.language) })}
        {' · '}
        {item.last_used_at
          ? t('assistentes.lista.ultimo_uso', { data: formatar(item.last_used_at, i18n.language) })
          : t('assistentes.lista.nunca_usou')}
      </p>
      {item.ativa && !confirmando && (
        <div className="mt-3">
          <button type="button" onClick={() => setConfirmando(true)} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
            {t('assistentes.lista.desconectar')}
          </button>
        </div>
      )}
      {item.ativa && confirmando && (
        <div className="mt-3">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={desconectar}
              disabled={ocupado}
              className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm font-semibold disabled:opacity-60`}
            >
              {t('assistentes.lista.confirmar')}
            </button>
            <button type="button" onClick={() => setConfirmando(false)} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
              {t('assistentes.lista.voltar')}
            </button>
          </div>
          <p className="mt-2 text-xs text-[var(--text-3)]">{t('assistentes.lista.confirmar_dica')}</p>
        </div>
      )}
    </li>
  )
}

function EnderecoCopiavel() {
  const { t } = useTranslation()
  const endereco = enderecoMcp(typeof window !== 'undefined' ? window.location.origin : '')

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(endereco)
      toast.success(t('assistentes.lista.copiado'))
    } catch {
      toast.error(t('assistentes.lista.erro_copiar'))
    }
  }

  return (
    <div className="flex w-full max-w-md flex-wrap items-center justify-center gap-2">
      <code className="min-w-0 break-all rounded-lg bg-[var(--surface)] px-3 py-2 text-sm text-[var(--text)]" dir="ltr">
        {endereco}
      </code>
      <button
        type="button"
        onClick={copiar}
        aria-label={`${t('assistentes.lista.copiar')}: ${t('assistentes.lista.endereco')}`}
        className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}
      >
        <Copy size={16} aria-hidden="true" />
        {t('assistentes.lista.copiar')}
      </button>
    </div>
  )
}

function ComoConectar() {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col items-center gap-3 rounded-2xl border border-dashed border-[var(--line-strong)] px-4 py-10 text-center">
      <Robot size={28} aria-hidden="true" className="text-[var(--text-3)]" />
      <p className="text-sm font-medium text-[var(--text)]">{t('assistentes.lista.vazio')}</p>
      <p className="max-w-md text-sm text-[var(--text-2)]">{t('assistentes.lista.como')}</p>
      <EnderecoCopiavel />
    </div>
  )
}

function ConectarOutro() {
  const { t } = useTranslation()
  return (
    <div className="mt-4 flex flex-col items-center gap-3 text-center">
      <p className="text-sm text-[var(--text-2)]">{t('assistentes.lista.outro')}</p>
      <EnderecoCopiavel />
    </div>
  )
}

export default function Conectados() {
  const { t } = useTranslation()
  const { autenticado, orgId, token, status } = useDadosNav()
  const queryClient = useQueryClient()
  const ligado = useAssistentesLigados()

  const lista = useQuery<ConexaoAssistente[]>({
    queryKey: chave(orgId),
    queryFn: () => listarAssistentesConectados(orgId as number, token as string),
    enabled: ligado === true && autenticado && !!orgId && !!token,
  })

  if (ligado === false) {
    return (
      <main className="mx-auto w-full max-w-3xl px-4 py-10">
        <p className="text-[var(--text-2)]">{t('assistentes.indisponivel')}</p>
      </main>
    )
  }
  if (status !== 'loading' && !autenticado) {
    return (
      <main className="mx-auto w-full max-w-3xl px-4 py-10">
        <p className="text-[var(--text-2)]">{t('assistentes.conectar.entrar')}</p>
      </main>
    )
  }

  const itens = lista.data ?? []
  const atualizar = () => queryClient.invalidateQueries({ queryKey: ['assistentes', 'conexoes'] })

  return (
    <main className="mx-auto w-full max-w-3xl px-4 pb-16 pt-6 sm:pt-10">
      <h1 className="text-3xl leading-tight text-[var(--text)]" style={SERIF}>
        {t('assistentes.titulo')}
      </h1>
      <div className="mt-4" aria-live="polite">
        {ligado === undefined || lista.isLoading ? (
          <div className={`${PAINEL} h-32 animate-pulse`} aria-hidden="true" />
        ) : lista.isError ? (
          <p className="text-sm text-[var(--text-2)]">{t('assistentes.lista.erro')}</p>
        ) : itens.length === 0 ? (
          <ComoConectar />
        ) : (
          <>
            <ul className={`${PAINEL} divide-y divide-[var(--line)] overflow-hidden`}>
              {itens.map((c) => (
                <Item key={c.connection_uuid} item={c} token={token} aoMudar={atualizar} />
              ))}
            </ul>
            <ConectarOutro />
          </>
        )}
      </div>
    </main>
  )
}
