'use client'

import React from 'react'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import PedidoExclusao from './PedidoExclusao'

/** Parte interativa de /excluir-conta: o pedido (com sessão) ou o convite para entrar. */
export default function AcaoExcluirConta({
  rotuloEntrar,
  rotuloSemAcesso,
}: {
  rotuloEntrar: string
  rotuloSemAcesso: string
}) {
  const session = useLHSession() as any
  const status: string = session?.status ?? 'loading'

  if (status === 'loading') return null
  if (status === 'authenticated') return <PedidoExclusao />
  return (
    <div className="flex flex-col items-start gap-3">
      <a
        href="/login?next=/excluir-conta"
        className="inline-flex items-center rounded-lg bg-black px-4 py-2 text-sm font-semibold text-white hover:bg-black/80"
      >
        {rotuloEntrar}
      </a>
      <p className="text-sm text-black/60">{rotuloSemAcesso}</p>
    </div>
  )
}
