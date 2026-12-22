'use client'

import React, { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import AuthenticatedClientElement from '@components/Security/AuthenticatedClientElement'
import TypeOfContentTitle from '@components/Objects/StyledElements/Titles/TypeOfContentTitle'
import GeneralWrapperStyled from '@components/Objects/StyledElements/Wrappers/GeneralWrapper'
import CommunityCard from '@components/Objects/Communities/CommunityCard'
import { CreateCommunityModal } from '@components/Objects/Modals/Communities/CreateCommunityModal'
import { EditCommunityModal } from '@components/Objects/Modals/Communities/EditCommunityModal'
import ContentPlaceHolderIfUserIsNotAdmin from '@components/Objects/ContentPlaceHolder'
import { Users, Plus, Search, LayoutGrid, List, ChevronRight, NotebookPen, Pin } from 'lucide-react'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import Link from 'next/link'
import { Community, agruparEmSecoes, fixadoEm, ordenarComFixados } from '@services/communities/communities'
import AudienciaSelo, { tituloSecao } from '@components/Objects/Communities/AudienciaSelo'
import { getUriWithOrg } from '@services/config/config'
import FeatureGate from '@components/Dashboard/Shared/FeatureGate/FeatureGate'
import { useTrackView, AnalyticsEvent } from '@services/analytics'

interface CommunitiesClientProps {
  communities: Community[]
  orgslug: string
  org_id: number
}

type Visualizacao = 'grade' | 'lista'
type Ordem = 'ordem' | 'recentes' | 'nome'

const CHAVE_VISUALIZACAO = 'lh_communities_view'

const semPrefixo = (uuid: string) => uuid.replace('community_', '')

const CommunitiesClient = ({ communities, orgslug, org_id }: CommunitiesClientProps) => {
  const { t, i18n } = useTranslation()
  const session = useLHSession() as any
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false)
  const [editingCommunity, setEditingCommunity] = useState<Community | null>(null)
  const [busca, setBusca] = useState('')
  const [ordem, setOrdem] = useState<Ordem>('ordem')
  // Grade é o padrão do upstream; a escolha do visitante fica no navegador.
  const [visualizacao, setVisualizacao] = useState<Visualizacao>('grade')

  useEffect(() => {
    try {
      const guardada = localStorage.getItem(CHAVE_VISUALIZACAO)
      if (guardada === 'grade' || guardada === 'lista') setVisualizacao(guardada)
    } catch { /* modo privado */ }
  }, [])

  const trocarVisualizacao = (nova: Visualizacao) => {
    setVisualizacao(nova)
    try { localStorage.setItem(CHAVE_VISUALIZACAO, nova) } catch { /* modo privado */ }
  }

  useTrackView(AnalyticsEvent.CommunitiesListViewed, {
    communities_count: communities.length,
  })

  const visiveis = useMemo(() => {
    const termo = busca.trim().toLowerCase()
    const filtradas = termo
      ? communities.filter((c) =>
          c.name.toLowerCase().includes(termo) ||
          (c.description || '').toLowerCase().includes(termo))
      : communities
    // Fixados sempre primeiro, em qualquer ordenação escolhida.
    // Ordem das áreas (padrão): fixados, `ordem` e data; agruparEmSecoes ordena.
    if (ordem === 'ordem') return filtradas
    return ordenarComFixados(filtradas, (a, b) => ordem === 'nome'
      ? a.name.localeCompare(b.name)
      : new Date(b.creation_date).getTime() - new Date(a.creation_date).getTime())
  }, [communities, busca, ordem])

  // Com busca ativa: uma lista só (as etiquetas dizem para quem é cada espaço).
  const secoes = useMemo(
    () => (busca.trim()
      ? [{ chave: 'busca', grupos: [] as string[], itens: visiveis }]
      : agruparEmSecoes(visiveis, ordem === 'ordem')),
    [visiveis, busca, ordem]
  )

  const botaoNova = (
    <AuthenticatedClientElement
      ressourceType="communities"
      action="create"
      checkMethod="roles"
      orgId={org_id}
    >
      <button
        onClick={() => setIsCreateModalOpen(true)}
        className="flex items-center gap-2 px-4 min-h-11 md:min-h-10 bg-black hover:bg-black/90 text-white rounded-lg transition-colors text-sm font-medium"
      >
        <Plus size={16} />
        {t('communities.new_community')}
      </button>
    </AuthenticatedClientElement>
  )

  return (
    <FeatureGate feature="communities" orgslug={orgslug} context="public">
    <GeneralWrapperStyled>
      <div className="flex flex-col space-y-2 mb-6">
        {/* flex-wrap: em 390px os botões descem para a linha de baixo em vez
            de empurrar a página para o lado (crítica 21/11, P0). */}
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <TypeOfContentTitle title={t('communities.title')} type="col" />
          <div className="flex flex-wrap items-center gap-2">
            {session?.status === 'authenticated' && (
              <Link
                href={getUriWithOrg(orgslug, '/caderno')}
                className="flex items-center gap-2 px-4 min-h-11 md:min-h-10 bg-white border border-gray-200 hover:bg-gray-50 text-gray-700 rounded-lg transition-colors text-sm font-medium"
              >
                <NotebookPen size={16} aria-hidden="true" />
                {t('communities.notebook.open')}
              </Link>
            )}
            {botaoNova}
          </div>
        </div>

        {/* Busca, ordenação e alternância de visualização.
            A grade de miniaturas ocupa uma tela inteira por punhado de
            comunidades; a lista mostra muito mais de uma vez. Tudo acontece no
            navegador: a página já recebe as comunidades do servidor. */}
        {communities.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 pb-2">
            <div className="relative w-full sm:w-auto sm:flex-1">
              <Search size={15} className="absolute start-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                type="search"
                value={busca}
                onChange={(e) => setBusca(e.target.value)}
                placeholder={t('communities.search_placeholder', 'Pesquisar comunidades...')}
                aria-label={t('communities.search_placeholder', 'Pesquisar comunidades...')}
                className="w-full min-h-11 md:min-h-10 bg-white border border-gray-200 rounded-lg ps-9 pe-3 py-2 text-base md:text-sm outline-none focus:border-gray-400 focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
              />
            </div>

            <select
              value={ordem}
              onChange={(e) => setOrdem(e.target.value as Ordem)}
              aria-label={t('communities.sort_label', 'Ordenar por')}
              className="min-h-11 md:min-h-10 bg-white border border-gray-200 rounded-lg px-3 py-2 text-sm outline-none focus:border-gray-400 focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
            >
              <option value="ordem">{t('communities.sort_ordem', 'Ordem das áreas')}</option>
              <option value="recentes">{t('communities.sort_recent', 'Mais recentes')}</option>
              <option value="nome">{t('communities.sort_name', 'Nome (A–Z)')}</option>
            </select>

            <div className="flex items-center bg-white border border-gray-200 rounded-lg p-0.5">
              <button
                type="button"
                onClick={() => trocarVisualizacao('lista')}
                aria-pressed={visualizacao === 'lista'}
                aria-label={t('communities.view_list', 'Ver em lista')}
                title={t('communities.view_list', 'Ver em lista')}
                className={`inline-flex h-10 w-10 items-center justify-center rounded-md transition-colors ${visualizacao === 'lista' ? 'bg-gray-100 text-gray-900' : 'text-gray-400 hover:text-gray-700'}`}
              >
                <List size={16} />
              </button>
              <button
                type="button"
                onClick={() => trocarVisualizacao('grade')}
                aria-pressed={visualizacao === 'grade'}
                aria-label={t('communities.view_grid', 'Ver em grade')}
                title={t('communities.view_grid', 'Ver em grade')}
                className={`inline-flex h-10 w-10 items-center justify-center rounded-md transition-colors ${visualizacao === 'grade' ? 'bg-gray-100 text-gray-900' : 'text-gray-400 hover:text-gray-700'}`}
              >
                <LayoutGrid size={16} />
              </button>
            </div>
          </div>
        )}

        {/* Seções: "Comunidade" (abertos + só membros) e uma por grupo
            restrito que a pessoa lê (ex.: "Área dos Discípulos"). Com busca
            ativa, lista plana com as etiquetas. Só mostra títulos quando há
            mais de uma seção. */}
        {visiveis.length > 0 && secoes.map((secao, i) => (
          <section
            key={secao.chave}
            aria-labelledby={secoes.length > 1 ? `secao-espacos-${i}` : undefined}
            className="space-y-3 pb-4"
          >
            {secoes.length > 1 && (
              <h2 id={`secao-espacos-${i}`} className="text-base font-semibold text-gray-900">
                {tituloSecao(secao.grupos, t, i18n.language, secao.chave)}
              </h2>
            )}

            {visualizacao === 'lista' && (
              <div className="bg-white rounded-xl nice-shadow overflow-hidden">
                {secao.itens.map((community: Community) => (
                  <Link
                    key={community.community_uuid}
                    href={getUriWithOrg(orgslug, `/community/${semPrefixo(community.community_uuid)}`)}
                    className="flex min-h-11 items-center gap-4 px-4 py-3 border-b border-gray-100 last:border-b-0 hover:bg-gray-50 transition-colors"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block text-sm font-semibold text-gray-900 truncate">{community.name}</span>
                      {community.description && (
                        <span className="block text-xs text-gray-500 truncate">{community.description}</span>
                      )}
                      <AudienciaSelo community={community} className="mt-0.5 max-w-full text-xs text-gray-600" />
                    </span>
                    {fixadoEm(community) && (
                      <span
                        role="img"
                        aria-label={t('communities.fixado', 'Fixado')}
                        title={t('communities.fixado', 'Fixado')}
                        className="shrink-0 text-gray-500"
                      >
                        <Pin size={14} aria-hidden="true" />
                      </span>
                    )}
                    <ChevronRight size={16} className="shrink-0 text-gray-300 rtl:rotate-180" aria-hidden="true" />
                  </Link>
                ))}
              </div>
            )}

            {visualizacao === 'grade' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
                {secao.itens.map((community: Community) => (
                  <div key={community.community_uuid}>
                    <CommunityCard
                      community={community}
                      orgslug={orgslug}
                      org_id={org_id}
                      variant="public"
                    />
                  </div>
                ))}
              </div>
            )}
          </section>
        ))}

        {/* Busca sem resultado: a organização tem comunidades, o filtro é que não achou. */}
        {communities.length > 0 && visiveis.length === 0 && (
          <div className="flex flex-col justify-center items-center py-10 px-4 border-2 border-dashed border-gray-100 rounded-2xl bg-gray-50/30">
            <p className="text-md text-gray-500">
              {t('communities.no_results', 'Nenhuma comunidade encontrada para esta busca.')}
            </p>
          </div>
        )}

        {communities.length === 0 && (
          <div className="flex flex-col justify-center items-center py-12 px-4 border-2 border-dashed border-gray-100 rounded-2xl bg-gray-50/30">
            <div className="p-4 bg-white rounded-full nice-shadow mb-4">
              <Users className="w-8 h-8 text-gray-300" strokeWidth={1.5} />
            </div>
            <h1 className="text-xl font-bold text-gray-600 mb-2">
              {t('communities.no_communities')}
            </h1>
            <p className="text-md text-gray-400 mb-6 text-center max-w-xs">
              <ContentPlaceHolderIfUserIsNotAdmin
                text={t('communities.no_communities_description')}
              />
            </p>
            <div className="flex justify-center">{botaoNova}</div>
          </div>
        )}
      </div>

      <CreateCommunityModal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        orgId={org_id}
        orgSlug={orgslug}
      />

      {editingCommunity && (
        <EditCommunityModal
          isOpen={!!editingCommunity}
          onClose={() => setEditingCommunity(null)}
          community={editingCommunity}
          orgSlug={orgslug}
        />
      )}
    </GeneralWrapperStyled>
    </FeatureGate>
  )
}

export default CommunitiesClient
