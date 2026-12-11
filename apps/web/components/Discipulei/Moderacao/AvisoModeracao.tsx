'use client'

/**
 * Avisos de moderação para quem ainda vê o item retido: o autor (e a Equipe).
 * Para todo o resto o item simplesmente não aparece.
 */

import React from 'react'
import { useTranslation } from 'react-i18next'
import type { TFunction } from 'i18next'
import toast from 'react-hot-toast'
import { EyeSlash } from '@phosphor-icons/react'
import type { EstadoModeracao } from '@services/communities/moderacao'

export function AvisoModeracao({ estado, className = '' }: { estado?: EstadoModeracao; className?: string }) {
  const { t } = useTranslation()
  if (!estado) return null
  return (
    <div
      role="status"
      className={`flex items-start gap-3 rounded-lg border border-[var(--line-strong)] bg-[var(--surface)] p-3 text-sm text-[var(--text)] ${className}`}
    >
      <EyeSlash size={18} aria-hidden="true" className="mt-0.5 shrink-0 text-[var(--text-2)]" />
      <p className="leading-snug">{t(`moderacao.estado.${estado}`)}</p>
    </div>
  )
}

export function SeloModeracao({ estado }: { estado?: EstadoModeracao }) {
  const { t } = useTranslation()
  if (!estado) return null
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full border border-[var(--line-strong)] px-2 py-0.5 text-xs font-medium text-[var(--text-2)]"
      title={t(`moderacao.estado.${estado}`)}
    >
      <EyeSlash size={12} aria-hidden="true" />
      {t(`moderacao.estado.selo_${estado}`)}
    </span>
  )
}

/** Avisa quem acabou de publicar que o filtro mandou o item para revisão. */
export function avisarSeEmRevisao(
  item: { moderation_state?: EstadoModeracao } | null | undefined,
  tipo: 'post' | 'comentario',
  t: TFunction
) {
  if (item?.moderation_state === 'review') {
    toast(t(`moderacao.enviado_revisao_${tipo}`), { duration: 6000 })
  }
}
