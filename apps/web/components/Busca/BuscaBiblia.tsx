'use client'

/**
 * Busca dentro da Bíblia (/biblia/buscar?q=&v=&t=&l=&o=&page=).
 *
 * Como nos apps bíblicos de referência: uma caixa só aceita referência
 * ("Jo 3:16" abre direto o leitor) ou palavras; todas as palavras precisam
 * estar no versículo; "frase entre aspas"; -palavra exclui; pala* pega
 * variações; filtros por testamento e livro; relevância ou ordem bíblica; os
 * termos aparecem destacados.
 *
 * Versões abertas: índice do servidor. Licenciadas: só com sessão; NVI pela
 * busca da YouVersion (o texto exibido é o da BLIVRE, com aviso, e o clique
 * abre na NVI); ARA/ARC/NTLH pela busca da API.Bible (texto licenciado
 * exibido com o crédito; FUMS reportado). Sem acesso, recua para a aberta.
 */
import React, { useEffect, useMemo, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { useTranslation } from 'react-i18next'
import { ChevronLeft, ChevronRight, Search } from 'lucide-react'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useOrg } from '@components/Contexts/OrgContext'
import { getUriWithOrg } from '@services/config/config'
import { searchBible } from '@services/search/search'
import { livrosDoTestamento } from '@/lib/biblia/consulta'
import { VERSOES, VERSOES_LICENCIADAS, versaoPorId } from '@/lib/biblia/versoes'
import { reportarFums } from '@/lib/biblia/fums'
import { useBibliaIdioma } from '@components/Biblia/useBibliaIdioma'
import Seletor, { type OpcaoSeletor } from '@components/Discipulei/Seletor/Seletor'
import { ListaVersiculos, type BibliaResultadoApi } from './ResultadosBiblicos'
import { gravarBuscaNoAparelho } from '@/lib/biblia/buscasRecentes'

const POR_PAGINA = 20
// Licenciadas oferecidas na busca (as opcionais da YouVersion ficam de fora)
const LICENCIADAS_BUSCA = new Set(['nvi', 'ara', 'arc', 'ntlh', 'rc69', 'niv', 'nkjv'])

const CAMPO =
  'h-11 min-w-0 font-normal normal-case tracking-normal rounded-lg border border-[var(--line)] bg-[var(--panel)] px-3 text-sm text-[var(--text)] focus:border-[var(--line-strong)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]'

