'use client'

import React, { useEffect, useId, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { ChevronDown, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { cn } from '@/lib/utils'
import { LIVROS, livroPorId, type NomesLivros } from '@/lib/biblia/referencias'
import { CHAVE_RECENTES, lerRecentes, type Recente } from '@/lib/biblia/recentes'
import { revelar } from '@/lib/discipulei/revelar'
import { agruparOpcoes, filtrarOpcoes, type OpcaoSeletor } from '@/lib/discipulei/seletor'
import FolhaResponsiva, { useFecharFolha } from '@components/Discipulei/Folha/FolhaResponsiva'
import { FOCO } from '@components/Discipulei/Navegacao/estilos'

/**
 * Seletor único de livro e capítulo: recentes, busca e a lista de livros em
 * acordeão, com a grade de capítulos embaixo do livro aberto.
 */

export interface SeletorCapituloProps {
  aberto: boolean
  aoMudar: (a: boolean) => void
  livroId: string
  capitulo: number
  nomes?: NomesLivros | null
  aoEscolher: (r: Recente) => void
  /** Gatilho de computador; o popover se prende a ele. */
  ancora?: React.ReactNode
}

export default function SeletorCapitulo({ aberto, aoMudar, ancora, ...conteudo }: SeletorCapituloProps) {
  const { t } = useTranslation()
  return (
    <FolhaResponsiva aberto={aberto} aoMudar={aoMudar} titulo={t('biblia.livro')} ancora={ancora}>
      <Conteudo {...conteudo} />
    </FolhaResponsiva>
  )
}

function lerDoAparelho(): Recente[] {
  try {
    return lerRecentes(window.localStorage.getItem(CHAVE_RECENTES))
  } catch {
    // Armazenamento bloqueado (modo privado): sem recentes.
    return []
  }
}

/** Só existe com a folha aberta: cada abertura começa do zero. */
function Conteudo({
  livroId,
  capitulo,
  nomes,
  aoEscolher,
}: Pick<SeletorCapituloProps, 'livroId' | 'capitulo' | 'nomes' | 'aoEscolher'>) {
  const { t } = useTranslation()
  const fechar = useFecharFolha()
  const base = useId()
  const listaRef = useRef<HTMLDivElement | null>(null)
  const atualRef = useRef<HTMLButtonElement | null>(null)

  const [recentes] = useState(lerDoAparelho)
  const [termo, setTermo] = useState('')
  const [expandido, setExpandido] = useState<string | null>(livroId)
  // A grade que já vem aberta não anima: a rolagem precisa da altura final.
  const [animar, setAnimar] = useState(false)

  const nomeLivro = (id: string) => nomes?.[id]?.nome ?? livroPorId(id)?.nome ?? id

  const opcoes: OpcaoSeletor[] = LIVROS.map((l) => ({
    valor: l.id,
    rotulo: nomeLivro(l.id),
    grupo: t(l.testamento === 'AT' ? 'biblia.antigo_testamento' : 'biblia.novo_testamento'),
  }))
  const grupos = agruparOpcoes(filtrarOpcoes(opcoes, termo))

  useEffect(() => {
    const rolar = () => atualRef.current?.scrollIntoView({ block: 'start' })
    rolar()
    // O popover só ganha a altura final depois de posicionado.
    const quadro = requestAnimationFrame(rolar)
    return () => cancelAnimationFrame(quadro)
  }, [])

  function escolher(r: Recente) {
    fechar(() => aoEscolher(r))
  }

  function alternar(id: string, botao: HTMLElement) {
    const antes = botao.getBoundingClientRect().top
    const abrindo = expandido !== id
    flushSync(() => {
      setAnimar(true)
      setExpandido((atual) => (atual === id ? null : id))
    })
    // Fechar a grade de um livro acima não pode tirar do lugar o livro tocado.
    if (listaRef.current) listaRef.current.scrollTop += botao.getBoundingClientRect().top - antes
    // Livro perto da borda de baixo: a grade abriria fora da tela. O pai é o
    // livro inteiro, então o nome continua à vista quando a grade não cabe.
    const livro = botao.parentElement
    if (abrindo && livro) void revelar(livro, window.matchMedia('(prefers-reduced-motion: reduce)').matches)
  }

  function mudarTermo(v: string) {
    setTermo(v)
    if (listaRef.current) listaRef.current.scrollTop = 0
  }

  return (
    <>
      {recentes.length > 0 ? (
        <div role="group" aria-labelledby={`${base}-recentes`} className="shrink-0 pt-2">
          <div id={`${base}-recentes`} className="px-5 text-xs font-semibold uppercase tracking-wide text-[var(--text-3)]">
            {t('biblia.recentes')}
          </div>
          {/* Uma linha que desliza no toque; no computador, sem gesto, quebra. */}
          <div className="flex gap-2 overflow-x-auto px-4 py-2 [scrollbar-width:none] lg:flex-wrap">
            {recentes.map((r) => (
              <button
                key={`${r.livroId}.${r.capitulo}`}
                type="button"
                onClick={() => escolher(r)}
                className={cn(
                  'inline-flex min-h-11 shrink-0 items-center rounded-full border border-[var(--line-strong)] px-4 text-sm tabular-nums text-[var(--text)] transition-colors hover:bg-[var(--surface)]',
                  FOCO,
                )}
              >
                {/* bdi: "1 Coríntios" não vira "Coríntios 1" em árabe. */}
                <bdi>
                  {nomeLivro(r.livroId)} {r.capitulo}
                </bdi>
              </button>
            ))}
          </div>
        </div>
      ) : null}

      <div className="shrink-0 px-3 pb-2 pt-2">
        <div className="flex min-h-11 items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--surface)] px-4 focus-within:border-[var(--text)]">
          <Search size={16} aria-hidden="true" className="shrink-0 text-[var(--text-3)]" />
          <input
            data-foco-inicial=""
            type="text"
            aria-label={t('seletor.buscar')}
            placeholder={t('seletor.buscar')}
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            enterKeyHint="search"
            value={termo}
            onChange={(e) => mudarTermo(e.target.value)}
            // `!`: o tema escuro pinta todo input e todo :focus-visible
            // (discipulei-dark.css, fora de camada); aqui o campo é a pílula.
            className="min-w-0 flex-1 border-0 bg-transparent! text-[15px] text-[var(--text)] outline-none! placeholder:text-[var(--text-3)]"
          />
        </div>
      </div>

      <div ref={listaRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3 pb-3">
        {grupos.map((g, gi) => (
          <div key={g.grupo} role="group" aria-labelledby={`${base}-grupo-${gi}`}>
            <div
              id={`${base}-grupo-${gi}`}
              className="px-3 pb-1 pt-3 text-xs font-semibold uppercase tracking-wide text-[var(--text-3)]"
            >
              {g.grupo}
            </div>
            {g.opcoes.map((o) => {
              const aberto = expandido === o.valor
              const atual = o.valor === livroId
              const idGrade = `${base}-grade-${o.valor}`
              return (
                <div key={o.valor}>
                  <button
                    ref={atual ? atualRef : undefined}
                    type="button"
                    aria-expanded={aberto}
                    aria-controls={aberto ? idGrade : undefined}
                    aria-current={atual ? 'true' : undefined}
                    onClick={(e) => alternar(o.valor, e.currentTarget)}
                    className={cn(
                      'flex min-h-12 w-full items-center gap-3 rounded-lg px-3 text-start text-[15px] text-[var(--text)] hover:bg-[var(--surface)]',
                      atual && 'bg-[var(--surface)] font-semibold',
                      FOCO,
                    )}
                  >
                    <span className="min-w-0 flex-1 truncate">
                      <bdi>{o.rotulo}</bdi>
                    </span>
                    <ChevronDown
                      size={18}
                      aria-hidden="true"
                      className={cn(
                        'shrink-0 text-[var(--text-3)] transition-transform duration-[250ms] motion-reduce:transition-none',
                        aberto && 'rotate-180',
                      )}
                    />
                  </button>
                  {aberto ? (
                    <div
                      id={idGrade}
                      className={cn(
                        'grid grid-rows-[1fr]',
                        animar &&
                          'transition-[grid-template-rows] duration-[250ms] ease-[cubic-bezier(0.16,1,0.3,1)] starting:grid-rows-[0fr] motion-reduce:transition-none',
                      )}
                    >
                      <div className="min-h-0 overflow-hidden">
                        <div className="grid grid-cols-[repeat(auto-fill,minmax(2.75rem,1fr))] gap-1.5 px-1 py-2">
                          {livroPorId(o.valor)!.versos.map((_, i) => {
                            const marcado = atual && i + 1 === capitulo
                            return (
                              <button
                                key={i}
                                type="button"
                                aria-current={marcado ? 'page' : undefined}
                                onClick={() => escolher({ livroId: o.valor, capitulo: i + 1 })}
                                className={cn(
                                  'flex size-11 items-center justify-center justify-self-center rounded-full text-[15px] tabular-nums',
                                  marcado
                                    ? 'bg-[var(--cta-bg)] font-semibold text-[var(--cta-fg)]'
                                    : 'text-[var(--text)] hover:bg-[var(--surface)]',
                                  FOCO,
                                )}
                              >
                                {i + 1}
                              </button>
                            )
                          })}
                        </div>
                      </div>
                    </div>
                  ) : null}
                </div>
              )
            })}
          </div>
        ))}
        {grupos.length === 0 ? (
          <div role="status" className="px-4 py-6 text-center text-sm text-[var(--text-2)]">
            {t('seletor.nada_encontrado')}
          </div>
        ) : null}
      </div>
    </>
  )
}
