/**
 * Cliente da API do Caderno (/api/v1/notes). Toda rota, menos a leitura por
 * link (/notes/shared/<token>), só devolve as notas da própria pessoa: nem
 * admin nem moderador leem o caderno de ninguém (LGPD art. 11).
 */
import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader, errorHandling } from '@services/utils/ts/requests'
import type { Propriedade } from '@/lib/caderno/propriedades'
import { ESQUEMA_EDITOR, dataLocal } from '@/lib/caderno/conteudo'
import { EVENTO_NOTA_PUBLICADA, EVENTO_TCD_SALVO } from '@/lib/discipulei/convitesEstudo'

/** Avisa o app (convites de estudo, N40) sem acoplar o Caderno à comunidade. */
function avisar(evento: string, detalhe?: unknown) {
  try {
    if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent(evento, { detail: detalhe }))
  } catch {
    // ambiente sem CustomEvent
  }
}

export type { Propriedade }

export type TipoNota = 'note' | 'tcd' | 'study'
export type Visibilidade = 'private' | 'link' | 'community'
export type EscopoLink = 'anyone_with_link' | 'members'

export interface RefBiblica {
  book: string
  chapter: number
  verse_start?: number | null
  verse_end?: number | null
}

export interface NotaResumo {
  note_uuid: string
  title: string
  kind: TipoNota
  tcd_date: string | null
  collection_uuid: string | null
  visibility: Visibilidade
  excerpt: string
  tags: string[]
  properties?: Propriedade[]
  /** dia da nota (AAAA-MM-DD): propriedade data, data do TCD ou dia da criação */
  day?: string
  created_at: string
  updated_at: string
  deleted_at: string | null
}

export interface Nota {
  note_uuid: string
  org_id: number
  title: string
  content_json: string
  kind: TipoNota
  tcd_date: string | null
  collection_uuid: string | null
  visibility: Visibilidade
  tags: string[]
  properties?: Propriedade[]
  links: { target_title: string; target_note_uuid: string | null }[]
  bible_refs: RefBiblica[]
  published_discussion_uuid: string | null
  published_community_uuid: string | null
  created_at: string
  updated_at: string
  deleted_at: string | null
  /** sobe a cada gravação; vai como base_revision no próximo salvamento */
  revision: number
  editor_schema?: number
}

export interface ListaNotas {
  items: NotaResumo[]
  total: number
  page: number
  limit: number
}

export interface Colecao {
  collection_uuid: string
  name: string
  parent_uuid: string | null
  position: number
  note_count: number
}

export interface Tag {
  tag_uuid: string
  name: string
  count: number
}

export interface Compartilhamento {
  share_uuid: string
  scope: EscopoLink
  created_at: string
  expires_at: string | null
}

export interface CompartilhamentoCriado extends Compartilhamento {
  token: string
}

export interface NotaCompartilhada {
  title: string
  content_json: string
  kind: TipoNota
  tcd_date: string | null
  updated_at: string
  author_name: string
  scope: EscopoLink
  properties?: Propriedade[]
}

export interface FiltrosNotas {
  collection_uuid?: string
  tag?: string
  kind?: TipoNota
  q?: string
  date_from?: string
  date_to?: string
  trash?: boolean
  page?: number
  limit?: number
  /** filtros por propriedade: ["tipo:Culto", "livro:João"] */
  prop?: string[]
}

const base = () => `${getAPIUrl()}notes`

async function chamar<T>(url: string, metodo: string, corpo: unknown, token?: string): Promise<T> {
  const res = await fetch(url, RequestBodyWithAuthHeader(metodo, corpo ?? null, null, token))
  return errorHandling(res)
}

/** Prefixo da API ↔ id curto da URL (/caderno/<id>). */
export const idDaNota = (noteUuid: string) => noteUuid.replace(/^note_/, '')
export const uuidDaNota = (id: string) => (id.startsWith('note_') ? id : `note_${id}`)

export function listarNotas(orgId: number, filtros: FiltrosNotas, token?: string) {
  const p = new URLSearchParams({ org_id: String(orgId) })
  for (const [k, v] of Object.entries(filtros)) {
    if (v === undefined || v === null || v === '') continue
    if (Array.isArray(v)) v.forEach((x) => x && p.append(k, String(x)))
    else p.set(k, String(v))
  }
  return chamar<ListaNotas>(`${base()}?${p}`, 'GET', null, token)
}

export function criarNota(
  dados: {
    org_id: number
    title?: string
    content_json?: string
    kind?: TipoNota
    collection_uuid?: string | null
    properties?: Propriedade[]
    /** dia local de quem cria (AAAA-MM-DD); o servidor usa para o dia da criação */
    local_date?: string
    /** uuid gerado aqui (novoUuidNota): repetir o envio não duplica a nota */
    note_uuid?: string
  },
  token?: string
) {
  return chamar<Nota>(
    base(),
    'POST',
    { ...dados, local_date: dados.local_date ?? dataLocal(), editor_schema: ESQUEMA_EDITOR },
    token
  )
}

export function obterNota(noteUuid: string, token?: string) {
  return chamar<Nota>(`${base()}/${encodeURIComponent(noteUuid)}`, 'GET', null, token)
}

