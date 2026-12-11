'use client'

import React from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { BookOpenText, NotePencil, Plus, SidebarSimple, SunHorizon } from '@phosphor-icons/react'
import { idDaNota, notasDoDia } from '@services/caderno/notas'
import { valorDe } from '@/lib/caderno/propriedades'
import { dataLocal, dataValida } from '@/lib/caderno/conteudo'
import { acaoTcd, tituloDoDia } from '@/lib/caderno/dia'
import { useCaderno, CHAVES_CADERNO } from './CadernoContexto'
import { hrefCaderno } from './PainelEsquerdo'
import { BOTAO_PRIMARIO, BOTAO_SECUNDARIO, FOCO, ICONE_PEQUENO, SERIF } from './estilos'

/**
 * /caderno/dia/<AAAA-MM-DD>: tudo o que a pessoa escreveu naquele dia.
 * O Tempo com Deus vem primeiro; as outras notas entram pelo dia da
 * propriedade "data" ou, sem ela, pelo dia em que foram criadas.
 */
export function PaginaDia({ data }: { data: string }) {
  const { t, i18n } = useTranslation()
  const c = useCaderno()
  const valida = dataValida(data)
  const local = i18n.language?.startsWith('pt') ? 'pt-BR' : i18n.language || 'pt-BR'

  const q = useQuery({
    queryKey: CHAVES_CADERNO.dia(c.orgId, data),
    queryFn: () => notasDoDia(c.orgId as number, data, c.token),
    enabled: valida && c.autenticado && !!c.orgId && !!c.token,
    staleTime: 30_000,
  })

  if (c.statusSessao === 'unauthenticated') {
    return (
      <div className="flex flex-1 items-center justify-center p-6">
        <p className="max-w-sm text-center text-sm text-[var(--text-2)]">{t('caderno.entre_para_usar')}</p>
      </div>
    )
  }

  const tcd = q.data?.tcd ?? null
  const notas = q.data?.notes ?? []
  const acao = acaoTcd(tcd)
  // O servidor não cria TCD em dia futuro; nesses dias a linha só aparece se já houver um.
  const mostraTcd = !!tcd || data <= dataLocal()

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex min-h-12 items-center gap-1 border-b border-[var(--line)] px-2 sm:px-3 lg:hidden">
        <button type="button" className={ICONE_PEQUENO} onClick={() => c.setEsquerdaAberta(true)} aria-label={t('caderno.abrir_navegacao')}>
          <SidebarSimple size={18} aria-hidden="true" />
        </button>
        <span className="flex-1" />
        <button type="button" className={ICONE_PEQUENO} onClick={() => c.setDireitaAberta(true)} aria-label={t('caderno.painel_estudo')}>
          <BookOpenText size={18} aria-hidden="true" />
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-[44rem] px-5 pb-24 pt-8 sm:px-8 lg:pt-12">
          {!valida ? (
            <p className="text-lg text-[var(--text)]">{t('caderno.dia.data_invalida')}</p>
          ) : (
            <>
              <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
                <h1
                  className="min-w-0 text-[2rem] font-medium leading-tight tracking-[-0.02em] text-[var(--text)] first-letter:uppercase"
                  style={SERIF}
                >
                  {tituloDoDia(data, local)}
                </h1>
                <Link href={hrefCaderno(c.orgslug, `/new?data=${data}`)} className={`${BOTAO_PRIMARIO} min-h-10 px-4 text-sm`}>
                  <Plus size={16} weight="bold" aria-hidden="true" />
                  {t('caderno.dia.nova_nota')}
                </Link>
              </div>

              {q.isLoading && (
                <div aria-busy="true">
                  <span className="sr-only">{t('biblia.carregando')}</span>
                  <ul className="flex flex-col gap-3" aria-hidden="true">
                    {[0, 1, 2].map((i) => (
                      <li key={i} className="h-14 animate-pulse rounded-lg bg-[var(--surface)]" />
                    ))}
                  </ul>
                </div>
              )}

              {q.isError && (
                <div className="flex flex-col items-start gap-3 border-t border-[var(--line)] pt-6">
                  <p className="text-sm text-[var(--text-2)]">{t('caderno.dia.erro_carregar')}</p>
                  <button type="button" onClick={() => q.refetch()} className={`${BOTAO_SECUNDARIO} min-h-10 px-4 text-sm`}>
                    {t('biblia.tentar_novamente')}
                  </button>
                </div>
              )}

              {q.isSuccess && (
                <ul className="flex flex-col border-t border-[var(--line)]">
                  {mostraTcd && (
                    <li className="group border-b border-[var(--line)]">
                      <Link href={hrefCaderno(c.orgslug, `/tcd/${data}`)} className={`flex items-start gap-3 py-4 ${FOCO}`}>
                        <SunHorizon size={18} aria-hidden="true" className="mt-0.5 shrink-0 text-[var(--text-3)]" />
                        <span className="min-w-0 flex-1">
                          <span className="block text-base font-medium text-[var(--text)] group-hover:underline group-hover:decoration-[var(--link-underline)] group-hover:underline-offset-4">
                            {acao === 'abrir' ? t('caderno.dia.tcd_abrir') : t('caderno.dia.tcd_comecar')}
                          </span>
                          {acao === 'abrir' && tcd?.excerpt && (
                            <span className="mt-1 line-clamp-2 block text-sm leading-snug text-[var(--text-2)]" dir="auto">
                              {tcd.excerpt}
                            </span>
                          )}
                        </span>
                      </Link>
                    </li>
                  )}
                  {notas.map((n) => {
                    const tipo = valorDe(n.properties, 'tipo')
                    return (
                      <li key={n.note_uuid} className="group border-b border-[var(--line)]">
                        <Link href={hrefCaderno(c.orgslug, `/${idDaNota(n.note_uuid)}`)} className={`flex items-start gap-3 py-4 ${FOCO}`}>
                          <NotePencil size={18} aria-hidden="true" className="mt-0.5 shrink-0 text-[var(--text-3)]" />
                          <span className="min-w-0 flex-1">
                            {tipo && <span className="block text-xs text-[var(--text-3)]">{tipo}</span>}
                            <span
                              className="block truncate text-base font-medium text-[var(--text)] group-hover:underline group-hover:decoration-[var(--link-underline)] group-hover:underline-offset-4"
                              dir="auto"
                            >
                              {n.title || t('caderno.sem_titulo')}
                            </span>
                          </span>
                        </Link>
                      </li>
                    )
                  })}
                </ul>
              )}

              {q.isSuccess && !notas.length && <p className="pt-6 text-sm text-[var(--text-2)]">{t('caderno.dia.vazio')}</p>}
            </>
          )}
        </div>
      </div>
    </div>
  )
}

export default PaginaDia
