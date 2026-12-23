/**
 * Regras puras dos termos, da privacidade e do portão legal (N60).
 * Sem imports: o teste carrega este arquivo direto no node.
 */

/** Mantenha igual a TERMS_VERSION / PRIVACY_VERSION da API e ao `versao` dos .md. */
export const VERSOES_LEGAIS = { termos: 1, privacidade: 1 } as const

export const IDADE_MINIMA = 16

/**
 * Mesma regra da API: só conta como 16 a partir do mês seguinte ao aniversário.
 * Mês ausente ou inválido = "não informado" = false.
 */
export function temIdadeMinima(valor: string | null | undefined, hoje: Date): boolean {
  const m = /^(\d{4})-(\d{2})$/.exec(valor ?? '')
  if (!m) return false
  const mes = Number(m[2])
  if (mes < 1 || mes > 12) return false
  const decorridos = hoje.getFullYear() * 12 + hoje.getMonth() - (Number(m[1]) * 12 + (mes - 1))
  return decorridos >= IDADE_MINIMA * 12 + 1
}

/** Lê o front matter (`versao`, `vigente_desde`) de um texto legal em markdown. */
export function lerCabecalho(md: string): { versao: number; vigenteDesde: string; corpo: string } {
  const m = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/.exec(md)
  if (!m) return { versao: 0, vigenteDesde: '', corpo: md }
  const campos: Record<string, string> = {}
  for (const linha of m[1].split(/\r?\n/)) {
    const i = linha.indexOf(':')
    if (i > 0) campos[linha.slice(0, i).trim()] = linha.slice(i + 1).trim()
  }
  const versao = Number(campos['versao'])
  return {
    versao: Number.isInteger(versao) ? versao : 0,
    vigenteDesde: campos['vigente_desde'] ?? '',
    corpo: md.slice(m[0].length),
  }
}

type CampoLegal = 'birth_month' | 'aceitou_termos' | 'consentiu_fe'

/** Devolve chaves i18n por campo com problema; `{}` = tudo certo. */
export function validarCamposLegais(
  v: { birth_month: string; aceitou_termos: boolean; consentiu_fe: boolean },
  hoje: Date,
  /** Falso quando a conta já tem o mês de nascimento (portão de aceite). */
  exigirNascimento = true,
  /** Falso na tela de aceite do portão: o menor de 16 segue e o servidor responde `blocked_age`. */
  bloquearMenor16 = true,
): Partial<Record<CampoLegal, string>> {
  const erros: Partial<Record<CampoLegal, string>> = {}
  if (!exigirNascimento) {
    // sem mês pedido: não valida nascimento
  } else if (!v.birth_month) erros.birth_month = 'legal.erros.mes_obrigatorio'
  else if (bloquearMenor16 && !temIdadeMinima(v.birth_month, hoje)) erros.birth_month = 'legal.erros.menor_16'
  if (!v.aceitou_termos) erros.aceitou_termos = 'legal.erros.aceite_obrigatorio'
  if (!v.consentiu_fe) erros.consentiu_fe = 'legal.erros.fe_obrigatoria'
  return erros
}

/** Códigos 403 que fecham o app atrás do portão. */
export const CODIGOS_PORTAO = ['TERMS_ACCEPTANCE_REQUIRED', 'ACCOUNT_BLOCKED_AGE'] as const

/** Código do portão se a resposta é um 403 do portão legal; senão null. `corpo` é o JSON da API. */
export function codigoPortaoLegal(status: number, corpo: any): string | null {
  const code = corpo?.detail?.code
  if (status === 403 && typeof code === 'string' && (CODIGOS_PORTAO as readonly string[]).includes(code)) return code
  return null
}

/** Evento de window disparado por `errorHandling` quando a API devolve um código do portão. */
export const EVENTO_PORTAO_LEGAL = 'discipulei:portao-legal'

const CODIGOS_ERRO_LEGAL = new Set([
  'TERMS_ACCEPTANCE_REQUIRED',
  'ACCOUNT_BLOCKED_AGE',
  'TERMS_VERSION_OUTDATED',
  'FAITH_CONSENT_REQUIRED',
  'BIRTH_MONTH_REQUIRED',
  'UNDER_MIN_AGE',
  'DELETION_FORBIDDEN',
  'DELETION_NOT_PENDING',
  'DELETION_CONFIRMATION_MISMATCH',
  'DELETION_REQUEST_NOT_FOUND',
  'USER_NOT_FOUND',
])

/** Código da API -> chave i18n `legal.erros.<snake>`; null se não for um código legal. */
export function chaveErroLegal(code: string): string | null {
  return CODIGOS_ERRO_LEGAL.has(code) ? `legal.erros.${code.toLowerCase()}` : null
}
