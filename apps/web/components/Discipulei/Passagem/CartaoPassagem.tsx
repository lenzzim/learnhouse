'use client'

/**
 * "Passagem de hoje" na tela Hoje: o trecho na versão da própria pessoa, a
 * pergunta, "Anotar" e "Conversar". O texto bíblico vem pelo mesmo caminho do
 * leitor (getVersesComRecuo); o cartão não guarda texto nem fala com as APIs
 * de Bíblia por conta própria.
 */

import React, { useEffect, useLayoutEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { getUriWithOrg } from '@services/config/config'
import { obterPassagemHoje } from '@services/passagem/passagem'
import { rotuloVerso } from '@/lib/biblia/fontes'
import { formatarReferencia, lerCodigoReferencia } from '@/lib/biblia/referencias'
import { versaoPorId } from '@/lib/biblia/versoes'
import { dataLocal } from '@/lib/caderno/conteudo'
import {
  chaveRespostas,
  diaBrasilia,
  esperaCartao,
  estadoDoCartao,
  lembrarCartao,
  urlLeitor,
  urlTcdComCitacao,
} from '@/lib/discipulei/passagem'
import { useBibliaIdioma, useNomesLivros } from '@components/Biblia/useBibliaIdioma'
import { useTextoDoTrecho } from '@components/Biblia/useTextoDoTrecho'
import { useOrg } from '@components/Contexts/OrgContext'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import {
  BOTAO_PRIMARIO,
  BOTAO_SECUNDARIO,
  FOCO,
  SERIF,
  caminhoDiscussao,
} from '@components/Discipulei/Navegacao/estilos'

const guarda = () => window.localStorage

/** Mesma altura mínima no placeholder e no cartão, para a página não pular. */
const CARTAO = 'min-h-[23rem] sm:min-h-72 rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5'

const LINK =
  'inline-flex min-h-11 items-center gap-1 text-sm font-medium text-[var(--text)] underline ' +
  'decoration-[var(--link-underline)] underline-offset-4 ' + FOCO

export function CartaoPassagem({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  const org = useOrg() as any
  const orgslug: string = org?.slug ?? ''
  const { autenticado, orgId, token } = useDadosNav()
  // `dataUpdatedAt`/`errorUpdatedAt` são lidos para cada busca redesenhar o
  // cartão, mesmo sem mudança: o link do TCD recalcula o dia (dataLocal).
  const { data: passagem, isError, dataUpdatedAt, errorUpdatedAt } = useQuery({
    queryKey: ['discipulei', 'passagem', 'hoje', orgId ?? 0],
    queryFn: () => obterPassagemHoje(orgId as number, token as string),
    enabled: autenticado && !!orgId && !!token,
    staleTime: 60_000,
    // PWA retomada no dia seguinte: o cartão de ontem não pode ficar.
    refetchOnWindowFocus: true,
  })
  const [esperado, setEsperado] = useState(false)
  useLayoutEffect(() => {
    if (orgId) setEsperado(esperaCartao(guarda, orgId, diaBrasilia()))
  }, [orgId])
  useEffect(() => {
    if (orgId && passagem !== undefined) lembrarCartao(guarda, orgId, diaBrasilia(), passagem !== null)
  }, [orgId, passagem, dataUpdatedAt, errorUpdatedAt])
  const { versao, texto } = useTextoDoTrecho(passagem?.ref)
  // nome do livro no idioma da interface, como no "Continue lendo"
  const { versaoPadrao, montado } = useBibliaIdioma()
  const nomes = useNomesLivros(montado ? versaoPadrao : null)

  // "Continuar no leitor" só quando o texto passou das 6 linhas.
  const paragrafo = useRef<HTMLParagraphElement>(null)
  const [cortado, setCortado] = useState(false)
  useLayoutEffect(() => {
    const el = paragrafo.current
    if (!el) {
      setCortado(false)
      return
    }
    const medir = () => setCortado(el.scrollHeight > el.clientHeight + 1)
    medir()
    if (typeof ResizeObserver === 'undefined') return
    const observador = new ResizeObserver(medir)
    observador.observe(el)
    return () => observador.disconnect()
  }, [texto])

  const estado = estadoDoCartao(passagem, isError, esperado)
  if (estado === 'nada') return null
  if (estado === 'esqueleto' || !passagem) {
    return <div aria-hidden="true" className={`${CARTAO} animate-pulse ${className}`} />
  }

  const referencia = lerCodigoReferencia(passagem.ref)
  const titulo = referencia ? formatarReferencia(referencia, false, nomes) : passagem.referencia
  const pronto = texto.tipo === 'pronto' ? texto : null
  const info = versaoPorId(pronto?.versao)
  const capitulo = pronto?.trecho.capitulo
  const versos = pronto?.trecho.versos ?? []
  const credito = (info?.fonte === 'licenciada' || pronto?.recuou) && capitulo?.copyrightCurto
  const leitor = getUriWithOrg(orgslug, urlLeitor(passagem.ref))
  const respostas = chaveRespostas(passagem.respostas)

  return (
    <section aria-labelledby="hoje-passagem" className={`${CARTAO} flex flex-col ${className}`}>
      <h2 id="hoje-passagem" className="text-xl leading-tight text-[var(--text)]" style={SERIF}>
        {t('passagem.titulo')} · <bdi>{titulo}</bdi>
      </h2>

      {texto.tipo === 'carregando' && (
        <div aria-hidden="true" className="mt-3 flex flex-col gap-2">
          {['w-full', 'w-11/12', 'w-full', 'w-2/3'].map((largura, i) => (
            <span key={i} className={`h-4 animate-pulse rounded bg-[var(--surface)] ${largura}`} />
          ))}
        </div>
      )}

      {pronto && (
        <div className="mt-3">
          <p
            ref={paragrafo}
            dir="auto"
            lang={info?.idioma}
            className={`line-clamp-6 text-lg leading-relaxed text-[var(--text)] ${
              cortado ? '[mask-image:linear-gradient(to_bottom,var(--text)_55%,transparent)]' : ''
            }`}
            style={SERIF}
          >
            {versos.map((v) => (
              <span key={v.numero}>
                {versos.length > 1 && (
                  <sup className="me-0.5 font-sans text-xs text-[var(--text-3)]">{rotuloVerso(capitulo, v.numero)}</sup>
                )}
                {v.texto}{' '}
              </span>
            ))}
          </p>
          {cortado && (
            <Link href={leitor} className={LINK}>
              {t('passagem.continuar')}
              {/* ‹ › já são espelhados pelo próprio texto em RTL. */}
              <span aria-hidden="true">›</span>
            </Link>
          )}
          {pronto.recuou && info && (
            <p className="mt-1 text-xs text-[var(--text-2)]">{t('passagem.versao_aberta', { versao: info.nome })}</p>
          )}
          {credito && <p className="mt-1 text-[0.7rem] leading-snug text-[var(--text-3)]">{credito}</p>}
        </div>
      )}

      {passagem.pergunta && (
        <p className="mt-4 border-s-2 border-[var(--line-strong)] ps-3 text-base leading-snug text-[var(--text)]">
          <bdi>{passagem.pergunta}</bdi>
        </p>
      )}

      {texto.tipo === 'erro' ? (
        <div className="mt-auto pt-4">
          <Link href={leitor} className={`${BOTAO_PRIMARIO} min-h-11 rounded-full! px-5 text-sm`}>
            {t('passagem.ler')}
          </Link>
        </div>
      ) : (
        <div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-2 pt-4">
          <div className="flex gap-2">
            <Link
              href={getUriWithOrg(orgslug, urlTcdComCitacao(dataLocal(), passagem.ref, pronto?.versao ?? versao))}
              className={`${BOTAO_SECUNDARIO} min-h-11 rounded-full! px-5 text-sm`}
            >
              {t('passagem.anotar')}
            </Link>
            <Link
              href={getUriWithOrg(orgslug, `${caminhoDiscussao(passagem.community_uuid, passagem.discussion_uuid)}#comentar`)}
              className={`${BOTAO_PRIMARIO} min-h-11 rounded-full! px-5 text-sm`}
            >
              {t('passagem.conversar')}
            </Link>
          </div>
          <p className="text-sm text-[var(--text-2)]">{t(respostas.chave, { count: respostas.count })}</p>
        </div>
      )}
    </section>
  )
}
