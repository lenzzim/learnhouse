'use client'

/**
 * Porta curta para quem não tem sessão (N59 §6.7; spec de 23/12 §7), em preto
 * e branco: abertura com foto e "Entrar" / "Criar conta", as áreas abertas a
 * todo membro (vitrine: capa, nome e frase, nunca conteúdo) e a Trilha do
 * Discipulado. Celular primeiro: uma coluna, alvos de 44px; duas colunas a
 * partir de `sm`.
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
        className="h-full w-full object-cover grayscale"
      />
    )
  }
  return <CapaArea nome={area.name} icone={area.icone} />
}

function Botoes({ orgslug }: { orgslug: string }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-3 sm:flex-row">
      <Link href={getUriWithOrg(orgslug, '/login')} className={`${BOTAO_PRIMARIO} min-h-11 rounded-full! px-6 text-sm`}>
        {t('entrada.entrar')}
      </Link>
      <Link href={getUriWithOrg(orgslug, '/signup')} className={`${BOTAO_SECUNDARIO} min-h-11 rounded-full! px-6 text-sm`}>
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
  // A palavra em destaque vai em itálico, onde quer que o idioma a ponha.
  const destaque = t('entrada.titulo_destaque')
  const titulo = t('entrada.titulo', { destaque })
  const corte = titulo.indexOf(destaque)

  return (
    <div className="bg-[var(--page)] text-[var(--text)]">
      <section aria-labelledby="entrada-titulo" className="relative isolate">
        <picture>
          <source media="(min-width: 640px)" srcSet="/discipulei/entrada.jpg" />
          <img
            src="/discipulei/entrada-celular.jpg"
            alt=""
            fetchPriority="high"
            className="absolute inset-0 -z-20 h-full w-full object-cover grayscale"
          />
        </picture>
        {/* Véu liso na cor da página: o texto passa AA sobre qualquer ponto da foto. */}
        <div aria-hidden="true" className="absolute inset-0 -z-10 bg-[var(--page)]/85" />
        <div className="mx-auto w-full max-w-3xl px-4 py-14 sm:px-8 sm:py-28">
          <p className="text-xs font-medium uppercase tracking-[0.08em] text-[var(--text-2)]">{t('entrada.rotulo')}</p>
          <h1
            id="entrada-titulo"
            className="mt-3 text-[2rem] font-medium leading-tight tracking-[-0.02em] sm:text-[3rem]"
            style={SERIF}
          >
            {corte < 0 ? (
              titulo
            ) : (
              <>
                {titulo.slice(0, corte)}
                <em>{destaque}</em>
                {titulo.slice(corte + destaque.length)}
              </>
            )}
          </h1>
          <p className="mt-4 max-w-prose text-base leading-relaxed text-[var(--text-2)]">{t('entrada.descricao')}</p>
          <div className="mt-6">
            <Botoes orgslug={orgslug} />
          </div>
        </div>
      </section>

      {secoes.length > 0 && (
        <section aria-labelledby="entrada-areas" className="mx-auto w-full max-w-3xl px-4 pt-14 sm:px-8 sm:pt-28">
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
                      className={`block overflow-hidden rounded-2xl border border-[var(--line)] bg-[var(--panel)] transition-colors hover:border-[var(--line-strong)] ${FOCO}`}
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

      <section aria-labelledby="entrada-trilha" className="mx-auto w-full max-w-3xl px-4 py-14 sm:px-8 sm:py-28">
        <h2 id="entrada-trilha" className="text-xl font-medium" style={SERIF}>
          {t('entrada.trilha_titulo')}
        </h2>
        <p className="mt-1 max-w-prose text-sm text-[var(--text-2)]">{t('entrada.trilha_texto')}</p>
        <a
          href="https://discipulei.com.br/"
          className={`mt-2 inline-flex min-h-11 items-center gap-2 text-sm font-semibold ${FOCO}`}
        >
          <span className="underline underline-offset-4">{t('entrada.trilha_link')}</span>
          <span aria-hidden="true" className="inline-block rtl:rotate-180">
            →
          </span>
        </a>
      </section>
    </div>
  )
}
