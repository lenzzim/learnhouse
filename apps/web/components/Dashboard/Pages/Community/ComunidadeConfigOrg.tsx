'use client'

/**
 * Painel do admin: configurações da comunidade para a org inteira (v5).
 *
 * - **Grupo de autores** (N45): publica nos espaços com "quem pode publicar =
 *   grupo" (ex.: Blog) e cria bate-papos. Admins e mantenedores sempre podem.
 * - **Grupos Homens e Mulheres** (N31/N42): usados só para *sugerir* ao admin
 *   em que grupo cada pessoa deveria entrar; ninguém é adicionado
 *   automaticamente — a entrada continua aprovada por um líder.
 * - **Passagem do dia**: espaço que recebe o post diário e a conta que o assina.
 * - **Links do WhatsApp**: vazio = padrão (variável de ambiente ou o link fixo).
 * - **Escolhas**: quem escolheu qual grupo (visível só aqui, para admins).
 */

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { Settings2 } from 'lucide-react'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { getUserGroups } from '@services/usergroups/usergroups'
import {
  listarEscolhasWhatsapp,
  obterConfigOrgAdmin,
  salvarConfigOrgAdmin,
  type ConfigOrgAdmin,
  type ConfigOrgAdminUpdate,
  type EscolhaWhatsappAdmin,
  type RefEspaco,
} from '@services/communities/membros'
import { BOTAO_SECUNDARIO } from '@components/Discipulei/Navegacao/estilos'

const CAMPO =
  'w-full min-h-11 rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-900 outline-none focus-visible:ring-2 focus-visible:ring-black'
const ROTULO = 'block text-sm font-semibold text-gray-800'
const AJUDA = 'mt-1 text-xs text-gray-500'

interface Grupo {
  id: number
  usergroup_uuid: string
  name: string
}

