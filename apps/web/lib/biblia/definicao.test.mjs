// node --test lib/biblia/definicao.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'

import { limparDefinicao } from './definicao.ts'

test('tira o ":" solto do começo', () => {
  assert.equal(limparDefinicao(': começo<br>1) primeiro', 'pt', false), 'começo<br>1) primeiro')
  assert.equal(limparDefinicao(' :  beginning', 'en', false), 'beginning')
})

test('tira as marcas "__" do início das seções', () => {
  assert.equal(limparDefinicao('<b>ἐν</b>, <br> __I. De lugar<br>__(a) em', 'pt', true), '<b>ἐν</b>, <br> I. De lugar<br>(a) em')
})

test('em português, adapta a transliteração hebraica em itálico', () => {
  assert.equal(
    limparDefinicao('Também significa: <i>re.shit</i> (רֵאשִׁית ": best" H7225H)', 'pt', false),
    'Também significa: <i>reshit</i> (רֵאשִׁית ": best" H7225H)'
  )
})

test('itálico que não é transliteração fica como está', () => {
  assert.equal(limparDefinicao('com <i>abl.). </i>', 'pt', true), 'com <i>abl.). </i>')
  assert.equal(limparDefinicao('<i>prep</i>', 'pt', false), '<i>prep</i>')
})

test('fora do português, só limpa as marcas', () => {
  assert.equal(limparDefinicao('Also means: <i>re.shit</i>', 'en', false), 'Also means: <i>re.shit</i>')
})
