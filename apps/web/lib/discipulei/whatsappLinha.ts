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
  /** Última resposta do servidor neste aparelho dizia "já entrou". Só vale enquanto carrega. */
  dicaEntrou?: boolean
}): EstadoLinhaWhatsapp {
  if (!e.habilitado || e.joined) return 'oculta'
  // Sem a dica, quem já entrou veria um espaço reservado sumir a cada carga.
  if (e.carregando) return e.dicaEntrou ? 'oculta' : 'carregando'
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

/**
 * Grava a marca já e só avisa a linha depois do clique. Se o aviso fosse
 * síncrono, a linha trocaria para a pergunta e tiraria o link do DOM antes de
 * o navegador abrir a nova aba.
 */
export function marcarAbriuEAvisarDepois(
  orgId: number,
  avisar: () => void,
  agendar: (f: () => void) => void = (f) => void setTimeout(f, 0),
  armazenamento?: Pick<Storage, 'setItem'>,
): void {
  marcarAbriuWhatsapp(orgId, armazenamento)
  agendar(avisar)
}

export function chaveDicaEntrouWhatsapp(orgId: number): string {
  return `discipulei:whatsapp-entrou:${orgId}`
}

export function lerDicaEntrouWhatsapp(orgId: number, armazenamento?: Pick<Storage, 'getItem'>): boolean {
  try {
    return (armazenamento ?? armazenamentoPadrao())?.getItem(chaveDicaEntrouWhatsapp(orgId)) === '1'
  } catch {
    return false
  }
}

/** Espelha o `joined` que o servidor devolveu, para a próxima carga não reservar espaço à toa. */
export function guardarDicaEntrouWhatsapp(
  orgId: number,
  entrou: boolean,
  armazenamento?: Pick<Storage, 'setItem' | 'removeItem'>,
): void {
  try {
    const a = armazenamento ?? armazenamentoPadrao()
    if (entrou) a?.setItem(chaveDicaEntrouWhatsapp(orgId), '1')
    else a?.removeItem(chaveDicaEntrouWhatsapp(orgId))
  } catch {
    // idem
  }
}

export function limparAbriuWhatsapp(orgId: number, armazenamento?: Pick<Storage, 'removeItem'>): void {
  try {
    ;(armazenamento ?? armazenamentoPadrao())?.removeItem(chaveAbriuWhatsapp(orgId))
  } catch {
    // idem
  }
}
