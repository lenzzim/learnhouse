/**
 * Cliente da comunidade v5 (24/11/2026): WhatsApp na entrada (N42),
 * configurações da org e grupo de autores (N45), salvos e compartilhar (N44).
 * Rotas em /api/v1/social; o servidor checa org e leitura em todas.
 *
 * A escolha do grupo do WhatsApp só volta para a própria pessoa e para admins.
 */
import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader, errorHandling } from '@services/utils/ts/requests'
import type { PostDoFeed } from '@services/communities/social'
import { resultadoCompartilhado, type ResultadoCompartilhado } from '@/lib/discipulei/entrada'

export type GrupoWhatsapp = 'homens' | 'mulheres'

/** Só se cada grupo tem link; o link em si nunca vem aqui. */
export interface WhatsappConfigurado {
  mulheres: boolean
  homens: boolean
}

export interface MeuWhatsapp {
  group: GrupoWhatsapp | null
  /** O passo único já foi mostrado (escolheu ou "Agora não"). */
  prompted: boolean
  /**
   * Link só do grupo escolhido (null sem escolha ou sem link configurado).
   * Espaço privativo: a API só devolve para membro logado da org.
   */
  url: string | null
  /** O grupo escolhido tem link? false = "Em breve o link aparece aqui". */
  configured: boolean
  /** A pessoa disse "Sim, entrei": o convite do Hoje some. */
  joined: boolean
}

export interface ConfigComunidade {
  is_author: boolean
  can_manage_events: boolean
  /** Admin ou grupo Equipe: vê a fila de moderação. */
  can_moderate?: boolean
  whatsapp: WhatsappConfigurado
}

export interface RefGrupo {
  usergroup_uuid: string
  name: string
}

export interface RefEspaco {
  community_uuid: string
  name: string
}

export interface ConfigOrgAdmin {
  authors_usergroup: RefGrupo | null
  men_usergroup: RefGrupo | null
  women_usergroup: RefGrupo | null
  whatsapp_men_url: string
  whatsapp_women_url: string
  default_whatsapp_men_url: string
  default_whatsapp_women_url: string
  /** Grupo sem link nenhum (nem painel nem env): mostrar aviso ao admin. */
  whatsapp_men_missing: boolean
  whatsapp_women_missing: boolean
  /** Passagem do dia: espaço que recebe o post (null = desligada). */
  passagem_community: RefEspaco | null
  /** Username de quem assina os posts (null = ninguém). */
  passagem_author_name: string | null
}

export interface ConfigOrgAdminUpdate {
  /** "" limpa; ausente mantém. */
  authors_usergroup_uuid?: string
  men_usergroup_uuid?: string
  women_usergroup_uuid?: string
  whatsapp_men_url?: string
  whatsapp_women_url?: string
  /** "" limpa; ausente mantém. */
  passagem_community_uuid?: string
  /** true = quem salva passa a assinar; false limpa; ausente mantém. */
  passagem_author_self?: boolean
}

export interface EscolhaWhatsappAdmin {
  user_uuid: string
  username: string
  first_name: string
  last_name: string
  whatsapp_group: GrupoWhatsapp | null
  /** Só sugestão: a entrada no grupo continua aprovada por um líder (N31). */
  suggested_usergroup: RefGrupo | null
  in_suggested_group: boolean
}

export interface PostCompartilhado {
  discussion_uuid: string
  community_uuid: string
  title: string
  author_name: string
  excerpt: string
  truncated: boolean
  label: string | null
  creation_date: string
  /** N59: o autor liberou o post inteiro no link. Decide o modo, não `truncated`. */
  leitura_completa?: boolean
  /** JSON do editor (ou texto antigo), só com a leitura completa valendo. */
  content?: string | null
}

export type PostSalvo = PostDoFeed & { saved: true }

/** Regras de cada espaço, guardadas em community.moderation_settings. */
export interface RegrasEspaco {
  /** 'all' = todos os membros publicam; 'group' = só um grupo de usuários. */
  post_policy?: 'all' | 'group'
  post_usergroup_uuid?: string | null
  comments_disabled?: boolean
  /** Nunca gera link público (ex.: "Pedidos de oração"). */
  not_shareable?: boolean
  /** Fixado no topo da lista de espaços desde (ISO 8601); null = não fixado. */
  pinned_at?: string | null
}

const base = () => `${getAPIUrl()}social`

async function chamar<T>(url: string, metodo: string, corpo: unknown, token?: string): Promise<T> {
  const res = await fetch(url, RequestBodyWithAuthHeader(metodo, corpo ?? null, null, token))
  return errorHandling(res)
}

// Config --------------------------------------------------------------------

export function obterConfigComunidade(orgId: number, token?: string) {
  return chamar<ConfigComunidade>(`${base()}/config?org_id=${orgId}`, 'GET', null, token)
}