export default function BuscaBiblia() {
  const { t } = useTranslation()
  const router = useRouter()
  const params = useSearchParams()
  const org = useOrg() as any
  const session = useLHSession() as any
  const { versaoPadrao, montado } = useBibliaIdioma()
  const token = session?.data?.tokens?.access_token

  const q = params.get('q') ?? ''
  const v = params.get('v') || (montado ? versaoPadrao : '')
  const testamento = (params.get('t') ?? '') as '' | 'AT' | 'NT'
  const livro = params.get('l') ?? ''
  const ordem = params.get('o') === 'canonica' ? 'canonica' : 'relevancia'
  const soNaVersao = params.get('e') === 'versao'
  // x=1: só as palavras digitadas (desliga a busca por tema)
  const exato = params.get('x') === '1'
  const pagina = Math.max(1, parseInt(params.get('page') ?? '1', 10) || 1)

  const [entrada, setEntrada] = useState(q)
  const [res, setRes] = useState<BibliaResultadoApi | null>(null)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState(false)

  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setEntrada(q), [q])

  const slug = org?.slug ?? ''
  const atualizar = (mudancas: Record<string, string | number | null>) => {
    const prox = new URLSearchParams(Array.from(params.entries()))
    for (const [k, val] of Object.entries(mudancas)) {
      if (val === null || val === '') prox.delete(k)
      else prox.set(k, String(val))
    }
    router.push(`?${prox.toString()}`)
  }

  useEffect(() => {
    if (q.trim().length < 2 || !v) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setRes(null)
      return
    }
    let cancelado = false
    setCarregando(true)
    setErro(false)
    searchBible(
      { query: q, versao: v, testamento, livro, ordem, escopo: soNaVersao ? 'versao' : 'todas', exato, page: pagina, limit: POR_PAGINA },
      token,
    )
      .then((r) => {
        if (cancelado) return
        if (!r?.success) {
          setErro(true)
          setRes(null)
          return
        }
        const dados = r.data as BibliaResultadoApi
        if (dados.referencia) {
          // referência: direto para a passagem (sem deixar a busca no histórico)
          router.replace(getUriWithOrg(slug, `/biblia?ref=${encodeURIComponent(dados.referencia)}&v=${encodeURIComponent(v)}`))
          return
        }
        setRes(dados)
      })
      .catch(() => {
        if (!cancelado) setErro(true)
      })
      .finally(() => {
        if (!cancelado) setCarregando(false)
      })
    return () => {
      cancelado = true
    }
  }, [q, v, testamento, livro, ordem, soNaVersao, exato, pagina, token, slug, router])

  // FUMS: a API.Bible pede o relatório de cada exibição de texto licenciado
  useEffect(() => {
    if (res?.fums) reportarFums([res.fums])
  }, [res?.fums])

  const livros = useMemo(() => livrosDoTestamento(testamento), [testamento])
  const opcoesVersao: OpcaoSeletor[] = [
    ...VERSOES.map((x) => ({ valor: x.id, rotulo: `${x.sigla} — ${x.nome}`, grupo: t('busca.versoes_abertas') })),
    ...VERSOES_LICENCIADAS.filter((x) => LICENCIADAS_BUSCA.has(x.id)).map((x) => ({
      valor: x.id,
      rotulo: `${x.sigla} — ${x.nome}`,
      grupo: t('biblia.grupo_licenciadas'),
    })),
  ]
  const opcoesTestamento: OpcaoSeletor[] = [
    { valor: '', rotulo: t('busca.toda_biblia') },
    { valor: 'AT', rotulo: t('biblia.antigo_testamento') },
    { valor: 'NT', rotulo: t('biblia.novo_testamento') },
  ]
  const opcoesLivro: OpcaoSeletor[] = [
    { valor: '', rotulo: t('busca.todos_livros') },
    ...livros.map((l) => ({ valor: l.id, rotulo: l.nome })),
  ]
  const opcoesOrdem: OpcaoSeletor[] = [
    { valor: 'relevancia', rotulo: t('busca.relevancia') },
    { valor: 'canonica', rotulo: t('busca.ordem_biblica') },
  ]
  const versaoPedida = versaoPorId(res?.versao ?? v)
  const versaoTexto = versaoPorId(res?.versao_texto ?? v)
  const totalPaginas = res ? Math.max(1, Math.ceil(res.total / POR_PAGINA)) : 1

  const hrefVersiculo = (codigo: string) =>
    getUriWithOrg(slug, `/biblia?ref=${encodeURIComponent(codigo)}&v=${encodeURIComponent(res?.versao ?? v)}`)

  const enviar = (e: React.FormEvent) => {
    e.preventDefault()
    const texto = entrada.trim()
    if (!texto) return
    gravarBuscaNoAparelho(texto)
    atualizar({ q: texto, page: null, v })
  }

  return (
    <div className="mx-auto w-full max-w-[760px] px-4 pb-16 pt-6 text-[var(--text)] sm:pt-10">
      <h1 className="mb-1 text-3xl">{t('busca.buscar_na_biblia')}</h1>
      <p className="mb-5 text-sm text-[var(--text-2)]">{t('busca.biblia_dica')}</p>

      <form role="search" onSubmit={enviar} className="flex flex-col gap-3">
        <div className="relative">
          <label htmlFor="busca-biblia" className="sr-only">
            {t('busca.buscar_na_biblia')}
          </label>
          <input
            id="busca-biblia"
            type="search"
            value={entrada}
            onChange={(e) => setEntrada(e.target.value)}
            placeholder={t('busca.biblia_placeholder')}
            enterKeyHint="search"
            className="h-12 w-full rounded-xl border border-[var(--line)] bg-[var(--panel)] pe-14 ps-4 text-base text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--line-strong)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)]"
          />
          <button
            type="submit"
            aria-label={t('busca.buscar')}
            className="absolute inset-y-1 end-1 flex w-11 items-center justify-center rounded-lg bg-black text-white"
          >
            <Search size={18} aria-hidden="true" />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <div className="col-span-2 sm:col-span-1 flex flex-col gap-1 text-[11px] font-medium uppercase tracking-wider text-[var(--text-2)]">
            {t('busca.versao')}
            <Seletor
              rotulo={t('busca.versao')}
              className={CAMPO}
              valor={v}
              opcoes={opcoesVersao}
              disposicao="lista"
              busca
              onMudar={(id) => atualizar({ v: id, page: null })}
            />
          </div>
          <div className="flex flex-col gap-1 text-[11px] font-medium uppercase tracking-wider text-[var(--text-2)]">
            {t('busca.testamento')}
            <Seletor
              rotulo={t('busca.testamento')}
              className={CAMPO}
              valor={testamento}
              opcoes={opcoesTestamento}
              disposicao="lista"
              onMudar={(id) => atualizar({ t: id, l: null, page: null })}
            />
          </div>
          <div className="flex flex-col gap-1 text-[11px] font-medium uppercase tracking-wider text-[var(--text-2)]">
            {t('busca.livro')}
            <Seletor
              rotulo={t('busca.livro')}
              className={CAMPO}
              valor={livro}
              opcoes={opcoesLivro}
              disposicao="lista"
              busca
              onMudar={(id) => atualizar({ l: id, page: null })}
            />
          </div>
          <div className="flex flex-col gap-1 text-[11px] font-medium uppercase tracking-wider text-[var(--text-2)]">
            {t('busca.ordem')}
            <Seletor
              rotulo={t('busca.ordem')}
              className={CAMPO}
              valor={ordem}
              opcoes={opcoesOrdem}
              disposicao="lista"
              onMudar={(id) => atualizar({ o: id === 'canonica' ? 'canonica' : null, page: null })}
            />
          </div>
        </div>

        {/* padrão: todas as versões abertas (pt, en, es); marcada, só a escolhida */}
        <label className="inline-flex min-h-11 cursor-pointer items-center gap-2 self-start text-sm text-[var(--text-2)]">
          <input
            type="checkbox"
            checked={soNaVersao}
            onChange={(e) => atualizar({ e: e.target.checked ? 'versao' : null, page: null })}
            className="size-4 accent-black"
          />
          {t('busca.so_na_versao', { versao: versaoPorId(v)?.sigla ?? v.toUpperCase() })}
        </label>
      </form>

      <div className="mt-6" aria-live="polite" aria-busy={carregando}>
        {!q.trim() ? null : carregando ? (
          <p className="py-10 text-center text-sm text-[var(--text-2)]">{t('busca.buscando')}</p>
        ) : erro ? (
          <p className="py-10 text-center text-sm text-[var(--text-2)]">{t('busca.erro')}</p>
        ) : res && res.total === 0 ? (
          <p className="py-10 text-center text-sm text-[var(--text-2)]">{t('busca.biblia_vazia', { query: q })}</p>
        ) : res ? (
          <>
            {res.tema && res.tema.length > 0 && (
              <div className="mb-3 flex flex-wrap items-center gap-x-3 rounded-lg border border-[var(--line)] bg-[var(--surface)] px-3 text-xs text-[var(--text-2)]">
                {res.por_tema ? (
                  <>
                    <p className="py-2">
                      <bdi>{t('busca.por_tema', { temas: res.tema.map((id) => t(`busca.temas.${id}`)).join(' · ') })}</bdi>
                    </p>
                    <button
                      type="button"
                      onClick={() => atualizar({ x: '1', page: null })}
                      className="min-h-11 font-medium text-[var(--text)] underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-[var(--focus)]"
                    >
                      {t('busca.so_as_palavras')}
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    onClick={() => atualizar({ x: null, page: null })}
                    className="min-h-11 text-start font-medium text-[var(--text)] underline underline-offset-2 focus-visible:outline-2 focus-visible:outline-[var(--focus)]"
                  >
                    <bdi>{t('busca.buscar_por_tema', { temas: res.tema.map((id) => t(`busca.temas.${id}`)).join(' · ') })}</bdi>
                  </button>
                )}
              </div>
            )}
            <p className="mb-3 text-xs text-[var(--text-2)]">
              {t('busca.n_versiculos', { count: res.total })}
              {versaoPedida ? ` · ${versaoPedida.sigla}` : ''}
            </p>
            {res.recuo && versaoPedida && versaoTexto && (
              <p className="mb-3 rounded-lg border border-[var(--line)] bg-[var(--surface)] px-3 py-2 text-xs text-[var(--text-2)]">
                {t(res.provedor === 'youversion' ? 'busca.recuo_youversion' : 'busca.recuo_aberta', {
                  versao: versaoPedida.sigla,
                  texto: versaoTexto.sigla,
                })}
              </p>
            )}
            <ListaVersiculos resultado={res} hrefVersiculo={(x) => hrefVersiculo(x.codigo)} />

            {totalPaginas > 1 && (
              <nav className="mt-6 flex items-center justify-between gap-2" aria-label={t('busca.paginacao')}>
                <button
                  type="button"
                  disabled={pagina <= 1}
                  onClick={() => atualizar({ page: pagina - 1 })}
                  className="inline-flex min-h-11 items-center gap-1 rounded-lg px-3 text-sm text-[var(--text-2)] hover:bg-[var(--surface)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <ChevronLeft size={16} aria-hidden="true" className="rtl:rotate-180" />
                  {t('search.previous')}
                </button>
                <span className="text-xs text-[var(--text-3)]">
                  {t('busca.pagina_de', { pagina, total: totalPaginas })}
                </span>
                <button
                  type="button"
                  disabled={pagina >= totalPaginas}
                  onClick={() => atualizar({ page: pagina + 1 })}
                  className="inline-flex min-h-11 items-center gap-1 rounded-lg px-3 text-sm text-[var(--text-2)] hover:bg-[var(--surface)] disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {t('search.next')}
                  <ChevronRight size={16} aria-hidden="true" className="rtl:rotate-180" />
                </button>
              </nav>
            )}

            <p className="mt-6 text-[11px] leading-relaxed text-[var(--text-3)]">
              {res.copyright || (versaoTexto ? t(`biblia.creditos.${versaoTexto.id}`, { defaultValue: versaoTexto.credito }) : '')}
            </p>
          </>
        ) : null}
      </div>
    </div>
  )
}
