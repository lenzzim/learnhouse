'use client'
import React, { useState } from 'react'
import { useTranslation } from 'react-i18next'
import dayjs from 'dayjs'
import { parseApiDate } from '@/lib/datas'
import relativeTime from 'dayjs/plugin/relativeTime'
import { MoreHorizontal, Pencil, Trash2, X, Check, Loader2, AlertCircle } from 'lucide-react'
import { Flag, Prohibit, SealCheck } from '@phosphor-icons/react'
import toast from 'react-hot-toast'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import {
  DiscussionCommentWithAuthor,
  DiscussionAuthor,
  updateComment,
  deleteComment,
} from '@services/communities/discussions'
import { getUserAvatarMediaDirectory } from '@services/media/media'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@components/ui/dropdown-menu"
import UserAvatar from '@components/Objects/UserAvatar'
import { CommentUpvoteButton } from './CommentUpvoteButton'
import { ReferenciasNoTexto, TextoComReferencias } from '@components/Biblia/ReferenciasNoTexto'
import { BotoesReacaoFe } from './ReacoesFe'
import { useDialogosModeracao } from '@components/Discipulei/Moderacao/useDialogosModeracao'
import { SeloModeracao, avisarSeEmRevisao } from '@components/Discipulei/Moderacao/AvisoModeracao'

dayjs.extend(relativeTime)

/**
 * Get the proper avatar URL for a user
 */
function getAvatarUrl(author: DiscussionAuthor | null): string | null {
  if (!author?.avatar_image) return null

  // If it's already a full URL (external auth like Google), use directly
  if (author.avatar_image.startsWith('http://') || author.avatar_image.startsWith('https://')) {
    return author.avatar_image
  }

  // Otherwise construct the media URL
  return getUserAvatarMediaDirectory(author.user_uuid, author.avatar_image)
}

interface CommentCardProps {
  comment: DiscussionCommentWithAuthor
  canManage?: boolean
  onDeleted: (commentUuid: string) => void
  onUpdated: (comment: DiscussionCommentWithAuthor) => void
  /** Discipulei (N39): reações "Amém/Orando" e resposta útil. */
  discussionUuid?: string
  communityUuid?: string
  reacoesAtivas?: boolean
  respostaUtil?: boolean
  aoAlternarUtil?: () => void
  /** Quem lê bloqueou o autor: a lista tira os comentários dele. */
  onAuthorBlocked?: (userUuid: string) => void
}

