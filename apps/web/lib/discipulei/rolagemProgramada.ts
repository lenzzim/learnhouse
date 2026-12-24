/**
 * Rolagem feita pelo código (ex.: o leitor puxa o versículo tocado para cima
 * da barra de seleção). A leitura imersiva consulta esta janela para não
 * tratar esse movimento como "rolar para baixo" e esconder as barras.
 */
let ate = 0

export function marcarRolagemProgramada(agora = Date.now(), duracao = 800): void {
  ate = agora + duracao
}

export function rolagemProgramadaAtiva(agora = Date.now()): boolean {
  return agora < ate
}
