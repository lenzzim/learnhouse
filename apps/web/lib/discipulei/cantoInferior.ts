/**
 * O canto inferior da tela (acima da barra de abas) é dividido por três
 * avisos: o passo do grupo do WhatsApp (N42), o convite de instalar o app e
 * o convite de estudo. Os dois usam o
 * mesmo lugar, então nunca podem aparecer juntos: quem pediu e recebeu o
 * canto fica com ele até soltar; o outro espera e aparece em seguida.
 *
 * Se os dois pedirem ao mesmo tempo, o convite de instalar vem primeiro.
 * Módulo puro (sem React) para ser testado no Node.
 *
 * A barra de seleção de versículos do leitor (`selecao`) usa o mesmo espaço e
 * é uma ação da pessoa: ela toma o canto na hora (os convites somem) e, quando
 * a seleção acaba, a vez volta para quem estava esperando. O painel do
 * verbete (Strong, `verbete`) faz o mesmo enquanto está aberto.
 */

export type DonoCanto = 'whatsapp' | 'instalar' | 'estudo' | 'selecao' | 'verbete'

/** Donos que tomam o canto mesmo com outro aviso já visível. */
const PREEMPTA: readonly DonoCanto[] = ['verbete', 'selecao']

// O passo do grupo do WhatsApp (N42) é o da primeira entrada: vem antes.
const PRIORIDADE: readonly DonoCanto[] = ['whatsapp', 'instalar', 'estudo']

let atual: DonoCanto | null = null
const querem = new Set<DonoCanto>()
const ouvintes = new Set<() => void>()

function recalcular() {
  const antes = atual
  const urgente = PREEMPTA.find((d) => querem.has(d))
  if (urgente) atual = urgente
  else if (!(atual && querem.has(atual))) {
    atual = PRIORIDADE.find((d) => querem.has(d)) ?? null
  }
  if (antes !== atual) ouvintes.forEach((f) => f())
}

/** Pede o canto. Devolve true se ficou com ele agora. */
export function pedirCanto(dono: DonoCanto): boolean {
  querem.add(dono)
  recalcular()
  return atual === dono
}

/** Solta o canto (ou desiste de esperar por ele). */
export function soltarCanto(dono: DonoCanto) {
  querem.delete(dono)
  recalcular()
}

export function donoDoCanto(): DonoCanto | null {
  return atual
}

/** Algum aviso (convite, WhatsApp, seleção, verbete) ocupa o canto agora? */
export function cantoOcupado(): boolean {
  return atual !== null
}

export function ouvirCanto(f: () => void): () => void {
  ouvintes.add(f)
  return () => {
    ouvintes.delete(f)
  }
}

/** Só para testes. */
export function _zerarCanto() {
  atual = null
  querem.clear()
  ouvintes.clear()
}

/**
 * A pílula de capítulo do leitor cede o canto só aos painéis que a própria
 * pessoa abriu. Com um convite ela continua (é o caminho para trocar de livro
 * no celular) e o convite é desenhado acima dela (--altura-pilula).
 */
export function pilulaCedeAoDono(dono: DonoCanto | null): boolean {
  return dono !== null && PREEMPTA.includes(dono)
}
