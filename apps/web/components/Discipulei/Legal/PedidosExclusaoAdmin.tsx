'use client'

/**
 * Fila de pedidos de exclusão de conta (N60), para admins da organização.
 * "Concluir exclusão" apaga tudo da pessoa e é irreversível: só aparece quando
 * a API diz `can_conclude` e exige digitar o username.
 */

import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { keepPreviousData, useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useOrg } from '@components/Contexts/OrgContext'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@components/ui/dialog'
import {
  concluirExclusao,
  listarPedidosExclusao,
  type PedidoExclusaoAdmin,
  type SituacaoExclusao,
} from '@services/legal/legal'
import { chaveErroLegal } from '@/lib/discipulei/legal'
import { parseApiDate } from '@/lib/datas'

const ABAS: SituacaoExclusao[] = ['pending', 'done', 'canceled']
const POR_PAGINA = 20
const CHAVE = ['legal', 'pedidos-exclusao'] as const

const BOTAO_NEUTRO =
  'px-4 py-2 text-sm font-semibold rounded-lg text-gray-700 bg-black/[0.05] hover:bg-black/[0.08] transition-colors disabled:opacity-50'
const BOTAO_PERIGO =
  'px-4 py-2 text-sm font-semibold rounded-lg text-white bg-red-600 hover:bg-red-700 transition-colors disabled:opacity-40 disabled:cursor-not-allowed'

function nomeDe(p: PedidoExclusaoAdmin): string {
  return p.display_name?.trim() || p.username
}

function Cartao({ pedido, aoConcluir }: { pedido: PedidoExclusaoAdmin; aoConcluir: (p: PedidoExclusaoAdmin) => void }) {
  const { t } = useTranslation()
  const data =
    pedido.status === 'done' && pedido.concluded_at
      ? t('legal.admin.concluido_em', { data: parseApiDate(pedido.concluded_at).format('L') })
      : pedido.status === 'canceled' && pedido.canceled_at
        ? t('legal.admin.cancelado_em', { data: parseApiDate(pedido.canceled_at).format('L') })
        : t('legal.admin.pedido_em', { data: parseApiDate(pedido.requested_at).format('L') })
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-white p-4 ring-1 ring-inset ring-black/10">
      <div className="min-w-0">
        <p className="truncate font-semibold text-gray-900">{nomeDe(pedido)}</p>
        <p className="truncate text-sm text-gray-500">
          @{pedido.username}
          {pedido.email ? ` · ${pedido.email}` : ''}
        </p>
        <p className="mt-1 text-xs text-gray-400">{data}</p>
      </div>
      {pedido.status === 'pending' && pedido.can_conclude && (
        <button type="button" onClick={() => aoConcluir(pedido)} className={BOTAO_PERIGO}>
          {t('legal.admin.concluir')}
        </button>
      )}
    </li>
  )
}

