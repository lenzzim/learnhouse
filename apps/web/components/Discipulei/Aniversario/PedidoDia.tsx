'use client'

/**
 * Cartão "pedido do dia" em Hoje: quem tem mês de nascimento mas não o dia
 * pode informá-lo, ou dispensar de vez neste aparelho. Nunca bloqueia a tela.
 * O status não traz o mês, só quantos dias ele tem: a grade para aí.
 */

import React, { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQueryClient } from '@tanstack/react-query'
import Seletor, { type OpcaoSeletor } from '@components/Discipulei/Seletor/Seletor'
import { CHAVE_SITUACAO_LEGAL } from '@components/Discipulei/Legal/PortaoLegal'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { salvarDiaNascimento } from '@services/legal/legal'
import { diasDoPedido, mostrarPedidoDia } from '@/lib/discipulei/legal'
import { cn } from '@/lib/utils'
import { useSituacaoLegal } from './useSituacaoLegal'

const CHAVE_FECHADO = 'discipulei:pedido-dia-fechado'

export function PedidoDia() {
  const { t } = useTranslation()
  const { situacao, token } = useSituacaoLegal()
  const queryClient = useQueryClient()
  // Começa fechado até ler o aparelho, para o cartão não piscar.
  const [fechado, setFechado] = useState(true)
  const [dia, setDia] = useState<string | null>(null)
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  useEffect(() => {
    try {
      setFechado(window.localStorage.getItem(CHAVE_FECHADO) === '1')
    } catch {
      setFechado(false)
    }
  }, [])

  if (!mostrarPedidoDia(situacao, fechado)) return null

  const dias: OpcaoSeletor[] = diasDoPedido(situacao?.birth_month_days).map((d) => ({ valor: String(d), rotulo: String(d) }))

  const dispensar = () => {
    try {
      window.localStorage.setItem(CHAVE_FECHADO, '1')
    } catch {
      // sem armazenamento: some só até recarregar
    }
    setFechado(true)
  }

  const salvar = async () => {
    if (!token || !dia || salvando) return
    setSalvando(true)
    setErro(null)
    try {
      // A resposta já é a situação nova: o cartão some (e o de parabéns pode aparecer).
      queryClient.setQueryData(CHAVE_SITUACAO_LEGAL, await salvarDiaNascimento(Number(dia), token))
    } catch (e: any) {
      setErro(e?.status === 422 ? 'aniversario.data_invalida' : 'aniversario.erro')
    } finally {
      setSalvando(false)
    }
  }

  return (
    <section
      aria-labelledby="hoje-pedido-dia"
      className="mb-6 rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5"
    >
      <h2 id="hoje-pedido-dia" className="text-xl leading-tight text-[var(--text)]" style={SERIF}>
        {t('aniversario.pedido_titulo')}
      </h2>
      <p className="mt-1 text-sm text-[var(--text-2)]">{t('aniversario.pedido_texto')}</p>
      <div className="mt-4 flex flex-wrap items-center gap-2">
        <Seletor
          rotulo={t('legal.campos.dia')}
          marcador={t('legal.campos.dia')}
          disposicao="grade"
          valor={dia}
          opcoes={dias}
          erro={erro ? 'hoje-pedido-dia-erro' : undefined}
          className="w-24 px-3"
          onMudar={(v) => {
            setDia(v)
            setErro(null)
          }}
        />
        <button
          type="button"
          onClick={salvar}
          disabled={!dia || salvando}
          className={cn(BOTAO_PRIMARIO, 'min-h-11 rounded-full px-5 text-sm disabled:opacity-50')}
        >
          {t('aniversario.salvar')}
        </button>
        <button
          type="button"
          onClick={dispensar}
          disabled={salvando}
          className={cn(BOTAO_SECUNDARIO, 'min-h-11 rounded-full px-5 text-sm')}
        >
          {t('aniversario.agora_nao')}
        </button>
      </div>
      {erro && (
        <p id="hoje-pedido-dia-erro" role="alert" className="mt-2 text-sm text-[var(--text)]">
          {t(erro)}
        </p>
      )}
    </section>
  )
}

export default PedidoDia
