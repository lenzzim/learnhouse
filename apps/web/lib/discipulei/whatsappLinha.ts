/**
 * Linha discreta do grupo do WhatsApp na tela Hoje (N42, convite sutil).
 *
 * `estadoLinhaWhatsapp` decide o que a linha mostra. A pergunta "Entrou no
 * grupo?" aparece depois que a pessoa toca no link: essa marca ("abriu") fica
 * só no aparelho, por org. O que vale para sempre é o "Sim, entrei", que vai
 * para o servidor (`joined`).
 */

export type EstadoLinhaWhatsapp = 'oculta' | 'carregando' | 'escolher' | 'entrar' | 'em_breve' | 'confirmar'

export function estadoLinhaWhatsapp(e: {
  habilitado: boolean
  carregando: boolean
  group: 'homens' | 'mulheres' | null
  joined: boolean
  url: string | null
  abriu: boolean
}): EstadoLinhaWhatsapp {
  if (!e.habilitado || e.joined) return 'oculta'
  if (e.carregando) return 'carregando'
  if (!e.group) return 'escolher'
  // Sem link configurado não há o que abrir: a pergunta não faz sentido.
  if (!e.url) return 'em_breve'
  return e.abriu ? 'confirmar' : 'entrar'
}

export function chaveAbriuWhatsapp(orgId: number): string {
  return `discipulei:whatsapp-abriu:${orgId}`
}

function armazenamentoPadrao(): Storage | undefined {
  try {
    return globalThis.localStorage
  } catch {
    return undefined
  }
}

/** A pessoa tocou no link do grupo neste aparelho? Erro de armazenamento = não. */
export function lerAbriuWhatsapp(orgId: number, armazenamento?: Pick<Storage, 'getItem'>): boolean {
  try {
    return (armazenamento ?? armazenamentoPadrao())?.getItem(chaveAbriuWhatsapp(orgId)) === '1'
  } catch {
    return false
  }
}

export function marcarAbriuWhatsapp(orgId: number, armazenamento?: Pick<Storage, 'setItem'>): void {
  try {
    ;(armazenamento ?? armazenamentoPadrao())?.setItem(chaveAbriuWhatsapp(orgId), '1')
  } catch {
    // Safari privado / cota cheia: segue sem a pergunta.
  }
}

export function limparAbriuWhatsapp(orgId: number, armazenamento?: Pick<Storage, 'removeItem'>): void {
  try {
    ;(armazenamento ?? armazenamentoPadrao())?.removeItem(chaveAbriuWhatsapp(orgId))
  } catch {
    // idem
  }
}
