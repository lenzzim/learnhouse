'use client'
import React, { useState, useEffect, useMemo, useRef, useId } from 'react'
import { useTranslation } from 'react-i18next'
import { Loader2, User, AlertCircle, Lock, UserPlus } from 'lucide-react'
import toast from 'react-hot-toast'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useOrgMembership } from '@components/Contexts/OrgContext'
import { useCommunityRights } from '@components/Hooks/useCommunityRights'
import {
  getComments,
  createComment,
  DiscussionCommentWithAuthor,
  DiscussionWithAuthor,
  LABEL_PERGUNTA,
} from '@services/communities/discussions'
import { marcarRespostaUtil } from '@services/communities/social'
import { CommentCard } from './CommentCard'
import { avisarSeEmRevisao } from '@components/Discipulei/Moderacao/AvisoModeracao'
import { ListaMencoes, useMencoesTextarea } from './Mencoes'
import { useLHAnalytics, AnalyticsEvent } from '@services/analytics'
import { focarComentarioPeloHash } from '@/lib/discipulei/passagem'

interface CommentSectionProps {
  discussionUuid: string
  communityUuid?: string
  isLocked?: boolean
  // Nota privada (caderno): sem público, então não há como responder.
  isPrivate?: boolean
  /** Para a resposta útil das perguntas (N39). */
  discussion?: DiscussionWithAuthor
  onDiscussionUpdated?: (updated: DiscussionWithAuthor) => void
}

