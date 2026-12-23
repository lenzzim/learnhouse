'use client'

/**
 * Pedido de exclusão da própria conta (N60). Autossuficiente: pega o token da
 * sessão e mostra o estado do pedido. A exclusão em si é decidida por um
 * administrador; aqui a pessoa só pede ou cancela.
 */

import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@components/ui/dialog'
import { cancelarPedidoExclusao, obterPedidoExclusao, pedirExclusao, type PedidoExclusao as Pedido } from '@services/legal/legal'
import { chaveErroLegal } from '@/lib/discipulei/legal'
import { parseApiDate } from '@/lib/datas'

const CHAVE = ['legal', 'pedido-exclusao'] as const

const BOTAO_PERIGO =
  'px-4 py-2 text-sm font-semibold rounded-lg text-white bg-red-600 hover:bg-red-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed'
const BOTAO_NEUTRO =
  'px-4 py-2 text-sm font-semibold rounded-lg text-gray-700 bg-black/[0.05] hover:bg-black/[0.08] transition-colors disabled:opacity-50'

export default function PedidoExclusao({
  aoMudar,
}: {
  /** Chamado depois de pedir ou cancelar com sucesso. */
  aoMudar?: (pedido: Pedido) => void
}) {
  const { t } = useTranslation()
  const session = useLHSession() as any
  const token: string | undefined = session?.data?.tokens?.access_token
  const queryClient = useQueryClient()
  const [aberto, setAberto] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const consulta = useQuery<Pedido | null>({
    queryKey: CHAVE,
    queryFn: () => obterPedidoExclusao(token as string),
    enabled: !!token,
    retry: false,
  })

  const mensagemDoErro = (e: any) => {
    const chave = chaveErroLegal(String(e?.detail?.code ?? ''))
    return chave ? t(chave) : t('legal.exclusao.erro')
  }

  const agir = async (acao: 'pedir' | 'cancelar') => {
    if (!token || ocupado) return
    setOcupado(true)
    setErro(null)
    try {
      const pedido = acao === 'pedir' ? await pedirExclusao(token) : await cancelarPedidoExclusao(token)
      toast.success(t(acao === 'pedir' ? 'legal.exclusao.pedido_enviado' : 'legal.exclusao.pedido_cancelado'))
      setAberto(false)
      await queryClient.invalidateQueries({ queryKey: CHAVE })
      aoMudar?.(pedido)
    } catch (e: any) {
      const msg = mensagemDoErro(e)
      if (acao === 'pedir') setErro(msg)
      else toast.error(msg)
    } finally {
      setOcupado(false)
    }
  }

  if (!token || consulta.isLoading) {
    return <p className="text-sm text-gray-500">{t('legal.exclusao.carregando')}</p>
  }
  if (consulta.error) {
    return <p className="text-sm text-red-600">{mensagemDoErro(consulta.error)}</p>
  }

  const pedido = consulta.data
  if (pedido && pedido.status === 'pending') {
    return (
      <div className="flex flex-col items-start gap-3">
        <p className="text-sm text-gray-700">
          {t('legal.exclusao.enviado_em', { data: parseApiDate(pedido.requested_at).format('L') })}
        </p>
        <button type="button" onClick={() => agir('cancelar')} disabled={ocupado} className={BOTAO_NEUTRO}>
          {t('legal.exclusao.cancelar')}
        </button>
      </div>
    )
  }

  return (
    <div className="flex flex-col items-start gap-3">
      <p className="max-w-xl text-sm text-gray-600">{t('legal.exclusao.texto')}</p>
      <button
        type="button"
        onClick={() => {
          setErro(null)
          setAberto(true)
        }}
        className={BOTAO_PERIGO}
      >
        {t('legal.exclusao.pedir')}
      </button>

      <Dialog open={aberto} onOpenChange={(o) => !ocupado && setAberto(o)}>
        <DialogContent className="max-w-md p-6">
          <DialogHeader>
            <DialogTitle>{t('legal.exclusao.dialogo_titulo')}</DialogTitle>
            <DialogDescription className="mt-3">{t('legal.exclusao.texto')}</DialogDescription>
          </DialogHeader>
          {erro && (
            <p role="alert" className="mt-3 text-sm text-red-600">
              {erro}
            </p>
          )}
          <DialogFooter className="mt-5 gap-2">
            <button type="button" onClick={() => setAberto(false)} disabled={ocupado} className={BOTAO_NEUTRO}>
              {t('legal.exclusao.voltar')}
            </button>
            <button type="button" onClick={() => agir('pedir')} disabled={ocupado} className={BOTAO_PERIGO}>
              {ocupado ? t('legal.exclusao.enviando') : t('legal.exclusao.confirmar')}
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  )
}
