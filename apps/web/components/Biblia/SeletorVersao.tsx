'use client'
import React from 'react'
import { useTranslation } from 'react-i18next'
import { VERSOES, versaoPorId, type Idioma, type VersaoInfo } from '@/lib/biblia/versoes'
import { filtrarLicenciadas } from '@/lib/biblia/fontes'
import Seletor, { type OpcaoSeletor } from '@components/Discipulei/Seletor/Seletor'
import { useVersoesLicenciadas } from './useFonteBiblia'

const IDIOMAS: Idioma[] = ['pt', 'en', 'es']

/**
 * <select> de versões agrupado por idioma. As licenciadas (API.Bible e YouVersion) liberadas
 * pelo servidor entram num grupo próprio logo depois do idioma delas:
 * "Licenciadas" (português) e "Licenciadas · Inglês". `opcaoVazia` acrescenta
 * uma opção "" no topo (ex.: "Não comparar", explícita no seletor de comparação).
 *
 * Usa o Seletor P&B (lista flutuante/folha). Com `curto` (popovers e painéis do
 * caderno, que fecham no clique fora) continua o <select> nativo, porque a lista
 * do Seletor é um portal e seria tratada como "fora" por esses hospedeiros.
 */
export function SeletorVersao({
  valor,
  onChange,
  rotulo,
  opcaoVazia,
  excluir,
  className,
  curto = false,
  semLicenciadas = false,
}: {
  valor: string
  onChange: (id: string) => void
  rotulo: string
  opcaoVazia?: string
  excluir?: string
  className?: string
  /** só a sigla nas opções (para espaços pequenos, como o popover) */
  curto?: boolean
  /** esconde as versões licenciadas */
  semLicenciadas?: boolean
}) {
  const { t } = useTranslation()
  const estado = useVersoesLicenciadas()
  let licenciadas: VersaoInfo[] = semLicenciadas ? [] : filtrarLicenciadas(estado)
  // versão licenciada vinda da URL antes do catálogo chegar: mantém a opção para o <select> não mentir
  const atual = versaoPorId(valor)
  if (atual?.fonte === 'licenciada' && !licenciadas.some((v) => v.id === atual.id)) licenciadas = [...licenciadas, atual]
  licenciadas = licenciadas.filter((v) => v.id !== excluir)

  if (!curto) {
    const opcoes: OpcaoSeletor[] = []
    if (opcaoVazia !== undefined) opcoes.push({ valor: '', rotulo: opcaoVazia })
    for (const idioma of IDIOMAS) {
      const grupoAberto = t(`biblia.idioma_${idioma}`)
      const grupoLic =
        idioma === 'pt'
          ? t('biblia.grupo_licenciadas')
          : t('biblia.grupo_licenciadas_idioma', { idioma: t(`biblia.idioma_${idioma}`) })
      const item = (v: VersaoInfo, grupo: string): OpcaoSeletor => ({
        valor: v.id,
        rotulo: `${v.sigla} — ${v.nome}`,
        grupo,
      })
      for (const v of VERSOES) if (v.idioma === idioma && v.id !== excluir) opcoes.push(item(v, grupoAberto))
      for (const v of licenciadas) if (v.idioma === idioma) opcoes.push(item(v, grupoLic))
    }
    return (
      <Seletor
        rotulo={rotulo}
        className={className}
        valor={valor}
        opcoes={opcoes}
        disposicao="lista"
        busca={opcoes.length > 12}
        onMudar={onChange}
      />
    )
  }

  const opcao = (v: VersaoInfo) => (
    <option key={v.id} value={v.id}>
      {curto ? v.sigla : `${v.sigla} — ${v.nome}`}
    </option>
  )
  const grupoLicenciadas = (idioma: Idioma) => {
    const lista = licenciadas.filter((v) => v.idioma === idioma)
    if (!lista.length) return null
    const rotuloGrupo =
      idioma === 'pt'
        ? t('biblia.grupo_licenciadas')
        : t('biblia.grupo_licenciadas_idioma', { idioma: t(`biblia.idioma_${idioma}`) })
    return <optgroup label={rotuloGrupo}>{lista.map(opcao)}</optgroup>
  }

  return (
    <select aria-label={rotulo} title={rotulo} className={className} value={valor} onChange={(e) => onChange(e.target.value)}>
      {opcaoVazia !== undefined && <option value="">{opcaoVazia}</option>}
      {IDIOMAS.map((idioma) => (
        <React.Fragment key={idioma}>
          <optgroup label={t(`biblia.idioma_${idioma}`)}>
            {VERSOES.filter((v) => v.idioma === idioma && v.id !== excluir).map(opcao)}
          </optgroup>
          {grupoLicenciadas(idioma)}
        </React.Fragment>
      ))}
    </select>
  )
}

export default SeletorVersao
