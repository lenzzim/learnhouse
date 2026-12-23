import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  ESTADO_INICIAL,
  LIMITES,
  proximoEstado,
} from '../lib/discipulei/leituraImersiva.ts'

const VISIVEL = 800
const TOTAL = 5000

test('LIMITES tem os valores combinados', () => {
  assert.deepEqual(LIMITES, { topo: 80, descer: 24, subir: 12, fim: 48 })
})

test('descer além do topo esconde', () => {
  const e = proximoEstado(ESTADO_INICIAL, 100, VISIVEL, TOTAL)
  assert.equal(e.oculto, true)
  assert.equal(e.ultimoY, 100)
})

test('perto do topo nunca esconde', () => {
  const e = proximoEstado(ESTADO_INICIAL, 60, VISIVEL, TOTAL)
  assert.equal(e.oculto, false)
})

test('subir 12px ou mais mostra de novo', () => {
  let e = { oculto: true, ultimoY: 1000, acumulado: 0 }
  e = proximoEstado(e, 995, VISIVEL, TOTAL)
  assert.equal(e.oculto, true)
  e = proximoEstado(e, 988, VISIVEL, TOTAL)
  assert.equal(e.oculto, false)
})

test('no fim da página mostra de novo', () => {
  const e = proximoEstado(
    { oculto: true, ultimoY: 4150, acumulado: 0 },
    4160,
    VISIVEL,
    TOTAL,
  )
  assert.equal(e.oculto, false)
})

test('inverter a direção zera o acumulado', () => {
  let e = { oculto: false, ultimoY: 1000, acumulado: 0 }
  e = proximoEstado(e, 1020, VISIVEL, TOTAL)
  assert.equal(e.oculto, false)
  e = proximoEstado(e, 1015, VISIVEL, TOTAL)
  assert.equal(e.oculto, false)
  e = proximoEstado(e, 1035, VISIVEL, TOTAL)
  assert.equal(e.oculto, false)
  e = proximoEstado(e, 1040, VISIVEL, TOTAL)
  assert.equal(e.oculto, true)
})

test('sem deslocamento o estado não muda', () => {
  const e = { oculto: true, ultimoY: 500, acumulado: 30 }
  assert.deepEqual(proximoEstado(e, 500, VISIVEL, TOTAL), e)
})
