/**
 * Carrega textos da Bíblia no cliente, com cache em memória:
 *  - traduções: public/biblia-dados/<versão>/<ID>.json
 *  - original (STEPBible): public/biblia-dados/original/<ID>/<cap>.json
 *  - léxico (STEPBible): public/biblia-dados/lexico/<H|G>/<bloco>.json
 *  - traduções do original: original-<pt|es>/ e lexico-<pt|es>/ (falha = inglês)
 * O caminho /biblia-dados/ é excluído do proxy de tenancy (ver proxy.ts),
 * então tudo é servido direto do /public.
 */
import { intervaloVersos, livroPorId, type NomesLivros, type Referencia } from './referencias'
import { VERSAO_PADRAO, versaoPorId } from './versoes'
import {
  caminhoGlosas,
  caminhoLexico,
  caminhoLexicoTraduzido,
  type CapituloOriginal,
  type GlosasCapitulo,
  type IdiomaOriginal,
  type Verbete,
  type VerbeteTraduzido,
} from './original'

export interface LivroDados {
  id: string
  nome: string
  abrev: string
  /** capitulos[c - 1][v - 1] = texto do versículo v do capítulo c ("" quando a versão não tem o versículo) */
  capitulos: string[][]
}

export interface Versiculo {
  numero: number
  texto: string
}

const RAIZ = '/biblia-dados'

const cacheJson = new Map<string, Promise<unknown>>()

function buscarJson<T>(url: string): Promise<T> {
  let p = cacheJson.get(url) as Promise<T> | undefined
  if (!p) {
    p = fetch(url)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`)
        return r.json() as Promise<T>
      })
      .catch((e) => {
        // não guarda falha no cache: a próxima tentativa refaz o fetch
        cacheJson.delete(url)
        throw e
      })
    cacheJson.set(url, p)
  }
  return p
}

export function carregarLivro(livroId: string, versao: string = VERSAO_PADRAO): Promise<LivroDados> {
  if (!livroPorId(livroId)) return Promise.reject(new Error(`livro desconhecido: ${livroId}`))
  if (!versaoPorId(versao)) return Promise.reject(new Error(`versão desconhecida: ${versao}`))
  return buscarJson<LivroDados>(`${RAIZ}/${versao}/${livroId}.json`)
}

interface IndiceVersao {
  livros: { id: string; nome: string; abrev: string }[]
}

/**
 * Nomes dos livros na versão (do index.json dela, já localizados: WEB/KJV em
 * inglês, RV1909/VBL em espanhol). Para o seletor de livro e os títulos.
 */
export async function carregarNomesLivros(versao: string = VERSAO_PADRAO): Promise<NomesLivros> {
  if (!versaoPorId(versao)) throw new Error(`versão desconhecida: ${versao}`)
  const indice = await buscarJson<IndiceVersao>(`${RAIZ}/${versao}/index.json`)
  const nomes: NomesLivros = {}
  for (const l of indice.livros) nomes[l.id] = { nome: l.nome, abrev: l.abrev }
  return nomes
}

/** Versículos cobertos pela referência (capítulo inteiro se não houver versículo); vazios ficam de fora. */
export async function versiculosDaReferencia(ref: Referencia, versao: string = VERSAO_PADRAO): Promise<Versiculo[]> {
  const livro = await carregarLivro(ref.livroId, versao)
  const capitulo = livro.capitulos[ref.capitulo - 1] ?? []
  const intervalo = intervaloVersos(ref)
  if (!intervalo) return []
  const [ini, fim] = intervalo
  const out: Versiculo[] = []
  for (let v = ini; v <= fim && v <= capitulo.length; v++) {
    if (capitulo[v - 1]) out.push({ numero: v, texto: capitulo[v - 1] })
  }
  return out
}

/** Palavras do hebraico/grego do capítulo (índice = versículo; 0 = título dos Salmos). */
export function carregarOriginal(livroId: string, capitulo: number): Promise<CapituloOriginal> {
  if (!livroPorId(livroId) || !Number.isInteger(capitulo) || capitulo < 1) {
    return Promise.reject(new Error('capítulo inválido'))
  }
  return buscarJson<CapituloOriginal>(`${RAIZ}/original/${livroId}/${capitulo}.json`)
}

export async function carregarVerbete(strong: string): Promise<Verbete | null> {
  const caminho = caminhoLexico(strong)
  if (!caminho) return null
  const bloco = await buscarJson<Record<string, Verbete>>(caminho)
  return bloco[strong] ?? null
}

export interface OriginalNaLingua {
  capitulo: CapituloOriginal
  glosas: GlosasCapitulo | null
}

/** Original + glosas da língua, em paralelo. Falha das glosas (ou inglês) = null. */
export async function carregarOriginalNaLingua(
  livroId: string,
  capitulo: number,
  idioma: IdiomaOriginal
): Promise<OriginalNaLingua> {
  const caminho = caminhoGlosas(livroId, capitulo, idioma)
  const [cap, glosas] = await Promise.all([
    carregarOriginal(livroId, capitulo),
    caminho ? buscarJson<GlosasCapitulo>(caminho).catch(() => null) : Promise.resolve(null),
  ])
  return { capitulo: cap, glosas }
}

export interface VerbeteNaLingua {
  verbete: Verbete | null
  traducao: VerbeteTraduzido | null
}

/** Verbete + tradução da língua. A tradução nunca derruba: falha ou ausência = null. */
export async function carregarVerbeteNaLingua(strong: string, idioma: IdiomaOriginal): Promise<VerbeteNaLingua> {
  const caminho = caminhoLexicoTraduzido(strong, idioma)
  const [verbete, traducao] = await Promise.all([
    carregarVerbete(strong),
    caminho
      ? buscarJson<Record<string, VerbeteTraduzido>>(caminho)
          .then((b) => b[strong] ?? null)
          .catch(() => null)
      : Promise.resolve(null),
  ])
  return { verbete, traducao }
}

/**
 * URL relativa do leitor para uma referência (mesmo host da org). Sem `v`, o
 * leitor abre na versão padrão do idioma de quem lê; `padrao` é essa versão,
 * para não repetir na URL.
 */
export function hrefLeitor(codigo: string, versao?: string, padrao: string = VERSAO_PADRAO): string {
  let href = `/biblia?ref=${encodeURIComponent(codigo)}`
  if (versao && versao !== padrao && versaoPorId(versao)) href += `&v=${versao}`
  return href
}
