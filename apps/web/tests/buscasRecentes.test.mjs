import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  MAX_BUSCAS,
  adicionarBusca,
  buscasDoAparelho,
  gravarBuscaNoAparelho,
  lerBuscas,
} from '../lib/biblia/buscasRecentes.ts'

// Buscas recentes (docs/superpowers/plans/2026-12-24-buscas-recentes.md)
const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

test('nova busca vai para o topo, sem espaços sobrando', () => {
  assert.deepEqual(adicionarBusca(['b', 'c'], '  a   b  '), ['a b', 'b', 'c'])
})

test('repetida sobe, sem diferença de maiúsculas', () => {
  assert.deepEqual(adicionarBusca(['amor', 'Fé'], 'fé'), ['fé', 'amor'])
})

test('guarda no máximo cinco', () => {
  assert.equal(MAX_BUSCAS, 5)
  let lista = []
  for (const b of ['b1', 'b2', 'b3', 'b4', 'b5', 'b6']) lista = adicionarBusca(lista, b)
  assert.deepEqual(lista, ['b6', 'b5', 'b4', 'b3', 'b2'])
})

test('curta ou vazia não entra', () => {
  assert.deepEqual(adicionarBusca(['x1'], 'a'), ['x1'])
  assert.deepEqual(adicionarBusca(['x1'], '   '), ['x1'])
})

test('corta em 200 caracteres', () => {
  assert.equal(adicionarBusca([], 'a'.repeat(250))[0].length, 200)
})

test('dado quebrado vira lista vazia', () => {
  assert.deepEqual(lerBuscas('{'), [])
  assert.deepEqual(lerBuscas('{"a":1}'), [])
  assert.deepEqual(lerBuscas(null), [])
  assert.deepEqual(lerBuscas('["amor", 3, "", "Amor", "fé"]'), ['amor', 'fé'])
})

test('sem navegador não quebra', () => {
  assert.deepEqual(buscasDoAparelho(), [])
  assert.doesNotThrow(() => gravarBuscaNoAparelho('amor'))
})
