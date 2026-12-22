/**
 * Redesenha o parágrafo editado quando o teclado do celular termina de compor.
 *
 * No Android o teclado (Gboard etc.) mantém a palavra em "composição"
 * enquanto se digita. Nesse tempo o ProseMirror não redesenha o nó de texto
 * composto (se redesenhasse, o teclado duplicaria letras), então uma
 * referência como "Marcos 6:10" é reconhecida mas o link não aparece. Ao fim
 * da composição o ProseMirror às vezes não marca o parágrafo para redesenho
 * (no Android ele adia o fim da composição enquanto há leitura pendente do
 * DOM) e o link só surgia ao reabrir a nota.
 *
 * Pior: digitando junto de um link já desenhado, o próprio Chrome do Android
 * desfaz o elemento <a> na tela, e o ProseMirror não percebe — continua
 * achando que o link está lá e reaproveita esse desenho em todo redesenho
 * (visto no celular: referência no estado, parágrafo sem <a>).
 *
 * Este plugin guarda onde foi a última edição e, pouco depois do
 * `compositionend` (e ao sair do editor), põe uma decoração INLINE nova sobre
 * todo o texto desse parágrafo. Como a decoração do texto muda, o ProseMirror
 * não pode reaproveitar o desenho antigo e redesenha o texto do zero, com os
 * links das referências, [[ligações]] e #tags. (Uma decoração de nó não basta:
 * ela só redesenha o contorno do parágrafo.) Nunca redesenha durante uma
 * composição.
 */
import { Plugin, PluginKey, type Transaction } from '@tiptap/pm/state'
import { Decoration, DecorationSet, type EditorView } from '@tiptap/pm/view'
import type { Node as PMNode } from '@tiptap/pm/model'

export interface EstadoRedesenho {
  decos: DecorationSet
  /** posição da última edição do documento (mapeada), ou null */
  ultima: number | null
  geracao: number
}

export const chaveRedesenho = new PluginKey<EstadoRedesenho>('redesenhoAposComposicao')

/** O ProseMirror fecha a composição em ~20 ms (+20 ms de leitura no Android). */
export const ESPERA_REDESENHO_MS = 80

/** Faixa [de, ate) do CONTEÚDO do bloco de texto que contém `pos`; null se vazio ou fora de um. */
function textoDoBloco(doc: PMNode, pos: number): [number, number] | null {
  const $pos = doc.resolve(Math.max(0, Math.min(pos, doc.content.size)))
  for (let d = $pos.depth; d > 0; d--) {
    if ($pos.node(d).isTextblock) {
      const de = $pos.start(d)
      const ate = $pos.end(d)
      return ate > de ? [de, ate] : null
    }
  }
  return null
}

/** Fim da última faixa alterada pela transação, no documento novo. */
function fimDaUltimaEdicao(tr: Transaction): number | null {
  let fim: number | null = null
  const mapas = tr.mapping.maps
  mapas.forEach((mapa, i) => {
    const resto = tr.mapping.slice(i + 1)
    mapa.forEach((_ai, _af, _ni, nf) => {
      fim = resto.map(nf, -1)
    })
  })
  return fim
}

function aplicar(tr: Transaction, anterior: EstadoRedesenho): EstadoRedesenho {
  let { decos, ultima, geracao } = anterior
  if (tr.docChanged) {
    decos = decos.map(tr.mapping, tr.doc)
    ultima = fimDaUltimaEdicao(tr) ?? (ultima == null ? null : tr.mapping.map(ultima))
  }
  if (tr.getMeta(chaveRedesenho)?.redesenhar) {
    const texto = ultima == null ? null : textoDoBloco(tr.doc, ultima)
    if (texto) {
      geracao += 1
      decos = DecorationSet.create(tr.doc, [
        Decoration.inline(texto[0], texto[1], { 'data-redesenho': String(geracao) }, { geracao }),
      ])
    }
  }
  return { decos, ultima, geracao }
}

type VisaoMinima = Pick<EditorView, 'state' | 'dispatch' | 'composing'> & { isDestroyed?: boolean }

/** Pede o redesenho, a menos que o teclado esteja compondo de novo. */
export function redesenharSePronto(view: VisaoMinima): void {
  if (view.isDestroyed || view.composing) return
  view.dispatch(view.state.tr.setMeta(chaveRedesenho, { redesenhar: true }).setMeta('addToHistory', false))
}

export function pluginRedesenhoAposComposicao(): Plugin<EstadoRedesenho> {
  return new Plugin<EstadoRedesenho>({
    key: chaveRedesenho,
    state: {
      init: () => ({ decos: DecorationSet.empty, ultima: null, geracao: 0 }),
      apply: aplicar,
    },
    props: {
      decorations: (state) => chaveRedesenho.getState(state)?.decos,
    },
    view(view) {
      let timer: ReturnType<typeof setTimeout> | undefined
      const agendar = () => {
        clearTimeout(timer)
        timer = setTimeout(() => redesenharSePronto(view), ESPERA_REDESENHO_MS)
      }
      view.dom.addEventListener('compositionend', agendar)
      view.dom.addEventListener('blur', agendar)
      return {
        destroy() {
          clearTimeout(timer)
          view.dom.removeEventListener('compositionend', agendar)
          view.dom.removeEventListener('blur', agendar)
        },
      }
    },
  })
}
