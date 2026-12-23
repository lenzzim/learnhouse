import { test } from 'node:test'
import assert from 'node:assert/strict'
import { _zerarCanto, cantoOcupado, pedirCanto, soltarCanto } from '../lib/discipulei/cantoInferior.ts'

test('cantoOcupado acompanha quem pede e solta o canto', () => {
  _zerarCanto()
  assert.equal(cantoOcupado(), false)
  pedirCanto('instalar')
  assert.equal(cantoOcupado(), true)
  soltarCanto('instalar')
  assert.equal(cantoOcupado(), false)
})
