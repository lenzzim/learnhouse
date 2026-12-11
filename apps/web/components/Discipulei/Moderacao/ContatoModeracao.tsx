'use client'

/**
 * "Denunciar um problema": contato publicado que as lojas exigem. O e-mail
 * vem das configurações da organização (painel > Comunidades); sem e-mail
 * configurado o link não aparece.
 */

import React from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { obterContatoModeracao } from '@services/communities/moderacao'
import { FOCO } from '@components/Discipulei/Navegacao/estilos'

export const CHAVE_CONTATO = (orgId: number | undefined) => ['moderacao', 'contato', orgId ?? 0]

export function useContatoModeracao(orgId: number | undefined): string | null {
  const q = useQuery<{ email: string | null }>({
    queryKey: CHAVE_CONTATO(orgId),
    queryFn: () => obterContatoModeracao(orgId as number),
    enabled: !!orgId,
    staleTime: 10 * 60_000,
  })
  return q.data?.email || null
}

export function mailtoDenuncia(email: string, assunto: string): string {
  return `mailto:${email}?subject=${encodeURIComponent(assunto)}`
}

/** Link do rodapé. */
export function LinkDenunciarProblema({ orgId }: { orgId: number | undefined }) {
  const { t } = useTranslation()
  const email = useContatoModeracao(orgId)
  if (!email) return null
  return (
    <a
      href={mailtoDenuncia(email, t('moderacao.contato.assunto'))}
      className={`inline-flex min-h-11 items-center px-2 text-sm text-[var(--text-2)] underline underline-offset-4 hover:text-[var(--text)] ${FOCO}`}
    >
      {t('moderacao.contato.link')}
    </a>
  )
}
