/**
 * "Anotar" da passagem de hoje: lê `?citar=&versao=` do TCD (dados da URL, sem
 * confiança) e monta a citação. Quem insere é o editor, pela mesma entrega do
 * "Anotar" do leitor (lib/caderno/citacaoPendente.ts). Módulo sem React: o
 * texto e os nomes dos livros entram como funções.
 */
import { avaliarCitacao, blocoCitacao, textoDoBloco } from '../biblia/citacao'
import type { Versiculo } from '../biblia/dados'
import { formatarReferencia, lerCodigoReferencia, type NomesLivros, type Referencia } from '../biblia/referencias'
import { versaoPorId, type VersaoInfo } from '../biblia/versoes'
import { comPrazo, PRAZO_FONTE_MS } from './passagem'

export interface PedidoCitacao {
  ref: Referencia
  versao: VersaoInfo
}

/** null se a passagem ou a versão não existirem: o TCD só abre. */
export function lerCitacaoDaUrl(citar: string | null | undefined, versao: string | null | undefined): PedidoCitacao | null {
  const ref = lerCodigoReferencia(citar)
  const info = versaoPorId(versao)
  return ref && info ? { ref, versao: info } : null
}

/** Licenciada: só a referência (o texto nem é buscado). Se a leitura falhar ou passar do prazo, também. */
export async function montarCitacao(
  { ref, versao }: PedidoCitacao,
  fontes: {
    lerVersos: (versao: string, ref: Referencia) => Promise<{ versos: Versiculo[] }>
    lerNomes: (versao: string) => Promise<NomesLivros | null>
  },
  prazoMs = PRAZO_FONTE_MS
) {
  const licenciada = versao.fonte === 'licenciada'
  const semTexto = licenciada || avaliarCitacao(ref, { modo: 'completa', licenciada }).excedeLimite
  const [nomes, versos] = await Promise.all([
    comPrazo(fontes.lerNomes(versao.id), prazoMs).catch(() => null),
    semTexto ? [] : comPrazo(fontes.lerVersos(versao.id, ref), prazoMs).then((r) => r.versos).catch(() => []),
  ])
  const titulo = formatarReferencia(ref, false, nomes)
  const texto = versos.length ? textoDoBloco(versos) : undefined
  return { titulo, bloco: blocoCitacao({ referencia: titulo, sigla: versao.sigla, licenciada, texto }) }
}

/** A mesma URL sem `citar` e `versao`: recarregar não cita de novo. */
export function urlSemCitacao(caminho: string, busca: string, hash = ''): string {
  const params = new URLSearchParams(busca)
  params.delete('citar')
  params.delete('versao')
  const resto = params.toString()
  return `${caminho}${resto ? `?${resto}` : ''}${hash}`
}
