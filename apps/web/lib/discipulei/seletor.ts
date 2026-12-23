// Lógica pura do Seletor (busca, grupos, teclado). Sem imports, como legal.ts.

export type OpcaoSeletor = {
  valor: string
  rotulo: string
  grupo?: string
  desativada?: boolean
  detalhe?: string
}

export type TeclaSeletor =
  | 'ArrowUp'
  | 'ArrowDown'
  | 'ArrowLeft'
  | 'ArrowRight'
  | 'Home'
  | 'End'

export function normalizarBusca(s: string): string {
  return s
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim()
}

export function filtrarOpcoes(
  opcoes: OpcaoSeletor[],
  termo: string,
): OpcaoSeletor[] {
  const t = normalizarBusca(termo)
  if (!t) return opcoes
  return opcoes.filter((o) => normalizarBusca(o.rotulo).includes(t))
}

export function agruparOpcoes(
  opcoes: OpcaoSeletor[],
): { grupo: string | null; opcoes: OpcaoSeletor[] }[] {
  const grupos: { grupo: string | null; opcoes: OpcaoSeletor[] }[] = []
  for (const o of opcoes) {
    const g = o.grupo ?? null
    let alvo = grupos.find((x) => x.grupo === g)
    if (!alvo) {
      alvo = { grupo: g, opcoes: [] }
      grupos.push(alvo)
    }
    alvo.opcoes.push(o)
  }
  return grupos
}

export function proximoIndice(
  atual: number,
  tecla: TeclaSeletor,
  total: number,
  colunas: number,
  desativadas: Set<number>,
  rtl = false,
): number {
  if (total <= 0) return atual
  const livre = (i: number) => i >= 0 && i < total && !desativadas.has(i)

  if (tecla === 'Home') {
    for (let i = 0; i < total; i++) if (livre(i)) return i
    return atual
  }
  if (tecla === 'End') {
    for (let i = total - 1; i >= 0; i--) if (livre(i)) return i
    return atual
  }

  let passo: number
  if (tecla === 'ArrowDown') passo = colunas
  else if (tecla === 'ArrowUp') passo = -colunas
  else {
    if (colunas <= 1) return atual
    const direita = tecla === 'ArrowRight'
    passo = direita !== rtl ? 1 : -1
  }

  for (let i = atual + passo; i >= 0 && i < total; i += passo) {
    if (livre(i)) return i
  }
  // Grade com a última linha incompleta (31 dias em 7 colunas): descer de
  // uma coluna que não existe lá cai no último item livre das linhas abaixo.
  if (tecla === 'ArrowDown' && colunas > 1) {
    const inicioProxima = (Math.floor(atual / colunas) + 1) * colunas
    for (let i = total - 1; i >= inicioProxima; i--) if (livre(i)) return i
  }
  return atual
}

export function indicePorDigitacao(
  opcoes: OpcaoSeletor[],
  prefixo: string,
  desde: number,
): number {
  // Só o início é aparado: o espaço no fim do buffer de digitação faz parte
  // do prefixo ("atos " acha "Atos dos Apóstolos", não "Atos").
  const p = normalizarBusca(prefixo + '.').slice(0, -1)
  const n = opcoes.length
  if (!p || n === 0) return -1
  for (let k = 1; k <= n; k++) {
    const i = (((desde + k) % n) + n) % n
    if (opcoes[i].desativada) continue
    if (normalizarBusca(opcoes[i].rotulo).startsWith(p)) return i
  }
  return -1
}

/**
 * Para onde a digitação leva, dado o buffer inteiro e a opção ativa.
 * Lista: a mesma letra repetida percorre as opções que começam com ela; um
 * prefixo de várias letras fica na opção ativa enquanto ela ainda casa.
 * Grade (números): o buffer é o número procurado, sempre a partir do início,
 * então "12" é o 12 e não o 120 que viria depois do atual.
 */
export function indiceDigitado(
  opcoes: OpcaoSeletor[],
  buffer: string,
  atual: number,
  grade = false,
): number {
  if (grade) return indicePorDigitacao(opcoes, buffer, -1)
  const repetida = buffer.length > 1 && [...buffer].every((c) => c === buffer[0])
  if (repetida) return indicePorDigitacao(opcoes, buffer[0], atual)
  return indicePorDigitacao(opcoes, buffer, buffer.length > 1 ? atual - 1 : atual)
}
