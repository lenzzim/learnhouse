'use client'

/**
 * Painel do admin: moderação e denúncias (exigência das lojas para conteúdo
 * gerado por usuário).
 *
 * - **E-mail para denúncias**: vira o link "Denunciar um problema" no menu do
 *   perfil e no rodapé. Vazio = o link não aparece.
 * - **Ocultar automaticamente**: com N denúncias de pessoas diferentes o item
 *   some até a Equipe revisar (0 desliga).
 * - **Termos**: post ou comentário com um deles vai para revisão (fica oculto
 *   até a Equipe aprovar) em vez de ser recusado.
 * - **Moderadores** (N53): o grupo de usuários que cuida da fila, além dos
 *   admins. Não é o grupo de autores do blog. Vazio = só admins moderam.
 */

import React, { useEffect, useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { ShieldCheck } from 'lucide-react'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { obterConfigModeracao, salvarConfigModeracao, type ConfigModeracao } from '@services/communities/moderacao'
import { getUserGroups } from '@services/usergroups/usergroups'
import { CHAVE_CONTATO } from '@components/Discipulei/Moderacao/ContatoModeracao'

const CAMPO =
  'w-full min-h-11 rounded-lg border border-gray-200 bg-white px-3 text-sm text-gray-900 outline-none focus-visible:ring-2 focus-visible:ring-black'
const ROTULO = 'block text-sm font-semibold text-gray-800'
const AJUDA = 'mt-1 text-xs text-gray-500'

const LIMITE_MAX = 50

interface Grupo {
  usergroup_uuid: string
  name: string
}

export default function ModeracaoConfigOrg({ orgId }: { orgId: number }) {
  const { t } = useTranslation()
  const session = useLHSession() as any
  const token: string | undefined = session?.data?.tokens?.access_token
  const queryClient = useQueryClient()
  const chave = ['discipulei', 'admin', 'moderacao', orgId]

  const config = useQuery<ConfigModeracao>({
    queryKey: chave,
    queryFn: () => obterConfigModeracao(orgId, token),
    enabled: !!orgId && !!token,
  })

  // Mesma chave do painel Comunidades: a lista de grupos é compartilhada.
  const grupos = useQuery<any, Error, Grupo[]>({
    queryKey: ['discipulei', 'admin', 'usergroups', orgId],
    queryFn: () => getUserGroups(orgId, token as string),
    select: (res: any) => {
      const lista = res?.data ?? res
      return Array.isArray(lista) ? lista : []
    },
    enabled: !!orgId && !!token,
  })

  const [moderadores, setModeradores] = useState('')
  const [email, setEmail] = useState('')
  const [limite, setLimite] = useState('3')
  const [termos, setTermos] = useState('')
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    const c = config.data
    if (!c) return
    setEmail(c.contact_email ?? '')
    setLimite(String(c.auto_hide_threshold ?? 3))
    setTermos((c.filter_terms ?? []).join('\n'))
    setModeradores(c.moderators_usergroup?.usergroup_uuid ?? '')
  }, [config.data])

  const salvar = async (e: React.FormEvent) => {
    e.preventDefault()
    const n = Number.parseInt(limite, 10)
    if (!Number.isFinite(n) || n < 0 || n > LIMITE_MAX) {
      toast.error(t('moderacao.config.limite_invalido', { max: LIMITE_MAX }))
      return
    }
    setSalvando(true)
    try {
      const novo = await salvarConfigModeracao(
        orgId,
        {
          contact_email: email.trim(),
          auto_hide_threshold: n,
          filter_terms: termos
            .split('\n')
            .map((x) => x.trim())
            .filter(Boolean),
          moderators_usergroup_uuid: moderadores,
        },
        token
      )
      queryClient.setQueryData(chave, novo)
      queryClient.invalidateQueries({ queryKey: CHAVE_CONTATO(orgId) })
      toast.success(t('moderacao.config.salvo'))
    } catch (err: any) {
      toast.error((typeof err?.detail === 'string' && err.detail) || t('moderacao.config.erro'))
    } finally {
      setSalvando(false)
    }
  }

  return (
    <section className="mb-8 rounded-xl border border-gray-200 bg-white p-5 nice-shadow" aria-labelledby="config-moderacao">
      <div className="flex flex-wrap items-center gap-2">
        <ShieldCheck size={18} aria-hidden="true" className="text-gray-500" />
        <h2 id="config-moderacao" className="text-lg font-bold text-gray-900">
          {t('moderacao.config.titulo')}
        </h2>
        <Link
          href="/moderacao"
          className="ms-auto inline-flex min-h-11 items-center rounded-lg border border-gray-200 px-3 text-sm font-medium text-gray-800 hover:bg-gray-50 outline-none focus-visible:ring-2 focus-visible:ring-black"
        >
          {t('moderacao.config.abrir_fila')}
        </Link>
      </div>
      <p className="mt-1 text-sm text-gray-500">{t('moderacao.config.descricao')}</p>

      {config.isLoading ? (
        <div className="mt-4 h-40 animate-pulse rounded-lg bg-gray-100" aria-hidden="true" />
      ) : config.isError ? (
        <p className="mt-4 text-sm text-gray-600">{t('moderacao.config.erro_carregar')}</p>
      ) : (
        <form onSubmit={salvar} className="mt-5 grid gap-5 md:grid-cols-2">
          <div className="md:col-span-2">
            <label htmlFor="mod-grupo" className={ROTULO}>
              {t('moderacao.config.moderadores')}
            </label>
            <select
              id="mod-grupo"
              value={moderadores}
              onChange={(e) => setModeradores(e.target.value)}
              className={CAMPO}
            >
              <option value="">{t('moderacao.config.moderadores_nenhum')}</option>
              {(grupos.data ?? []).map((g) => (
                <option key={g.usergroup_uuid} value={g.usergroup_uuid}>
                  {g.name}
                </option>
              ))}
            </select>
            <p className={AJUDA}>{t('moderacao.config.moderadores_ajuda')}</p>
          </div>

          <div>
            <label htmlFor="mod-email" className={ROTULO}>
              {t('moderacao.config.email')}
            </label>
            <input
              id="mod-email"
              type="email"
              inputMode="email"
              autoComplete="off"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={CAMPO}
            />
            <p className={AJUDA}>{t('moderacao.config.email_ajuda')}</p>
            {!email.trim() && (
              <p className="mt-2 rounded-lg border border-gray-300 bg-gray-50 px-3 py-2 text-xs font-medium text-gray-800" role="note">
                {t('moderacao.config.email_vazio_aviso')}
              </p>
            )}
          </div>

          <div>
            <label htmlFor="mod-limite" className={ROTULO}>
              {t('moderacao.config.limite')}
            </label>
            <input
              id="mod-limite"
              type="number"
              inputMode="numeric"
              min={0}
              max={LIMITE_MAX}
              value={limite}
              onChange={(e) => setLimite(e.target.value)}
              className={CAMPO}
            />
            <p className={AJUDA}>{t('moderacao.config.limite_ajuda')}</p>
          </div>

          <div className="md:col-span-2">
            <label htmlFor="mod-termos" className={ROTULO}>
              {t('moderacao.config.termos')}
            </label>
            <textarea
              id="mod-termos"
              rows={5}
              value={termos}
              onChange={(e) => setTermos(e.target.value)}
              className={`${CAMPO} py-2`}
            />
            <p className={AJUDA}>{t('moderacao.config.termos_ajuda')}</p>
          </div>

          <div className="md:col-span-2 flex justify-end">
            <button
              type="submit"
              disabled={salvando}
              className="inline-flex min-h-11 items-center rounded-lg bg-black px-5 text-sm font-bold text-white hover:bg-gray-800 disabled:opacity-60 outline-none focus-visible:ring-2 focus-visible:ring-black focus-visible:ring-offset-2"
            >
              {t('moderacao.config.salvar')}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
