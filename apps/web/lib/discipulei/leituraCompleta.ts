/**
 * Leitura completa no link compartilhado (N59): funções puras, sem React.
 *
 * - `mensagemDoErro`: chave de texto para o `detail` que a API devolve ao
 *   ligar a opção (AUTOR_NAO_ADULTO, POST_NAO_COMPARTILHAVEL).
 * - `opcaoLeitura`: esconde a opção do autor menor e diz o motivo.
 * - `mencoesComoTexto`: o link é público, então menção não leva ao perfil.
 *   Cada nó de menção vira texto simples com o nome visível.
 * - `lerConteudoCompartilhado`: o `content` chega como string (JSON do editor
 *   ou texto antigo); devolve o documento sem menções, ou o texto como está.
 * - `modoDoPost`: completo ou prévia, por `leitura_completa` e `content`.
 *   Nunca por `truncated`, que continua verdadeiro com o conteúdo inteiro.
 */

type No = { type?: string; text?: string; attrs?: Record<string, unknown>; content?: No[]; [k: string]: unknown }

const CHAVES: Record<string, string> = {
  AUTOR_NAO_ADULTO: 'compartilhar.leitura.erro_autor_nao_adulto',
  POST_NAO_COMPARTILHAVEL: 'compartilhar.leitura.erro_nao_compartilhavel',
}
const CHAVE_GENERICA = 'compartilhar.leitura.erro'

export function mensagemDoErro(detail: unknown): string {
  const codigo =
    typeof detail === 'string'
      ? detail
      : detail && typeof detail === 'object' && typeof (detail as { detail?: unknown }).detail === 'string'
        ? (detail as { detail: string }).detail
        : ''
  return CHAVES[codigo] ?? CHAVE_GENERICA
}

/**
 * O que a tela do autor mostra para a leitura completa (§10.5). Com
 * `leitura_completa_bloqueio` (só vem para o autor), a opção some e fica o
 * motivo numa linha; se já estava ligada, continua à mostra para desligar.
 */
export function opcaoLeitura(share: {
  leitura_completa?: boolean
  leitura_completa_bloqueio?: string | null
}): { mostrarOpcao: boolean; motivo: string | null } {
  const bloqueio = share.leitura_completa_bloqueio
  if (!bloqueio) return { mostrarOpcao: true, motivo: null }
  return { mostrarOpcao: !!share.leitura_completa, motivo: mensagemDoErro(bloqueio) }
}

function nomeDaMencao(attrs: Record<string, unknown> | undefined): string {
  const rotulo = typeof attrs?.label === 'string' ? attrs.label.trim() : ''
  if (rotulo) return rotulo
  const id = typeof attrs?.id === 'string' ? attrs.id.trim().replace(/^@+/, '') : ''
  return id ? `@${id}` : ''
}

function trocar(no: No): No[] {
  if (no.type === 'mention') {
    const nome = nomeDaMencao(no.attrs)
    return nome ? [{ type: 'text', text: nome }] : []
  }
  if (!Array.isArray(no.content)) return [no]
  return [{ ...no, content: no.content.flatMap(trocar) }]
}

/** Devolve uma cópia do documento com as menções trocadas por texto. */
export function mencoesComoTexto<T extends No>(doc: T): T {
  return trocar(doc)[0] as T
}

export function lerConteudoCompartilhado(content: string | null | undefined): No | string | null {
  if (!content) return null
  try {
    const doc = JSON.parse(content)
    if (doc && typeof doc === 'object' && doc.type === 'doc') return mencoesComoTexto(doc as No)
  } catch {
    // não é JSON: texto antigo
  }
  return content
}

export function modoDoPost(post: { leitura_completa?: boolean; content?: string | null }): 'completo' | 'previa' {
  return post.leitura_completa === true && !!post.content ? 'completo' : 'previa'
}
