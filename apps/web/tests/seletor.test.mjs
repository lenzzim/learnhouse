import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  normalizarBusca,
  filtrarOpcoes,
  agruparOpcoes,
  proximoIndice,
  indicePorDigitacao,
  indiceDigitado,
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

test('indicePorDigitacao mantém espaço no fim do prefixo (rótulos de várias palavras)', () => {
  const ops = ['Atos', 'Atos dos Apóstolos'].map((rotulo, i) => ({ valor: String(i), rotulo }))
  assert.equal(indicePorDigitacao(ops, 'atos ', -1), 1)
  assert.equal(indicePorDigitacao(ops, '  atos', -1), 0)
})

test('indicePorDigitacao pula opção desativada', () => {
  const ops = [
    { valor: 'a', rotulo: 'Jó', desativada: true },
    { valor: 'b', rotulo: 'Joel' },
  ]
  assert.equal(indicePorDigitacao(ops, 'jo', -1), 1)
  assert.equal(indicePorDigitacao([ops[0]], 'jo', -1), -1)
})

test('proximoIndice: ArrowDown na grade cai no último item da linha incompleta', () => {
  // 31 dias, 7 colunas: a última linha tem só 29 e 30.
  assert.equal(proximoIndice(24, 'ArrowDown', 31, 7, new Set()), 30)
  assert.equal(proximoIndice(27, 'ArrowDown', 31, 7, new Set([30])), 29)
  assert.equal(proximoIndice(29, 'ArrowDown', 31, 7, new Set()), 29)
  assert.equal(proximoIndice(20, 'ArrowDown', 31, 7, new Set()), 27)
})

test('indiceDigitado na grade: o número digitado, não o primeiro que começa com ele', () => {
  const caps = Array.from({ length: 150 }, (_, i) => ({ valor: String(i + 1), rotulo: String(i + 1) }))
  const atual = 22 // capítulo 23
  assert.equal(indiceDigitado(caps, '1', atual, true), 0)
  assert.equal(indiceDigitado(caps, '12', atual, true), 11)
  assert.equal(indiceDigitado(caps, '11', atual, true), 10)
  assert.equal(indiceDigitado(caps, '150', atual, true), 149)
  assert.equal(indiceDigitado(caps, '15', 140, true), 14)
  assert.equal(indiceDigitado(caps, '9', atual, true), 8)
  assert.equal(indiceDigitado(caps, '999', atual, true), -1)
})

test('indiceDigitado na lista: letra repetida cicla; prefixo fica no item se ainda casa', () => {
  const ops = ['Jó', 'Joel', 'Jonas', 'Josué'].map((rotulo, i) => ({ valor: String(i), rotulo }))
  assert.equal(indiceDigitado(ops, 'j', -1), 0)
  assert.equal(indiceDigitado(ops, 'jj', 0), 1)
  assert.equal(indiceDigitado(ops, 'jo', 1), 1)
  assert.equal(indiceDigitado(ops, 'jon', 1), 2)
})
