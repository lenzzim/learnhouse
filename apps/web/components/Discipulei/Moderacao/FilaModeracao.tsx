'use client'

/**
 * Fila de moderação (admins e o grupo de moderadores escolhido no painel).
 * Denúncias abertas agrupadas por item, com contagem e motivos; conteúdo
 * retido pelo filtro de termos. "Ocultar conteúdo" é reversível e nada é
 * apagado. Quem denunciou nunca aparece aqui: o servidor nem manda.
 *
 * N53: casos graves vêm primeiro (o servidor ordena) com o prazo da meta de
 * análise (24 h graves, 72 h demais); "Sobre a pessoa" dá aviso ou remove da
 * comunidade (A6, mínimo); casos graves mostram que a evidência foi guardada.
 */

import React, { useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { Archive, ArrowSquareOut, Clock, Funnel, ShieldCheck, UserMinus, Warning, WarningOctagon } from '@phosphor-icons/react'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO, FOCO, SERIF, caminhoDiscussao } from '@components/Discipulei/Navegacao/estilos'
import { getUriWithOrg } from '@services/config/config'
import { nomeDaPessoa } from '@services/communities/social'
import {
  MOTIVOS_DENUNCIA,
  agirNoCaso,
  agirSobrePessoa,
  listarFila,
  type AcaoModeracao,
  type AcaoPessoa,
  type CasoModeracao,
  type ListaCasos,
  type SituacaoCaso,
} from '@services/communities/moderacao'
import { parseApiDate } from '@/lib/datas'
import { PAINEL, rotaPessoa } from '@components/Discipulei/Social/comum'
import { SeloModeracao } from './AvisoModeracao'
import { CHAVE_PENDENTES } from './useModeracaoNav'

const ABAS: SituacaoCaso[] = ['open', 'hidden', 'dismissed']
const POR_PAGINA = 20

export const CHAVE_FILA = ['moderacao', 'fila'] as const

function linkDoCaso(c: CasoModeracao, orgslug: string): string | null {
  if (c.target_type === 'profile') {
    return c.author && !c.content_state ? rotaPessoa(c.author.user_uuid) : null
  }
  if (!c.community_uuid || !c.discussion_uuid) return null
  return getUriWithOrg(orgslug, caminhoDiscussao(c.community_uuid, c.discussion_uuid))
}

