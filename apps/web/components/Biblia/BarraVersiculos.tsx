'use client'
import React, { useEffect, useRef, useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import {
  ArrowsLeftRight,
  BookmarkSimple,
  Copy,
  Eraser,
  NotePencil,
  ShareNetwork,
  Translate,
  X,
} from '@phosphor-icons/react'
import { CORES, type Cor } from '@/lib/caderno/cores'
import { useInterfaceOculta, useMostrarInterface } from '@components/Discipulei/Navegacao/LeituraImersiva'

/**
 * Barra de ações da seleção de versículos (P0 do plano do leitor, item 1;
 * barra dupla de 24/12/2026).
 * Celular: presa embaixo, acima das abas, em três faixas:
 * referência · ✕ / marcar (as 6 cores a um toque, remover, favorito) /
 * estudar (anotar, copiar, comparar, original, compartilhar). Com a interface
 * oculta (leitura imersiva) vira uma pílula "João 3:16-17 · 2"; tocar reabre.
 * Computador: barra flutuante numa linha, com tudo à vista. Destacar,
 * favoritar e anotar pedem sessão.
 */

// Botões da faixa "estudar" (celular): ícone em cima, rótulo pequeno embaixo.
const ESTUDO =
  'flex min-h-12 min-w-0 flex-1 flex-col items-center justify-center gap-0.5 rounded-lg px-0.5 text-[var(--text-2)] transition-colors hover:bg-[var(--surface)] hover:text-[var(--text)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] aria-pressed:text-[var(--text)] aria-pressed:bg-[var(--surface)]'
const ROTULO_ESTUDO = 'w-full truncate text-center text-[0.7rem] leading-tight'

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

type Popover = 'anotar' | null

const ITEM_MENU =
  'flex min-h-11 w-full items-center gap-2 rounded-lg px-3 text-start text-sm text-[var(--text)] hover:bg-[var(--surface)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] aria-pressed:bg-[var(--surface)]'
const CAIXA_POPOVER =
  'absolute bottom-full end-3 z-10 mb-2 rounded-xl border border-[var(--line-strong)] bg-[var(--panel)] p-1'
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
    requestAnimationFrame(() => barraRef.current?.querySelector<HTMLElement>('[role="group"] :is(button, a)')?.focus())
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

  const amostra = (cor: Cor) => (
    <span
      aria-hidden="true"
      data-cor={cor}
      className={`caderno-amostra-marca block h-7 w-7 rounded-full lg:h-6 lg:w-6 ${p.corAtual === cor ? 'ring-2 ring-[var(--text)] ring-offset-2 ring-offset-[var(--panel)]' : ''}`}
    />
  )
  const fechar = (
    <button type="button" onClick={p.aoFechar} className={ALVO} aria-label={t('biblia.limpar_selecao')} title={t('biblia.limpar_selecao')}>
      <X size={18} aria-hidden="true" />
    </button>
  )

  return (
    <>
      <div
        ref={barraRef}
        role="toolbar"
        data-barra-selecao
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
        <p className="sr-only" aria-live="polite">
          {p.rotulo} — {contagem}
        </p>

        {/* celular: três faixas (referência · ✕ / marcar / estudar) */}
        <div className={`${SO_CELULAR} mx-auto flex max-w-[680px] flex-col`}>
          <div className="flex items-center gap-1">
            {/* referência: livro abreviado, a contagem fica */}
            <p className="flex min-w-0 flex-1 items-baseline gap-1.5 ps-1 text-sm font-medium" aria-hidden="true">
              <span className="truncate">{p.rotuloCurto}</span>
              <span className="shrink-0 text-xs font-normal text-[var(--text-3)]">· {p.quantidade}</span>
            </p>
            {fechar}
          </div>

          <div
            role="group"
            aria-label={t('biblia.grupo_marcar')}
            className="flex items-center overflow-x-auto [scrollbar-width:none]"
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
                    onClick={() => p.aoDestacar(cor)}
                    aria-pressed={p.corAtual === cor}
                    aria-label={t('biblia.destacar_cor', { cor: t(`caderno_editor.cores.${cor}`) })}
                    title={t(`caderno_editor.cores.${cor}`)}
                    className={`${ALVO} min-w-10 px-0`}
                  >
                    {amostra(cor)}
                  </button>
                ))}
                {p.algumDestaque && (
                  <button
                    type="button"
                    onClick={() => p.aoDestacar(null)}
                    className={ALVO}
                    aria-label={t('biblia.remover_destaque')}
                    title={t('biblia.remover_destaque')}
                  >
                    <Eraser size={18} aria-hidden="true" />
                  </button>
                )}
              </>
            )}
            <button
              type="button"
              onClick={p.aoFavoritar}
              aria-pressed={p.todosFavoritos}
              disabled={pedeEntrar}
              aria-label={p.todosFavoritos ? t('biblia.desmarcar_favorito') : t('biblia.favorito')}
              title={pedeEntrar ? t('biblia.entrar_para_destacar') : p.todosFavoritos ? t('biblia.desmarcar_favorito') : t('biblia.favorito')}
              className={`${ALVO} ms-auto ${p.todosFavoritos ? 'text-[var(--text)]' : ''}`}
            >
              <BookmarkSimple size={20} weight={p.todosFavoritos ? 'fill' : 'regular'} aria-hidden="true" />
            </button>
          </div>

          <div role="group" aria-label={t('biblia.grupo_estudar')} className="flex items-stretch gap-0.5">
            <button
              type="button"
              data-barra-popover
              onClick={() => alternar('anotar')}
              aria-haspopup="menu"
              aria-expanded={aberto === 'anotar'}
              aria-label={t('biblia.anotar')}
              title={t('biblia.anotar')}
              className={ESTUDO}
            >
              <NotePencil size={20} aria-hidden="true" />
              <span className={ROTULO_ESTUDO}>{t('biblia.anotar')}</span>
            </button>
            {aberto === 'anotar' && menuAnotar}
            <button type="button" onClick={p.aoCopiar} aria-label={t('biblia.copiar')} title={t('biblia.copiar')} className={ESTUDO}>
              <Copy size={20} aria-hidden="true" />
              <span className={ROTULO_ESTUDO}>{t('biblia.copiar')}</span>
            </button>
            <button
              type="button"
              onClick={p.aoComparar}
              aria-pressed={p.comparando}
              aria-label={t('biblia.comparar')}
              title={t('biblia.comparar')}
              className={ESTUDO}
            >
              <ArrowsLeftRight size={20} aria-hidden="true" />
              <span className={ROTULO_ESTUDO}>{t('biblia.comparar')}</span>
            </button>
            <button
              type="button"
              onClick={p.aoOriginal}
              aria-pressed={p.originalAberto}
              aria-label={t('biblia.original')}
              title={t('biblia.original')}
              className={ESTUDO}
            >
              <Translate size={20} aria-hidden="true" />
              <span className={ROTULO_ESTUDO}>{t('biblia.original')}</span>
            </button>
            <button
              type="button"
              onClick={p.aoCompartilhar}
              aria-label={t('biblia.compartilhar')}
              title={t('biblia.compartilhar')}
              className={ESTUDO}
            >
              <ShareNetwork size={20} aria-hidden="true" />
              <span className={ROTULO_ESTUDO}>{t('biblia.compartilhar_curto')}</span>
            </button>
          </div>
        </div>

        {/* computador: uma linha, tudo à vista */}
        <div className={`${SO_COMPUTADOR} flex items-center gap-1`}>
          <div
            role="group"
            aria-label={t('biblia.destacar')}
            className="flex items-center gap-1 overflow-x-auto [scrollbar-width:none]"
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
                    onClick={() => p.aoDestacar(cor)}
                    aria-pressed={p.corAtual === cor}
                    aria-label={t('biblia.destacar_cor', { cor: t(`caderno_editor.cores.${cor}`) })}
                    title={t(`caderno_editor.cores.${cor}`)}
                    className={`${ALVO} px-0`}
                  >
                    {amostra(cor)}
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => p.aoDestacar(null)}
                  disabled={!p.algumDestaque}
                  className={ALVO}
                  aria-label={t('biblia.remover_destaque')}
                  title={t('biblia.remover_destaque')}
                >
                  <Eraser size={18} aria-hidden="true" />
                </button>
              </>
            )}
          </div>
          <span className="mx-1 block h-5 w-px shrink-0 bg-[var(--line)]" aria-hidden="true" />
          <button type="button" onClick={p.aoCopiar} className={ALVO} aria-label={t('biblia.copiar')} title={t('biblia.copiar')}>
            <Copy size={18} aria-hidden="true" />
            <span>{t('biblia.copiar')}</span>
          </button>
          <button type="button" onClick={p.aoCompartilhar} className={ALVO} aria-label={t('biblia.compartilhar')} title={t('biblia.compartilhar')}>
            <ShareNetwork size={18} aria-hidden="true" />
            <span>{t('biblia.compartilhar')}</span>
          </button>
          <div className="relative">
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
              <span>{t('biblia.anotar')}</span>
            </button>
            {aberto === 'anotar' && menuAnotar}
          </div>
          <button
            type="button"
            onClick={p.aoFavoritar}
            aria-pressed={p.todosFavoritos}
            disabled={pedeEntrar}
            title={pedeEntrar ? t('biblia.entrar_para_destacar') : undefined}
            className={`${ALVO} ${p.todosFavoritos ? 'text-[var(--text)]' : ''}`}
          >
            <BookmarkSimple size={18} weight={p.todosFavoritos ? 'fill' : 'regular'} aria-hidden="true" />
            <span>{p.todosFavoritos ? t('biblia.desmarcar_favorito') : t('biblia.favorito')}</span>
          </button>
          <button type="button" onClick={p.aoComparar} aria-pressed={p.comparando} className={ALVO}>
            <ArrowsLeftRight size={18} aria-hidden="true" />
            <span>{t('biblia.comparar')}</span>
          </button>
          <button type="button" onClick={p.aoOriginal} aria-pressed={p.originalAberto} className={ALVO}>
            <Translate size={18} aria-hidden="true" />
            <span>{t('biblia.original')}</span>
          </button>
          {fechar}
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
