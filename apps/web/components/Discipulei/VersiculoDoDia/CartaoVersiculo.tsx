'use client'

/**
 * "Versículo do dia" na tela Hoje: a API dá só a referência; o texto vem na
 * versão da própria pessoa, pelo mesmo caminho do cartão da passagem.
 */

import React from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { getUriWithOrg } from '@services/config/config'
import { obterVersiculoDoDia } from '@services/biblia/versiculoDoDia'
import { rotuloVerso } from '@/lib/biblia/fontes'
import { codigoReferencia, formatarReferencia, lerCodigoReferencia } from '@/lib/biblia/referencias'
import { versaoPorId } from '@/lib/biblia/versoes'
import { dataLocal } from '@/lib/caderno/conteudo'
import { diaBrasilia, urlLeitor, urlTcdComCitacao } from '@/lib/discipulei/passagem'
import { useBibliaIdioma, useNomesLivros } from '@components/Biblia/useBibliaIdioma'
import { useTextoDoTrecho } from '@components/Biblia/useTextoDoTrecho'
import { useOrg } from '@components/Contexts/OrgContext'
import { BOTAO_SECUNDARIO, SERIF } from '@components/Discipulei/Navegacao/estilos'

/** Mesma altura mínima no placeholder e no cartão, para a página não pular. */
const CARTAO = 'min-h-[9rem] rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5'

const BOTAO = `${BOTAO_SECUNDARIO} min-h-11 rounded-full! px-5 text-sm`

export function CartaoVersiculo({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  const org = useOrg() as any
  const orgslug: string = org?.slug ?? ''
  const { data, isError } = useQuery({
    queryKey: ['discipulei', 'versiculo-do-dia', diaBrasilia()],
    queryFn: obterVersiculoDoDia,
    staleTime: 60 * 60 * 1000,
    refetchOnWindowFocus: true,
    retry: 1,
  })
  const referencia = lerCodigoReferencia(data?.ref)
  const { texto } = useTextoDoTrecho(data?.ref)
  // nome do livro no idioma da interface, como no cartão da passagem
  const { versaoPadrao, montado } = useBibliaIdioma()
  const nomes = useNomesLivros(montado ? versaoPadrao : null)

  // O cartão é esperado todo dia: reserva o lugar até a referência chegar.
  if (!data) {
    return isError ? null : <div aria-hidden="true" className={`${CARTAO} animate-pulse ${className}`} />
  }
  if (!referencia) return null

  const pronto = texto.tipo === 'pronto' ? texto : null
  const info = versaoPorId(pronto?.versao)
  const capitulo = pronto?.trecho.capitulo
  const versos = pronto?.trecho.versos ?? []
  const credito = (info?.fonte === 'licenciada' || pronto?.recuou) && capitulo?.copyrightCurto
  const codigoCapitulo = codigoReferencia({ livroId: referencia.livroId, capitulo: referencia.capitulo })

  return (
    <section aria-labelledby="hoje-versiculo" className={`${CARTAO} flex flex-col ${className}`}>
      <h2 id="hoje-versiculo" className="text-xl leading-tight text-[var(--text)]" style={SERIF}>
        {t('versiculo_dia.titulo')}
      </h2>

      {texto.tipo === 'carregando' && (
        <div aria-hidden="true" className="mt-3 flex flex-col gap-2">
          {['w-full', 'w-2/3'].map((largura, i) => (
            <span key={i} className={`h-4 animate-pulse rounded bg-[var(--surface)] ${largura}`} />
          ))}
        </div>
      )}

      {pronto && (
        <p dir="auto" lang={info?.idioma} className="mt-3 text-lg leading-relaxed text-[var(--text)]" style={SERIF}>
          {versos.map((v) => (
            <span key={v.numero}>
              {versos.length > 1 && (
                <sup className="me-0.5 font-sans text-xs text-[var(--text-3)]">{rotuloVerso(capitulo, v.numero)}</sup>
              )}
              {v.texto}{' '}
            </span>
          ))}
        </p>
      )}

      <p className="mt-2 text-sm font-medium text-[var(--text-2)]">
        <bdi>{formatarReferencia(referencia, false, nomes)}</bdi>
      </p>

      {texto.tipo === 'erro' && <p className="mt-2 text-sm text-[var(--text-2)]">{t('versiculo_dia.erro_texto')}</p>}
      {pronto?.recuou && info && (
        <p className="mt-1 text-xs text-[var(--text-2)]">{t('passagem.versao_aberta', { versao: info.nome })}</p>
      )}
      {credito && <p className="mt-1 text-[0.7rem] leading-snug text-[var(--text-3)]">{credito}</p>}

      <div className="mt-auto flex flex-wrap gap-2 pt-4">
        <Link href={getUriWithOrg(orgslug, urlLeitor(codigoCapitulo))} className={BOTAO}>
          {t('versiculo_dia.ler_capitulo')}
        </Link>
        {pronto && (
          <Link
            href={getUriWithOrg(orgslug, urlTcdComCitacao(dataLocal(), data.ref, pronto.versao))}
            className={BOTAO}
          >
            {t('versiculo_dia.anotar')}
          </Link>
        )}
      </div>
    </section>
  )
}