function CartaoCaso({
  caso,
  orgslug,
  ocupado,
  aoAgir,
  aoAgirPessoa,
}: {
  caso: CasoModeracao
  orgslug: string
  ocupado: boolean
  aoAgir: (acao: AcaoModeracao) => void
  aoAgirPessoa: (acao: AcaoPessoa) => void
}) {
  const { t } = useTranslation()
  const [confirmarRemocao, setConfirmarRemocao] = useState(false)
  const prazo = caso.status === 'open' && caso.due_at ? parseApiDate(caso.due_at) : null
  const link = linkDoCaso(caso, orgslug)
  const motivos = MOTIVOS_DENUNCIA.filter((m) => (caso.reasons?.[m] ?? 0) > 0)
  const soFiltro = caso.flagged_by_filter && caso.pending_reports === 0
  const quando = parseApiDate(caso.update_date || caso.creation_date)

  const botao = (acao: AcaoModeracao, rotulo: string, primario = false) => (
    <button
      key={acao + rotulo}
      type="button"
      disabled={ocupado}
      onClick={() => aoAgir(acao)}
      className={`${primario ? BOTAO_PRIMARIO : BOTAO_SECUNDARIO} min-h-11 px-4 text-sm disabled:opacity-60`}
    >
      {rotulo}
    </button>
  )

  let acoes: React.ReactNode[] = []
  if (caso.status === 'open') {
    acoes = soFiltro
      ? [botao('restore', t('moderacao.fila.aprovar'), true), botao('hide', t('moderacao.fila.ocultar'))]
      : [botao('hide', t('moderacao.fila.ocultar'), true), botao('dismiss', t('moderacao.fila.descartar'))]
  } else if (caso.status === 'hidden') {
    acoes = [botao('restore', t('moderacao.fila.reexibir'))]
  } else {
    acoes = [botao('hide', t('moderacao.fila.ocultar'))]
  }

  return (
    <li className={`${PAINEL} p-4 sm:p-5`}>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="rounded-full bg-[var(--text)] px-2 py-0.5 font-semibold text-[var(--page)]">
          {t(`moderacao.fila.tipo.${caso.target_type}`)}
        </span>
        {caso.severe && (
          <span className="inline-flex items-center gap-1 rounded-full border-2 border-[var(--text)] px-2 py-0.5 font-bold text-[var(--text)]">
            <WarningOctagon size={12} weight="fill" aria-hidden="true" />
            {t('moderacao.fila.grave')}
          </span>
        )}
        {prazo && (
          <span
            className={`inline-flex items-center gap-1 ${caso.overdue ? 'font-semibold text-[var(--text)]' : 'text-[var(--text-2)]'}`}
            title={prazo.format('LLL')}
          >
            <Clock size={12} weight={caso.overdue ? 'fill' : 'regular'} aria-hidden="true" />
            {caso.overdue
              ? t('moderacao.fila.prazo_vencido', { quando: prazo.fromNow() })
              : t('moderacao.fila.prazo', { quando: prazo.format('LLL') })}
          </span>
        )}
        {caso.evidence_retained && (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--line-strong)] px-2 py-0.5 text-[var(--text-2)]">
            <Archive size={12} aria-hidden="true" />
            {t('moderacao.fila.evidencia')}
          </span>
        )}
        {caso.pending_reports > 0 && (
          <span className="font-medium text-[var(--text)]">
            {t('moderacao.fila.denuncias', { count: caso.pending_reports })}
          </span>
        )}
        {caso.flagged_by_filter && (
          <span className="inline-flex items-center gap-1 rounded-full border border-[var(--line-strong)] px-2 py-0.5 text-[var(--text-2)]">
            <Funnel size={12} aria-hidden="true" />
            {t('moderacao.fila.filtro', { termo: caso.filter_term })}
          </span>
        )}
        {caso.auto_hidden && caso.content_state === 'auto_hidden' && (
          <span className="rounded-full border border-[var(--line-strong)] px-2 py-0.5 text-[var(--text-2)]">
            {t('moderacao.fila.auto_oculto')}
          </span>
        )}
        {caso.content_state && caso.content_state !== 'auto_hidden' && <SeloModeracao estado={caso.content_state} />}
        <span className="ms-auto text-[var(--text-3)]" title={quando.format('LLL')}>
          {quando.fromNow()}
        </span>
      </div>

      {caso.title && (
        <h3 className="mt-3 text-base font-semibold leading-snug text-[var(--text)]" dir="auto">
          {caso.title}
        </h3>
      )}
      {caso.excerpt && (
        <p className="mt-1 whitespace-pre-wrap break-words text-sm leading-relaxed text-[var(--text-2)]" dir="auto">
          {caso.excerpt}
        </p>
      )}

      <p className="mt-2 flex flex-wrap gap-x-1.5 text-sm text-[var(--text-2)]">
        {caso.author && <span>{t('moderacao.fila.autor', { nome: nomeDaPessoa(caso.author) })}</span>}
        {caso.author && caso.community_name && <span aria-hidden="true">·</span>}
        {caso.community_name && <span>{t('moderacao.fila.espaco', { espaco: caso.community_name })}</span>}
      </p>

      {motivos.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-1.5" aria-label={t('moderacao.fila.motivos')}>
          {motivos.map((m) => (
            <li key={m} className="rounded-full border border-[var(--line)] bg-[var(--surface)] px-2.5 py-1 text-xs text-[var(--text)]">
              {t(`moderacao.denuncia.motivos.${m}`)} <span className="tabular-nums text-[var(--text-2)]">· {caso.reasons[m]}</span>
            </li>
          ))}
        </ul>
      )}

      {caso.details?.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className={`inline-flex min-h-11 cursor-pointer items-center text-[var(--text)] underline underline-offset-4 ${FOCO}`}>
            {t('moderacao.fila.detalhes', { count: caso.details.length })}
          </summary>
          <ul className="mt-1 flex flex-col gap-2">
            {caso.details.map((d, i) => (
              <li key={i} className="border-s-2 border-[var(--line-strong)] ps-3 text-[var(--text-2)]" dir="auto">
                {d}
              </li>
            ))}
          </ul>
        </details>
      )}

      {caso.decided_at && caso.decision && (
        <p className="mt-3 text-xs text-[var(--text-3)]">
          {t('moderacao.fila.decidido', {
            acao: t(`moderacao.fila.acoes.${caso.decision}`),
            nome: caso.decided_by ? nomeDaPessoa(caso.decided_by) : t('moderacao.fila.sistema'),
            quando: parseApiDate(caso.decided_at).format('LLL'),
          })}
        </p>
      )}

      {caso.author && (
        <details className="mt-3 text-sm">
          <summary className={`inline-flex min-h-11 cursor-pointer items-center text-[var(--text)] underline underline-offset-4 ${FOCO}`}>
            {t('moderacao.fila.pessoa.titulo', { nome: nomeDaPessoa(caso.author) })}
          </summary>
          <p className="mt-1 text-xs leading-snug text-[var(--text-3)]">{t('moderacao.fila.pessoa.ajuda')}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={ocupado}
              onClick={() => aoAgirPessoa('warn')}
              className={`${BOTAO_SECUNDARIO} inline-flex min-h-11 items-center gap-1.5 px-4 text-sm disabled:opacity-60`}
            >
              <Warning size={16} aria-hidden="true" />
              {t('moderacao.fila.pessoa.avisar')}
            </button>
            {confirmarRemocao ? (
              <>
                <p role="alert" className="basis-full text-sm leading-snug text-[var(--text)]">
                  {t('moderacao.fila.pessoa.confirmar_remocao', { nome: nomeDaPessoa(caso.author) })}
                </p>
                <button
                  type="button"
                  disabled={ocupado}
                  onClick={() => {
                    setConfirmarRemocao(false)
                    aoAgirPessoa('remove')
                  }}
                  className={`${BOTAO_PRIMARIO} min-h-11 px-4 text-sm disabled:opacity-60`}
                >
                  {t('moderacao.fila.pessoa.remover_sim')}
                </button>
                <button
                  type="button"
                  onClick={() => setConfirmarRemocao(false)}
                  className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm`}
                >
                  {t('moderacao.fila.pessoa.cancelar')}
                </button>
              </>
            ) : (
              <button
                type="button"
                disabled={ocupado}
                onClick={() => setConfirmarRemocao(true)}
                className={`${BOTAO_SECUNDARIO} inline-flex min-h-11 items-center gap-1.5 px-4 text-sm disabled:opacity-60`}
              >
                <UserMinus size={16} aria-hidden="true" />
                {t('moderacao.fila.pessoa.remover')}
              </button>
            )}
          </div>
        </details>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        {acoes}
        {link && (
          <Link
            href={link}
            className={`ms-auto inline-flex min-h-11 items-center gap-1.5 px-1 text-sm text-[var(--text)] underline underline-offset-4 ${FOCO}`}
          >
            {t('moderacao.fila.abrir')}
            <ArrowSquareOut size={14} aria-hidden="true" className="rtl:-scale-x-100" />
          </Link>
        )}
      </div>
    </li>
  )
}

export default function FilaModeracao({ orgslug }: { orgslug: string }) {
  const { t } = useTranslation()
  const { autenticado, orgId, token, status } = useDadosNav()
  const queryClient = useQueryClient()
  const [aba, setAba] = useState<SituacaoCaso>('open')
  const [pagina, setPagina] = useState(1)
  const [ocupado, setOcupado] = useState<string | null>(null)

  const fila = useQuery<ListaCasos>({
    queryKey: [...CHAVE_FILA, orgId ?? 0, aba, pagina],
    queryFn: () => listarFila(orgId as number, aba, pagina, token),
    enabled: autenticado && !!orgId && !!token,
    placeholderData: keepPreviousData,
    retry: false,
  })

  const agir = async (caso: CasoModeracao, acao: AcaoModeracao) => {
    if (!orgId) return
    setOcupado(caso.case_uuid)
    try {
      await agirNoCaso(orgId, caso.case_uuid, acao, token)
      toast.success(t(`moderacao.fila.feito_${acao}`))
      queryClient.invalidateQueries({ queryKey: CHAVE_FILA })
      queryClient.invalidateQueries({ queryKey: CHAVE_PENDENTES(orgId) })
    } catch {
      toast.error(t('moderacao.fila.erro'))
    } finally {
      setOcupado(null)
    }
  }

  const agirPessoa = async (caso: CasoModeracao, acao: AcaoPessoa) => {
    if (!orgId) return
    setOcupado(caso.case_uuid)
    try {
      await agirSobrePessoa(orgId, caso.case_uuid, acao, token)
      toast.success(t(`moderacao.fila.pessoa.feito_${acao}`))
      queryClient.invalidateQueries({ queryKey: CHAVE_FILA })
    } catch (err: any) {
      if (err?.status === 403 || err?.status === 422) toast.error(t('moderacao.fila.pessoa.sem_permissao'))
      else if (err?.status === 404) toast.error(t('moderacao.fila.pessoa.nao_membro'))
      else toast.error(t('moderacao.fila.erro'))
    } finally {
      setOcupado(null)
    }
  }

  if (status !== 'loading' && !autenticado) {
    return (
      <main className="mx-auto w-full max-w-3xl px-4 py-10">
        <p className="text-[var(--text-2)]">{t('moderacao.fila.sem_permissao')}</p>
      </main>
    )
  }

  const erro = fila.error as any
  const semPermissao = erro?.status === 403
  const dados = fila.data
  const totalPaginas = Math.max(1, Math.ceil((dados?.total ?? 0) / POR_PAGINA))

  return (
    <main className="mx-auto w-full max-w-3xl px-4 pb-16 pt-6 sm:pt-10">
      <h1 className="flex items-center gap-2 text-3xl leading-tight text-[var(--text)]" style={SERIF}>
        <ShieldCheck size={26} aria-hidden="true" />
        {t('moderacao.fila.titulo')}
      </h1>
      <p className="mt-1 text-sm text-[var(--text-2)]">{t('moderacao.fila.descricao')}</p>

      {semPermissao ? (
        <p className="mt-8 text-[var(--text-2)]">{t('moderacao.fila.sem_permissao')}</p>
      ) : (
        <>
          <div className="mt-6 flex flex-wrap gap-2" role="tablist" aria-label={t('moderacao.fila.titulo')}>
            {ABAS.map((a) => (
              <button
                key={a}
                type="button"
                role="tab"
                aria-selected={aba === a}
                onClick={() => {
                  setAba(a)
                  setPagina(1)
                }}
                className={`min-h-11 rounded-full border px-4 text-sm transition-colors ${FOCO} ${
                  aba === a
                    ? 'border-[var(--text)] bg-[var(--text)] text-[var(--page)]'
                    : 'border-[var(--line)] text-[var(--text-2)] hover:bg-[var(--surface)]'
                }`}
              >
                {t(`moderacao.fila.abas.${a}`)}
                {a === 'open' && (dados?.open_count ?? 0) > 0 && (
                  <span className="ms-1.5 tabular-nums">({dados!.open_count})</span>
                )}
              </button>
            ))}
          </div>

          <section aria-live="polite" className="mt-4" role="tabpanel">
            {fila.isLoading ? (
              <div className={`${PAINEL} h-40 animate-pulse`} aria-hidden="true" />
            ) : erro ? (
              <p className="text-sm text-[var(--text-2)]">{t('moderacao.fila.erro_carregar')}</p>
            ) : (dados?.cases.length ?? 0) === 0 ? (
              <p className="rounded-2xl border border-dashed border-[var(--line-strong)] px-4 py-10 text-center text-sm text-[var(--text-2)]">
                {t(`moderacao.fila.vazio_${aba}`)}
              </p>
            ) : (
              <ul className="flex flex-col gap-3">
                {dados!.cases.map((c) => (
                  <CartaoCaso
                    key={c.case_uuid}
                    caso={c}
                    orgslug={orgslug}
                    ocupado={ocupado === c.case_uuid}
                    aoAgir={(acao) => agir(c, acao)}
                    aoAgirPessoa={(acao) => agirPessoa(c, acao)}
                  />
                ))}
              </ul>
            )}
          </section>

          {totalPaginas > 1 && (
            <nav className="mt-6 flex items-center justify-between gap-3" aria-label={t('moderacao.fila.paginas')}>
              <button
                type="button"
                onClick={() => setPagina((p) => Math.max(1, p - 1))}
                disabled={pagina <= 1}
                className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm disabled:opacity-50`}
              >
                {t('moderacao.fila.anterior')}
              </button>
              <span className="text-sm tabular-nums text-[var(--text-2)]">
                {pagina} / {totalPaginas}
              </span>
              <button
                type="button"
                onClick={() => setPagina((p) => Math.min(totalPaginas, p + 1))}
                disabled={pagina >= totalPaginas}
                className={`${BOTAO_SECUNDARIO} min-h-11 px-4 text-sm disabled:opacity-50`}
              >
                {t('moderacao.fila.proxima')}
              </button>
            </nav>
          )}
        </>
      )}
    </main>
  )
}
