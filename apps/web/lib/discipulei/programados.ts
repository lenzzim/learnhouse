// Regras puras de posts programados (sem imports: roda em node --test).

export type StatusProgramado = 'pendente' | 'publicando' | 'publicado' | 'cancelado' | 'falhou'

const STATUS_CONHECIDOS: readonly string[] = ['pendente', 'publicando', 'publicado', 'cancelado', 'falhou']

const MIN_MS = 5 * 60 * 1000
const MAX_MS = 90 * 24 * 60 * 60 * 1000
// Brasília = UTC−3 fixo (sem horário de verão desde 2019).
const OFFSET_BRASILIA_MS = 3 * 60 * 60 * 1000

/** "AAAA-MM-DDTHH:MM" (Brasília) → epoch ms, ou NaN se inválido. */
function localParaEpoch(local: string): number {
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})$/.exec(local)
  if (!m) return NaN
  const [ano, mes, dia, hora, min] = m.slice(1).map(Number)
  const d = new Date(Date.UTC(ano, mes - 1, dia, hora, min))
  // Rejeita datas que o Date "corrige" (ex.: 31 de fevereiro).
  if (
    d.getUTCFullYear() !== ano ||
    d.getUTCMonth() !== mes - 1 ||
    d.getUTCDate() !== dia ||
    d.getUTCHours() !== hora ||
    d.getUTCMinutes() !== min
  ) {
    return NaN
  }
  return d.getTime() + OFFSET_BRASILIA_MS
}

/** Valida o horário digitado (Brasília): mínimo 5 min e máximo 90 dias à frente. */
export function validarHorario(local: string, agora: Date): 'cedo' | 'longe' | 'invalido' | null {
  const alvo = localParaEpoch(local)
  if (Number.isNaN(alvo)) return 'invalido'
  const diff = alvo - agora.getTime()
  if (diff < MIN_MS) return 'cedo'
  if (diff > MAX_MS) return 'longe'
  return null
}

export function chaveDoStatus(s: string): string {
  return STATUS_CONHECIDOS.includes(s) ? `programados.status.${s}` : 'programados.status.outro'
}

/** "AAAA-MM-DDTHH:MM" → { data: "DD/MM/AAAA", hora: "HH:MM" } para o aviso de sucesso. */
export function dataEHoraLocal(local: string): { data: string; hora: string } {
  const [d, h] = local.split('T')
  const [a, m, dia] = d.split('-')
  return { data: `${dia}/${m}/${a}`, hora: h }
}

/** Texto simples → documento Tiptap mínimo (um parágrafo por linha; linha vazia = parágrafo vazio). */
export function textoParaTiptap(texto: string): { type: 'doc'; content: any[] } {
  const linhas = texto.replace(/\r\n?/g, '\n').split('\n')
  return {
    type: 'doc',
    content: linhas.map((linha) =>
      linha ? { type: 'paragraph', content: [{ type: 'text', text: linha }] } : { type: 'paragraph' }
    ),
  }
}

/**
 * Mensagem legível de um `detail` de erro da API: texto, objeto com `message`
 * (moderação) ou lista do pydantic (usa o `msg` do primeiro item).
 */
export function mensagemDeErro(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const primeiro: any = detail[0]
    if (typeof primeiro === 'string') return primeiro
    return primeiro && typeof primeiro.msg === 'string' ? primeiro.msg : ''
  }
  if (detail && typeof detail === 'object') {
    const m = (detail as any).message
    return typeof m === 'string' ? m : JSON.stringify(detail)
  }
  return ''
}

/** Resposta de agendamento com status "falhou" é erro (nada foi publicado). */
export function motivoDaFalha(p: { status: string; failure_reason?: string | null }): string | null {
  return p.status === 'falhou' ? p.failure_reason || '' : null
}