export default function PedidosExclusaoAdmin() {
  const { t } = useTranslation()
  const session = useLHSession() as any
  const org = useOrg() as any
  const token: string | undefined = session?.data?.tokens?.access_token
  const orgId: number | undefined = org?.id
  const queryClient = useQueryClient()

  const [aba, setAba] = useState<SituacaoExclusao>('pending')
  const [pagina, setPagina] = useState(1)
  const [alvo, setAlvo] = useState<PedidoExclusaoAdmin | null>(null)
  const [digitado, setDigitado] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const fila = useQuery<PedidoExclusaoAdmin[]>({
    queryKey: [...CHAVE, orgId ?? 0, aba, pagina],
    queryFn: () => listarPedidosExclusao(orgId as number, aba, pagina, token as string),
    enabled: !!orgId && !!token,
    placeholderData: keepPreviousData,
    retry: false,
  })

  const fechar = () => {
    if (ocupado) return
    setAlvo(null)
    setDigitado('')
    setErro(null)
  }

  const concluir = async () => {
    if (!alvo || !token || ocupado || digitado.trim() !== alvo.username) return
    setOcupado(true)
    setErro(null)
    try {
      await concluirExclusao(alvo.request_uuid, digitado.trim(), token)
      toast.success(t('legal.admin.feito'))
      setAlvo(null)
      setDigitado('')
      await queryClient.invalidateQueries({ queryKey: CHAVE })
    } catch (e: any) {
      const chave = chaveErroLegal(String(e?.detail?.code ?? ''))
      setErro(chave ? t(chave) : t('legal.admin.erro'))
    } finally {
      setOcupado(false)
    }
  }

  const erroFila = fila.error as any
  const semPermissao = erroFila?.status === 403
  const itens = fila.data ?? []
  // A API não devolve o total: página cheia sugere que há outra.
  const temProxima = itens.length >= POR_PAGINA

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-6 sm:px-10">
      {semPermissao ? (
        <p className="text-sm text-gray-500">{t('legal.admin.sem_permissao')}</p>
      ) : (
        <>
          <div className="flex flex-wrap gap-2" role="tablist" aria-label={t('legal.admin.titulo')}>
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
                className={`rounded-full border px-4 py-1.5 text-sm transition-colors ${
                  aba === a ? 'border-black bg-black text-white' : 'border-black/15 text-gray-600 hover:bg-black/5'
                }`}
              >
                {t(`legal.admin.abas.${a}`)}
              </button>
            ))}
          </div>

          <section aria-live="polite" className="mt-4" role="tabpanel">
            {fila.isLoading ? (
              <div className="h-24 animate-pulse rounded-xl bg-black/5" aria-hidden="true" />
            ) : erroFila ? (
              <p className="text-sm text-red-600">{t('legal.admin.erro_carregar')}</p>
            ) : itens.length === 0 ? (
              <p className="rounded-xl border border-dashed border-black/15 px-4 py-10 text-center text-sm text-gray-500">
                {t(`legal.admin.vazio_${aba}`)}
              </p>
            ) : (
              <ul className="flex flex-col gap-3">
                {itens.map((p) => (
                  <Cartao
                    key={p.request_uuid}
                    pedido={p}
                    aoConcluir={(x) => {
                      setErro(null)
                      setDigitado('')
                      setAlvo(x)
                    }}
                  />
                ))}
              </ul>
            )}
          </section>

          {(pagina > 1 || temProxima) && (
            <nav className="mt-6 flex items-center justify-between gap-3" aria-label={t('legal.admin.paginas')}>
              <button
                type="button"
                onClick={() => setPagina((p) => Math.max(1, p - 1))}
                disabled={pagina <= 1}
                className={BOTAO_NEUTRO}
              >
                {t('legal.admin.anterior')}
              </button>
              <span className="text-sm tabular-nums text-gray-500">{pagina}</span>
              <button type="button" onClick={() => setPagina((p) => p + 1)} disabled={!temProxima} className={BOTAO_NEUTRO}>
                {t('legal.admin.proxima')}
              </button>
            </nav>
          )}
        </>
      )}

      <Dialog open={!!alvo} onOpenChange={(o) => !o && fechar()}>
        <DialogContent className="max-w-md p-6">
          <DialogHeader>
            <DialogTitle>{t('legal.admin.dialogo_titulo', { nome: alvo ? nomeDe(alvo) : '' })}</DialogTitle>
            <DialogDescription className="mt-3">{t('legal.admin.aviso')}</DialogDescription>
          </DialogHeader>
          <div className="mt-4">
            <label className="mb-1.5 block text-xs font-medium text-black/50" htmlFor="confirma-exclusao">
              {t('legal.admin.digite', { username: alvo?.username ?? '' })}
            </label>
            <input
              id="confirma-exclusao"
              type="text"
              value={digitado}
              onChange={(e) => setDigitado(e.target.value)}
              placeholder={alvo?.username}
              autoComplete="off"
              className="w-full rounded-xl border border-black/10 bg-white px-3 py-2 text-sm focus:border-red-400 focus:outline-none focus:ring-2 focus:ring-red-500/30"
            />
            {erro && (
              <p role="alert" className="mt-2 text-xs text-red-600">
                {erro}
              </p>
            )}
          </div>
          <DialogFooter className="mt-5 gap-2">
            <button type="button" onClick={fechar} disabled={ocupado} className={BOTAO_NEUTRO}>
              {t('legal.admin.cancelar')}
            </button>
            <button
              type="button"
              onClick={concluir}
              disabled={ocupado || !alvo || digitado.trim() !== alvo.username}
              className={BOTAO_PERIGO}
            >
              {ocupado ? t('legal.admin.concluindo') : t('legal.admin.confirmar')}
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
