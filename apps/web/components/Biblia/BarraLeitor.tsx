'use client'

import React, { useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { Check, ChevronDown, Columns2, Ellipsis, Languages, Search } from 'lucide-react'
import { Highlighter } from '@phosphor-icons/react'
import { cn } from '@/lib/utils'
import type { NomesLivros, Referencia } from '@/lib/biblia/referencias'
import type { Recente } from '@/lib/biblia/recentes'
import { versaoPorId } from '@/lib/biblia/versoes'
import { CampoBuscaBiblia } from '@components/Busca/CampoBuscaBiblia'
import FolhaResponsiva, { useFecharFolha } from '@components/Discipulei/Folha/FolhaResponsiva'
import { useDadosNav } from '@components/Discipulei/Navegacao/useDadosNav'
import { BOTAO_ICONE, BOTAO_SECUNDARIO, FOCO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { OutrasTraducoes } from './OutrasTraducoes'
import SeletorCapitulo from './SeletorCapitulo'
import { SeletorVersao } from './SeletorVersao'

/**
 * Barra do leitor da Bíblia: versão, busca, ⋯ e, para visitante, Entrar; no
 * computador, também "livro e capítulo" (no celular esse caminho é a pílula de
 * baixo). Fica grudada no topo, abaixo da faixa "Entrar na organização"
 * (--topo-faixa, do ShellDiscipulei). Abaixo de lg ocupa o lugar da
 * BarraSuperior do app e entra no modo imersivo como ela.
 */

export interface BarraLeitorProps {
  /** "João 3", no computador. */
  rotuloCapitulo: string
  livroId: string
  capitulo: number
  nomes?: NomesLivros | null
  /** O seletor de livro e capítulo é controlado por quem usa a barra. */
  capituloAberto: boolean
  aoMudarCapituloAberto: (a: boolean) => void
  aoEscolherCapitulo: (r: Recente) => void
  versaoA: string
  versaoB: string | null
  aoMudarVersao: (id: string) => void
  /** "" desliga a comparação. */
  aoMudarComparar: (id: string) => void
  mostrarOriginal: boolean
  aoAlternarOriginal: () => void
  /** Ausente para visitante: o item some do ⋯. */
  aoAbrirDestaques?: () => void
  referenciaPassagem: Referencia
  hrefEntrar: string
}

const PILULA =
  'min-h-11 w-auto min-w-0 rounded-full border-[var(--line-strong)] bg-transparent font-serif text-base'

const LINHA =
  'flex min-h-12 w-full items-center gap-3 rounded-lg px-3 text-start text-[15px] text-[var(--text)] hover:bg-[var(--surface)]'

export function BarraLeitor({
  rotuloCapitulo,
  livroId,
  capitulo,
  nomes,
  capituloAberto,
  aoMudarCapituloAberto,
  aoEscolherCapitulo,
  versaoA,
  versaoB,
  aoMudarVersao,
  aoMudarComparar,
  mostrarOriginal,
  aoAlternarOriginal,
  aoAbrirDestaques,
  referenciaPassagem,
  hrefEntrar,
}: BarraLeitorProps) {
  const { t } = useTranslation()
  const { status } = useDadosNav()
  const [buscaAberta, setBuscaAberta] = useState(false)
  const [menuAberto, setMenuAberto] = useState(false)

  const sigla = (id: string) => versaoPorId(id)?.sigla ?? id.toUpperCase()
  const siglas = versaoB ? `${sigla(versaoA)} · ${sigla(versaoB)}` : sigla(versaoA)

  return (
    <div
      data-barra-imersiva="superior"
      className="sticky border-b border-[var(--line)] bg-[var(--panel)] text-[var(--text)]"
      style={{
        top: 'var(--topo-faixa, 0px)',
        zIndex: 'var(--z-nav)',
        // Como na BarraSuperior: sobe sobre o recuo de área segura do <body> e
        // o preenche com o próprio fundo (app instalado, relógio do iPhone).
        marginTop: 'calc(-1 * env(safe-area-inset-top, 0px))',
        paddingTop: 'env(safe-area-inset-top, 0px)',
      }}
    >
      {/* Alinhada à coluna do texto do leitor. */}
      <div
        className={cn(
          'mx-auto flex h-14 w-full items-center gap-1 px-2 sm:px-4',
          versaoB ? 'max-w-[1040px]' : 'max-w-[680px]',
        )}
      >
        <SeletorCapitulo
          aberto={capituloAberto}
          aoMudar={aoMudarCapituloAberto}
          livroId={livroId}
          capitulo={capitulo}
          nomes={nomes}
          aoEscolher={aoEscolherCapitulo}
          ancora={
            <button
              type="button"
              onClick={() => aoMudarCapituloAberto(true)}
              aria-haspopup="dialog"
              aria-expanded={capituloAberto}
              aria-label={`${t('biblia.livro_capitulo')}: ${rotuloCapitulo}`}
              className={cn(
                'hidden min-h-11 min-w-0 items-center gap-1.5 rounded-full border border-[var(--line-strong)] px-4 text-base hover:bg-[var(--surface)] lg:inline-flex',
                FOCO,
              )}
              style={SERIF}
            >
              <bdi className="truncate">{rotuloCapitulo}</bdi>
              <ChevronDown size={16} aria-hidden="true" className="shrink-0 text-[var(--text-2)]" />
            </button>
          }
        />

        <SeletorVersao
          rotulo={t('biblia.versao')}
          className={PILULA}
          valor={versaoA}
          onChange={aoMudarVersao}
          gatilho={{ texto: siglas, nome: `${t('biblia.versao')}: ${siglas}` }}
        />

        <div className="ms-auto flex shrink-0 items-center gap-1">
          <FolhaResponsiva
            aberto={buscaAberta}
            aoMudar={setBuscaAberta}
            titulo={t('busca.buscar_na_biblia')}
            compacta="computador"
            ancora={
              <button
                type="button"
                onClick={() => setBuscaAberta(true)}
                aria-haspopup="dialog"
                aria-expanded={buscaAberta}
                aria-label={t('busca.buscar_na_biblia')}
                className={BOTAO_ICONE}
              >
                <Search size={22} aria-hidden="true" />
              </button>
            }
          >
            <Busca versao={versaoA} />
          </FolhaResponsiva>

          <FolhaResponsiva
            aberto={menuAberto}
            aoMudar={setMenuAberto}
            titulo={t('biblia.mais_opcoes')}
            compacta="sempre"
            ancora={
              <button
                type="button"
                onClick={() => setMenuAberto(true)}
                aria-haspopup="dialog"
                aria-expanded={menuAberto}
                aria-label={t('biblia.mais_opcoes')}
                data-gatilho-menu=""
                className={BOTAO_ICONE}
              >
                <Ellipsis size={22} aria-hidden="true" />
              </button>
            }
          >
            <Menu
              versaoA={versaoA}
              versaoB={versaoB}
              aoMudarComparar={aoMudarComparar}
              mostrarOriginal={mostrarOriginal}
              aoAlternarOriginal={aoAlternarOriginal}
              aoAbrirDestaques={aoAbrirDestaques}
              referenciaPassagem={referenciaPassagem}
            />
          </FolhaResponsiva>

          {/* Só quando se sabe que é visitante: carregando não reserva espaço,
              e quem tem sessão nunca vê o botão piscar. */}
          {status === 'unauthenticated' ? (
            <Link
              href={hrefEntrar}
              className={cn(BOTAO_SECUNDARIO, 'ms-1 min-h-11 shrink-0 rounded-full px-4 text-sm')}
            >
              {t('auth.login')}
            </Link>
          ) : null}
        </div>
      </div>
    </div>
  )
}

function Busca({ versao }: { versao: string }) {
  // Fecha antes de navegar, para o router não disputar o histórico da folha.
  const fechar = useFecharFolha()
  // A folha corta o que passa da altura: com as buscas recentes, rola aqui dentro.
  return (
    <div className="min-h-0 overflow-y-auto overscroll-contain px-4 pb-4 pt-3">
      <CampoBuscaBiblia versao={versao} focoInicial aoNavegar={fechar} />
    </div>
  )
}

function Menu({
  versaoA,
  versaoB,
  aoMudarComparar,
  mostrarOriginal,
  aoAlternarOriginal,
  aoAbrirDestaques,
  referenciaPassagem,
}: Pick<
  BarraLeitorProps,
  | 'versaoA'
  | 'versaoB'
  | 'aoMudarComparar'
  | 'mostrarOriginal'
  | 'aoAlternarOriginal'
  | 'aoAbrirDestaques'
  | 'referenciaPassagem'
>) {
  const { t } = useTranslation()
  const fechar = useFecharFolha()
  const comparando = versaoB
    ? `${t('biblia.comparar_com')}: ${versaoPorId(versaoB)?.sigla ?? versaoB}`
    : `${t('biblia.comparar_com')}…`

  return (
    <div className="min-h-0 overflow-y-auto overscroll-contain p-2">
      <SeletorVersao
        rotulo={t('biblia.comparar_com')}
        className={cn(LINHA, 'border-transparent bg-transparent')}
        valor={versaoB ?? ''}
        opcaoVazia={t('biblia.nao_comparar')}
        excluir={versaoA}
        onChange={(id) => fechar(() => aoMudarComparar(id))}
        gatilho={{ texto: comparando, nome: comparando, icone: <Columns2 size={18} aria-hidden="true" className="shrink-0" /> }}
      />
      <button type="button" aria-pressed={mostrarOriginal} onClick={aoAlternarOriginal} className={cn(LINHA, FOCO)}>
        <Languages size={18} aria-hidden="true" className="shrink-0" />
        <span className="min-w-0 flex-1">{t('biblia.mostrar_original')}</span>
        <Check size={18} aria-hidden="true" className={cn('shrink-0', mostrarOriginal ? 'opacity-100' : 'opacity-0')} />
      </button>
      {aoAbrirDestaques ? (
        <button type="button" onClick={() => fechar(aoAbrirDestaques)} className={cn(LINHA, FOCO)}>
          <Highlighter size={18} aria-hidden="true" className="shrink-0" />
          {t('biblia.meus_destaques')}
        </button>
      ) : null}
      {/* O link abre em aba nova: a folha fecha depois, para não cancelar o clique. */}
      <div
        className="mt-1 border-t border-[var(--line)] pt-1"
        onClick={(e) => {
          if ((e.target as HTMLElement).closest('a')) window.setTimeout(() => fechar(), 0)
        }}
      >
        <OutrasTraducoes referencia={referenciaPassagem} emLista />
      </div>
    </div>
  )
}

export default BarraLeitor
