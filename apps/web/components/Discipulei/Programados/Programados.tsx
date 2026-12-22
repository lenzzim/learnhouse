'use client'

/**
 * Meus posts programados (N58). Lista privada: só a própria pessoa vê.
 * Editar e cancelar só enquanto o status é "pendente".
 */

import React, { useState } from 'react'
import Link from 'next/link'
import { useSearchParams } from 'next/navigation'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { ClockCountdown, Megaphone, PencilSimple, Prohibit } from '@phosphor-icons/react'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO, FOCO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { getUriWithOrg } from '@services/config/config'
import {
  cancelarProgramado,
  editarProgramado,
  listarMeusProgramados,
  type Programado,
  type ProgramadoUpdate,
} from '@services/communities/programados'
import { chaveDoStatus, dataEHoraLocal, validarHorario } from '@/lib/discipulei/programados'
import { PAINEL } from '@components/Discipulei/Social/comum'
import { DiscussionEditor } from '@components/Objects/Communities/DiscussionEditor'

/** Conteúdo salvo (Tiptap JSON serializado) → documento para o editor; texto solto passa direto. */
function lerConteudo(content: string | null | undefined): any {
  if (!content) return null
  try {
    const parsed = JSON.parse(content)
    return parsed && typeof parsed === 'object' && parsed.type === 'doc' ? parsed : content
  } catch {
    return content
  }
}

/** Lista só dos pendentes; a dos encerrados também usa o prefixo, então invalidar ['programados'] atualiza as duas. */
export const CHAVE_PROGRAMADOS = (orgId: number | undefined) => ['programados', orgId ?? 0] as const
const CHAVE_TODOS = (orgId: number | undefined) => ['programados', orgId ?? 0, 'todos'] as const

const CAMPO =
  'w-full rounded-lg border border-[var(--line-strong)] bg-[var(--page)] px-3 py-2.5 text-sm text-[var(--text)] ' + FOCO

