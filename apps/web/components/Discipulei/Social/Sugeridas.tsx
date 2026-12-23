'use client'

/**
 * "Sugeridas para você" (N55 etapa 2): poucas pessoas que podem interessar, com um motivo curto.
 * O motivo nunca cita nomes e não há ranking. Some se a lista vem vazia ou dá erro.
 */

import React from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { FOCO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { listarSugestoes, nomeDaPessoa, naoRepetirEm4xx, type Pessoa, type Sugestao } from '@services/communities/social'
import { chaveDoMotivo } from '@/lib/discipulei/sugestoes'
import { AvatarPessoa, PAINEL, rotaPessoa } from './comum'
import { BotaoSeguir } from './Pessoas'

export default function Sugeridas({ orgId, token }: { orgId: number; token?: string }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const chave = ['social', 'sugeridas', orgId]
  const lista = useQuery<Sugestao[]>({
    queryKey: chave,
    queryFn: () => listarSugestoes(orgId, { limit: 6 }, token),
    enabled: !!orgId && !!token,
    staleTime: 60 * 1000,
    retry: naoRepetirEm4xx,
  })

  // Ao seguir, a pessoa sai da seção e as listas que dependem do vínculo são refeitas.
  const aoSeguir = (p: Pessoa) => {
    queryClient.setQueryData<Sugestao[]>(chave, (atual) => atual?.filter((x) => x.user_uuid !== p.user_uuid))
    queryClient.invalidateQueries({ queryKey: ['social', 'pessoas'] })
    queryClient.invalidateQueries({ queryKey: ['social', 'feed-seguindo'] })
  }

  const itens = (lista.data ?? []).filter((s) => !s.is_self && !s.is_following)
  if (lista.isError || itens.length === 0) return null

  return (
    <section aria-label={t('social.pessoas.sugeridas.regiao')} className="mt-4">
      <h2 className="mb-2 text-lg text-[var(--text)]" style={SERIF}>
        {t('social.pessoas.sugeridas.titulo')}
      </h2>
      <ul className={`${PAINEL} divide-y divide-[var(--line)] overflow-hidden`}>
        {itens.map((s) => (
          <li key={s.user_uuid} className="flex items-center gap-3 px-4 py-3">
            <Link href={rotaPessoa(s.user_uuid)} className={`flex min-h-11 min-w-0 flex-1 items-center gap-3 rounded-lg ${FOCO}`}>
              <AvatarPessoa pessoa={s} />
              <span className="min-w-0">
                <span className="block truncate text-base font-medium text-[var(--text)]">{nomeDaPessoa(s)}</span>
                <span className="block text-xs text-[var(--text-3)]">{t(chaveDoMotivo(s.reason))}</span>
              </span>
            </Link>
            <BotaoSeguir pessoa={s} orgId={orgId} token={token} aoMudar={aoSeguir} />
          </li>
        ))}
      </ul>
    </section>
  )
}
