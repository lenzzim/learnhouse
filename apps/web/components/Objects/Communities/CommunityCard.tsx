'use client'
import { useOrg } from '@components/Contexts/OrgContext'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import AuthenticatedClientElement from '@components/Security/AuthenticatedClientElement'
import ConfirmationModal from '@components/Objects/StyledElements/ConfirmationModal/ConfirmationModal'
import { getUriWithOrg } from '@services/config/config'
import { deleteCommunity, Community, fixadoEm } from '@services/communities/communities'
import { getCommunityThumbnailMediaDirectory } from '@services/media/media'
import { revalidateTags } from '@services/utils/ts/requests'
import { useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/lib/query/keys'
import { MoreVertical, Trash2, Edit, ExternalLink, Pin } from 'lucide-react'
import Link from 'next/link'
import { CapaArea } from '@components/Discipulei/Areas/CapaArea'
import AudienciaSelo from './AudienciaSelo'
import { useRouter } from 'next/navigation'
import React from 'react'
import { useTranslation } from 'react-i18next'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@components/ui/dropdown-menu"

type PropsType = {
  community: Community
  orgslug: string
  org_id: string | number
  onEdit?: () => void
  variant?: 'dashboard' | 'public'
}

const removeCommunityPrefix = (communityid: string) => {
  return communityid.replace('community_', '')
}

function CommunityCard(props: PropsType) {
  const { t } = useTranslation()
  const org = useOrg() as any
  const communityId = removeCommunityPrefix(props.community.community_uuid)
  const variant = props.variant || 'dashboard'

  // Different links based on variant
  const communityLink = variant === 'dashboard'
    ? getUriWithOrg(props.orgslug, `/dash/communities/${communityId}/general`)
    : getUriWithOrg(props.orgslug, `/community/${communityId}`)

  return (
    <div
      className="group relative flex flex-col bg-white rounded-xl nice-shadow overflow-hidden w-full transition-all duration-300 hover:scale-[1.01]"
    >
      {variant === 'dashboard' && (
        <CommunityAdminEditsArea
          orgslug={props.orgslug}
          org_id={props.org_id}
          community_uuid={props.community.community_uuid}
          community={props.community}
          onEdit={props.onEdit}
        />
      )}

      <Link
        href={communityLink}
        className="block relative aspect-video overflow-hidden bg-gray-50"
      >
        {props.community.thumbnail_image && org?.org_uuid ? (
          <img
            src={getCommunityThumbnailMediaDirectory(
              org.org_uuid,
              props.community.community_uuid,
              props.community.thumbnail_image
            )}
            alt={props.community.name}
            className="w-full h-full object-cover"
          />
        ) : (
          <CapaArea nome={props.community.name} cor={props.community.cor} icone={props.community.icone} />
        )}
        {fixadoEm(props.community) && (
          <span
            role="img"
            aria-label={t('communities.fixado', 'Fixado')}
            title={t('communities.fixado', 'Fixado')}
            className="absolute top-2 start-2 z-10 inline-flex h-7 w-7 items-center justify-center rounded-full bg-white/95 text-gray-900 shadow-md"
          >
            <Pin size={14} aria-hidden="true" />
          </span>
        )}
      </Link>

      <div className="p-3 flex flex-col space-y-1.5">
        <Link
          href={communityLink}
          className="text-base font-bold text-gray-900 leading-tight hover:text-black transition-colors line-clamp-1"
        >
          {props.community.name}
        </Link>

        {props.community.frase && (
          <p className="text-sm text-gray-700 line-clamp-2">{props.community.frase}</p>
        )}

        {props.community.description && (
          <p className="text-xs text-gray-500 line-clamp-2 min-h-[1.5rem]">
            {props.community.description}
          </p>
        )}

        <div className="pt-1.5 flex items-center justify-between gap-2 border-t border-gray-100">
          {/* Para quem é: derivado do acesso real (público, só membros, grupo). */}
          <AudienciaSelo community={props.community} className="text-xs font-medium text-gray-600" />

          {variant === 'dashboard' ? (
            <Link
              href={getUriWithOrg(props.orgslug, `/dash/communities/${communityId}/general`)}
              className="inline-flex min-h-9 shrink-0 items-center text-xs font-medium text-gray-500 hover:text-gray-900 transition-colors"
            >
              {t('dashboard.courses.communities.card.open_settings')}
            </Link>
          ) : (
            <Link
              href={communityLink}
              className="inline-flex min-h-9 shrink-0 items-center text-xs font-medium text-gray-500 hover:text-gray-900 transition-colors"
            >
              {t('dashboard.courses.communities.card.view_community')}
            </Link>
          )}
        </div>
      </div>
    </div>
  )
}

const CommunityAdminEditsArea = (props: any) => {
  const { t } = useTranslation()
  const router = useRouter()
  const session = useLHSession() as any
  const queryClient = useQueryClient()

  const deleteCommunityUI = async () => {
    await deleteCommunity(props.community_uuid, session.data?.tokens?.access_token)
    await revalidateTags(['communities'], props.orgslug)
    queryClient.invalidateQueries({ queryKey: queryKeys.community.list(props.org_id) })
    queryClient.invalidateQueries({ queryKey: queryKeys.community.detail(props.community_uuid) })
    router.refresh()
  }

  return (
    <AuthenticatedClientElement
      action="delete"
      ressourceType="communities"
      orgId={props.org_id}
      checkMethod="roles"
    >
      <div className="absolute top-2 end-2 z-20">
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <button aria-label={t('communities.acoes_comunidade')} className="p-1.5 bg-white/90 backdrop-blur-sm rounded-full hover:bg-white transition-all shadow-md">
              <MoreVertical size={18} className="text-gray-700" />
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-48">
            <DropdownMenuItem asChild>
              <Link
                href={getUriWithOrg(props.orgslug, `/dash/communities/${removeCommunityPrefix(props.community_uuid)}/general`)}
                className="flex items-center px-2 py-1.5 text-sm text-gray-700 hover:bg-gray-50 rounded-md transition-colors"
              >
                <ExternalLink className="me-2 h-4 w-4" /> {t('dashboard.courses.communities.card.open_settings')}
              </Link>
            </DropdownMenuItem>
            {props.onEdit && (
              <DropdownMenuItem asChild>
                <button
                  onClick={props.onEdit}
                  className="w-full text-start flex items-center px-2 py-1.5 text-sm text-gray-700 hover:bg-gray-50 rounded-md transition-colors"
                >
                  <Edit className="me-2 h-4 w-4" /> {t('dashboard.courses.communities.card.quick_edit')}
                </button>
              </DropdownMenuItem>
            )}
            <DropdownMenuItem asChild>
              <ConfirmationModal
                confirmationMessage={t('dashboard.courses.communities.modals.delete.message')}
                confirmationButtonText={t('dashboard.courses.communities.modals.delete.button')}
                dialogTitle={t('dashboard.courses.communities.modals.delete.title', { name: props.community.name })}
                dialogTrigger={
                  <button className="w-full text-start flex items-center px-2 py-1.5 text-sm text-red-600 hover:bg-red-50 rounded-md transition-colors">
                    <Trash2 className="me-2 h-4 w-4" /> {t('dashboard.courses.communities.modals.delete.button')}
                  </button>
                }
                functionToExecute={deleteCommunityUI}
                status="warning"
              />
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </AuthenticatedClientElement>
  )
}

export default CommunityCard