export function obterConfigOrgAdmin(orgId: number, token?: string) {
  return chamar<ConfigOrgAdmin>(`${base()}/admin/settings?org_id=${orgId}`, 'GET', null, token)
}

export function salvarConfigOrgAdmin(orgId: number, dados: ConfigOrgAdminUpdate, token?: string) {
  return chamar<ConfigOrgAdmin>(`${base()}/admin/settings?org_id=${orgId}`, 'PUT', dados, token)
}

export function listarEscolhasWhatsapp(orgId: number, page: number, token?: string) {
  return chamar<EscolhaWhatsappAdmin[]>(`${base()}/admin/whatsapp?org_id=${orgId}&page=${page}&limit=50`, 'GET', null, token)
}

// WhatsApp (N42) ------------------------------------------------------------

export function obterMeuWhatsapp(orgId: number, token?: string) {
  return chamar<MeuWhatsapp>(`${base()}/whatsapp?org_id=${orgId}`, 'GET', null, token)
}

/**
 * group = escolha; dismissed = "Agora não"; group null sem dismissed = apagar a escolha.
 * joined = "Sim, entrei" (mande junto o grupo atual: a API não mexe no grupo quando só vem joined).
 */
export function salvarMeuWhatsapp(
  orgId: number,
  dados: { group: GrupoWhatsapp | null; dismissed?: boolean; joined?: boolean },
  token?: string
) {
  return chamar<MeuWhatsapp>(`${base()}/whatsapp?org_id=${orgId}`, 'PUT', dados, token)
}

// Salvos (N44) --------------------------------------------------------------

export function listarSalvos(orgId: number, page: number, token?: string) {
  return chamar<PostSalvo[]>(`${base()}/salvos?org_id=${orgId}&page=${page}&limit=20`, 'GET', null, token)
}

export function salvarPost(discussionUuid: string, salvo: boolean, token?: string) {
  return chamar<{ saved: boolean }>(
    `${base()}/discussions/${encodeURIComponent(discussionUuid)}/salvo`,
    salvo ? 'PUT' : 'DELETE',
    null,
    token
  )
}

// Compartilhar (N44) --------------------------------------------------------

export function alternarCompartilhamento(discussionUuid: string, ligado: boolean, token?: string) {
  return chamar<{ enabled: boolean; shareable: boolean }>(
    `${base()}/discussions/${encodeURIComponent(discussionUuid)}/compartilhamento`,
    'PUT',
    { enabled: ligado },
    token
  )
}

/** Liga/desliga a leitura completa no link (N59). Erro: `detail` = AUTOR_NAO_ADULTO | POST_NAO_COMPARTILHAVEL. */
export function definirLeituraCompleta(discussionUuid: string, ligado: boolean, token?: string) {
  return chamar<{ enabled: boolean }>(
    `${base()}/discussions/${encodeURIComponent(discussionUuid)}/leitura-completa`,
    'PUT',
    { enabled: ligado },
    token
  )
}

export type LeituraCompartilhado =
  | { estado: 'ok'; post: PostCompartilhado }
  | { estado: Exclude<ResultadoCompartilhado, 'ok'>; post: null }

/**
 * Prévia pública (sem login), chamada pelo servidor Next (/p/, /api/og).
 * `visitante` = cabecalhosDoVisitante(...) da requisição original, para o
 * limite por IP da API contar o visitante. Sem cache: desligou, sumiu.
 * 429/5xx/rede = `tente_de_novo`; o resto que não é 2xx = `nao_encontrado`.
 */
export async function lerPostCompartilhado(
  orgId: number,
  discussionUuid: string,
  visitante: Record<string, string> = {}
): Promise<LeituraCompartilhado> {
  let res: Response
  try {
    res = await fetch(`${base()}/compartilhado/${encodeURIComponent(discussionUuid)}?org_id=${orgId}`, {
      method: 'GET',
      headers: { ...visitante, 'Content-Type': 'application/json' },
      cache: 'no-store',
    })
  } catch {
    return { estado: 'tente_de_novo', post: null }
  }
  const estado = resultadoCompartilhado(res.status)
  if (estado !== 'ok') return { estado, post: null }
  try {
    return { estado: 'ok', post: (await res.json()) as PostCompartilhado }
  } catch {
    return { estado: 'tente_de_novo', post: null }
  }
}

/** Atalho: o post, ou null para qualquer coisa que não seja 2xx (imagem genérica no /api/og). */
export async function obterPostCompartilhado(
  orgId: number,
  discussionUuid: string,
  visitante: Record<string, string> = {}
): Promise<PostCompartilhado | null> {
  return (await lerPostCompartilhado(orgId, discussionUuid, visitante)).post
}

/** Caminho público do post compartilhado (sem o prefixo "discussion_"). */
export function caminhoCompartilhado(discussionUuid: string): string {
  return `/p/${discussionUuid.replace(/^discussion_/, '')}`
}
