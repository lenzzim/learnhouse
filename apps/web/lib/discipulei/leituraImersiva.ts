// Leitura imersiva: quando recolher a barra do app enquanto a pessoa rola.
// Função pura, sem imports: o provider (React) só alimenta com a posição.

export type EstadoImersivo = {
  oculto: boolean
  ultimoY: number
  // Deslocamento acumulado na direção atual: + descendo, − subindo.
  acumulado: number
}

export const LIMITES = { topo: 80, descer: 24, subir: 12, fim: 48 }

export const ESTADO_INICIAL: EstadoImersivo = {
  oculto: false,
  ultimoY: 0,
  acumulado: 0,
}

export function proximoEstado(
  e: EstadoImersivo,
  y: number,
  alturaVisivel: number,
  alturaTotal: number,
): EstadoImersivo {
  const delta = y - e.ultimoY
  if (delta === 0) return e

  // Mesma direção soma; inverter recomeça a contagem no novo deslocamento.
  const mesmaDirecao = e.acumulado !== 0 && Math.sign(e.acumulado) === Math.sign(delta)
  const acumulado = mesmaDirecao ? e.acumulado + delta : delta

  const naBase = alturaTotal - (y + alturaVisivel) <= LIMITES.fim
  const mostrar = acumulado <= -LIMITES.subir || y <= LIMITES.topo || naBase
  const esconder = y > LIMITES.topo && acumulado >= LIMITES.descer

  const oculto = mostrar ? false : esconder ? true : e.oculto
  return { oculto, ultimoY: y, acumulado }
}