export default function ComunidadeConfigOrg({ orgId, espacos = [] }: { orgId: number; espacos?: RefEspaco[] }) {
  const { t } = useTranslation()
  const session = useLHSession() as any
  const token: string | undefined = session?.data?.tokens?.access_token
  const queryClient = useQueryClient()
  const chave = ['discipulei', 'admin', 'config-org', orgId]

  const config = useQuery<ConfigOrgAdmin>({
    queryKey: chave,
    queryFn: () => obterConfigOrgAdmin(orgId, token),
    enabled: !!orgId && !!token,
  })

  const grupos = useQuery<any, Error, Grupo[]>({
    queryKey: ['discipulei', 'admin', 'usergroups', orgId],
    queryFn: () => getUserGroups(orgId, token as string),
    select: (res: any) => {
      const lista = res?.data ?? res
      return Array.isArray(lista) ? lista : []
    },
    enabled: !!orgId && !!token,
    staleTime: 60_000,
  })

  const [pagina, setPagina] = useState(1)
  const escolhas = useQuery<EscolhaWhatsappAdmin[]>({
    queryKey: ['discipulei', 'admin', 'whatsapp', orgId, pagina],
    queryFn: () => listarEscolhasWhatsapp(orgId, pagina, token),
    enabled: !!orgId && !!token,
  })

  const [autores, setAutores] = useState('')
  const [homens, setHomens] = useState('')
  const [mulheres, setMulheres] = useState('')
  const [linkHomens, setLinkHomens] = useState('')
  const [linkMulheres, setLinkMulheres] = useState('')
  const [passagem, setPassagem] = useState('')
  const [salvando, setSalvando] = useState(false)

  // Valores do servidor, um a um: assinar ou remover a assinatura não apaga o
  // que ainda não foi salvo nos outros campos.
  const salvoAutores = config.data?.authors_usergroup?.usergroup_uuid ?? ''
  const salvoHomens = config.data?.men_usergroup?.usergroup_uuid ?? ''
  const salvoMulheres = config.data?.women_usergroup?.usergroup_uuid ?? ''
  const salvoLinkHomens = config.data?.whatsapp_men_url ?? ''
  const salvoLinkMulheres = config.data?.whatsapp_women_url ?? ''
  const salvoPassagem = config.data?.passagem_community?.community_uuid ?? ''

  useEffect(() => {
    setAutores(salvoAutores)
    setHomens(salvoHomens)
    setMulheres(salvoMulheres)
    setLinkHomens(salvoLinkHomens)
    setLinkMulheres(salvoLinkMulheres)
    setPassagem(salvoPassagem)
  }, [salvoAutores, salvoHomens, salvoMulheres, salvoLinkHomens, salvoLinkMulheres, salvoPassagem])

  const enviar = async (dados: ConfigOrgAdminUpdate) => {
    setSalvando(true)
    try {
      const novo = await salvarConfigOrgAdmin(orgId, dados, token)
      queryClient.setQueryData(chave, novo)
      queryClient.invalidateQueries({ queryKey: ['discipulei', 'admin', 'whatsapp', orgId] })
      toast.success(t('admin_comunidade.salvo'))
    } catch (err: any) {
      toast.error((typeof err?.detail === 'string' && err.detail) || t('admin_comunidade.erro'))
    } finally {
      setSalvando(false)
    }
  }

  const salvar = (e: React.FormEvent) => {
    e.preventDefault()
    enviar({
      authors_usergroup_uuid: autores,
      men_usergroup_uuid: homens,
      women_usergroup_uuid: mulheres,
      whatsapp_men_url: linkHomens.trim(),
      whatsapp_women_url: linkMulheres.trim(),
      passagem_community_uuid: passagem,
    })
  }

  const listaGrupos = grupos.data ?? []
  const seletor = (id: string, valor: string, mudar: (v: string) => void) => (
    <select id={id} value={valor} onChange={(e) => mudar(e.target.value)} className={CAMPO}>
      <option value="">{t('admin_comunidade.nenhum_grupo')}</option>
      {listaGrupos.map((g) => (
        <option key={g.usergroup_uuid} value={g.usergroup_uuid}>
          {g.name}
        </option>
      ))}
    </select>
  )

  // O espaço salvo continua na lista mesmo que não tenha vindo na página de espaços.
  const espacoSalvo = config.data?.passagem_community
  const listaEspacos =
    espacoSalvo && !espacos.some((c) => c.community_uuid === espacoSalvo.community_uuid)
      ? [espacoSalvo, ...espacos]
      : espacos
  const autorPassagem = config.data?.passagem_author_name

  const nomePessoa = (p: EscolhaWhatsappAdmin) => `${p.first_name || ''} ${p.last_name || ''}`.trim() || p.username

  return (
    <section className="mb-8 rounded-xl border border-gray-200 bg-white p-5 nice-shadow" aria-labelledby="config-comunidade">
      <div className="flex items-center gap-2">
        <Settings2 size={18} aria-hidden="true" className="text-gray-500" />
        <h2 id="config-comunidade" className="text-lg font-bold text-gray-900">
          {t('admin_comunidade.titulo')}
        </h2>
      </div>
      <p className="mt-1 text-sm text-gray-500">{t('admin_comunidade.descricao')}</p>

      {config.isLoading ? (
        <div className="mt-4 h-40 animate-pulse rounded-lg bg-gray-100" aria-hidden="true" />
      ) : config.isError ? (
        <p className="mt-4 text-sm text-gray-600">{t('admin_comunidade.erro_carregar')}</p>
      ) : (
        <form onSubmit={salvar} className="mt-5 grid gap-5 md:grid-cols-2">
          <div className="md:col-span-2">
            <label htmlFor="cfg-autores" className={ROTULO}>
              {t('admin_comunidade.grupo_autores')}
            </label>
            {seletor('cfg-autores', autores, setAutores)}
            <p className={AJUDA}>{t('admin_comunidade.grupo_autores_ajuda')}</p>
          </div>

          <div>
            <label htmlFor="cfg-homens" className={ROTULO}>
              {t('admin_comunidade.grupo_homens')}
            </label>
            {seletor('cfg-homens', homens, setHomens)}
          </div>
          <div>
            <label htmlFor="cfg-mulheres" className={ROTULO}>
              {t('admin_comunidade.grupo_mulheres')}
            </label>
            {seletor('cfg-mulheres', mulheres, setMulheres)}
          </div>
          <p className={`${AJUDA} md:col-span-2 -mt-3`}>{t('admin_comunidade.grupos_genero_ajuda')}</p>

          <div>
            <label htmlFor="cfg-link-homens" className={ROTULO}>
              {t('admin_comunidade.link_homens')}
            </label>
            <input
              id="cfg-link-homens"
              type="url"
              inputMode="url"
              value={linkHomens}
              onChange={(e) => setLinkHomens(e.target.value)}
              placeholder={config.data?.default_whatsapp_men_url}
              className={CAMPO}
            />
            <p className={`${AJUDA} break-all`}>
              {config.data?.default_whatsapp_men_url
                ? t('admin_comunidade.link_padrao', { url: config.data.default_whatsapp_men_url })
                : t('admin_comunidade.link_sem_padrao')}
            </p>
            {config.data?.whatsapp_men_missing && (
              <p role="status" className="mt-1 rounded-md bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
                {t('admin_comunidade.aviso_sem_link')}
              </p>
            )}
          </div>
          <div>
            <label htmlFor="cfg-link-mulheres" className={ROTULO}>
              {t('admin_comunidade.link_mulheres')}
            </label>
            <input
              id="cfg-link-mulheres"
              type="url"
              inputMode="url"
              value={linkMulheres}
              onChange={(e) => setLinkMulheres(e.target.value)}
              placeholder={config.data?.default_whatsapp_women_url}
              className={CAMPO}
            />
            <p className={`${AJUDA} break-all`}>
              {config.data?.default_whatsapp_women_url
                ? t('admin_comunidade.link_padrao', { url: config.data.default_whatsapp_women_url })
                : t('admin_comunidade.link_sem_padrao')}
            </p>
            {config.data?.whatsapp_women_missing && (
              <p role="status" className="mt-1 rounded-md bg-amber-50 px-3 py-2 text-xs font-medium text-amber-900">
                {t('admin_comunidade.aviso_sem_link')}
              </p>
            )}
          </div>

          <fieldset className="grid gap-5 border-t border-gray-100 pt-5 md:col-span-2 md:grid-cols-2">
            <legend className="sr-only">{t('admin_comunidade.passagem_titulo')}</legend>
            <h3 aria-hidden="true" className="text-base font-bold text-gray-900 md:col-span-2">
              {t('admin_comunidade.passagem_titulo')}
            </h3>
            <div>
              <label htmlFor="cfg-passagem-espaco" className={ROTULO}>
                {t('admin_comunidade.passagem_espaco')}
              </label>
              <select id="cfg-passagem-espaco" value={passagem} onChange={(e) => setPassagem(e.target.value)} className={CAMPO}>
                <option value="">{t('admin_comunidade.passagem_nenhum')}</option>
                {listaEspacos.map((c) => (
                  <option key={c.community_uuid} value={c.community_uuid}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
            <div role="group" aria-labelledby="cfg-passagem-autor">
              <span id="cfg-passagem-autor" className={ROTULO}>
                {t('admin_comunidade.passagem_autor')}
              </span>
              <div className="flex flex-wrap items-center gap-2">
                <span role="status" className="me-1 inline-flex min-h-11 min-w-0 items-center break-all text-sm text-gray-900">
                  {autorPassagem ? `@${autorPassagem}` : t('admin_comunidade.passagem_sem_autor')}
                </span>
                <button
                  type="button"
                  disabled={salvando}
                  onClick={() => enviar({ passagem_author_self: true })}
                  className={`${BOTAO_SECUNDARIO} min-h-11 rounded-full! px-4 text-sm disabled:opacity-60`}
                >
                  {t('admin_comunidade.passagem_assinar')}
                </button>
                {autorPassagem && (
                  <button
                    type="button"
                    disabled={salvando}
                    onClick={() => enviar({ passagem_author_self: false })}
                    className={`${BOTAO_SECUNDARIO} min-h-11 rounded-full! px-4 text-sm disabled:opacity-60`}
                  >
                    {t('admin_comunidade.passagem_remover')}
                  </button>
                )}
              </div>
            </div>
            <p className={`${AJUDA} md:col-span-2 -mt-3`}>{t('admin_comunidade.passagem_ajuda')}</p>
          </fieldset>

          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={salvando}
              className="min-h-11 rounded-lg bg-black px-5 text-sm font-bold text-white disabled:opacity-60"
            >
              {salvando ? t('admin_comunidade.salvando') : t('admin_comunidade.salvar')}
            </button>
          </div>
        </form>
      )}

      <div className="mt-8 border-t border-gray-100 pt-5">
        <h3 className="text-base font-bold text-gray-900">{t('admin_comunidade.escolhas_titulo')}</h3>
        <p className="mt-1 text-xs text-gray-500">{t('admin_comunidade.escolhas_ajuda')}</p>
        {escolhas.isLoading ? (
          <div className="mt-3 h-20 animate-pulse rounded-lg bg-gray-100" aria-hidden="true" />
        ) : (escolhas.data?.length ?? 0) === 0 ? (
          <p className="mt-3 text-sm text-gray-500">
            {pagina > 1 ? t('admin_comunidade.escolhas_fim') : t('admin_comunidade.escolhas_vazio')}
          </p>
        ) : (
          <ul className="mt-3 divide-y divide-gray-100 rounded-lg border border-gray-100">
            {escolhas.data!.map((p) => (
              <li key={p.user_uuid} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2.5 text-sm">
                <span className="min-w-0 flex-1 truncate font-medium text-gray-900">
                  {nomePessoa(p)} <span className="font-normal text-gray-500">@{p.username}</span>
                </span>
                <span className="text-gray-700">
                  {p.whatsapp_group === 'homens' ? t('admin_comunidade.escolheu_homens') : t('admin_comunidade.escolheu_mulheres')}
                </span>
                <span className="w-full text-xs text-gray-500 sm:w-auto">
                  {!p.suggested_usergroup
                    ? t('admin_comunidade.sem_grupo_configurado')
                    : p.in_suggested_group
                      ? t('admin_comunidade.ja_no_grupo', { grupo: p.suggested_usergroup.name })
                      : t('admin_comunidade.sugerido', { grupo: p.suggested_usergroup.name })}
                </span>
              </li>
            ))}
          </ul>
        )}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {pagina > 1 && (
            <button
              type="button"
              onClick={() => setPagina((n) => Math.max(1, n - 1))}
              className="min-h-11 rounded-lg border border-gray-200 px-4 text-sm"
            >
              {t('admin_comunidade.anterior')}
            </button>
          )}
          {(escolhas.data?.length ?? 0) >= 50 && (
            <button
              type="button"
              onClick={() => setPagina((n) => n + 1)}
              className="min-h-11 rounded-lg border border-gray-200 px-4 text-sm"
            >
              {t('admin_comunidade.proxima')}
            </button>
          )}
          <Link
            href="/dash/users/settings/usergroups"
            className="inline-flex min-h-11 items-center px-2 text-sm font-medium text-gray-900 underline underline-offset-2"
          >
            {t('admin_comunidade.abrir_grupos')}
          </Link>
        </div>
      </div>
    </section>
  )
}
