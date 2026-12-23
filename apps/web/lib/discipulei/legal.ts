/**
 * Regras puras dos termos, da privacidade e do portão legal (N60).
 * Sem imports: o teste carrega este arquivo direto no node.
 */

/** Mantenha igual a TERMS_VERSION / PRIVACY_VERSION da API e ao `versao` dos .md. */
export const VERSOES_LEGAIS = { termos: 2, privacidade: 2 } as const

export const IDADE_MINIMA = 16

/** Dias do mês (mês 1–12), com fevereiro bissexto pelo calendário gregoriano. */
export function diasNoMes(ano: number, mes: number): number {
  if (mes === 2) return (ano % 4 === 0 && ano % 100 !== 0) || ano % 400 === 0 ? 29 : 28
  return [4, 6, 9, 11].includes(mes) ? 30 : 31
}

/**
 * Devolve o dia, ou null se ele não existe naquele mês/ano (31 de abril, 29/02 em ano comum).
 * Ano nulo conta como bissexto; mês nulo só confere 1–31.
 */
export function ajustarDia(dia: number | null, ano: number | null, mes: number | null): number | null {
  if (dia === null || !Number.isInteger(dia) || dia < 1 || dia > 31) return null
  if (mes === null) return dia
  return dia <= diasNoMes(ano ?? 2000, mes) ? dia : null
}

/**
 * Par enviado à API a partir do que está escolhido nos três Seletores
 * ('' = ainda não escolhido). Mês vazio enquanto ano ou mês faltam; dia que
 * não existe naquele mês vira null.
 */
export function montarNascimento(
  ano: string,
  mes: string,
  dia: number | null,
): { birth_month: string; birth_day: number | null } {
  return {
    birth_month: ano && mes ? `${ano}-${mes}` : '',
    birth_day: ajustarDia(dia, ano ? Number(ano) : null, mes ? Number(mes) : null),
  }
}

/**
 * Mesma regra da API (`_age_reached`).
 * Com dia: idade exata, 16 na própria data de aniversário; 29/02 conta de 01/03 em ano comum.
 * Sem dia: só conta como 16 a partir do mês seguinte ao aniversário.
 * Mês ausente ou inválido = "não informado" = false.
 */
export function temIdadeMinima(
  valor: string | null | undefined,
  hoje: Date,
  dia?: number | null,
): boolean {
  const m = /^(\d{4})-(\d{2})$/.exec(valor ?? '')
  if (!m) return false
  const ano = Number(m[1])
  const mes = Number(m[2])
  if (mes < 1 || mes > 12) return false
  if (dia === null || dia === undefined) {
    const decorridos = hoje.getFullYear() * 12 + hoje.getMonth() - (ano * 12 + (mes - 1))
    return decorridos >= IDADE_MINIMA * 12 + 1
  }
  if (ajustarDia(dia, ano, mes) === null) return false
  const anoAlvo = ano + IDADE_MINIMA
  let mesAlvo = mes
  let diaAlvo = dia
  if (mes === 2 && dia === 29 && diasNoMes(anoAlvo, 2) === 28) {
    mesAlvo = 3
    diaAlvo = 1
  }
  const alvo = anoAlvo * 10000 + mesAlvo * 100 + diaAlvo
  return hoje.getFullYear() * 10000 + (hoje.getMonth() + 1) * 100 + hoje.getDate() >= alvo
}

/**
 * `birthday` ("MM-DD", de /legal/status) é hoje, pela data local do aparelho.
 * 29/02 vale em 28/02 de ano não bissexto. Nulo ou malformado = false.
 */
export function aniversarioHoje(birthday: string | null | undefined, hoje: Date): boolean {
  const m = /^(\d{2})-(\d{2})$/.exec(birthday ?? '')
  if (!m) return false
  const mes = Number(m[1])
  const dia = Number(m[2])
  if (mes < 1 || mes > 12 || dia < 1 || dia > diasNoMes(2000, mes)) return false
  const mesHoje = hoje.getMonth() + 1
  const diaHoje = hoje.getDate()
  if (mes === mesHoje && dia === diaHoje) return true
  return mes === 2 && dia === 29 && mesHoje === 2 && diaHoje === 28 && diasNoMes(hoje.getFullYear(), 2) === 28
}

/**
 * Cartão "pedido do dia" em Hoje: só para quem já tem o mês e ainda não deu o dia.
 * Sem mês (`needs_age`) a API recusa o dia sozinho; a data completa é do portão.
 */
export function mostrarPedidoDia(
  situacao: { birth_day_known: boolean; needs_age: boolean } | undefined,
  fechado: boolean,
): boolean {
  return !!situacao && situacao.birth_day_known === false && !situacao.needs_age && !fechado
}

/** Dias da grade do pedido: os do mês de nascimento; sem o dado, 31 (a API valida). */
export function diasDoPedido(diasNoMesDeNascimento: number | null | undefined): number[] {
  return Array.from({ length: diasNoMesDeNascimento ?? 31 }, (_, i) => i + 1)
}

/** Cartão de parabéns: no dia, até a pessoa fechar naquele ano (`anoFechado`, ex.: "2026"). */
export function mostrarParabens(
  birthday: string | null | undefined,
  anoFechado: string | null,
  hoje: Date,
): boolean {
  return aniversarioHoje(birthday, hoje) && anoFechado !== String(hoje.getFullYear())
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
  v: { birth_month: string; birth_day?: number | null; aceitou_termos: boolean; consentiu_fe: boolean },
  hoje: Date,
  /** Falso quando a conta já tem a data de nascimento (portão de aceite). */
  exigirNascimento = true,
  /** Falso na tela de aceite do portão: o menor de 16 segue e o servidor responde `blocked_age`. */
  bloquearMenor16 = true,
): Partial<Record<CampoLegal, string>> {
  const erros: Partial<Record<CampoLegal, string>> = {}
  if (!exigirNascimento) {
    // sem mês pedido: não valida nascimento
  } else if (!v.birth_month || v.birth_day == null) erros.birth_month = 'legal.erros.data_obrigatoria'
  else if (bloquearMenor16 && !temIdadeMinima(v.birth_month, hoje, v.birth_day)) erros.birth_month = 'legal.erros.menor_16'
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
