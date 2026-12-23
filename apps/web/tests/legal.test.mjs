import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  VERSOES_LEGAIS,
  IDADE_MINIMA,
  temIdadeMinima,
  lerCabecalho,
  validarCamposLegais,
  CODIGOS_PORTAO,
  EVENTO_PORTAO_LEGAL,
  chaveErroLegal,
} from '../lib/discipulei/legal.ts'

test('idade mínima é 16 e conta só a partir do mês seguinte ao aniversário', () => {
  assert.equal(IDADE_MINIMA, 16)
  assert.equal(temIdadeMinima('2010-12', new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('2010-12', new Date(2027, 0, 1)), true)
  assert.equal(temIdadeMinima('2010-11', new Date(2026, 11, 22)), true)
})

test('mês ausente ou inválido não tem idade mínima', () => {
  assert.equal(temIdadeMinima(null, new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima(undefined, new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('', new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('2010-13', new Date(2026, 11, 22)), false)
  assert.equal(temIdadeMinima('abc', new Date(2026, 11, 22)), false)
})

for (const [nome, arquivo] of [
  ['termos', 'content/legal/termos.md'],
  ['privacidade', 'content/legal/privacidade.md'],
]) {
  test(`cabeçalho de ${nome} bate com a versão vigente`, () => {
    const c = lerCabecalho(readFileSync(arquivo, 'utf8'))
    assert.equal(c.versao, VERSOES_LEGAIS[nome])
    assert.match(c.vigenteDesde, /^\d{4}-\d{2}-\d{2}$/)
    assert.ok(c.corpo.includes('PROPOSTA'))
    assert.ok(!c.corpo.startsWith('---'))
  })
}

test('lerCabecalho sem front matter devolve versão 0 e corpo inteiro', () => {
  const c = lerCabecalho('# Só texto')
  assert.equal(c.versao, 0)
  assert.equal(c.vigenteDesde, '')
  assert.equal(c.corpo, '# Só texto')
})

test('validarCamposLegais', () => {
  const hoje = new Date(2026, 11, 22)
  assert.deepEqual(
    validarCamposLegais({ birth_month: '', aceitou_termos: false, consentiu_fe: false }, hoje),
    {
      birth_month: 'legal.erros.mes_obrigatorio',
      aceitou_termos: 'legal.erros.aceite_obrigatorio',
      consentiu_fe: 'legal.erros.fe_obrigatoria',
    },
  )
  assert.deepEqual(
    validarCamposLegais({ birth_month: '2011-06', aceitou_termos: true, consentiu_fe: true }, hoje),
    { birth_month: 'legal.erros.menor_16' },
  )
  assert.deepEqual(
    validarCamposLegais({ birth_month: '1990-01', aceitou_termos: true, consentiu_fe: true }, hoje),
    {},
  )
})

test('portão e códigos de erro', () => {
  assert.deepEqual([...CODIGOS_PORTAO], ['TERMS_ACCEPTANCE_REQUIRED', 'ACCOUNT_BLOCKED_AGE'])
  assert.equal(EVENTO_PORTAO_LEGAL, 'discipulei:portao-legal')
  assert.equal(chaveErroLegal('UNDER_MIN_AGE'), 'legal.erros.under_min_age')
  for (const c of [
    'TERMS_ACCEPTANCE_REQUIRED', 'ACCOUNT_BLOCKED_AGE', 'TERMS_VERSION_OUTDATED',
    'FAITH_CONSENT_REQUIRED', 'BIRTH_MONTH_REQUIRED', 'UNDER_MIN_AGE', 'DELETION_FORBIDDEN',
    'DELETION_NOT_PENDING', 'DELETION_CONFIRMATION_MISMATCH', 'DELETION_REQUEST_NOT_FOUND',
    'USER_NOT_FOUND',
  ]) {
    assert.equal(chaveErroLegal(c), `legal.erros.${c.toLowerCase()}`)
  }
  assert.equal(chaveErroLegal('OUTRO'), null)
})

test('requests.ts dispara o evento do portão', () => {
  const src = readFileSync('services/utils/ts/requests.ts', 'utf8')
  assert.ok(src.includes('EVENTO_PORTAO_LEGAL'))
})