export function salvarNota(
  noteUuid: string,
  dados: {
    title?: string
    content_json?: string
    collection_uuid?: string
    bible_refs?: RefBiblica[]
    properties?: Propriedade[]
    /** revisão que esta tela editou; se mudou no servidor, 409 (conflitoDeRevisao) */
    base_revision?: number
  },
  token?: string
) {
  const corpo = dados.content_json !== undefined ? { ...dados, editor_schema: ESQUEMA_EDITOR } : dados
  return chamar<Nota>(`${base()}/${encodeURIComponent(noteUuid)}`, 'PUT', corpo, token).then((nota) => {
    // TCD salvo com texto novo (N40). O convite espera a pessoa parar de escrever.
    if (nota?.kind === 'tcd' && dados.content_json !== undefined) {
      avisar(EVENTO_TCD_SALVO, { note_uuid: nota.note_uuid })
    }
    return nota
  })
}

/** Versão atual da nota quando o salvamento foi recusado por revisão velha. */
export function conflitoDeRevisao(e: unknown): Nota | null {
  const err = e as { status?: number; detail?: { code?: string; current?: Nota } } | null
  if (err?.status === 409 && err.detail?.code === 'revision_conflict' && err.detail.current) {
    return err.detail.current
  }
  return null
}

export function moverParaLixeira(noteUuid: string, token?: string) {
  return chamar<{ ok: boolean }>(`${base()}/${encodeURIComponent(noteUuid)}`, 'DELETE', null, token)
}

export function restaurarNota(noteUuid: string, token?: string) {
  return chamar<Nota>(`${base()}/${encodeURIComponent(noteUuid)}/restore`, 'POST', null, token)
}

export function apagarDeVez(noteUuid: string, token?: string) {
  return chamar<{ ok: boolean }>(`${base()}/${encodeURIComponent(noteUuid)}/permanent`, 'DELETE', null, token)
}

/** Nota com esse título exato (sem diferenciar maiúsculas), ou null. */
export async function resolverTitulo(orgId: number, titulo: string, token?: string): Promise<NotaResumo | null> {
  try {
    return await chamar<NotaResumo>(
      `${base()}/resolve?org_id=${orgId}&title=${encodeURIComponent(titulo)}`,
      'GET',
      null,
      token
    )
  } catch (e: any) {
    if (e?.status === 404) return null
    throw e
  }
}

/** TCD do dia, só se já existir (404 quando ainda não foi criado). */
export function obterTcd(orgId: number, data: string, token?: string) {
  return chamar<Nota>(`${base()}/tcd/${encodeURIComponent(data)}?org_id=${orgId}`, 'GET', null, token)
}

/** TCD do dia: abre o que existe ou cria (idempotente). */
export function abrirTcd(orgId: number, data: string, token?: string) {
  return chamar<Nota>(`${base()}/tcd`, 'POST', { org_id: orgId, date: data }, token)
}

export function calendarioTcd(orgId: number, mes: string, hoje: string, token?: string) {
  return chamar<{ dates: string[]; streak: number; note_dates: string[] }>(
    `${base()}/tcd-calendar?org_id=${orgId}&month=${mes}&today=${hoje}`,
    'GET',
    null,
    token
  )
}

export type NotasDoDia = { date: string; tcd: NotaResumo | null; notes: NotaResumo[] }

/** Todas as notas do dia: o TCD (se existir e não estiver na lixeira) e as demais. */
export function notasDoDia(orgId: number, data: string, token?: string) {
  return chamar<NotasDoDia>(`${base()}/day/${encodeURIComponent(data)}?org_id=${orgId}`, 'GET', null, token)
}

export function backlinks(noteUuid: string, token?: string) {
  return chamar<NotaResumo[]>(`${base()}/${encodeURIComponent(noteUuid)}/backlinks`, 'GET', null, token)
}

export async function exportarMarkdown(noteUuid: string, token?: string): Promise<{ nome: string; texto: string }> {
  const res = await fetch(
    `${base()}/${encodeURIComponent(noteUuid)}/export`,
    RequestBodyWithAuthHeader('GET', null, null, token)
  )
  if (!res.ok) throw Object.assign(new Error('export'), { status: res.status })
  const disp = res.headers.get('content-disposition') || ''
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disp)
  return { nome: m ? decodeURIComponent(m[1]) : 'nota.md', texto: await res.text() }
}

export function listarColecoes(orgId: number, token?: string) {
  return chamar<Colecao[]>(`${base()}/collections?org_id=${orgId}`, 'GET', null, token)
}

export function criarColecao(orgId: number, nome: string, paiUuid: string | null, token?: string) {
  return chamar<Colecao>(`${base()}/collections`, 'POST', { org_id: orgId, name: nome, parent_uuid: paiUuid }, token)
}

export function editarColecao(
  uuid: string,
  dados: { name?: string; parent_uuid?: string; position?: number },
  token?: string
) {
  return chamar<Colecao>(`${base()}/collections/${encodeURIComponent(uuid)}`, 'PUT', dados, token)
}