function FormularioEdicao({
  item,
  token,
  aoFechar,
  aoSalvar,
}: {
  item: Programado
  token: string | undefined
  aoFechar: () => void
  aoSalvar: () => void
}) {
  const { t } = useTranslation()
  const ehNota = item.source === 'nota'
  const [titulo, setTitulo] = useState(item.title)
  // O editor nasce com o texto atual e só vai no corpo se a pessoa mexer nele.
  const [conteudo, setConteudo] = useState<any>(() => lerConteudo(item.content))
  const [mexeuNoTexto, setMexeuNoTexto] = useState(false)
  const [quando, setQuando] = useState(item.publish_at_local)
  const [ocupado, setOcupado] = useState(false)
  const erro = quando ? validarHorario(quando, new Date()) : 'invalido'
  const idBase = `prog-${item.scheduled_uuid}`

  const salvar = async (e: React.FormEvent) => {
    e.preventDefault()
    if (erro || !token) return
    const corpo: ProgramadoUpdate = {}
    if (!ehNota && titulo.trim() && titulo.trim() !== item.title) corpo.title = titulo.trim()
    if (!ehNota && mexeuNoTexto) corpo.content = conteudo ? JSON.stringify(conteudo) : ''

    if (quando !== item.publish_at_local) corpo.publish_at_local = quando
    if (Object.keys(corpo).length === 0) {
      aoFechar()
      return
    }
    setOcupado(true)
    try {
      await editarProgramado(item.scheduled_uuid, corpo, token)
      toast.success(t('programados.lista.salvo'))
      aoSalvar()
    } catch (err: any) {
      // A API explica o motivo (ex.: link bloqueado no espaço); sem ele, o texto genérico.
      toast.error(err?.message && err.status ? err.message : t('programados.lista.erro_editar'))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <form onSubmit={salvar} className="mt-3 flex flex-col gap-3 border-t border-[var(--line)] pt-3">
      {!ehNota && (
        <>
          <div>
            <label htmlFor={`${idBase}-titulo`} className="mb-1 block text-sm font-medium text-[var(--text)]">
              {t('programados.lista.campo_titulo')}
            </label>
            <input id={`${idBase}-titulo`} value={titulo} onChange={(e) => setTitulo(e.target.value)} className={CAMPO} dir="auto" />
          </div>
          <div>
            <span className="mb-1 block text-sm font-medium text-[var(--text)]">
              {t('programados.lista.campo_texto')}
            </span>
            <DiscussionEditor
              content={conteudo}
              onChange={(novo) => {
                setConteudo(novo)
                setMexeuNoTexto(true)
              }}
              placeholder={t('communities.create_discussion.details_placeholder')}
              minHeight="140px"
              mencoes={{ communityUuid: item.community_uuid }}
            />
            <p className="mt-1 text-xs text-[var(--text-3)]">{t('programados.lista.dica_texto')}</p>
          </div>
        </>
      )}
      <div>
        <label htmlFor={`${idBase}-quando`} className="mb-1 block text-sm font-medium text-[var(--text)]">
          {t('programados.campo')}
        </label>
        <input
          id={`${idBase}-quando`}
          type="datetime-local"
          value={quando}
          onChange={(e) => setQuando(e.target.value)}
          aria-invalid={!!erro}
          className={`${CAMPO} sm:w-auto`}
        />
        <p className="mt-1 text-xs text-[var(--text-3)]">{t('programados.dica')}</p>
        {erro && <p className="mt-1 text-sm text-[var(--text)]" role="alert">{t(`programados.erro.${erro}`)}</p>}
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={ocupado || !!erro} className={`${BOTAO_PRIMARIO} min-h-11 px-5 text-sm disabled:opacity-60`}>
          {t('programados.lista.salvar')}
        </button>
        <button type="button" onClick={aoFechar} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
          {t('programados.lista.voltar')}
        </button>
      </div>
    </form>
  )
}

function ItemProgramado({ item, token, aoMudar }: { item: Programado; token: string | undefined; aoMudar: () => void }) {
  const { t } = useTranslation()
  const [modo, setModo] = useState<'ver' | 'editar' | 'cancelar'>('ver')
  const [ocupado, setOcupado] = useState(false)
  const { data, hora } = dataEHoraLocal(item.publish_at_local)
  const pendente = item.status === 'pendente'

  const cancelar = async () => {
    if (!token) return
    setOcupado(true)
    try {
      await cancelarProgramado(item.scheduled_uuid, token)
      toast.success(t('programados.lista.cancelado'))
      setModo('ver')
      aoMudar()
    } catch {
      toast.error(t('programados.lista.erro_cancelar'))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <li className="px-4 py-3.5">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-[var(--text-3)]">
        {item.is_aviso && (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--line-strong)] px-2 py-0.5 font-semibold text-[var(--text)]">
            <Megaphone size={12} weight="fill" aria-hidden="true" />
            {t('programados.lista.aviso')}
          </span>
        )}
        <span>{item.community_name}</span>
        <span aria-hidden="true">·</span>
        <span>{t('programados.lista.quando', { data, hora })}</span>
        <span aria-hidden="true">·</span>
        <span className="font-semibold text-[var(--text-2)]">{t(chaveDoStatus(item.status))}</span>
      </div>
      <p className="mt-1 text-base font-medium leading-snug text-[var(--text)]" dir="auto">
        {item.title || t('programados.lista.sem_titulo')}
      </p>
      {item.status === 'falhou' && item.failure_reason && (
        <p className="mt-1 text-sm text-[var(--text-2)]">{t('programados.lista.motivo', { motivo: item.failure_reason })}</p>
      )}
      {pendente && modo === 'ver' && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" onClick={() => setModo('editar')} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
            <PencilSimple size={16} aria-hidden="true" />
            {t('programados.lista.editar')}
          </button>
          <button type="button" onClick={() => setModo('cancelar')} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
            <Prohibit size={16} aria-hidden="true" />
            {t('programados.lista.cancelar')}
          </button>
        </div>
      )}
      {pendente && modo === 'cancelar' && (
        <div className="mt-3">
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={cancelar}
              disabled={ocupado}
              className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm font-semibold disabled:opacity-60`}
            >
              {t('programados.lista.confirmar_cancelar')}
            </button>
            <button type="button" onClick={() => setModo('ver')} className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}>
              {t('programados.lista.voltar')}
            </button>
          </div>
          <p className="mt-2 text-xs text-[var(--text-3)]">{t('programados.lista.confirmar_dica')}</p>
        </div>
      )}
      {pendente && modo === 'editar' && (
        <FormularioEdicao
          item={item}
          token={token}
          aoFechar={() => setModo('ver')}
          aoSalvar={() => {
            setModo('ver')
            aoMudar()
          }}
        />
      )}
    </li>
  )
}

export default function PaginaProgramados({ orgslug }: { orgslug: string }) {
  const { t } = useTranslation()
  const { autenticado, orgId, token, status } = useDadosNav()
  const queryClient = useQueryClient()
  const espaco = useSearchParams().get('espaco')
  const [encerrados, setEncerrados] = useState(false)

  const lista = useQuery<Programado[]>({
    queryKey: encerrados ? CHAVE_TODOS(orgId) : CHAVE_PROGRAMADOS(orgId),
    queryFn: () => listarMeusProgramados(orgId as number, token as string, encerrados),
    enabled: autenticado && !!orgId && !!token,
  })

  if (status !== 'loading' && !autenticado) {
    return (
      <main className="mx-auto w-full max-w-3xl px-4 py-10">
        <p className="text-[var(--text-2)]">{t('social.pessoas.so_membros')}</p>
      </main>
    )
  }

  const todos = lista.data ?? []
  const itens = espaco ? todos.filter((p) => p.community_uuid === espaco) : todos
  const nomeEspaco = espaco ? todos.find((p) => p.community_uuid === espaco)?.community_name ?? '' : ''
  const atualizar = () => queryClient.invalidateQueries({ queryKey: ['programados'] })

  return (
    <main className="mx-auto w-full max-w-3xl px-4 pb-16 pt-6 sm:pt-10">
      <h1 className="text-3xl leading-tight text-[var(--text)]" style={SERIF}>
        {t('programados.lista.titulo')}
      </h1>
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2">
        <label className="flex min-h-11 items-center gap-2 text-sm text-[var(--text)]">
          <input type="checkbox" checked={encerrados} onChange={(e) => setEncerrados(e.target.checked)} className="h-4 w-4" />
          {t('programados.lista.mostrar_encerrados')}
        </label>
        {espaco && (
          <span className="flex flex-wrap items-center gap-2 text-sm text-[var(--text-2)]">
            {t('programados.lista.filtro_espaco', { espaco: nomeEspaco || '…' })}
            <Link href={getUriWithOrg(orgslug, '/programados')} className={`underline ${FOCO}`}>
              {t('programados.lista.limpar_filtro')}
            </Link>
          </span>
        )}
      </div>
      <div className="mt-4" aria-live="polite">
        {lista.isLoading ? (
          <div className={`${PAINEL} h-32 animate-pulse`} aria-hidden="true" />
        ) : lista.isError ? (
          <p className="text-sm text-[var(--text-2)]">{t('programados.lista.erro')}</p>
        ) : itens.length === 0 ? (
          <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-[var(--line-strong)] px-4 py-10 text-center">
            <ClockCountdown size={28} aria-hidden="true" className="text-[var(--text-3)]" />
            <p className="text-sm text-[var(--text-2)]">{t('programados.lista.vazio')}</p>
          </div>
        ) : (
          <ul className={`${PAINEL} divide-y divide-[var(--line)] overflow-hidden`}>
            {itens.map((p) => (
              <ItemProgramado key={p.scheduled_uuid} item={p} token={token} aoMudar={atualizar} />
            ))}
          </ul>
        )}
      </div>
    </main>
  )
}
