/**
 * Entrada do visitante (N59): funções puras, sem React nem next/*.
 *
 * - `destinoLogin`: para onde mandar quem chega sem sessão a uma página que
 *   exige login (comunidade, Agenda). Usa o `?next=` que a tela de login já
 *   aceita. Só caminho interno sobrevive; o resto cai em `/`. A tela de login
 *   e o /redirect_from_auth (proxy.ts) conferem de novo: três barreiras.
 * - `fonteOg`: de onde a imagem de prévia (/api/og) pode tirar o título.
 *   Nunca da sessão nem da leitura da comunidade, só de rotas públicas que
 *   não mostram conteúdo: a vitrine (nome da área) e o compartilhado (título
 *   do post que o autor liberou para fora).
 */

import { safeInternalPath } from '../../services/security/url.ts'

/** Login com volta para `caminho` (rota do navegador, sem /orgs/<slug>). */
export function destinoLogin(caminho: string | null | undefined): string {
  const seguro = caminho ? safeInternalPath(caminho, '/') : '/'
  return `/login?next=${encodeURIComponent(seguro || '/')}`
}

export type SituacaoSessao = 'visitante' | 'renovando' | 'logado'

/**
 * Quem pede a página, pela sessão do servidor (`getServerSession`):
 * - `visitante`: nenhuma sessão -> login com volta;
 * - `renovando`: membro com o access token vencido e o cookie de refresh
 *   ainda lá (`unresolved`). O servidor não pode renovar sem queimar o token
 *   (ver lib/auth/server.ts); o cliente renova e recarrega a rota. Nunca
 *   login nem 404 nem lista vazia;
 * - `logado`: tem access token.
 */
export function situacaoSessao(
  session: { unresolved?: boolean; tokens?: { access_token?: string } | null } | null | undefined
): SituacaoSessao {
  if (!session) return 'visitante'
  if (session.unresolved || !session.tokens?.access_token) return 'renovando'
  return 'logado'
}

/** Renovações pedidas pela tela de espera antes de oferecer "Entrar". */
export const MAX_TENTATIVAS_RENOVACAO = 2
/** Tempo máximo na tela de espera, aconteça o que acontecer. */
export const LIMITE_RENOVACAO_MS = 15_000
/** Quanto esperar a rota recarregada sair desta tela antes de tentar de novo. */
export const ESPERA_RECARGA_MS = 4_000

export interface EstadoRenovacao {
  /** Status do AuthContext no cliente. */
  status: 'loading' | 'authenticated' | 'unauthenticated'
  /** Renovações já pedidas por esta tela. */
  tentativas: number
  /** Há uma renovação em curso. */
  emAndamento: boolean
  /** Já recarregou a rota e ainda está dentro da espera de ESPERA_RECARGA_MS. */
  aguardandoRecarga: boolean
  /** Token devolvido pela última renovação desta tela (null = não veio token). */
  tokenNovo: string | null
  /** Token com que a rota foi recarregada da última vez. */
  recarregadoCom: string | null
  decorridoMs: number
}

export type AcaoRenovacao = 'esperar' | 'renovar' | 'recarregar' | 'entrar'

/**
 * Próximo passo da tela de espera do membro com o token vencido
 * (RenovarSessao). Recarrega a rota só com um token que esta tela acabou de
 * obter e só uma vez por token; renova no máximo MAX_TENTATIVAS_RENOVACAO
 * vezes; passado LIMITE_RENOVACAO_MS, oferece "Entrar". Nunca laço.
 */
export function proximaAcaoRenovacao(e: EstadoRenovacao): AcaoRenovacao {
  if (e.decorridoMs >= LIMITE_RENOVACAO_MS) return 'entrar'
  if (e.emAndamento || e.aguardandoRecarga) return 'esperar'
  if (e.tokenNovo && e.tokenNovo !== e.recarregadoCom) return 'recarregar'
  if (e.status === 'loading') return 'esperar'
  if (e.tentativas >= MAX_TENTATIVAS_RENOVACAO) return 'entrar'
  return 'renovar'
}

/** Uma área da vitrine: só metadados, nunca conteúdo (Task 3, §6.2). */
export interface AreaVitrine {
  community_uuid: string
  name: string
  secao: string | null
  ordem: number | null
  frase: string | null
  icone: string | null
  cor: string | null
  thumbnail_image: string | null
}

type RespostaHttp = { ok: boolean; json: () => Promise<unknown> }

