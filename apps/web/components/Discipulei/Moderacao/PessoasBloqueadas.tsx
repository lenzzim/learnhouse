'use client'

/**
 * "Pessoas bloqueadas", nas configurações do seu perfil (página Pessoas).
 * Desbloquear é silencioso, como bloquear; seguir de novo fica por sua conta.
 */

import React, { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import toast from 'react-hot-toast'
import { CaretDown } from '@phosphor-icons/react'
import { BOTAO_SECUNDARIO, FOCO, SERIF } from '@components/Discipulei/Navegacao/estilos'
import { desbloquear, listarBloqueados, type PessoaBloqueada } from '@services/communities/moderacao'
import { nomeDaPessoa } from '@services/communities/social'
import { AvatarPessoa, PAINEL } from '@components/Discipulei/Social/comum'

export const CHAVE_BLOQUEADOS = (orgId: number | undefined) => ['moderacao', 'bloqueados', orgId ?? 0]

export function PessoasBloqueadas({ orgId, token }: { orgId: number; token?: string }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [aberta, setAberta] = useState(false)
  const [ocupado, setOcupado] = useState<string | null>(null)
  const secao = useRef<HTMLElement>(null)

  // Link "Pessoas bloqueadas" do perfil chega com #bloqueadas: abre e rola.
  useEffect(() => {
    if (window.location.hash === '#bloqueadas') {
      setAberta(true)
      secao.current?.scrollIntoView({ block: 'start' })
    }
  }, [])

  const lista = useQuery<PessoaBloqueada[]>({
    queryKey: CHAVE_BLOQUEADOS(orgId),
    queryFn: () => listarBloqueados(orgId, token),
    enabled: !!token,
  })

  const tirar = async (p: PessoaBloqueada) => {
    setOcupado(p.user_uuid)
    try {
      await desbloquear(orgId, p.user_uuid, token)
      queryClient.setQueryData<PessoaBloqueada[]>(CHAVE_BLOQUEADOS(orgId), (atual) =>
        atual?.filter((x) => x.user_uuid !== p.user_uuid)
      )
      queryClient.invalidateQueries({ queryKey: ['social'] })
      toast.success(t('moderacao.bloqueadas.desbloqueada'))
    } catch {
      toast.error(t('moderacao.bloqueadas.erro'))
    } finally {
      setOcupado(null)
    }
  }

  const total = lista.data?.length ?? 0
  const idLista = 'lista-pessoas-bloqueadas'

  return (
    <section ref={secao} id="bloqueadas" aria-labelledby="titulo-bloqueadas" className={`${PAINEL} p-5`}>
      <button
        type="button"
        onClick={() => setAberta((v) => !v)}
        aria-expanded={aberta}
        aria-controls={idLista}
        className={`flex min-h-11 w-full items-center justify-between gap-3 rounded-lg text-start ${FOCO}`}
      >
        <span className="min-w-0">
          <span id="titulo-bloqueadas" className="block text-lg text-[var(--text)]" style={SERIF}>
            {t('moderacao.bloqueadas.titulo')}
          </span>
          <span className="mt-0.5 block text-sm text-[var(--text-2)]">
            {lista.isLoading ? '…' : t('moderacao.bloqueadas.contagem', { count: total })}
          </span>
        </span>
        <CaretDown
          size={18}
          aria-hidden="true"
          className={`shrink-0 text-[var(--text-2)] transition-transform ${aberta ? 'rotate-180' : ''}`}
        />
      </button>

      {aberta && (
        <div id={idLista} className="mt-3">
          <p className="text-sm leading-snug text-[var(--text-2)]">{t('moderacao.bloqueadas.descricao')}</p>
          {lista.isError ? (
            <p className="mt-3 text-sm text-[var(--text-2)]">{t('moderacao.bloqueadas.erro_carregar')}</p>
          ) : total === 0 && !lista.isLoading ? (
            <p className="mt-3 rounded-lg border border-dashed border-[var(--line-strong)] px-4 py-5 text-sm text-[var(--text-2)]">
              {t('moderacao.bloqueadas.vazio')}
            </p>
          ) : (
            <ul className="mt-3 divide-y divide-[var(--line)] rounded-lg border border-[var(--line)]">
              {(lista.data ?? []).map((p) => {
                const nome = nomeDaPessoa(p)
                return (
                  <li key={p.user_uuid} className="flex items-center gap-3 px-3 py-2.5">
                    <AvatarPessoa pessoa={p} tamanho={32} />
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-[var(--text)]">{nome}</span>
                    <button
                      type="button"
                      onClick={() => tirar(p)}
                      disabled={ocupado === p.user_uuid}
                      aria-label={t('moderacao.bloqueadas.desbloquear_nome', { nome })}
                      className={`${BOTAO_SECUNDARIO} min-h-11 shrink-0 rounded-full px-4 text-sm disabled:opacity-60`}
                    >
                      {t('moderacao.bloqueadas.desbloquear')}
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}

export default PessoasBloqueadas
