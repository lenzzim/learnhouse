'use client'

/**
 * Página de entrada para quem não tem sessão (N59, §6.7): o que é o
 * Discipulei, as áreas abertas a todo membro (vitrine: capa, nome e frase,
 * nunca conteúdo) e "Entrar" / "Criar conta". Celular primeiro: uma coluna,
 * alvos de 44px; duas colunas a partir de `sm`.
 *
 * As áreas chegam prontas do servidor (`obterVitrine`), já filtradas e na
 * ordem da API; aqui só agrupamos por seção mantendo essa ordem. Sem áreas
 * (org abaixo do plano, erro, nenhuma aberta), a chamada e os botões ficam.
 * Cada área leva ao login com volta para ela (a página da área redireciona).
 */

import React, { useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useOrg } from '@components/Contexts/OrgContext'
import { getUriWithOrg } from '@services/config/config'
import { getCommunityThumbnailMediaDirectory } from '@services/media/media'
import type { AreaVitrine } from '@services/communities/vitrine'
import { agruparPorSecao } from '@/lib/communities/areas'
import { SECAO_COMUNIDADE } from '@/lib/communities/audiencia'
import { CapaArea } from '@components/Discipulei/Areas/CapaArea'
import { tituloSecao } from '@components/Objects/Communities/AudienciaSelo'
import {
  BOTAO_PRIMARIO,
  BOTAO_SECUNDARIO,
  FOCO,
  SERIF,
  semPrefixo,
} from '@components/Discipulei/Navegacao/estilos'

function Capa({ area, orgUuid }: { area: AreaVitrine; orgUuid?: string }) {
  const [falhou, setFalhou] = useState(false)
  if (area.thumbnail_image && orgUuid && !falhou) {
    return (
      <img
        src={getCommunityThumbnailMediaDirectory(orgUuid, area.community_uuid, area.thumbnail_image)}
        alt=""
        loading="lazy"
        onError={() => setFalhou(true)}
        className="h-full w-full object-cover"
      />
    )
  }
  return <CapaArea nome={area.name} cor={area.cor} icone={area.icone} />
}

function Botoes({ orgslug }: { orgslug: string }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-3 sm:flex-row">
      <Link href={getUriWithOrg(orgslug, '/login')} className={`${BOTAO_PRIMARIO} min-h-11 px-6 text-sm`}>
        {t('entrada.entrar')}
      </Link>
      <Link href={getUriWithOrg(orgslug, '/signup')} className={`${BOTAO_SECUNDARIO} min-h-11 px-6 text-sm`}>
        {t('entrada.criar_conta')}
      </Link>
    </div>
  )
}

export default function EntradaVisitante({ orgslug, areas }: { orgslug: string; areas: AreaVitrine[] }) {
  const { t, i18n } = useTranslation()
  const org = useOrg() as any
  // A vitrine só tem áreas sem grupo: sem `secao`, a seção é "Comunidade".
  // `false`: mantém a ordem que a API já aplicou (fixadas, ordem, criação).
  const secoes = agruparPorSecao(areas, () => SECAO_COMUNIDADE, false)
  const variasSecoes = secoes.length > 1

  return (
    <div className="bg-[var(--page)] text-[var(--text)]">
      <section aria-labelledby="entrada-titulo" className="mx-auto w-full max-w-3xl px-4 pb-10 pt-10 sm:px-8 sm:pt-16">
        <p className="text-xs font-medium uppercase tracking-[0.08em] text-[var(--text-3)]">{t('entrada.rotulo')}</p>
        <h1
          id="entrada-titulo"
          className="mt-3 text-[1.75rem] font-medium leading-tight tracking-[-0.02em] sm:text-[2.5rem]"
          style={SERIF}
        >
          {t('entrada.titulo')}
        </h1>
        <p className="mt-4 max-w-prose text-base leading-relaxed text-[var(--text-2)]">{t('entrada.descricao')}</p>
        <div className="mt-6">
          <Botoes orgslug={orgslug} />
        </div>
      </section>

      {secoes.length > 0 && (
        <section aria-labelledby="entrada-areas" className="mx-auto w-full max-w-3xl px-4 pb-10 sm:px-8">
          <h2 id="entrada-areas" className="text-xl font-medium" style={SERIF}>
            {t('entrada.areas_titulo')}
          </h2>
          <p className="mt-1 text-sm text-[var(--text-2)]">{t('entrada.areas_descricao')}</p>

          {secoes.map(({ secao, areas: itens }, i) => (
            <div key={secao} className="mt-6">
              {variasSecoes && (
                <h3 id={`entrada-secao-${i}`} className="mb-3 text-sm font-semibold text-[var(--text-3)]">
                  {tituloSecao([], t, i18n.language, secao)}
                </h3>
              )}
              <ul
                aria-labelledby={variasSecoes ? `entrada-secao-${i}` : 'entrada-areas'}
                className="grid grid-cols-1 gap-4 sm:grid-cols-2"
              >
                {itens.map((area) => (
                  <li key={area.community_uuid}>
                    <Link
                      href={getUriWithOrg(orgslug, `/community/${semPrefixo(area.community_uuid, 'community_')}`)}
                      rel="nofollow"
                      className={`block overflow-hidden rounded-xl border border-[var(--line)] bg-[var(--panel)] transition-colors hover:border-[var(--line-strong)] ${FOCO}`}
                    >
                      <div className="aspect-video w-full overflow-hidden">
                        <Capa area={area} orgUuid={org?.org_uuid} />
                      </div>
                      <div className="p-4">
                        <p className="text-base font-semibold leading-snug" dir="auto">
                          {area.name}
                        </p>
                        {area.frase && (
                          <p className="mt-1 text-sm leading-snug text-[var(--text-2)]" dir="auto">
                            {area.frase}
                          </p>
                        )}
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      )}

      <section
        aria-labelledby="entrada-convite"
        className="mx-auto mb-10 w-full max-w-3xl px-4 sm:px-8"
      >
        <div className="rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5">
          <h2 id="entrada-convite" className="mb-4 text-base font-medium">
            {t('entrada.convite_fim')}
          </h2>
          <Botoes orgslug={orgslug} />
        </div>
      </section>
    </div>
  )
}
