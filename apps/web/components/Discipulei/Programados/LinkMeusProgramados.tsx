'use client'

/** "Meus programados" dentro de um espaço: só aparece para quem tem programados pendentes nele. */

import React from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { ClockCountdown } from '@phosphor-icons/react'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { FOCO } from '@components/Discipulei/Navegacao/estilos'
import { getUriWithOrg } from '@services/config/config'
import { listarMeusProgramados, type Programado } from '@services/communities/programados'

export default function LinkMeusProgramados({ orgslug, communityUuid }: { orgslug: string; communityUuid: string }) {
  const { t } = useTranslation()
  const { autenticado, orgId, token } = useDadosNav()
  // Mesma chave da página: um fetch serve os dois.
  const { data } = useQuery<Programado[]>({
    queryKey: ['programados', orgId ?? 0],
    queryFn: () => listarMeusProgramados(orgId as number, token as string, false),
    enabled: autenticado && !!orgId && !!token,
  })
  const tem = (data ?? []).some((p) => p.community_uuid === communityUuid && p.status === 'pendente')
  if (!tem) return null
  return (
    <Link
      href={`${getUriWithOrg(orgslug, '/programados')}?espaco=${encodeURIComponent(communityUuid)}`}
      className={`mb-3 inline-flex min-h-11 items-center gap-2 rounded-lg border border-gray-200 bg-white px-4 text-sm font-medium text-gray-700 hover:bg-gray-50 ${FOCO}`}
    >
      <ClockCountdown size={16} aria-hidden="true" />
      {t('programados.lista.meus')}
    </Link>
  )
}