export function CommentCard({
  comment,
  canManage = false,
  onDeleted,
  onUpdated,
  discussionUuid,
  reacoesAtivas = false,
  respostaUtil = false,
  aoAlternarUtil,
  onAuthorBlocked,
}: CommentCardProps) {
  const { t } = useTranslation()
  const session = useLHSession() as any
  const accessToken = session?.data?.tokens?.access_token
  const currentUserId = session?.data?.user?.id

  const [isEditing, setIsEditing] = useState(false)
  const [editContent, setEditContent] = useState(comment.content)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isHovered, setIsHovered] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const isAuthor = currentUserId === comment.author_id
  const canDelete = isAuthor || canManage
  // Denunciar e bloquear: qualquer pessoa logada que não seja o autor.
  const podeDenunciar = !!currentUserId && !isAuthor
  const showMenu = isAuthor || canManage || podeDenunciar
  const timeAgo = parseApiDate(comment.creation_date).fromNow()
  const authorName = comment.author
    ? `${comment.author.first_name} ${comment.author.last_name}`.trim() || comment.author.username
    : t('common.unknown')
  const moderacao = useDialogosModeracao({
    alvo: { tipo: 'comment', uuid: comment.comment_uuid },
    pessoa: comment.author ? { user_uuid: comment.author.user_uuid, nome: authorName } : null,
    aoBloquear: onAuthorBlocked,
  })

  const handleEdit = async () => {
    if (!editContent.trim() || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      const updated = await updateComment(
        comment.comment_uuid,
        { content: editContent.trim() },
        accessToken
      )
      onUpdated(updated)
      avisarSeEmRevisao(updated, 'comentario', t)
      setIsEditing(false)
    } catch (err: any) {
      const message =
        (err?.detail && typeof err.detail === 'object' && err.detail.message) ||
        (typeof err?.detail === 'string' && err.detail) ||
        err?.message ||
        t('communities.comments.failed_to_update')
      setError(message)
      toast.error(message)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleDelete = async () => {
    if (isSubmitting) return

    setIsSubmitting(true)
    try {
      await deleteComment(comment.comment_uuid, accessToken)
      onDeleted(comment.comment_uuid)
    } catch (err: any) {
      const message =
        (err?.detail && typeof err.detail === 'object' && err.detail.message) ||
        (typeof err?.detail === 'string' && err.detail) ||
        err?.message ||
        t('communities.comments.failed_to_delete')
      toast.error(message)
    } finally {
      setIsSubmitting(false)
    }
  }

  const cancelEdit = () => {
    setEditContent(comment.content)
    setIsEditing(false)
    setError(null)
  }

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      handleEdit()
    }
    if (e.key === 'Escape') {
      cancelEdit()
    }
  }

  return (
    <div
      className={`group flex items-start sm:items-center gap-3 sm:gap-4 py-3 px-4 transition-colors border-b border-gray-100 last:border-b-0 ${
        respostaUtil ? 'bg-gray-50 border-s-2 border-s-gray-900' : 'hover:bg-gray-50/50'
      }`}
      onMouseEnter={() => setIsHovered(true)}
      onMouseLeave={() => setIsHovered(false)}
    >
      {/* Upvote Section */}
      <div className="hidden sm:block flex-shrink-0 w-12">
        <CommentUpvoteButton
          commentUuid={comment.comment_uuid}
          initialVoteCount={comment.upvote_count || 0}
          initialHasVoted={comment.has_voted || false}
        />
      </div>

      {/* Main Content */}
      <div className="flex-1 min-w-0">
        <div className="flex items-start gap-3">
          {/* Avatar */}
          <div className="flex-shrink-0">
            <UserAvatar
              width={32}
              rounded="rounded-full"
              avatar_url={getAvatarUrl(comment.author) || undefined}
              predefined_avatar={comment.author?.avatar_image ? undefined : 'empty'}
              showProfilePopup={true}
              userId={comment.author?.id?.toString()}
              shadow="shadow-none"
            />
          </div>

          {/* Content */}
          <div className="flex-1 min-w-0">
            {isEditing ? (
              <div className="space-y-2">
                {error && (
                  <div className="flex items-center gap-2 px-3 py-2 bg-red-50 rounded-lg text-red-700 text-sm">
                    <AlertCircle size={14} className="flex-shrink-0" />
                    <span>{error}</span>
                  </div>
                )}
                <textarea
                  value={editContent}
                  onChange={(e) => {
                    setEditContent(e.target.value)
                    if (error) setError(null)
                  }}
                  onKeyDown={handleKeyDown}
                  rows={2}
                  autoFocus
                  className={`w-full px-3 py-2 text-sm border rounded-lg outline-none transition-all resize-none ${
                    error ? 'border-red-300' : 'border-gray-200 focus:border-gray-300'
                  }`}
                />
                <div className="flex items-center gap-2">
                  <button
                    onClick={handleEdit}
                    disabled={!editContent.trim() || isSubmitting}
                    className="px-3 py-1 text-xs font-medium text-white bg-neutral-900 hover:bg-neutral-800 rounded-md transition-colors disabled:opacity-50 flex items-center gap-1"
                  >
                    {isSubmitting ? <Loader2 size={12} className="animate-spin" /> : t('communities.comments.save')}
                  </button>
                  <button
                    onClick={cancelEdit}
                    disabled={isSubmitting}
                    className="px-3 py-1 text-xs text-gray-600 hover:text-gray-900 transition-colors"
                  >
                    {t('communities.comments.cancel')}
                  </button>
                </div>
              </div>
            ) : (
              <>
                {respostaUtil && (
                  <p className="mb-1 inline-flex items-center gap-1 text-xs font-semibold text-gray-900">
                    <SealCheck size={14} weight="fill" aria-hidden="true" />
                    {t('social.resposta_util.selo')}
                  </p>
                )}
                <div className="flex items-center gap-2 mb-0.5">
                  <span className="font-medium text-gray-900 text-sm">{authorName}</span>
                  <span className="text-gray-400 text-xs">{timeAgo}</span>
                  <SeloModeracao estado={comment.moderation_state} />
                </div>
                <ReferenciasNoTexto>
                  <p className="text-sm text-gray-700 whitespace-pre-wrap" dir="auto">
                    <TextoComReferencias texto={comment.content} />
                  </p>
                </ReferenciasNoTexto>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <div className="sm:hidden">
                    <CommentUpvoteButton
                      commentUuid={comment.comment_uuid}
                      initialVoteCount={comment.upvote_count || 0}
                      initialHasVoted={comment.has_voted || false}
                    />
                  </div>
                  {discussionUuid && (
                    <BotoesReacaoFe
                      discussionUuid={discussionUuid}
                      commentUuid={comment.comment_uuid}
                      desativado={!reacoesAtivas}
                      compacto
                    />
                  )}
                  {aoAlternarUtil && (
                    <button
                      type="button"
                      onClick={aoAlternarUtil}
                      aria-pressed={respostaUtil}
                      className="inline-flex min-h-11 items-center gap-1.5 rounded-full px-2.5 text-xs font-medium text-gray-600 underline decoration-[var(--link-underline)] underline-offset-4 hover:text-gray-900"
                    >
                      <SealCheck size={14} aria-hidden="true" />
                      {respostaUtil ? t('social.resposta_util.desmarcar') : t('social.resposta_util.marcar')}
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        </div>
      </div>

      {/* Actions - Right side */}
      {showMenu && !isEditing && (
        <div className={`flex-shrink-0 transition-opacity opacity-100 md:opacity-0 md:group-hover:opacity-100 md:focus-within:opacity-100 ${isHovered ? 'md:opacity-100' : ''}`}>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <button aria-label={t('social.discussao.acoes_comentario')} className="inline-flex h-11 w-11 items-center justify-center hover:bg-gray-100 rounded transition-colors">
                <MoreHorizontal size={16} className="text-gray-400" />
              </button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-52">
              {isAuthor && (
                <DropdownMenuItem onClick={() => setIsEditing(true)}>
                  <Pencil className="me-2 h-4 w-4" />
                  {t('communities.comments.edit')}
                </DropdownMenuItem>
              )}
              {canDelete && (
                <DropdownMenuItem
                  onClick={handleDelete}
                  className="text-red-600 focus:text-red-600 focus:bg-red-50"
                >
                  <Trash2 className="me-2 h-4 w-4" />
                  {t('communities.comments.delete')}
                </DropdownMenuItem>
              )}
              {podeDenunciar && (
                <DropdownMenuItem onSelect={moderacao.abrirDenuncia}>
                  <Flag size={16} aria-hidden="true" className="me-2" />
                  {t('moderacao.denunciar_comentario')}
                </DropdownMenuItem>
              )}
              {podeDenunciar && comment.author && (
                <DropdownMenuItem onSelect={moderacao.abrirBloqueio}>
                  <Prohibit size={16} aria-hidden="true" className="me-2" />
                  {t('moderacao.bloquear_nome', { nome: authorName })}
                </DropdownMenuItem>
              )}
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      )}
      {moderacao.dialogos}
    </div>
  )
}

export default CommentCard
