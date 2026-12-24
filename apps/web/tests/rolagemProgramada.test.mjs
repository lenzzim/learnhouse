import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { marcarRolagemProgramada, rolagemProgramadaAtiva } from '../lib/discipulei/rolagemProgramada.ts'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

test('rolagem programada: ativa só dentro da janela marcada', () => {
  marcarRolagemProgramada(1000, 800)
  assert.equal(rolagemProgramadaAtiva(1000), true)
  assert.equal(rolagemProgramadaAtiva(1799), true)
  assert.equal(rolagemProgramadaAtiva(1800), false)
})

test('a leitura imersiva não esconde as barras numa rolagem programada', () => {
  const imersiva = ler('components/Discipulei/Navegacao/LeituraImersiva.tsx')
  const corpo = imersiva.slice(imersiva.indexOf('function bloqueado()'), imersiva.indexOf('/**', imersiva.indexOf('function bloqueado()')))
  assert.match(corpo, /rolagemProgramadaAtiva\(\)/)
})

test('o leitor marca a rolagem antes de rolar para o versículo', () => {
  const leitor = ler('components/Biblia/LeitorBiblia.tsx')
  const i = leitor.indexOf('marcarRolagemProgramada()')
  assert.ok(i > 0, 'marca a rolagem')
  assert.ok(i < leitor.indexOf('window.scrollBy({ top: dy'), 'marca antes do scrollBy')
})