export function CommentSection({
  discussionUuid,
  communityUuid,
  isLocked = false,
  isPrivate = false,
  discussion,
  onDiscussionUpdated,
}: CommentSectionProps) {
  const { t } = useTranslation()
  const session = useLHSession() as any
  const accessToken = session?.data?.tokens?.access_token
  const isAuthenticated = session?.status === 'authenticated'
  const { isUserPartOfTheOrg } = useOrgMembership()
  // canComment do espaço (v5): o admin pode desligar comentários (N45).
  const { canManageCommunity, canComment: espacoAceitaComentarios } = useCommunityRights(communityUuid || '')
  const { track } = useLHAnalytics('learner')
  const canComment = isAuthenticated && isUserPartOfTheOrg

  const [comments, setComments] = useState<DiscussionCommentWithAuthor[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [newComment, setNewComment] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isFocused, setIsFocused] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const idListaMencoes = useId()
  const mencoes = useMencoesTextarea({
    ref: textareaRef,
    valor: newComment,
    setValor: setNewComment,
    contexto: communityUuid && !isPrivate ? { communityUuid, discussionUuid } : null,
    token: accessToken,
  })

  // Resposta útil: só em perguntas; o autor ou quem modera marca.
  const currentUserId = session?.data?.user?.id
  const ehPergunta = (discussion?.label || '') === LABEL_PERGUNTA && !isPrivate
  const podeMarcarUtil = ehPergunta && !!discussion && (currentUserId === discussion.author_id || canManageCommunity)
  // Só o uuid do comentário vem da API (o id numérico é interno).
  const aceitoUuid = discussion?.accepted_comment_uuid ?? null
  const ordenados = useMemo(() => {
    if (!ehPergunta || !aceitoUuid) return comments
    const aceito = comments.find((c) => c.comment_uuid === aceitoUuid)
    return aceito ? [aceito, ...comments.filter((c) => c.comment_uuid !== aceitoUuid)] : comments
  }, [comments, ehPergunta, aceitoUuid])

  const alternarUtil = async (comment: DiscussionCommentWithAuthor) => {
    if (!discussion) return
    const novo = aceitoUuid === comment.comment_uuid ? null : comment
    try {
      const r = await marcarRespostaUtil(discussion.discussion_uuid, novo ? novo.comment_uuid : null, accessToken)
      onDiscussionUpdated?.({ ...discussion, accepted_comment_uuid: r.accepted_comment_uuid })
    } catch (err: any) {
      toast.error((typeof err?.detail === 'string' && err.detail) || t('social.resposta_util.erro'))
    }
  }

  useEffect(() => {
    let stale = false

    const fetchComments = async () => {
      setIsLoading(true)
      try {
        const result = await getComments(discussionUuid, 1, 100, null, accessToken)
        if (!stale) {
          setComments(result || [])
        }
      } catch {
        // silent — loading errors are handled by the empty state
      } finally {
        if (!stale) {
          setIsLoading(false)
        }
      }
    }

    fetchComments()

    return () => {
      stale = true
    }
  }, [discussionUuid, accessToken])

  // "Conversar" (Passagem de hoje): abre o post já no campo de comentário.
  // Espera a lista carregar para a rolagem parar no lugar certo; uma vez só.
  const focouPeloHash = useRef(false)
  useEffect(() => {
    if (isLoading || focouPeloHash.current) return
    focouPeloHash.current = focarComentarioPeloHash(window.location.hash, textareaRef.current)
  }, [isLoading, canComment, espacoAceitaComentarios])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!newComment.trim() || !canComment || isSubmitting) return

    setIsSubmitting(true)
    setError(null)
    try {
      const comment = await createComment(
        discussionUuid,
        { content: newComment.trim() },
        accessToken
      )
      track(AnalyticsEvent.CommentPosted, {
        existing_comment_count: comments.length,
        is_locked: isLocked,
      })
      setComments((prev) => [...prev, comment])
      avisarSeEmRevisao(comment, 'comentario', t)
      setNewComment('')
      setIsFocused(false)
    } catch (err: any) {
      const message =
        // Bloqueado não comenta no post de quem o bloqueou (N53, A3).
        (err?.detail?.code === 'INTERACTION_UNAVAILABLE' && t('moderacao.interacao_indisponivel')) ||
        (err?.detail && typeof err.detail === 'object' && err.detail.message) ||
        (typeof err?.detail === 'string' && err.detail) ||
        err?.message ||
        t('communities.comments.failed_to_post')
      setError(message)
      toast.error(message)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (mencoes.onKeyDown(e)) return
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      handleSubmit(e)
    }
  }

  const handleCommentDeleted = (commentUuid: string) => {
    setComments((prev) => prev.filter((c) => c.comment_uuid !== commentUuid))
  }

  const handleAuthorBlocked = (userUuid: string) => {
    setComments((prev) => prev.filter((c) => c.author?.user_uuid !== userUuid))
  }

  const handleCommentUpdated = (updatedComment: DiscussionCommentWithAuthor) => {
    setComments((prev) =>
      prev.map((c) =>
        c.comment_uuid === updatedComment.comment_uuid ? updatedComment : c
      )
    )
  }

  return (
    <div>
      {/* Replies List */}
      {isLoading ? (
        <div className="flex items-center justify-center py-8">
          <Loader2 size={18} className="animate-spin text-gray-400" />
        </div>
      ) : comments.length === 0 ? (
        <div className="py-8 text-center">
          <p className="text-gray-400 text-sm">{t('communities.comments.no_replies')}</p>
        </div>
      ) : (
        <>
          {ordenados.map((comment) => (
            <CommentCard
              key={comment.comment_uuid}
              comment={comment}
              canManage={canManageCommunity}
              onDeleted={handleCommentDeleted}
              onUpdated={handleCommentUpdated}
              discussionUuid={discussionUuid}
              communityUuid={communityUuid}
              reacoesAtivas={!isPrivate}
              respostaUtil={ehPergunta && comment.comment_uuid === aceitoUuid}
              aoAlternarUtil={podeMarcarUtil ? () => alternarUtil(comment) : undefined}
              onAuthorBlocked={handleAuthorBlocked}
            />
          ))}
        </>
      )}

      {/* Reply Input */}
      <div className="p-4 border-t border-gray-100">
        {isPrivate ? (
          <div className="flex items-center gap-2 px-3 py-2 bg-gray-50 rounded-md">
            <Lock size={14} className="text-gray-500" />
            <p className="text-sm text-gray-600">{t('communities.visibility.comments_private')}</p>
          </div>
        ) : isLocked ? (
          <div className="flex items-center gap-2 px-3 py-2 bg-gray-100 rounded-md">
            <Lock size={14} className="text-gray-500" />
            <p className="text-sm text-gray-700">{t('communities.comments.locked')}</p>
          </div>
        ) : canComment && !espacoAceitaComentarios ? (
          <div className="flex items-center gap-2 px-3 py-2 bg-gray-50 rounded-md">
            <Lock size={14} className="text-gray-500" />
            <p className="text-sm text-gray-600">{t('social.comentarios_desligados')}</p>
          </div>
        ) : canComment ? (
          <div>
            {error && (
              <div className="flex items-center gap-2 mb-2 px-3 py-2 bg-red-50 rounded-md text-red-700 text-sm">
                <AlertCircle size={14} className="flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <ListaMencoes estado={mencoes.estado} id={idListaMencoes} />
            <p className="sr-only" aria-live="polite">
              {mencoes.estado ? t('social.mencoes.resultados', { count: mencoes.estado.itens.length }) : ''}
            </p>
            <form onSubmit={handleSubmit}>
              <div className={`rounded-md border transition-all ${
                error
                  ? 'border-red-300'
                  : isFocused
                    ? 'border-gray-300'
                    : 'border-gray-200'
              }`}>
                <textarea dir="auto"
                  ref={textareaRef}
                  value={newComment}
                  onChange={(e) => {
                    setNewComment(e.target.value)
                    if (error) setError(null)
                  }}
                  onFocus={() => setIsFocused(true)}
                  onBlur={() => {
                    if (!newComment) setIsFocused(false)
                    // Deixa o toque na lista de menções terminar antes de fechar.
                    window.setTimeout(mencoes.fechar, 150)
                  }}
                  aria-autocomplete="list"
                  aria-controls={mencoes.estado ? idListaMencoes : undefined}
                  aria-expanded={!!mencoes.estado}
                  onKeyDown={handleKeyDown}
                  aria-label={t('communities.comments.write_reply')}
                  placeholder={t('communities.comments.write_reply')}
                  rows={isFocused || newComment ? 2 : 1}
                  className="w-full px-3 py-2 text-sm bg-transparent outline-none resize-none placeholder:text-gray-400"
                />

                {(isFocused || newComment) && (
                  <div className="flex items-center justify-end px-2 py-2 border-t border-gray-100">
                    <button
                      type="submit"
                      disabled={!newComment.trim() || isSubmitting}
                      className="min-h-11 px-4 py-1 text-sm font-medium text-white bg-neutral-900 hover:bg-neutral-800 rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-1"
                    >
                      {isSubmitting ? (
                        <Loader2 size={12} className="animate-spin" />
                      ) : (
                        t('communities.comments.reply')
                      )}
                    </button>
                  </div>
                )}
              </div>
            </form>
          </div>
        ) : isAuthenticated && !isUserPartOfTheOrg ? (
          <div className="flex items-center gap-2 px-3 py-2 bg-gray-100 rounded-md">
            <UserPlus size={14} className="text-gray-500" />
            <p className="text-sm text-gray-700">
              {t('communities.comments.join_org_to_reply')}
            </p>
          </div>
        ) : (
          <div className="flex items-center gap-2 px-3 py-2 bg-gray-50 rounded-md">
            <User size={14} className="text-gray-400" />
            <p className="text-sm text-gray-500">
              <span className="font-medium text-gray-700">{t('communities.comments.sign_in_to_reply')}</span> {t('communities.comments.to_reply')}
            </p>
          </div>
        )}
      </div>
    </div>
  )
}

export default CommentSection
