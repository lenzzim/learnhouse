'use client'

/**
 * Campo "Buscar na Bíblia" do leitor: leva para /biblia/buscar na versão que
 * está aberta. Referência digitada ("Jo 3:16", "Sl 23") vai direto para a
 * passagem, sem passar pela página de resultados. Com o campo vazio, mostra as
 * buscas recentes deste aparelho (nada vai ao servidor).
 */
import React, { useRef, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useTranslation } from 'react-i18next'
import { History, Search } from 'lucide-react'
import { useOrg } from '@components/Contexts/OrgContext'
import { getUriWithOrg } from '@services/config/config'
import { codigoLeitor, interpretarConsulta } from '@/lib/biblia/consulta'
import { buscasDoAparelho, gravarBuscaNoAparelho, limparBuscasDoAparelho } from '@/lib/biblia/buscasRecentes'

export function CampoBuscaBiblia({
  versao,
  className = '',
  focoInicial = false,
  aoNavegar,
}: {
  versao: string
  className?: string
  /** Dentro da FolhaResponsiva: o campo já abre focado, também no celular. */
  focoInicial?: boolean
  /** Envolve a navegação (a folha fecha antes de o router mudar de página). */
  aoNavegar?: (ir: () => void) => void
}) {
  const { t } = useTranslation()
  const router = useRouter()
  const org = useOrg() as any
  const [valor, setValor] = useState('')
  const [recentes, setRecentes] = useState<string[]>(buscasDoAparelho)
  const campoRef = useRef<HTMLInputElement>(null)

  const buscar = (q: string) => {
    gravarBuscaNoAparelho(q)
    const ref = interpretarConsulta(q)
    const slug = org?.slug ?? ''
    const destino = ref
      ? `/biblia?ref=${encodeURIComponent(codigoLeitor(ref))}&v=${encodeURIComponent(versao)}`
      : `/biblia/buscar?q=${encodeURIComponent(q)}&v=${encodeURIComponent(versao)}`
    const ir = () => router.push(getUriWithOrg(slug, destino))
    if (aoNavegar) aoNavegar(ir)
    else ir()
  }

  const enviar = (e: React.FormEvent) => {
    e.preventDefault()
    const q = valor.trim()
    if (q) buscar(q)
  }

  const limpar = () => {
    limparBuscasDoAparelho()
    setRecentes([])
    // o botão some com a lista: o foco volta para o campo, não para a página
    campoRef.current?.focus()
  }

  return (
    <div className={className}>
      <form role="search" onSubmit={enviar} className="relative">
        <label className="sr-only" htmlFor="campo-busca-biblia">
          {t('busca.buscar_na_biblia')}
        </label>
        <input
          ref={campoRef}
          id="campo-busca-biblia"
          type="search"
          data-foco-inicial={focoInicial ? 'sempre' : undefined}
          value={valor}
          onChange={(e) => setValor(e.target.value)}
          placeholder={t('busca.biblia_placeholder_curto')}
          enterKeyHint="search"
          className="h-11 w-full rounded-full border border-[var(--line)] bg-[var(--panel)] pe-12 ps-4 text-base text-[var(--text)] placeholder:text-[var(--text-3)] focus:border-[var(--line-strong)] focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus)] sm:text-sm"
        />
        <button
          type="submit"
          aria-label={t('busca.buscar_na_biblia')}
          className="absolute inset-y-0 end-0 flex w-11 items-center justify-center rounded-full text-[var(--text-2)] hover:text-[var(--text)] focus-visible:outline-2 focus-visible:outline-[var(--focus)]"
        >
          <Search size={18} aria-hidden="true" />
        </button>
      </form>

      {valor.trim() === '' && recentes.length > 0 ? (
        <div role="group" aria-labelledby="buscas-recentes-titulo" className="mt-3">
          <div className="flex items-center justify-between ps-2">
            <span id="buscas-recentes-titulo" className="text-xs font-semibold uppercase tracking-wide text-[var(--text-3)]">
              {t('busca.recentes')}
            </span>
            <button
              type="button"
              onClick={limpar}
              aria-label={t('busca.limpar_recentes_rotulo')}
              className="min-h-11 rounded-lg px-3 text-sm text-[var(--text-2)] hover:text-[var(--text)] focus-visible:outline-2 focus-visible:outline-[var(--focus)]"
            >
              {t('busca.limpar_recentes')}
            </button>
          </div>
          <ul>
            {recentes.map((b) => (
              <li key={b}>
                <button
                  type="button"
                  onClick={() => buscar(b)}
                  className="flex min-h-11 w-full items-center gap-3 rounded-lg px-2 text-start text-sm text-[var(--text)] hover:bg-[var(--surface)] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-[var(--focus)]"
                >
                  <History size={16} aria-hidden="true" className="shrink-0 text-[var(--text-3)]" />
                  <bdi className="min-w-0 truncate">{b}</bdi>
                </button>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  )
}
