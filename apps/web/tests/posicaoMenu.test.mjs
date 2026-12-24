import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ALTURA_MENU_CORES, posicaoMenu } from '../lib/caderno/posicaoMenu.ts'

const area = (topo, base) => ({ topo, base, alturaJanela: 800 })

test('cabe embaixo: abre embaixo, limitado ao espaço que sobra', () => {
  assert.equal(ALTURA_MENU_CORES, 318)
  assert.deepEqual(posicaoMenu({ top: 60, bottom: 100 }, area(0, 800), 318), { top: 106, maxHeight: 682 })
})

test('não cabe embaixo e há mais lugar em cima: abre para cima', () => {
  assert.deepEqual(posicaoMenu({ top: 600, bottom: 640 }, area(0, 800), 318), { bottom: 206, maxHeight: 582 })
})

test('celular deitado ou teclado aberto: rola dentro do que se vê', () => {
  // visível só até 360 px (teclado); o botão está no alto
  assert.deepEqual(posicaoMenu({ top: 50, bottom: 90 }, area(0, 360), 318), { top: 96, maxHeight: 252 })
  // área visível rolada (iOS): o topo não é zero
  assert.deepEqual(posicaoMenu({ top: 400, bottom: 440 }, area(120, 480), 318), { bottom: 406, maxHeight: 262 })
})

test('o menu de cores usa a conta, rola e não perde o lugar da rolagem', () => {
  const fonte = readFileSync(new URL('../components/Caderno/editor/MenuCores.tsx', import.meta.url), 'utf8')
  assert.match(fonte, /posicaoMenu\(r, /)
  assert.match(fonte, /window\.visualViewport/)
  assert.match(fonte, /overflow-y-auto overscroll-contain/)
  // recalcular a posição (rolagem) não pode devolver o foco ao tom ativo
  assert.match(fonte, /\}, \[aberto, posicionado\]\)/)
})
