'use client'

import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { ESTADO_INICIAL, proximoEstado, type EstadoImersivo } from '@/lib/discipulei/leituraImersiva'
import { rolagemProgramadaAtiva } from '@/lib/discipulei/rolagemProgramada'

/**
 * Leitura imersiva: no celular/tablet as barras do shell (topo e abas) saem
 * da tela ao rolar para baixo e voltam ao rolar para cima. A regra de quando
 * esconder fica em lib/discipulei/leituraImersiva.ts; aqui só se lê a posição
 * da rolagem e se marca o app.
 *
 * - O provedor (no ShellDiscipulei) guarda se está oculto e põe
 *   `data-interface-oculta` no elemento `.discipulei-app`, que define
 *   `--altura-barra-inferior` (o CSS zera a variável e desliza as barras).
 * - Cada tela de leitura liga `useLeituraImersiva()`; só uma por vez.
 * - Abaixo de 1024px apenas: o CSS ignora o atributo no computador.
 */

type Contexto = {
  oculto: boolean
  definir: (oculto: boolean) => void
  /** A tela ativa registra como voltar ao estado visível na posição atual. */
  registrarMostrar: (fn: (() => void) | null) => void
  mostrar: () => void
}

const ContextoImersivo = createContext<Contexto>({
  oculto: false,
  definir: () => {},
  registrarMostrar: () => {},
  mostrar: () => {},
})

export function LeituraImersivaProvider({ children }: { children: React.ReactNode }) {
  const [oculto, setOculto] = useState(false)
  const sentinela = useRef<HTMLSpanElement>(null)
  const mostrarAtivo = useRef<(() => void) | null>(null)

  // `.discipulei-app` vive no layout, acima do shell: marca-se o elemento de fora.
  useEffect(() => {
    const raiz = sentinela.current?.closest('.discipulei-app')
    if (!raiz) return
    raiz.toggleAttribute('data-interface-oculta', oculto)
    return () => raiz.removeAttribute('data-interface-oculta')
  }, [oculto])

  // Funções estáveis: o efeito de `useLeituraImersiva` depende delas e não pode reiniciar a cada mudança.
  const registrarMostrar = useCallback((fn: (() => void) | null) => {
    mostrarAtivo.current = fn
  }, [])
  const mostrar = useCallback(() => {
    mostrarAtivo.current?.()
    setOculto(false)
  }, [])

  const valor = useMemo<Contexto>(
    () => ({ oculto, definir: setOculto, registrarMostrar, mostrar }),
    [oculto, registrarMostrar, mostrar],
  )
  return (
    <ContextoImersivo.Provider value={valor}>
      <span ref={sentinela} hidden />
      {children}
    </ContextoImersivo.Provider>
  )
}

/** As barras do shell estão recolhidas agora? (Para o que flutua junto com elas.) */
export function useInterfaceOculta(): boolean {
  return useContext(ContextoImersivo).oculto
}

/**
 * Reabre as barras agora, na posição atual: zera o acumulado de descida, de
 * modo que só a próxima descida (>= 24px) volta a escondê-las.
 */
export function useMostrarInterface(): () => void {
  return useContext(ContextoImersivo).mostrar
}

const SELETOR_BARRAS = '[data-barra-imersiva]'

function focoNasBarras(): boolean {
  const ativo = document.activeElement
  if (!ativo || !ativo.closest(SELETOR_BARRAS)) return false
  // Só foco de teclado: o toque numa aba também a foca e não deve travar as barras.
  try {
    return ativo.matches(':focus-visible')
  } catch {
    return true
  }
}

/** Seletor, modal ou menu aberto, foco de teclado numa das barras, ou rolagem feita pelo código. */
function bloqueado(): boolean {
  return (
    rolagemProgramadaAtiva() ||
    !!document.querySelector('[data-seletor-conteudo]') ||
    !!document.querySelector('[role="dialog"][data-state="open"]') ||
    !!document.querySelector('[role="menu"][data-state="open"]') ||
    focoNasBarras()
  )
}

/**
 * Liga a leitura imersiva enquanto a tela está montada. Sem `rolagem` observa
 * a janela; com ela, o contêiner que rola (ex.: `#caderno-rolagem`). Ao
 * desmontar, as barras voltam.
 */
export function useLeituraImersiva(rolagem?: React.RefObject<HTMLElement | null>): void {
  const { definir, registrarMostrar } = useContext(ContextoImersivo)

  useEffect(() => {
    const el = rolagem ? rolagem.current : null
    if (rolagem && !el) return

    const ler = () =>
      el
        ? { y: el.scrollTop, visivel: el.clientHeight, total: el.scrollHeight }
        : { y: window.scrollY, visivel: window.innerHeight, total: document.documentElement.scrollHeight }

    let estado: EstadoImersivo = { ...ESTADO_INICIAL, ultimoY: ler().y }
    // Com as barras fora, o contêiner de rolagem pode crescer (Caderno: o CSS
    // devolve o espaço do topo e das abas, animando por 200ms). Para o "fim"
    // não oscilar: visível, a decisão de esconder usa a altura que o contêiner
    // terá oculto (atual + `crescimento`); oculto, usa a altura real, de modo
    // que chegar ao fim ainda reabre as barras. `crescimento` começa na soma
    // das barras e passa a ser o medido na primeira vez que as barras saem.
    let alturaComBarras = ler().visivel
    let crescimento = el
      ? Array.from(document.querySelectorAll<HTMLElement>(SELETOR_BARRAS)).reduce((soma, b) => soma + b.offsetHeight, 0)
      : 0
    let quadro = 0

    const aplicar = (novo: EstadoImersivo) => {
      estado = novo
      definir(novo.oculto)
    }

    const avaliar = () => {
      quadro = 0
      const { y, visivel, total } = ler()
      if (bloqueado()) {
        aplicar({ oculto: false, ultimoY: y, acumulado: 0 })
        alturaComBarras = visivel
        return
      }
      if (!estado.oculto) alturaComBarras = visivel
      else if (visivel > alturaComBarras) crescimento = visivel - alturaComBarras
      const alturaDoFim = estado.oculto ? visivel : visivel + crescimento
      const novo = proximoEstado(estado, y, alturaDoFim, total)
      if (novo !== estado) aplicar(novo)
    }

    const agendar = () => {
      if (!quadro) quadro = requestAnimationFrame(avaliar)
    }

    const aoFocar = (e: FocusEvent) => {
      if ((e.target as Element | null)?.closest?.(SELETOR_BARRAS)) agendar()
    }

    registrarMostrar(() => aplicar({ oculto: false, ultimoY: ler().y, acumulado: 0 }))

    const alvo: HTMLElement | Window = el ?? window
    alvo.addEventListener('scroll', agendar, { passive: true })
    window.addEventListener('resize', agendar, { passive: true })
    document.addEventListener('focusin', aoFocar)
    // Seletor/modal/menu abrem num portal filho do <body>: reavalia sem rolagem.
    const observador = new MutationObserver(agendar)
    observador.observe(document.body, { childList: true })

    return () => {
      alvo.removeEventListener('scroll', agendar)
      window.removeEventListener('resize', agendar)
      document.removeEventListener('focusin', aoFocar)
      observador.disconnect()
      if (quadro) cancelAnimationFrame(quadro)
      registrarMostrar(null)
      definir(false)
    }
  }, [rolagem, definir, registrarMostrar])
}
