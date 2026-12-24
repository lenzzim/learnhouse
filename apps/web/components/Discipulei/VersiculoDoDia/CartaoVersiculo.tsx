'use client'

/**
 * "Versículo do dia" na tela Hoje: a API dá só a referência; o texto vem na
 * versão da própria pessoa, pelo mesmo caminho do cartão da passagem.
 */

import React, { useEffect, useState } from 'react'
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

const CARTAO = 'rounded-2xl border border-[var(--line)] bg-[var(--panel)] p-5'

/**
 * Reserva do versículo, igual carregando e pronto, para a página não pular:
 * linhas de text-lg leading-relaxed (1,828125rem), 4 no celular e 2 do `sm`
 * para cima, o que cabe um ou dois versículos.
 */
const VERSO = 'mt-3 min-h-[7.3125rem] sm:min-h-[3.65625rem]'

/** Os dois dias de que o cartão depende: o do versículo e o local, do TCD. */
const diasAgora = () => `${diaBrasilia()} ${dataLocal()}`

function LinhasDoVerso() {
  return (
    <div aria-hidden="true" className={`${VERSO} flex animate-pulse flex-col gap-3`}>
      {['w-full', 'w-11/12', 'w-2/3 sm:hidden'].map((largura) => (
        <span key={largura} className={`h-4 rounded bg-[var(--surface)] ${largura}`} />
      ))}
    </div>
  )
}

/** Versão licenciada traz uma linha de crédito: reservada desde o esqueleto. */
function LinhaDoCredito() {
  return <span aria-hidden="true" className="mt-1 block h-[0.9625rem]" />
}

/** O cartão sem conteúdo: título, versículo, referência e botões, nas alturas reais. */
function Esqueleto({ className, licenciada }: { className: string; licenciada: boolean }) {
  return (
    <div aria-hidden="true" className={`${CARTAO} flex flex-col ${className}`}>
      <span className="h-[1.5625rem] w-40 animate-pulse rounded bg-[var(--surface)]" />
      <LinhasDoVerso />
      <span className="mt-2 h-5 w-24 animate-pulse rounded bg-[var(--surface)]" />
      {licenciada && <LinhaDoCredito />}
      <div className="mt-auto flex flex-wrap gap-2 pt-4">
        {/* larguras dos botões reais: maiores que isso quebram em duas linhas a 360 px */}
        {[{ botao: 'ler', largura: 'w-32' }, { botao: 'anotar', largura: 'w-24' }].map(({ botao, largura }) => (
          <span key={botao} className={`h-11 ${largura} rounded-full animate-pulse bg-[var(--surface)]`} />
        ))}
      </div>
    </div>
  )
}

const BOTAO = `${BOTAO_SECUNDARIO} min-h-11 rounded-full! px-5 text-sm`

export function CartaoVersiculo({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  const org = useOrg() as any
  const orgslug: string = org?.slug ?? ''
  // `dataUpdatedAt`/`errorUpdatedAt` são lidos para cada busca redesenhar o
  // cartão, mesmo sem mudança: o link do TCD recalcula o dia (dataLocal).
  const { data, isError, dataUpdatedAt, errorUpdatedAt } = useQuery({
    queryKey: ['discipulei', 'versiculo-do-dia', diaBrasilia()],
    queryFn: obterVersiculoDoDia,
    staleTime: 60 * 60 * 1000,
    refetchOnWindowFocus: true,
    retry: 1,
  })
  // PWA retomada depois da meia-noite: com o dado ainda fresco não há busca
  // nova, então é a virada do dia que redesenha o cartão e troca a chave.
  const [, setDias] = useState(diasAgora)
  useEffect(() => {
    const aoVoltar = () => setDias(diasAgora())
    document.addEventListener('visibilitychange', aoVoltar)
    window.addEventListener('focus', aoVoltar)
    return () => {
      document.removeEventListener('visibilitychange', aoVoltar)
      window.removeEventListener('focus', aoVoltar)
    }
  }, [])
  const referencia = lerCodigoReferencia(data?.ref)
  const { versao, texto } = useTextoDoTrecho(data?.ref)
  // nome do livro no idioma da interface, como no cartão da passagem
  const { versaoPadrao, montado } = useBibliaIdioma()
  const nomes = useNomesLivros(montado ? versaoPadrao : null)

  const licenciada = versaoPorId(versao)?.fonte === 'licenciada'

  // O cartão é esperado todo dia: reserva o lugar até a referência chegar.
  if (!data) {
    if (isError) return null
    return <Esqueleto className={className} licenciada={licenciada} />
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

      {texto.tipo === 'carregando' && <LinhasDoVerso />}

      {pronto && (
        <p dir="auto" lang={info?.idioma} className={`${VERSO} text-lg leading-relaxed text-[var(--text)]`} style={SERIF}>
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
      {texto.tipo === 'carregando' && licenciada && <LinhaDoCredito />}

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
