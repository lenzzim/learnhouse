'use client'

/**
 * Tela cheia da conta pausada por idade (N60, menor de 16). A pessoa só pode
 * sair ou pedir a exclusão da conta.
 */

import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { signOut } from '@components/Contexts/AuthContext'
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '@components/ui/dialog'
import PedidoExclusao from './PedidoExclusao'

export default function TelaBloqueioIdade() {
  const { t } = useTranslation()
  const [exclusaoAberta, setExclusaoAberta] = useState(false)

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="bloqueio-idade-titulo"
      className="fixed inset-0 flex items-center justify-center overflow-y-auto bg-white p-4"
      style={{ zIndex: 'var(--z-overlay)' as any }}
    >
      <div className="w-full max-w-md py-8">
        <h1 id="bloqueio-idade-titulo" className="text-2xl font-bold text-black">
          {t('legal.bloqueio.titulo')}
        </h1>
        <p className="mt-2 mb-6 text-sm text-black/70">{t('legal.bloqueio.corpo')}</p>
        <div className="flex flex-col gap-2">
          <button
            type="button"
            onClick={() => setExclusaoAberta(true)}
            className="h-[44px] rounded-lg bg-red-600 text-sm font-semibold text-white hover:bg-red-700"
          >
            {t('legal.bloqueio.pedir_exclusao')}
          </button>
          <button
            type="button"
            onClick={() => signOut({ redirect: true, callbackUrl: '/' })}
            className="h-[40px] text-sm font-medium text-black/60 hover:text-black"
          >
            {t('legal.bloqueio.sair')}
          </button>
        </div>
      </div>

      <Dialog open={exclusaoAberta} onOpenChange={setExclusaoAberta}>
        <DialogContent className="max-w-md p-6">
          <DialogHeader>
            <DialogTitle>{t('legal.exclusao.titulo')}</DialogTitle>
          </DialogHeader>
          <div className="mt-3">
            <PedidoExclusao aoMudar={() => setExclusaoAberta(false)} />
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}
