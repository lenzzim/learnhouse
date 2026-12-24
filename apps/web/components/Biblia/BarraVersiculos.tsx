'use client'
import React, { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import {
  ArrowsLeftRight,
  BookmarkSimple,
  Copy,
  DotsThree,
  Eraser,
  Highlighter,
  NotePencil,
  ShareNetwork,
  Translate,
  X,
} from '@phosphor-icons/react'
import { CORES, type Cor } from '@/lib/caderno/cores'
import { useInterfaceOculta, useMostrarInterface } from '@components/Discipulei/Navegacao/LeituraImersiva'

/**
 * Barra de ações da seleção de versículos (P0 do plano do leitor, item 1).
 * Celular: uma linha só (≤ 64px + área segura) presa embaixo, acima das abas:
 * referência · Destacar (abre as 4 cores e "remover") · copiar
 * · anotar · "⋯" (compartilhar, favoritar, comparar, original) · ✕. Com a interface oculta
 * (leitura imersiva) vira uma pílula "João 3:16-17 · 2"; tocar reabre a barra.
 * Computador: barra flutuante com tudo à vista. Destacar, favoritar e anotar
 * pedem sessão.
 */

const ALVO =
  'inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center gap-1.5 rounded-lg px-2 text-xs text-[var(--text-2)] transition-colors hover:bg-[var(--surface)] hover:text-[var(--text)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] disabled:opacity-40 lg:min-h-9 lg:min-w-9'

export interface PropsBarraVersiculos {
  /** "João 3:16-17, 19" */
  rotulo: string
  /** "Jo 3:16-17, 19": o que se vê no celular, onde o nome inteiro não cabe */
  rotuloCurto: string
  quantidade: number
  /** tom comum a todos os selecionados (null = nenhum ou misturado) */
  corAtual: Cor | null
  algumDestaque: boolean
  todosFavoritos: boolean
  logado: boolean
  hrefEntrar: string
  comparando: boolean
  originalAberto: boolean
  aoDestacar: (cor: Cor | null) => void
  aoCopiar: () => void
  aoCompartilhar: () => void
  aoAnotar: (destino: 'nota' | 'tcd') => void
  aoFavoritar: () => void
  aoComparar: () => void
  aoOriginal: () => void
  aoFechar: () => void
}

type Popover = 'cores' | 'anotar' | 'mais' | null

const ITEM_MENU =
  'flex min-h-11 w-full items-center gap-2 rounded-lg px-3 text-start text-sm text-[var(--text)] hover:bg-[var(--surface)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] aria-pressed:bg-[var(--surface)]'
const CAIXA_POPOVER =
  'absolute bottom-full end-3 z-10 mb-2 rounded-xl border border-[var(--line-strong)] bg-[var(--panel)] p-1'
// Só o celular: os itens que no computador ficam inline, com rótulo.
const SO_CELULAR = 'lg:hidden'
const SO_COMPUTADOR = 'max-lg:hidden'

export function BarraVersiculos(p: PropsBarraVersiculos) {
  const { t } = useTranslation()
  const [aberto, setAberto] = useState<Popover>(null)
  const barraRef = useRef<HTMLDivElement | null>(null)
  const oculta = useInterfaceOculta()
  const mostrarInterface = useMostrarInterface()

  // Fora de um popover: fecha (ignorando o que está dentro do Seletor, que vive num portal).
  useEffect(() => {
    if (!aberto) return
    const fora = (e: PointerEvent) => {
      const alvo = e.target as Element | null
      if (alvo?.closest?.('[data-barra-popover], [data-seletor-conteudo]')) return
      setAberto(null)
    }
    document.addEventListener('pointerdown', fora)
    return () => document.removeEventListener('pointerdown', fora)
  }, [aberto])

  // A barra some (pílula): os popovers fecham junto.
  useEffect(() => {
    // No computador a barra não recolhe (o CSS ignora o estado): o menu aberto fica.
    if (oculta && window.matchMedia('(max-width: 1023.98px)').matches) setAberto(null)
  }, [oculta])

  const alternar = (qual: Exclude<Popover, null>) => setAberto((a) => (a === qual ? null : qual))
  const pedeEntrar = !p.logado
  const contagem = t('biblia.n_selecionados', { count: p.quantidade })

  const reabrir = () => {
    mostrarInterface()
    requestAnimationFrame(() => barraRef.current?.querySelector<HTMLElement>('button, a')?.focus())
  }

  const menuAnotar = (
    <div
      role="menu"
      data-barra-popover
      aria-label={t('biblia.anotar')}
      className={`${CAIXA_POPOVER} w-60 lg:start-0 lg:end-auto`}
      style={{ boxShadow: 'var(--sombra-md)' }}
    >
      {pedeEntrar ? (
        <Link role="menuitem" href={p.hrefEntrar} className={ITEM_MENU}>
          {t('biblia.entrar_para_anotar')}
        </Link>
      ) : (
        (['nota', 'tcd'] as const).map((d) => (
          <button
            key={d}
            type="button"
            role="menuitem"
            autoFocus={d === 'nota'}
            onClick={() => {
              setAberto(null)
              p.aoAnotar(d)
            }}
            className={ITEM_MENU}
          >
            {d === 'nota' ? t('biblia.anotar_nova_nota') : t('biblia.anotar_tcd_hoje')}
          </button>
        ))
      )}
    </div>
  )

  return (
    <>
      <div
        ref={barraRef}
        role="toolbar"
        aria-label={t('biblia.acoes_selecao', { ref: p.rotulo })}
        onKeyDown={(e) => {
          if (e.key === 'Escape') {
            e.stopPropagation()
            if (aberto) setAberto(null)
            else p.aoFechar()
          }
        }}
        className={`fixed inset-x-0 z-40 border-t border-[var(--line-strong)] bg-[var(--panel)] px-3 pb-[calc(0.25rem_+_max(0px,_env(safe-area-inset-bottom)_-_var(--altura-barra-inferior,0px)))] pt-1 font-sans text-[var(--text)] lg:inset-x-auto lg:left-1/2 lg:w-max lg:max-w-[calc(100vw-2rem)] lg:-translate-x-1/2 lg:rounded-2xl lg:border lg:px-2 lg:py-1.5 ${oculta ? 'max-lg:hidden' : ''}`}
        style={{ bottom: 'var(--altura-barra-inferior, 0px)', boxShadow: 'var(--sombra-lg)' }}
      >
        <div className="mx-auto flex max-w-[680px] items-center gap-0.5 lg:max-w-none lg:gap-1">
          {/* referência (celular): livro abreviado, a contagem fica */}
          <p className="flex min-w-0 flex-1 items-baseline gap-1.5 ps-1 text-sm font-medium lg:hidden" aria-hidden="true">
            <span className="truncate">{p.rotuloCurto}</span>
            <span className="shrink-0 text-xs font-normal text-[var(--text-3)]">· {p.quantidade}</span>
          </p>
          <p className="sr-only" aria-live="polite">
            {p.rotulo} — {contagem}
          </p>

          {/* cores: popover no celular (abre pelo botão Destacar), inline no computador */}
          <div
            role="group"
            data-barra-popover
            aria-label={t('biblia.destacar')}
            className={`${aberto === 'cores' ? 'flex' : 'hidden'} ${CAIXA_POPOVER} items-center gap-1 max-lg:w-max max-lg:max-w-[calc(100vw-1.5rem)] max-lg:flex-wrap max-lg:justify-end lg:static lg:mb-0 lg:flex lg:overflow-x-auto lg:rounded-none lg:border-0 lg:bg-transparent lg:p-0 lg:[scrollbar-width:none] shadow-[var(--sombra-md)] lg:shadow-none`}
          >
            {pedeEntrar ? (
              <Link href={p.hrefEntrar} className={`${ALVO} underline decoration-[var(--link-underline)] underline-offset-2`}>
                {t('biblia.entrar_para_destacar')}
              </Link>
            ) : (
              <>
                {CORES.map((cor) => (
                  <button
                    key={cor}
                    type="button"
                    onClick={() => {
                      setAberto(null)
                      p.aoDestacar(cor)
                    }}
                    aria-pressed={p.corAtual === cor}
                    aria-label={t('biblia.destacar_cor', { cor: t(`caderno_editor.cores.${cor}`) })}
                    title={t(`caderno_editor.cores.${cor}`)}
                    className={`${ALVO} px-0`}
                  >
                    <span
                      aria-hidden="true"
                      data-cor={cor}
                      className={`caderno-amostra-marca block h-7 w-7 rounded-full lg:h-6 lg:w-6 ${p.corAtual === cor ? 'ring-2 ring-[var(--text)] ring-offset-2 ring-offset-[var(--panel)]' : ''}`}
                    />
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => {
                    setAberto(null)
                    p.aoDestacar(null)
                  }}
                  disabled={!p.algumDestaque}
                  className={ALVO}
                  aria-label={t('biblia.remover_destaque')}
                  title={t('biblia.remover_destaque')}
                >
                  <Eraser size={18} aria-hidden="true" />
                </button>
              </>
            )}
            <span className="mx-1 hidden h-5 w-px shrink-0 bg-[var(--line)] lg:block" aria-hidden="true" />
          </div>

          {/* ações */}
          <div className="flex items-center gap-0.5 lg:gap-1">
            <button
              type="button"
              data-barra-popover
              onClick={() => alternar('cores')}
              aria-expanded={aberto === 'cores'}
              aria-label={t('biblia.destacar')}
              title={t('biblia.destacar')}
              className={`${ALVO} ${SO_CELULAR}`}
            >
              <Highlighter size={20} aria-hidden="true" />
            </button>
            <button type="button" onClick={p.aoCopiar} className={ALVO} aria-label={t('biblia.copiar')} title={t('biblia.copiar')}>
              <Copy size={18} aria-hidden="true" />
              <span className="max-lg:sr-only">{t('biblia.copiar')}</span>
            </button>
            <button type="button" onClick={p.aoCompartilhar} className={`${ALVO} ${SO_COMPUTADOR}`} aria-label={t('biblia.compartilhar')} title={t('biblia.compartilhar')}>
              <ShareNetwork size={18} aria-hidden="true" />
              <span className="max-lg:sr-only">{t('biblia.compartilhar')}</span>
            </button>
            <div className="lg:relative">
              <button
                type="button"
                data-barra-popover
                onClick={() => alternar('anotar')}
                aria-haspopup="menu"
                aria-expanded={aberto === 'anotar'}
                aria-label={t('biblia.anotar')}
                title={t('biblia.anotar')}
                className={ALVO}
              >
                <NotePencil size={18} aria-hidden="true" />
                <span className="max-lg:sr-only">{t('biblia.anotar')}</span>
              </button>
              {aberto === 'anotar' && menuAnotar}
            </div>

            {/* computador: favoritar, comparar, original à vista */}
            <button
              type="button"
              onClick={p.aoFavoritar}
              aria-pressed={p.todosFavoritos}
              disabled={pedeEntrar}
              title={pedeEntrar ? t('biblia.entrar_para_destacar') : undefined}
              className={`${ALVO} ${SO_COMPUTADOR} ${p.todosFavoritos ? 'text-[var(--text)]' : ''}`}
            >
              <BookmarkSimple size={18} weight={p.todosFavoritos ? 'fill' : 'regular'} aria-hidden="true" />
              <span>{p.todosFavoritos ? t('biblia.desmarcar_favorito') : t('biblia.favorito')}</span>
            </button>
            <button type="button" onClick={p.aoComparar} aria-pressed={p.comparando} className={`${ALVO} ${SO_COMPUTADOR}`}>
              <ArrowsLeftRight size={18} aria-hidden="true" />
              <span>{t('biblia.comparar')}</span>
            </button>
            <button type="button" onClick={p.aoOriginal} aria-pressed={p.originalAberto} className={`${ALVO} ${SO_COMPUTADOR}`}>
              <Translate size={18} aria-hidden="true" />
              <span>{t('biblia.original')}</span>
            </button>

            {/* celular: "⋯" */}
            <div className={SO_CELULAR}>
              <button
                type="button"
                data-barra-popover
                onClick={() => alternar('mais')}
                aria-haspopup="menu"
                aria-expanded={aberto === 'mais'}
                aria-label={t('biblia.mais_acoes')}
                title={t('biblia.mais_acoes')}
                className={ALVO}
              >
                <DotsThree size={22} weight="bold" aria-hidden="true" />
              </button>
              {aberto === 'mais' && (
                <div
                  role="menu"
                  data-barra-popover
                  aria-label={t('biblia.mais_acoes')}
                  className={`${CAIXA_POPOVER} w-60`}
                  style={{ boxShadow: 'var(--sombra-md)' }}
                >
                  <button
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setAberto(null)
                      p.aoCompartilhar()
                    }}
                    className={ITEM_MENU}
                  >
                    <ShareNetwork size={18} aria-hidden="true" />
                    {t('biblia.compartilhar')}
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    disabled={pedeEntrar}
                    aria-pressed={p.todosFavoritos}
                    onClick={() => {
                      setAberto(null)
                      p.aoFavoritar()
                    }}
                    className={`${ITEM_MENU} disabled:opacity-40`}
                  >
                    <BookmarkSimple size={18} weight={p.todosFavoritos ? 'fill' : 'regular'} aria-hidden="true" />
                    {p.todosFavoritos ? t('biblia.desmarcar_favorito') : t('biblia.favorito')}
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    aria-pressed={p.comparando}
                    onClick={() => {
                      setAberto(null)
                      p.aoComparar()
                    }}
                    className={ITEM_MENU}
                  >
                    <ArrowsLeftRight size={18} aria-hidden="true" />
                    {t('biblia.comparar')}
                  </button>
                  <button
                    type="button"
                    role="menuitem"
                    aria-pressed={p.originalAberto}
                    onClick={() => {
                      setAberto(null)
                      p.aoOriginal()
                    }}
                    className={ITEM_MENU}
                  >
                    <Translate size={18} aria-hidden="true" />
                    {t('biblia.original')}
                  </button>
                </div>
              )}
            </div>
          </div>

          <button type="button" onClick={p.aoFechar} className={ALVO} aria-label={t('biblia.limpar_selecao')} title={t('biblia.limpar_selecao')}>
            <X size={18} aria-hidden="true" />
          </button>
        </div>
      </div>

      {/* pílula: interface oculta (leitura imersiva), só no celular/tablet */}
      <button
        type="button"
        onClick={reabrir}
        aria-label={t('biblia.abrir_acoes')}
        className={`fixed start-1/2 z-40 min-h-11 max-w-[calc(100vw-2rem)] -translate-x-1/2 items-center gap-1.5 rounded-full border border-[var(--line-strong)] bg-[var(--panel)] px-4 font-sans text-sm font-medium text-[var(--text)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] rtl:translate-x-1/2 ${oculta ? 'flex lg:hidden' : 'hidden'}`}
        style={{ bottom: 'calc(var(--altura-barra-inferior, 0px) + 0.75rem + env(safe-area-inset-bottom))', boxShadow: 'var(--sombra-lg)' }}
      >
        <span className="truncate">{p.rotuloCurto}</span>
        <span aria-hidden="true">·</span>
        <span aria-hidden="true" className="shrink-0">{p.quantidade}</span>
      </button>
    </>
  )
}

export default BarraVersiculos
