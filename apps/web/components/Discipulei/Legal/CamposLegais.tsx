'use client'

/**
 * Campos legais do cadastro (N60): mês/ano de nascimento (16+), aceite dos
 * termos e consentimento de dados de fé em caixa separada e em destaque.
 * Controlado: o pai (Formik) guarda os valores e os erros.
 */

import React, { useMemo } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { Info } from 'lucide-react'
import { mesesDeNascimento } from '@/lib/discipulei/consentimento'

export type ValoresLegais = {
  birth_month: string
  aceitou_termos: boolean
  consentiu_fe: boolean
}

type Props = {
  valores: ValoresLegais
  /** Chaves i18n por campo (saída de `validarCamposLegais`); só aparecem se o campo foi tocado. */
  erros: Partial<Record<keyof ValoresLegais, string>>
  onChange: (campo: keyof ValoresLegais, valor: string | boolean) => void
  /** Falso quando a conta já tem o mês de nascimento (portão de aceite). */
  mostrarNascimento?: boolean
}

const entrada =
  'box-border w-full bg-neutral-50 text-black rounded-lg px-4 border border-neutral-200 h-[44px] focus:outline-none focus:ring-2 focus:ring-black/5 focus:border-neutral-400 text-sm'

function Erro({ chave }: { chave?: string }) {
  const { t } = useTranslation()
  if (!chave) return null
  return (
    <span role="alert" className="text-red-500 text-xs flex items-center gap-1 mt-1">
      <Info size={11} />
      <span>{t(chave)}</span>
    </span>
  )
}

export default function CamposLegais({ valores, erros, onChange, mostrarNascimento = true }: Props) {
  const { t } = useTranslation()
  const meses = useMemo(() => mesesDeNascimento(new Date()), [])

  // "Li e aceito os {termos} e a {privacidade}." -> troca os marcadores por links.
  const partes = t('legal.campos.aceite').split(/(\{termos\}|\{privacidade\})/)

  return (
    <div className="flex flex-col gap-4">
      {mostrarNascimento && (
      <div>
        <label htmlFor="birth_month" className="block mb-1.5 text-[13px] font-semibold text-black/70">
          {t('legal.campos.nascimento')}
        </label>
        <select
          id="birth_month"
          name="birth_month"
          required
          value={valores.birth_month}
          onChange={(e) => onChange('birth_month', e.target.value)}
          className={entrada}
        >
          <option value="">{t('legal.campos.selecione')}</option>
          {meses.map((m) => (
            <option key={m.valor} value={m.valor}>
              {m.rotulo}
            </option>
          ))}
        </select>
        <p className="mt-1 text-xs text-black/50">{t('legal.campos.nascimento_ajuda')}</p>
        <Erro chave={erros.birth_month} />
      </div>
      )}

      <div>
        <label className="flex items-start gap-2 text-[13px] text-black/70">
          <input
            type="checkbox"
            name="aceitou_termos"
            checked={valores.aceitou_termos}
            onChange={(e) => onChange('aceitou_termos', e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0"
          />
          <span>
            {partes.map((p, i) =>
              p === '{termos}' ? (
                <Link key={i} href="/termos" target="_blank" className="font-semibold underline">
                  {t('legal.titulo_termos')}
                </Link>
              ) : p === '{privacidade}' ? (
                <Link key={i} href="/privacidade" target="_blank" className="font-semibold underline">
                  {t('legal.titulo_privacidade')}
                </Link>
              ) : (
                <React.Fragment key={i}>{p}</React.Fragment>
              ),
            )}
          </span>
        </label>
        <Erro chave={erros.aceitou_termos} />
      </div>

      <div className="rounded-xl border-2 border-amber-300 bg-amber-50 p-4">
        <label className="flex items-start gap-2 text-[13px] font-medium text-black/80">
          <input
            type="checkbox"
            name="consentiu_fe"
            checked={valores.consentiu_fe}
            onChange={(e) => onChange('consentiu_fe', e.target.checked)}
            className="mt-0.5 h-4 w-4 shrink-0"
          />
          <span>{t('legal.campos.fe')}</span>
        </label>
        <Erro chave={erros.consentiu_fe} />
      </div>
    </div>
  )
}
