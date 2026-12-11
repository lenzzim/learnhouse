// Testes da página do dia do Caderno.
// Rodar (a partir de apps/web):  node --test lib/caderno/dia.test.mjs
// .mjs pelo mesmo motivo de lib/biblia/referencias.test.mjs (TS5097).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { acaoTcd, tituloDoDia } from './dia.ts'

test('acaoTcd sem tcd é começar', () => {
  assert.equal(acaoTcd(null), 'comecar')
})

test('acaoTcd sem texto é começar', () => {
  assert.equal(acaoTcd({ excerpt: '  ' }), 'comecar')
})

test('acaoTcd com texto é abrir', () => {
  assert.equal(acaoTcd({ excerpt: 'Salmo 23: o Senhor é meu pastor' }), 'abrir')
})

test('tituloDoDia em pt-BR', () => {
  assert.equal(tituloDoDia('2026-12-14', 'pt-BR'), 'segunda-feira, 14 de dezembro')
})
