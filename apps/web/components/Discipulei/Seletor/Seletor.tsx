'use client'

import React, { useCallback, useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from 'react'
import * as PopoverPrimitive from '@radix-ui/react-popover'
import * as DialogPrimitive from '@radix-ui/react-dialog'
import { Check, ChevronDown, Search, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { cn } from '@/lib/utils'
import { Z_INDEX } from '@/lib/z-index'
import {
  agruparOpcoes,
  filtrarOpcoes,
  indiceDigitado,
  proximoIndice,
  type OpcaoSeletor,
  type TeclaSeletor,
} from '@/lib/discipulei/seletor'
import { BOTAO_ICONE, FOCO, SERIF } from '../Navegacao/estilos'

export type { OpcaoSeletor }

export interface SeletorProps {
  /** Título da folha e nome acessível do gatilho. */
  rotulo: string
  valor: string | null
  opcoes: OpcaoSeletor[]
  onMudar: (valor: string) => void
  /** grade: números (capítulo, dia, versículo). */
  disposicao?: 'lista' | 'grade'
  /** Campo de busca no topo (livros, versões, listas > 12). */
  busca?: boolean
  /** Texto quando valor === null ("Mês", "Livro"). */
  marcador?: string
  id?: string
  /** Com name, renderiza <input type="hidden"> para formulários. */
  name?: string
  obrigatorio?: boolean
  /** id da mensagem de erro (aria-describedby / aria-invalid). */
  erro?: string
  desativado?: boolean
  /** Largura do gatilho. */
  className?: string
  /** Gatilho com texto próprio (no lugar da opção atual) e nome acessível. */
  gatilho?: { texto: string; nome: string; icone?: React.ReactNode }
}

/**
 * Seletor P&B. No computador (>= 640px) abre uma lista flutuante (Popover do
 * Radix) presa ao gatilho; no celular, uma folha que sobe de baixo (Dialog do
 * Radix). A lista e a grade são um listbox próprio com aria-activedescendant:
 * o foco fica no listbox (ou no campo de busca) e as setas movem a opção ativa.
 * A busca usa filtrarOpcoes (sem acento/maiúscula), não o cmdk, para que
 * teclado e ARIA tenham uma implementação só.
 */

const CONSULTA_COMPUTADOR = '(min-width: 640px)'

// Acima de tudo: da barra inferior (NAV) e dos modais Radix já abertos, porque
// o Seletor também é usado dentro deles.
const Z_SELETOR = Z_INDEX.NAV_MENU + 1

/** Marca, em history.state, a entrada empilhada pela folha aberta. */
const CHAVE_HISTORICO = '__seletorFolha'

const TECLAS_NAVEGACAO: readonly string[] = ['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End']

function assinarTela(aviso: () => void) {
  const m = window.matchMedia(CONSULTA_COMPUTADOR)
  m.addEventListener('change', aviso)
  return () => m.removeEventListener('change', aviso)
}

function useComputador(): boolean {
  return useSyncExternalStore(
    assinarTela,
    () => window.matchMedia(CONSULTA_COMPUTADOR).matches,
    () => false,
  )
}

/** Opções na ordem em que aparecem na tela (agrupadas). */
function ordenar(opcoes: OpcaoSeletor[], termo: string): OpcaoSeletor[] {
  return agruparOpcoes(filtrarOpcoes(opcoes, termo)).flatMap((g) => g.opcoes)
}

export default function Seletor({
  rotulo,
  valor,
  opcoes,
  onMudar,
  disposicao = 'lista',
  busca = false,
  marcador,
  id,
  name,
  obrigatorio,
  erro,
  desativado,
  className,
  gatilho: proprio,
}: SeletorProps) {
  const { t } = useTranslation()
  const computador = useComputador()
  const base = useId()
  const idGatilho = id ?? `${base}-gatilho`
  const idRotulo = `${base}-rotulo`
  const idValor = `${base}-valor`
  const idLista = `${base}-lista`
  const idOpcao = (i: number) => `${base}-op-${i}`

  const gatilhoRef = useRef<HTMLButtonElement>(null)
  const listaRef = useRef<HTMLDivElement | null>(null)
  const buscaRef = useRef<HTMLInputElement | null>(null)
  const digitacao = useRef({ buffer: '', ate: 0 })

  const [aberto, setAberto] = useState(false)
  const [termo, setTermo] = useState('')
  const [ativo, setAtivo] = useState(-1)
  const [teclado, setTeclado] = useState(false)
  const [dir, setDir] = useState<'ltr' | 'rtl'>('ltr')

  const grade = disposicao === 'grade'
  const grupos = useMemo(() => agruparOpcoes(filtrarOpcoes(opcoes, busca ? termo : '')), [opcoes, busca, termo])
  const exibidas = useMemo(() => grupos.flatMap((g) => g.opcoes), [grupos])
  const desativadas = useMemo(
    () => new Set(exibidas.flatMap((o, i) => (o.desativada ? [i] : []))),
    [exibidas],
  )
  const atual = opcoes.find((o) => o.valor === valor) ?? null

  const indiceInicial = useCallback(
    (lista: OpcaoSeletor[]) => {
      const i = lista.findIndex((o) => o.valor === valor && !o.desativada)
      return i >= 0 ? i : lista.findIndex((o) => !o.desativada)
    },
    [valor],
  )

  /** Rola a lista até a opção i (no meio ao abrir; o mínimo ao navegar). */
  const rolar = useCallback((i: number, centro = false) => {
    const lista = listaRef.current
    const el = i >= 0 ? (document.getElementById(`${base}-op-${i}`) as HTMLElement | null) : null
    if (!lista || !el) return
    // offsetTop é relativo ao listbox (position: relative) e ignora transform
    // de animação, então serve antes de o Popover terminar de se posicionar.
    const topo = el.offsetTop
    const altura = el.offsetHeight
    const visivel = lista.clientHeight
    if (centro) lista.scrollTop = topo - (visivel - altura) / 2
    else if (topo < lista.scrollTop) lista.scrollTop = topo
    else if (topo + altura > lista.scrollTop + visivel) lista.scrollTop = topo + altura - visivel
  }, [base])

  function abrir(porTeclado: boolean) {
    if (desativado) return
    const lista = ordenar(opcoes, '')
    setTermo('')
    setAtivo(indiceInicial(lista))
    setTeclado(porTeclado)
    digitacao.current = { buffer: '', ate: 0 }
    const g = gatilhoRef.current
    setDir(g && getComputedStyle(g).direction === 'rtl' ? 'rtl' : 'ltr')
    setAberto(true)
  }

  const fechar = () => setAberto(false)

  // Folha do celular e o "voltar" (Android/Capacitor, gesto, botão do
  // navegador): abrir a folha empilha uma entrada no histórico, na mesma URL
  // (pushState nativo, que o App Router do Next integra sem recarregar).
  // Voltar fecha a folha; fechar de outro jeito tira a entrada com
  // history.back(), só se ela ainda estiver no topo. O valor escolhido só é
  // entregue depois desse back, para um onMudar que navega (router.push) não
  // disputar o histórico com ele.
  const folhaAberta = aberto && !computador
  const onMudarRef = useRef(onMudar)
  onMudarRef.current = onMudar
  const pendente = useRef<string | null>(null)
  const naPilha = useRef(false)

  useEffect(() => {
    if (!folhaAberta) return
    const marca = `${base}:${Date.now()}`
    window.history.pushState({ ...window.history.state, [CHAVE_HISTORICO]: marca }, '')
    naPilha.current = true

    const aoVoltar = () => {
      if (window.history.state?.[CHAVE_HISTORICO] === marca) return
      naPilha.current = false
      setAberto(false)
    }
    window.addEventListener('popstate', aoVoltar)

    return () => {
      window.removeEventListener('popstate', aoVoltar)
      const entregar = () => {
        const v = pendente.current
        pendente.current = null
        if (v !== null) onMudarRef.current(v)
      }
      const noTopo = naPilha.current && window.history.state?.[CHAVE_HISTORICO] === marca
      naPilha.current = false
      if (!noTopo) {
        entregar()
        return
      }
      let feito = false
      const depois = () => {
        if (feito) return
        feito = true
        window.removeEventListener('popstate', depois)
        entregar()
      }
      window.addEventListener('popstate', depois)
      // Rede de segurança caso o popstate não chegue.
      window.setTimeout(depois, 400)
      window.history.back()
    }
  }, [folhaAberta, base])

  function escolher(i: number) {
    const o = exibidas[i]
    if (!o || o.desativada) return
    if (o.valor !== valor) {
      if (folhaAberta) pendente.current = o.valor
      else onMudar(o.valor)
    }
    fechar()
  }

  function mudarTermo(v: string) {
    setTermo(v)
    setAtivo(indiceInicial(ordenar(opcoes, v)))
    if (listaRef.current) listaRef.current.scrollTop = 0
  }

  /** Colunas da grade como estão na tela: opções na mesma linha da primeira. */
  function contarColunas(): number {
    const ops = listaRef.current?.querySelectorAll<HTMLElement>('[role="option"]')
    if (!ops || ops.length === 0) return 1
    const topo = ops[0].offsetTop
    let n = 0
    for (const o of ops) {
      if (o.offsetTop !== topo) break
      n++
    }
    return Math.max(1, n)
  }

  function irPara(i: number) {
    setAtivo(i)
    setTeclado(true)
    rolar(i)
  }

  function aoTeclar(e: React.KeyboardEvent<HTMLElement>) {
    const tecla = e.key
    const noCampo = e.currentTarget === buscaRef.current
    const agora = Date.now()
    const d = digitacao.current
    const digitando = !noCampo && agora <= d.ate && d.buffer.length > 0

    if (TECLAS_NAVEGACAO.includes(tecla)) {
      // No campo de busca, esquerda/direita andam no texto.
      if (noCampo && (tecla === 'ArrowLeft' || tecla === 'ArrowRight')) return
      e.preventDefault()
      const colunas = grade ? contarColunas() : 1
      const partida = ativo < 0 ? 'Home' : (tecla as TeclaSeletor)
      const novo = proximoIndice(ativo, partida, exibidas.length, colunas, desativadas, dir === 'rtl')
      if (novo >= 0 && novo < exibidas.length) irPara(novo)
      return
    }

    if (tecla === 'Enter' || (tecla === ' ' && !noCampo && !digitando)) {
      e.preventDefault()
      escolher(ativo)
      return
    }

    const imprimivel = tecla.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey
    if (!imprimivel || noCampo) return

    // Folha com busca e foco no listbox (celular): a digitação vai para o campo.
    if (busca) {
      buscaRef.current?.focus()
      return
    }

    // Digitação para pular (regras em indiceDigitado).
    e.preventDefault()
    d.buffer = (agora > d.ate ? '' : d.buffer) + tecla
    d.ate = agora + 600
    const i = indiceDigitado(exibidas, d.buffer, ativo, grade)
    if (i >= 0) irPara(i)
  }

  function aoAbrirFoco(e: Event) {
    e.preventDefault()
    const alvo = busca && computador ? buscaRef.current : listaRef.current
    alvo?.focus({ preventScroll: true })
    rolar(ativo, true)
    // O Popover só ganha a altura máxima final depois de posicionado.
    requestAnimationFrame(() => rolar(ativo, true))
  }

  function aoFecharFoco(e: Event) {
    e.preventDefault()
    gatilhoRef.current?.focus()
  }

  const aoMudarAberto = (v: boolean) => {
    if (!v) fechar()
  }

  const botao = (
    <button
      ref={gatilhoRef}
      type="button"
      id={idGatilho}
      disabled={desativado}
      aria-haspopup="listbox"
      aria-expanded={aberto}
      aria-controls={aberto ? idLista : undefined}
      aria-label={proprio?.nome}
      aria-labelledby={proprio ? undefined : `${idRotulo} ${idValor}`}
      aria-invalid={erro ? true : undefined}
      aria-describedby={erro}
      onClick={(e) => (aberto ? fechar() : abrir(e.detail === 0))}
      onKeyDown={(e) => {
        if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
          e.preventDefault()
          abrir(true)
        }
      }}
      className={cn(
        'inline-flex min-h-11 w-full items-center gap-2 rounded-lg border bg-[var(--surface)] px-4 text-start text-[15px] text-[var(--text)] transition-colors hover:border-[var(--line-strong)] disabled:cursor-not-allowed disabled:opacity-50',
        erro ? 'border-[var(--text)]' : 'border-[var(--line)]',
        FOCO,
        className,
      )}
    >
      {proprio?.icone}
      <span id={idRotulo} className="sr-only">
        {rotulo}
      </span>
      <span id={idValor} className={cn('min-w-0 flex-1 truncate', !atual && 'text-[var(--text-2)]')}>
        {proprio ? <bdi>{proprio.texto}</bdi> : atual ? atual.rotulo : (marcador ?? t('seletor.escolher'))}
      </span>
      <ChevronDown size={18} aria-hidden="true" className="shrink-0 text-[var(--text-2)]" />
    </button>
  )

  const campoBusca = busca ? (
    <div className="shrink-0 px-3 pb-2 pt-3">
      <div className="flex min-h-11 items-center gap-2 rounded-full border border-[var(--line)] bg-[var(--surface)] px-4 focus-within:border-[var(--text)]">
        <Search size={16} aria-hidden="true" className="shrink-0 text-[var(--text-3)]" />
        <input
          ref={buscaRef}
          type="text"
          role="combobox"
          aria-expanded={true}
          aria-controls={idLista}
          aria-autocomplete="list"
          aria-activedescendant={ativo >= 0 ? idOpcao(ativo) : undefined}
          aria-label={t('seletor.buscar')}
          placeholder={t('seletor.buscar')}
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          enterKeyHint="go"
          value={termo}
          onChange={(e) => mudarTermo(e.target.value)}
          onKeyDown={aoTeclar}
          // `!`: o tema escuro pinta todo input e todo :focus-visible
          // (discipulei-dark.css, fora de camada); aqui o campo é a pílula.
          className="min-w-0 flex-1 border-0 bg-transparent! text-[15px] text-[var(--text)] outline-none! placeholder:text-[var(--text-3)]"
        />
      </div>
    </div>
  ) : null

  let indice = 0
  const conteudoLista = grupos.map((g, gi) => {
    const idCabecalho = `${base}-grupo-${gi}`
    const itens = g.opcoes.map((o) => {
      const i = indice++
      const selecionada = o.valor === valor
      const marcada = teclado && i === ativo
      return (
        <div
          key={o.valor}
          id={idOpcao(i)}
          role="option"
          aria-selected={selecionada}
          aria-disabled={o.desativada || undefined}
          onPointerDown={() => setTeclado(false)}
          onClick={() => escolher(i)}
          className={cn(
            'cursor-pointer select-none text-[var(--text)] aria-disabled:cursor-not-allowed aria-disabled:text-[var(--text-3)]',
            grade
              ? 'flex size-11 items-center justify-center justify-self-center rounded-full text-[15px] tabular-nums hover:bg-[var(--surface)] aria-selected:bg-[var(--cta-bg)] aria-selected:font-semibold aria-selected:text-[var(--cta-fg)] aria-disabled:hover:bg-transparent'
              : 'flex min-h-12 items-center gap-3 rounded-lg px-3 text-[15px] hover:bg-[var(--surface)] aria-selected:bg-[var(--surface)] aria-disabled:hover:bg-transparent',
            marcada && 'outline-2 -outline-offset-2 outline-[var(--text)]',
          )}
        >
          {grade ? (
            o.rotulo
          ) : (
            <>
              <span className="min-w-0 flex-1 truncate">{o.rotulo}</span>
              {o.detalhe ? <span className="shrink-0 text-xs text-[var(--text-3)]">{o.detalhe}</span> : null}
              <Check
                size={18}
                aria-hidden="true"
                className={cn('shrink-0', selecionada ? 'opacity-100' : 'opacity-0')}
              />
            </>
          )}
        </div>
      )
    })
    const corpo = grade ? (
      <div className="grid grid-cols-[repeat(auto-fill,minmax(2.75rem,1fr))] gap-1.5">{itens}</div>
    ) : (
      itens
    )
    if (g.grupo === null) return <React.Fragment key={`g${gi}`}>{corpo}</React.Fragment>
    return (
      <div key={`g${gi}`} role="group" aria-labelledby={idCabecalho} className={gi > 0 ? 'mt-2' : undefined}>
        <div
          id={idCabecalho}
          role="presentation"
          className="px-3 pb-1 pt-3 text-xs font-semibold uppercase tracking-wide text-[var(--text-3)]"
        >
          {g.grupo}
        </div>
        {corpo}
      </div>
    )
  })

  const lista = (
    <>
      <div
        ref={listaRef}
        id={idLista}
        role="listbox"
        aria-label={rotulo}
        aria-activedescendant={ativo >= 0 ? idOpcao(ativo) : undefined}
        aria-required={obrigatorio || undefined}
        tabIndex={busca ? -1 : 0}
        onKeyDown={aoTeclar}
        className={cn(
          // O anel de foco fica na opção ativa, não na caixa toda.
          'relative min-h-0 flex-1 overflow-y-auto overscroll-contain outline-none!',
          grade ? 'p-3' : computador ? 'p-1.5' : 'px-3 py-1.5',
          busca && 'pt-0',
        )}
      >
        {conteudoLista}
      </div>
      {exibidas.length === 0 ? (
        <div role="status" className="px-4 pb-6 pt-3 text-center text-sm text-[var(--text-2)]">
          {t('seletor.nada_encontrado')}
        </div>
      ) : null}
    </>
  )

  return (
    <>
      <PopoverPrimitive.Root open={aberto && computador} onOpenChange={aoMudarAberto} modal>
        <PopoverPrimitive.Anchor asChild>{botao}</PopoverPrimitive.Anchor>
        <PopoverPrimitive.Portal>
          <PopoverPrimitive.Content
            // Com dir="rtl" no conteúdo, o floating-ui do Radix já espelha
            // "start": a lista se alinha à borda inicial do gatilho.
            dir={dir}
            align="start"
            sideOffset={6}
            collisionPadding={12}
            data-seletor-conteudo=""
            onOpenAutoFocus={aoAbrirFoco}
            onCloseAutoFocus={aoFecharFoco}
            style={{ zIndex: Z_SELETOR, boxShadow: 'var(--sombra-lg)' }}
            className={cn(
              'flex max-h-[min(60vh,26rem,var(--radix-popover-content-available-height,26rem))] flex-col overflow-hidden rounded-2xl border border-[var(--line-strong)] bg-[var(--panel)] text-[var(--text)]',
              grade
                ? 'w-[min(25rem,calc(100vw_-_1.5rem))]'
                : 'w-[max(16rem,var(--radix-popover-trigger-width))] max-w-[calc(100vw_-_1.5rem)]',
            )}
          >
            {campoBusca}
            {lista}
          </PopoverPrimitive.Content>
        </PopoverPrimitive.Portal>
      </PopoverPrimitive.Root>

      <DialogPrimitive.Root open={aberto && !computador} onOpenChange={aoMudarAberto}>
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay
            data-seletor-conteudo=""
            className="lh-modal-overlay fixed inset-0 bg-[var(--overlay)]"
            style={{ zIndex: Z_SELETOR }}
          />
          <DialogPrimitive.Content
            dir={dir}
            aria-describedby={undefined}
            data-seletor-conteudo=""
            onOpenAutoFocus={aoAbrirFoco}
            onCloseAutoFocus={aoFecharFoco}
            // Com busca, altura fixa: a folha não encolhe enquanto se digita.
            className={cn(
              'folha-inferior fixed inset-x-0 bottom-0 flex flex-col rounded-t-3xl border-t border-[var(--line-strong)] bg-[var(--panel)] pb-[max(0.5rem,env(safe-area-inset-bottom))] text-[var(--text)]',
              busca ? 'h-[85dvh]' : 'max-h-[85dvh]',
            )}
            style={{ zIndex: Z_SELETOR, boxShadow: 'var(--sombra-lg)' }}
          >
            <div className="flex shrink-0 justify-center pt-2" aria-hidden="true">
              <span className="h-1 w-10 rounded-full bg-[var(--line-strong)]" />
            </div>
            <div className="flex shrink-0 items-center justify-between gap-3 pe-3 ps-5 pt-1">
              <DialogPrimitive.Title className="min-w-0 truncate text-xl leading-tight text-[var(--text)]" style={SERIF}>
                {rotulo}
              </DialogPrimitive.Title>
              <DialogPrimitive.Close className={BOTAO_ICONE} aria-label={t('seletor.fechar')}>
                <X size={20} aria-hidden="true" />
              </DialogPrimitive.Close>
            </div>
            {campoBusca}
            {lista}
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>

      {name ? <input type="hidden" name={name} value={valor ?? ''} /> : null}
    </>
  )
}