const textoOuNulo = (v: unknown) => (typeof v === 'string' && v ? v : null)

/**
 * Lê a resposta de GET /communities/org/{id}/vitrine. Qualquer coisa que não
 * seja 2xx com uma lista vira lista vazia: org abaixo do plano Standard
 * responde 403, o limitador responde 429, e a página de entrada tem de abrir
 * mesmo assim (chamada + Entrar/Criar conta, sem áreas). Só os campos da
 * vitrine passam adiante.
 */
export async function lerVitrine(res: RespostaHttp | null | undefined): Promise<AreaVitrine[]> {
  if (!res || !res.ok) return []
  let dados: unknown
  try {
    dados = await res.json()
  } catch {
    return []
  }
  if (!Array.isArray(dados)) return []
  const areas: AreaVitrine[] = []
  for (const a of dados) {
    if (!a || typeof a !== 'object') continue
    const r = a as Record<string, unknown>
    if (typeof r.community_uuid !== 'string' || typeof r.name !== 'string') continue
    areas.push({
      community_uuid: r.community_uuid,
      name: r.name,
      secao: textoOuNulo(r.secao),
      ordem: typeof r.ordem === 'number' ? r.ordem : null,
      frase: textoOuNulo(r.frase),
      icone: textoOuNulo(r.icone),
      cor: textoOuNulo(r.cor),
      thumbnail_image: textoOuNulo(r.thumbnail_image),
    })
  }
  return areas
}

export type FonteOg = 'vitrine' | 'compartilhado' | 'fixa' | 'generica'

/**
 * `espaco` -> vitrine (só áreas abertas a todo membro, só o nome);
 * `discussao` -> compartilhado (só post compartilhável, só o título);
 * `comunidades` -> texto fixo; qualquer outra coisa -> imagem genérica.
 */
export function fonteOg(tipo: string | null | undefined): FonteOg {
  if (tipo === 'espaco') return 'vitrine'
  if (tipo === 'discussao') return 'compartilhado'
  if (tipo === 'comunidades') return 'fixa'
  return 'generica'
}

export type ResultadoCompartilhado = 'ok' | 'nao_encontrado' | 'tente_de_novo'

/**
 * Como o /p/ trata a resposta de GET /social/compartilhado (status HTTP, ou
 * null quando a API nem respondeu). Limite de ritmo (429) e falha da API
 * (5xx, rede) pedem nova tentativa; só o que a API nega vira 404. Assim um
 * pico de visitas não faz um link válido parecer apagado.
 */
export function resultadoCompartilhado(status: number | null | undefined): ResultadoCompartilhado {
  if (typeof status !== 'number') return 'tente_de_novo'
  if (status >= 200 && status < 300) return 'ok'
  if (status === 429 || status >= 500) return 'tente_de_novo'
  return 'nao_encontrado'
}

/**
 * Cabeçalhos que identificam o visitante, repassados nas chamadas que o
 * servidor Next faz à API em nome dele (/compartilhado, vitrine), para o
 * limite por IP contar o visitante e não o servidor. Repassados como vieram,
 * igual ao proxy de /api/auth: quem decide se confia neles é o
 * get_client_ip da API (só quando a conexão vem de endereço local, o proxy).
 * Nada de cookie nem token.
 */
export function cabecalhosDoVisitante(ler: (nome: string) => string | null | undefined): Record<string, string> {
  const saida: Record<string, string> = {}
  for (const [nome, chave] of [
    ['x-forwarded-for', 'X-Forwarded-For'],
    ['x-real-ip', 'X-Real-IP'],
  ] as const) {
    const valor = ler(nome)
    if (typeof valor === 'string' && valor.trim()) saida[chave] = valor.trim()
  }
  return saida
}

/**
 * Título da aba das páginas só com login (comunidade, post, evento). Os
 * metadados são genéricos para todos (prévia de link, buscadores); só o
 * `<title>` do membro logado ganha o nome real, buscado com o token dele.
 * Visitante e sessão renovando nem chamam a API. Erro ou nome vazio = genérico.
 */
export async function tituloDaAba(
  situacao: SituacaoSessao,
  buscarNome: () => Promise<string | null | undefined>,
  generico: string,
  formatar: (nome: string) => string
): Promise<string> {
  if (situacao !== 'logado') return generico
  try {
    const nome = await buscarNome()
    return typeof nome === 'string' && nome.trim() ? formatar(nome.trim()) : generico
  } catch {
    return generico
  }
}
