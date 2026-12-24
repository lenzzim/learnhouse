import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  CHAVE_RECENTES,
  MAX_RECENTES,
  adicionarRecente,
  lerRecentes,
} from '../lib/biblia/recentes.ts'
import { rotaLeitorBiblia } from '../lib/discipulei/nav.ts'

const r = (livroId, capitulo) => ({ livroId, capitulo })

test('constantes dos recentes', () => {
  assert.equal(CHAVE_RECENTES, 'discipulei_biblia_recentes')
  assert.equal(MAX_RECENTES, 5)
})

test('adicionarRecente põe o item numa lista vazia', () => {
  assert.deepEqual(adicionarRecente([], r('JHN', 3)), [r('JHN', 3)])
})

test('adicionarRecente sobe o repetido ao topo sem duplicar', () => {
  const lista = [r('GEN', 1), r('JHN', 3), r('PSA', 23)]
  assert.deepEqual(adicionarRecente(lista, r('JHN', 3)), [r('JHN', 3), r('GEN', 1), r('PSA', 23)])
})

test('adicionarRecente corta em 5 e tira o mais antigo', () => {
  const lista = [r('GEN', 1), r('GEN', 2), r('GEN', 3), r('GEN', 4), r('GEN', 5)]
  assert.deepEqual(adicionarRecente(lista, r('JHN', 3)), [
    r('JHN', 3),
    r('GEN', 1),
    r('GEN', 2),
    r('GEN', 3),
    r('GEN', 4),
  ])
})

test('lerRecentes devolve [] para vazio, JSON quebrado ou que não é lista', () => {
  assert.deepEqual(lerRecentes(null), [])
  assert.deepEqual(lerRecentes('x{'), [])
  assert.deepEqual(lerRecentes('{"a":1}'), [])
})

test('lerRecentes descarta livro desconhecido e capítulo fora do livro', () => {
  const bruto =
    '[{"livroId":"XXX","capitulo":1},{"livroId":"JHN","capitulo":99},{"livroId":"JHN","capitulo":3}]'
  assert.deepEqual(lerRecentes(bruto), [r('JHN', 3)])
})

test('lerRecentes descarta itens malformados e corta em 5', () => {
  assert.deepEqual(
    lerRecentes('[null,1,{"livroId":"JHN","capitulo":0},{"livroId":"JHN","capitulo":1.5},{"livroId":"JHN","capitulo":"3"}]'),
    []
  )
  const seis = [1, 2, 3, 4, 5, 6].map((c) => r('GEN', c))
  assert.deepEqual(lerRecentes(JSON.stringify(seis)), seis.slice(0, 5))
})

test('rotaLeitorBiblia só no leitor', () => {
  assert.equal(rotaLeitorBiblia('/biblia'), true)
  assert.equal(rotaLeitorBiblia('/orgs/x/biblia'), true)
  assert.equal(rotaLeitorBiblia('/biblia/buscar'), false)
  assert.equal(rotaLeitorBiblia('/hoje'), false)
  assert.equal(rotaLeitorBiblia(null), false)
})

test('lerRecentes tira livro e capítulo repetidos, ficando o primeiro', () => {
  const bruto = JSON.stringify([r('JHN', 3), r('JHN', 3), r('GEN', 1)])
  assert.deepEqual(lerRecentes(bruto), [r('JHN', 3), r('GEN', 1)])
})
