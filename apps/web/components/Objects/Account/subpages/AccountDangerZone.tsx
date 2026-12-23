'use client'
import React from 'react'
import { AlertTriangle } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import PedidoExclusao from '@components/Discipulei/Legal/PedidoExclusao'

// Exclusão da conta (N60): a pessoa não apaga na hora. Ela pede, um
// administrador analisa e conclui (apaga tudo e não dá para desfazer).
export default function AccountDangerZone() {
  const { t } = useTranslation()

  return (
    <div className="bg-white rounded-xl nice-shadow ring-1 ring-inset ring-red-100 overflow-hidden mt-6">
      <div className="flex flex-col bg-red-50/60 -space-y-1 px-5 py-3 mx-3 mt-3 rounded-md">
        <h1 className="font-bold text-xl text-red-700 flex items-center gap-2">
          <AlertTriangle size={18} />
          {t('legal.exclusao.titulo')}
        </h1>
      </div>
      <div className="mx-5 mt-3 mb-5">
        <PedidoExclusao />
      </div>
    </div>
  )
}
