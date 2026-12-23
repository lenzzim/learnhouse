import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  normalizarBusca,
  filtrarOpcoes,
  agruparOpcoes,
  proximoIndice,
  indicePorDigitacao,
} from '../lib/discipulei/seletor.ts'

test('normalizarBusca remove acento, caixa e espaços', () => {
  assert.equal(normalizarBusca('  Gênesis '), 'genesis')
})

test('filtrarOpcoes filtra por rótulo normalizado', () => {
  const ops = [
    { valor: 'gn', rotulo: 'Gênesis' },
    { valor: 'ex', rotulo: 'Êxodo' },
  ]
  assert.deepEqual(filtrarOpcoes(ops, 'gen').map((o) => o.valor), ['gn'])
  assert.equal(filtrarOpcoes(ops, '').length, 2)
})

test('agruparOpcoes mantém ordem de primeira aparição', () => {
  const g = agruparOpcoes([
    { valor: '1', rotulo: 'a', grupo: 'AT' },
    { valor: '2', rotulo: 'b', grupo: 'AT' },
    { valor: '3', rotulo: 'c', grupo: 'NT' },
  ])
  assert.deepEqual(g.map((x) => x.grupo), ['AT', 'NT'])
  assert.equal(g[0].opcoes.length, 2)
  const s = agruparOpcoes([{ valor: '1', rotulo: 'a' }])
  assert.equal(s.length, 1)
  assert.equal(s[0].grupo, null)
})

test('proximoIndice', () => {
  assert.equal(proximoIndice(0, 'ArrowDown', 5, 1, new Set([1])), 2)
  assert.equal(proximoIndice(4, 'ArrowDown', 5, 1, new Set()), 4)
  assert.equal(proximoIndice(0, 'ArrowRight', 30, 7, new Set()), 1)
  assert.equal(proximoIndice(0, 'ArrowDown', 30, 7, new Set()), 7)
  assert.equal(proximoIndice(1, 'ArrowRight', 30, 7, new Set(), true), 0)
  assert.equal(proximoIndice(3, 'End', 5, 1, new Set([4])), 3)
  assert.equal(proximoIndice(2, 'ArrowRight', 5, 1, new Set()), 2)
})

test('indicePorDigitacao', () => {
  const ops = [{ rotulo: 'Juízes' }, { rotulo: 'Jó' }, { rotulo: 'Joel' }].map((o, i) => ({ valor: String(i), ...o }))
  assert.equal(indicePorDigitacao(ops, 'jo', 1), 2)
  assert.equal(indicePorDigitacao(ops, 'zz', 0), -1)
})
