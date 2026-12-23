'use client'

/**
 * Campos legais do cadastro (N60): data de nascimento (16+) em três
 * Seletores (dia, mês, ano), aceite dos termos e consentimento de dados de fé
 * em caixa separada e em destaque. Controlado: o pai (Formik) guarda os
 * valores e os erros.
 */

import React, { useMemo, useState } from 'react'
import Link from 'next/link'
import { useTranslation } from 'react-i18next'
import { Info } from 'lucide-react'
import Seletor, { type OpcaoSeletor } from '@components/Discipulei/Seletor/Seletor'
import { IDADE_MINIMA, ajustarDia, diasNoMes } from '@/lib/discipulei/legal'

export type ValoresLegais = {
  /** AAAA-MM; vazio enquanto mês ou ano faltam. */
  birth_month: string
  birth_day: number | null
  aceitou_termos: boolean
  consentiu_fe: boolean
}

type Props = {
  valores: ValoresLegais
  /** Chaves i18n por campo (saída de `validarCamposLegais`); só aparecem se o campo foi tocado. */
  erros: Partial<Record<keyof ValoresLegais, string>>
  onChange: (campo: keyof ValoresLegais, valor: string | boolean | number | null) => void
  /** Falso quando a conta já tem o mês de nascimento (portão de aceite). */
  mostrarNascimento?: boolean
}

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

type PropsNascimento = {
  /** AAAA-MM ou vazio. */
  mes: string
  dia: number | null
  /** Chave i18n do erro (só quando o pai quer mostrá-lo). */
  erro?: string
  /** Prefixo de ids (vários formulários na mesma tela). */
  idBase: string
  /** Sempre chamado com o par completo; mês vazio enquanto mês ou ano faltam. */
  onChange: (mes: string, dia: number | null) => void
  /** escura: textos pelos tokens do app (folhas); clara: páginas brancas do cadastro. */
  variante?: 'clara' | 'tokens'
}

/**
 * Dia, mês e ano de nascimento. Guarda ano e mês por separado até os dois
 * existirem; o dia que deixa de existir (31 de fevereiro) volta a "Dia" e
 * nunca é enviado.
 */
export function CamposNascimento({ mes, dia, erro, idBase, onChange, variante = 'clara' }: PropsNascimento) {
  const tokens = variante === 'tokens'
  const { t, i18n } = useTranslation()
  const [ano, setAno] = useState(/^\d{4}-\d{2}$/.test(mes) ? mes.slice(0, 4) : '')
  const [mm, setMm] = useState(/^\d{4}-\d{2}$/.test(mes) ? mes.slice(5, 7) : '')

  const idioma = i18n.language || 'pt'
  const nomesMeses = useMemo(() => {
    let fmt: Intl.DateTimeFormat
    try {
      fmt = new Intl.DateTimeFormat(idioma, { month: 'long' })
    } catch {
      fmt = new Intl.DateTimeFormat('pt', { month: 'long' })
    }
    return Array.from({ length: 12 }, (_, i) => {
      const n = fmt.format(new Date(2000, i, 15))
      return { valor: String(i + 1).padStart(2, '0'), rotulo: n.charAt(0).toLocaleUpperCase(idioma) + n.slice(1) }
    })
  }, [idioma])

  const anos = useMemo<OpcaoSeletor[]>(() => {
    const topo = new Date().getFullYear() - IDADE_MINIMA
    return Array.from({ length: topo - 1900 + 1 }, (_, i) => ({ valor: String(topo - i), rotulo: String(topo - i) }))
  }, [])

  const numAno = ano ? Number(ano) : null
  const numMes = mm ? Number(mm) : null

  const dias = useMemo<OpcaoSeletor[]>(
    () =>
      Array.from({ length: 31 }, (_, i) => ({
        valor: String(i + 1),
        rotulo: String(i + 1),
        desativada: numMes !== null && i + 1 > diasNoMes(numAno ?? 2000, numMes),
      })),
    [numAno, numMes],
  )

  const emitir = (novoAno: string, novoMes: string, novoDia: number | null) => {
    const ajustado = ajustarDia(novoDia, novoAno ? Number(novoAno) : null, novoMes ? Number(novoMes) : null)
    onChange(novoAno && novoMes ? `${novoAno}-${novoMes}` : '', ajustado)
  }

  const idErro = `${idBase}-erro`

  return (
    <div role="group" aria-labelledby={`${idBase}-rotulo`}>
      <span id={`${idBase}-rotulo`} className={`block mb-1.5 ${tokens ? 'text-sm font-medium text-[var(--text)]' : 'text-[13px] font-semibold text-black/70'}`}>
        {t('legal.campos.nascimento')}
      </span>
      <div className="flex gap-2">
        <Seletor
          id={`${idBase}-dia`}
          rotulo={t('legal.campos.dia')}
          marcador={t('legal.campos.dia')}
          disposicao="grade"
          valor={dia === null ? null : String(dia)}
          opcoes={dias}
          obrigatorio
          erro={erro ? idErro : undefined}
          className="w-[76px] shrink-0 px-3"
          onMudar={(v) => emitir(ano, mm, Number(v))}
        />
        <Seletor
          id={`${idBase}-mes`}
          rotulo={t('legal.campos.mes')}
          marcador={t('legal.campos.mes')}
          valor={mm || null}
          opcoes={nomesMeses}
          obrigatorio
          erro={erro ? idErro : undefined}
          className="min-w-0 flex-1 px-3"
          onMudar={(v) => {
            setMm(v)
            emitir(ano, v, dia)
          }}
        />
        <Seletor
          id={`${idBase}-ano`}
          rotulo={t('legal.campos.ano')}
          marcador={t('legal.campos.ano')}
          valor={ano || null}
          opcoes={anos}
          busca
          obrigatorio
          erro={erro ? idErro : undefined}
          className="w-[92px] shrink-0 px-3"
          onMudar={(v) => {
            setAno(v)
            emitir(v, mm, dia)
          }}
        />
      </div>
      <p className={`mt-1 text-xs ${tokens ? 'text-[var(--text-2)]' : 'text-black/50'}`}>{t('legal.campos.nascimento_ajuda')}</p>
      <span id={idErro}>
        <Erro chave={erro} />
      </span>
    </div>
  )
}

export default function CamposLegais({ valores, erros, onChange, mostrarNascimento = true }: Props) {
  const { t } = useTranslation()

  // "Li e aceito os {termos} e a {privacidade}." -> troca os marcadores por links.
  const partes = t('legal.campos.aceite').split(/(\{termos\}|\{privacidade\})/)

  return (
    <div className="flex flex-col gap-4">
      {mostrarNascimento && (
        <CamposNascimento
          idBase="nascimento"
          mes={valores.birth_month}
          dia={valores.birth_day}
          erro={erros.birth_month}
          onChange={(m, d) => {
            onChange('birth_month', m)
            onChange('birth_day', d)
          }}
        />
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

      <div className="rounded-2xl border-2 border-black bg-black/5 p-4">
        <label className="flex items-start gap-2 text-[13px] font-medium text-black/70">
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
