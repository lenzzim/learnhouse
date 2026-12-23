'use client'

import React, { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react'
import * as PopoverPrimitive from '@radix-ui/react-popover'
import * as DialogPrimitive from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { cn } from '@/lib/utils'
import { Z_INDEX } from '@/lib/z-index'
import { BOTAO_ICONE, SERIF } from '../Navegacao/estilos'

/**
 * Folha que sobe no celular e no tablet (Dialog do Radix) e, no computador
 * (>= 1024px), popover preso à `ancora` (ou diálogo centrado sem ela). A
 * abertura é controlada: o gatilho pode estar em qualquer lugar.
 *
 * O corte é `lg` e não os 640px do Seletor porque os gatilhos de celular (a
 * pílula de baixo) só existem abaixo de lg.
 *
 * O conteúdo é uma coluna flex de altura limitada: quem entra cuida da própria
 * rolagem. No computador, o elemento com data-foco-inicial recebe o foco;
 * com data-foco-inicial="sempre", também no celular (o teclado sobe junto).
 * `compacta` faz a altura seguir o conteúdo, sempre ou só no computador.
 */

const CONSULTA_COMPUTADOR = '(min-width: 1024px)'

// Como no Seletor: acima da barra inferior e dos modais Radix já abertos.
const Z_FOLHA = Z_INDEX.NAV_MENU + 1

/** A mesma marca do Seletor em history.state (cada folha com o seu valor). */
const CHAVE_HISTORICO = '__seletorFolha'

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

type Fechar = (depois?: () => void) => void

const ContextoFolha = createContext<Fechar>(() => {})

/**
 * Para o conteúdo da folha: fecha e só então roda `depois`. Use quando a
 * escolha navega, para o router.push não disputar o histórico com o "voltar"
 * que a folha empilhou.
 */
export function useFecharFolha(): Fechar {
  return useContext(ContextoFolha)
}

export interface FolhaResponsivaProps {
  aberto: boolean
  aoMudar: (a: boolean) => void
  /** Título da folha e nome acessível do popover. */
  titulo: string
  /** Desenhada no lugar; no computador o popover se prende a ela. */
  ancora?: React.ReactNode
  compacta?: 'sempre' | 'computador'
  children: React.ReactNode
}

export default function FolhaResponsiva({ aberto, aoMudar, titulo, ancora, compacta, children }: FolhaResponsivaProps) {
  const { t } = useTranslation()
  const computador = useComputador()
  const base = useId()
  const ancoraRef = useRef<HTMLDivElement | null>(null)
  const origem = useRef<HTMLElement | null>(null)
  const [dir, setDir] = useState<'ltr' | 'rtl'>('ltr')

  const popover = computador && !!ancora
  const curta = compacta === 'sempre' || (compacta === 'computador' && computador)
  const folhaAberta = aberto && !computador

  useLayoutEffect(() => {
    if (!aberto) return
    const el = ancoraRef.current ?? document.documentElement
    setDir(getComputedStyle(el).direction === 'rtl' ? 'rtl' : 'ltr')
  }, [aberto])

  // "Voltar" (Android/Capacitor, gesto, navegador): como no Seletor, a folha
  // empilha uma entrada no histórico, na mesma URL. Voltar fecha; fechar de
  // outro jeito tira a entrada, se ela ainda estiver no topo.
  const aoMudarRef = useRef(aoMudar)
  aoMudarRef.current = aoMudar
  const pendente = useRef<(() => void) | null>(null)
  const naPilha = useRef(false)

  useEffect(() => {
    if (!folhaAberta) return
    const marca = `${base}:${Date.now()}`
    window.history.pushState({ ...window.history.state, [CHAVE_HISTORICO]: marca }, '')
    naPilha.current = true

    const aoVoltar = () => {
      if (window.history.state?.[CHAVE_HISTORICO] === marca) return
      naPilha.current = false
      aoMudarRef.current(false)
    }
    window.addEventListener('popstate', aoVoltar)

    return () => {
      window.removeEventListener('popstate', aoVoltar)
      const entregar = () => {
        const depois = pendente.current
        pendente.current = null
        depois?.()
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

  const fechar: Fechar = (depois) => {
    if (depois) {
      if (folhaAberta) pendente.current = depois
      else depois()
    }
    aoMudar(false)
  }

  const aoMudarAberto = (v: boolean) => {
    if (!v) aoMudar(false)
  }

  function aoAbrirFoco(e: Event) {
    e.preventDefault()
    // Ainda é quem abriu: o Radix só move o foco depois deste aviso.
    origem.current = document.activeElement as HTMLElement | null
    const conteudo = e.target as HTMLElement
    // No celular o foco fica na folha, para o teclado não subir sozinho (a não
    // ser que o campo peça).
    const alvo = conteudo.querySelector<HTMLElement>(computador ? '[data-foco-inicial]' : '[data-foco-inicial="sempre"]')
    ;(alvo ?? conteudo).focus({ preventScroll: true })
  }

  function aoFecharFoco(e: Event) {
    e.preventDefault()
    const o = origem.current
    // O Safari não foca botão no clique: aí volta para o gatilho da âncora.
    const alvo =
      o && o !== document.body && o.isConnected ? o : ancoraRef.current?.querySelector<HTMLElement>('button, a[href]')
    alvo?.focus({ preventScroll: true })
  }

  const conteudo = <ContextoFolha.Provider value={fechar}>{children}</ContextoFolha.Provider>

  return (
    <>
      <PopoverPrimitive.Root open={aberto && popover} onOpenChange={aoMudarAberto} modal>
        {ancora ? (
          // `contents` abaixo de lg: a âncora fica como se não houvesse caixa.
          <PopoverPrimitive.Anchor ref={ancoraRef} className="contents lg:inline-flex">
            {ancora}
          </PopoverPrimitive.Anchor>
        ) : null}
        <PopoverPrimitive.Portal>
          <PopoverPrimitive.Content
            dir={dir}
            align="start"
            sideOffset={6}
            collisionPadding={12}
            aria-label={titulo}
            data-seletor-conteudo=""
            onOpenAutoFocus={aoAbrirFoco}
            onCloseAutoFocus={aoFecharFoco}
            style={{ zIndex: Z_FOLHA, boxShadow: 'var(--sombra-lg)' }}
            className={cn(
              'flex w-[min(26rem,calc(100vw_-_1.5rem))] flex-col overflow-hidden rounded-2xl border border-[var(--line-strong)] bg-[var(--panel)] pt-1 text-[var(--text)] outline-none!',
              curta
                ? 'max-h-[min(70vh,34rem,var(--radix-popover-content-available-height,34rem))]'
                : 'h-[min(70vh,34rem,var(--radix-popover-content-available-height,34rem))]',
            )}
          >
            {conteudo}
          </PopoverPrimitive.Content>
        </PopoverPrimitive.Portal>
      </PopoverPrimitive.Root>

      <DialogPrimitive.Root open={aberto && !popover} onOpenChange={aoMudarAberto}>
        <DialogPrimitive.Portal>
          <DialogPrimitive.Overlay
            data-seletor-conteudo=""
            className="lh-modal-overlay fixed inset-0 bg-[var(--overlay)]"
            style={{ zIndex: Z_FOLHA }}
          />
          <DialogPrimitive.Content
            dir={dir}
            aria-describedby={undefined}
            data-seletor-conteudo=""
            onOpenAutoFocus={aoAbrirFoco}
            onCloseAutoFocus={aoFecharFoco}
            className={cn(
              'folha-inferior fixed flex flex-col overflow-hidden border-[var(--line-strong)] bg-[var(--panel)] text-[var(--text)] outline-none!',
              computador
                ? 'top-1/2 start-1/2 w-[min(26rem,calc(100vw_-_1.5rem))] -translate-x-1/2 -translate-y-1/2 rounded-3xl border rtl:translate-x-1/2'
                : 'inset-x-0 bottom-0 rounded-t-3xl border-t pb-[max(0.5rem,env(safe-area-inset-bottom))]',
              curta ? 'max-h-[85dvh]' : 'h-[85dvh]',
            )}
            style={{ zIndex: Z_FOLHA, boxShadow: 'var(--sombra-lg)' }}
          >
            {computador ? null : (
              <div className="flex shrink-0 justify-center pt-2" aria-hidden="true">
                <span className="h-1 w-10 rounded-full bg-[var(--line-strong)]" />
              </div>
            )}
            <div className="flex shrink-0 items-center justify-between gap-3 pe-3 ps-5 pt-1">
              <DialogPrimitive.Title className="min-w-0 truncate text-xl leading-tight text-[var(--text)]" style={SERIF}>
                {titulo}
              </DialogPrimitive.Title>
              <DialogPrimitive.Close className={BOTAO_ICONE} aria-label={t('seletor.fechar')}>
                <X size={20} aria-hidden="true" />
              </DialogPrimitive.Close>
            </div>
            {conteudo}
          </DialogPrimitive.Content>
        </DialogPrimitive.Portal>
      </DialogPrimitive.Root>
    </>
  )
}
