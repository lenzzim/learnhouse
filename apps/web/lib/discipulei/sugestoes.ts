// Motivos de sugestão de pessoas (N55 etapa 2). Sem imports: o node --test carrega este arquivo direto.

export type MotivoSugestao = 'followed_by_following' | 'new_member' | 'shared_space'

export const MOTIVOS: MotivoSugestao[] = ['followed_by_following', 'new_member', 'shared_space']

// Valor desconhecido (cliente antigo, servidor novo) cai num texto neutro.
export function chaveDoMotivo(m: string): string {
  const conhecido = (MOTIVOS as string[]).includes(m)
  return `social.pessoas.sugeridas.motivo_${conhecido ? m : 'outro'}`
}