export function apagarColecao(uuid: string, token?: string) {
  return chamar<{ ok: boolean }>(`${base()}/collections/${encodeURIComponent(uuid)}`, 'DELETE', null, token)
}

export function listarTags(orgId: number, token?: string) {
  return chamar<Tag[]>(`${base()}/tags?org_id=${orgId}`, 'GET', null, token)
}

export function renomearTag(tagUuid: string, nome: string, token?: string) {
  return chamar<Tag>(`${base()}/tags/${encodeURIComponent(tagUuid)}`, 'PUT', { name: nome }, token)
}

export function listarLinks(noteUuid: string, token?: string) {
  return chamar<Compartilhamento[]>(`${base()}/${encodeURIComponent(noteUuid)}/shares`, 'GET', null, token)
}

export function criarLink(noteUuid: string, escopo: EscopoLink, token?: string) {
  return chamar<CompartilhamentoCriado>(
    `${base()}/${encodeURIComponent(noteUuid)}/shares`,
    'POST',
    { scope: escopo },
    token
  )
}

export function revogarLink(noteUuid: string, shareUuid: string, token?: string) {
  return chamar<{ ok: boolean }>(
    `${base()}/${encodeURIComponent(noteUuid)}/shares/${encodeURIComponent(shareUuid)}`,
    'DELETE',
    null,
    token
  )
}

export function publicarNaComunidade(noteUuid: string, communityUuid: string, token?: string) {
  return chamar<{ discussion_uuid: string; community_uuid: string }>(
    `${base()}/${encodeURIComponent(noteUuid)}/publish`,
    'POST',
    { community_uuid: communityUuid },
    token
  ).then((r) => {
    avisar(EVENTO_NOTA_PUBLICADA, r)
    return r
  })
}

/** Copia as notas antigas ("Meu caderno" = discussões privadas). Idempotente. */
export function migrarCadernoAntigo(orgId: number, token?: string) {
  return chamar<{ copied: number }>(`${base()}/migrate-legacy?org_id=${orgId}`, 'POST', null, token)
}

/** Leitura pública por link. Sem cache e sem referer. */
export async function lerCompartilhada(tokenLink: string, tokenSessao?: string): Promise<NotaCompartilhada> {
  const opcoes = RequestBodyWithAuthHeader('GET', null, null, tokenSessao)
  const res = await fetch(`${base()}/shared/${encodeURIComponent(tokenLink)}`, {
    ...opcoes,
    referrerPolicy: 'no-referrer',
  })
  return errorHandling(res)
}

/* ------------------------------------------------------- modelos do usuário */

export interface ModeloUsuario {
  template_uuid: string
  name: string
  kind: TipoNota | null
  content_json: string
  properties?: Propriedade[]
  created_at: string
  updated_at: string
}

export function listarModelos(orgId: number, token?: string) {
  return chamar<ModeloUsuario[]>(`${base()}/templates?org_id=${orgId}`, 'GET', null, token)
}

export function criarModelo(
  dados: { org_id: number; name: string; content_json: string; kind?: TipoNota | null; properties?: Propriedade[] },
  token?: string
) {
  return chamar<ModeloUsuario>(`${base()}/templates`, 'POST', dados, token)
}

export function apagarModelo(uuid: string, token?: string) {
  return chamar<{ ok: boolean }>(`${base()}/templates/${encodeURIComponent(uuid)}`, 'DELETE', null, token)
}

/* ------------------------------------------------------- propriedades */

export interface ValoresPropriedade {
  key: string
  values: { value: string; count: number }[]
}

/** Chaves e valores já usados nas notas (para sugestões e filtros). */
export function listarPropriedades(orgId: number, token?: string) {
  return chamar<ValoresPropriedade[]>(`${base()}/properties?org_id=${orgId}`, 'GET', null, token)
}

/* ------------------------------------------------------------ imagens */

export interface Anexo {
  attachment_uuid: string
  mime: string
  size: number
  width: number | null
  height: number | null
}

export const TIPOS_IMAGEM = ['image/jpeg', 'image/png', 'image/webp', 'image/gif']
export const IMAGEM_MAX_BYTES = 5 * 1024 * 1024

/** Envia uma imagem para a nota (privada; só o dono lê). */
export async function enviarImagem(noteUuid: string, arquivo: File | Blob, token?: string): Promise<Anexo> {
  const corpo = new FormData()
  corpo.append('file', arquivo, (arquivo as File).name || 'imagem')
  const res = await fetch(`${base()}/${encodeURIComponent(noteUuid)}/attachments`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    credentials: 'include',
    cache: 'no-store',
    body: corpo,
  })
  return errorHandling(res)
}

/** Endereço de leitura de um anexo em cada contexto. */
export const urlAnexo = {
  dono: (anexo: string) => `${base()}/attachments/${encodeURIComponent(anexo)}`,
  link: (tokenLink: string) => (anexo: string) =>
    `${base()}/shared/${encodeURIComponent(tokenLink)}/attachments/${encodeURIComponent(anexo)}`,
  discussao: (anexo: string) => `${base()}/discussion-attachments/${encodeURIComponent(anexo)}`,
}
