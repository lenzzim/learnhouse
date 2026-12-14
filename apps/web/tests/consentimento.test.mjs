import { test } from 'node:test'
import assert from 'node:assert/strict'
import { CONSENT_TEXT_IS_DRAFT, mesesDeNascimento, eMaiorDeIdade } from '../lib/discipulei/consentimento.ts'

const hoje = new Date(2026, 11, 14) // 14/12/2026

test('maior de idade só a partir do mês seguinte ao do 18º aniversário', () => {
  assert.equal(eMaiorDeIdade('2008-12', hoje), false) // faz 18 neste mês
  assert.equal(eMaiorDeIdade('2008-11', hoje), true) // 18 completos no mês passado
  assert.equal(eMaiorDeIdade('2009-01', hoje), false)
})

test('valor inválido não é maior de idade', () => {
  assert.equal(eMaiorDeIdade('', hoje), false)
  assert.equal(eMaiorDeIdade('abc', hoje), false)
  assert.equal(eMaiorDeIdade('2008-13', hoje), false)
})

test('meses de nascimento: 1.201 itens, do mês atual para trás, AAAA-MM', () => {
  const meses = mesesDeNascimento(hoje)
  assert.equal(meses.length, 1201)
  assert.equal(meses[0].valor, '2026-12')
  assert.equal(meses[1].valor, '2026-11')
  assert.equal(meses[12].valor, '2025-12')
  assert.equal(meses[1200].valor, '1926-12')
  for (const m of meses) assert.match(m.valor, /^\d{4}-\d{2}$/)
  const valores = meses.map((m) => m.valor)
  assert.deepEqual([...valores].sort().reverse(), valores)
  assert.ok(meses[0].rotulo.length > 0)
})

test('texto provisório ainda é rascunho', () => {
  assert.equal(CONSENT_TEXT_IS_DRAFT, true)
})
