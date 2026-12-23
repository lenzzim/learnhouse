/**
 * Regras puras do aceite de perfil visível (N55). Sem imports: o teste do Node
 * carrega este arquivo direto.
 */

/** Vira false só quando o texto jurídico final entrar (o teste lembra disso). */
export const CONSENT_TEXT_IS_DRAFT = true

/** Mesma regra do servidor: meses decorridos >= 18*12 + 1. */
export function eMaiorDeIdade(valor: string, hoje: Date): boolean {
  const m = /^(\d{4})-(\d{2})$/.exec(valor)
  if (!m) return false
  const mes = Number(m[2])
  if (mes < 1 || mes > 12) return false
  const decorridos = hoje.getFullYear() * 12 + hoje.getMonth() - (Number(m[1]) * 12 + (mes - 1))
  return decorridos >= 18 * 12 + 1
}
