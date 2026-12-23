import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { MOTIVOS, chaveDoMotivo } from '../lib/discipulei/sugestoes.ts'

const buscar = (obj, caminho) =>
  caminho.split('.').reduce((o, k) => (o && typeof o === 'object' ? o[k] : undefined), obj)

test('chaveDoMotivo mapeia os três motivos e cai em motivo_outro para valor desconhecido', () => {
  assert.equal(chaveDoMotivo('followed_by_following'), 'social.pessoas.sugeridas.motivo_followed_by_following')
  assert.equal(chaveDoMotivo('new_member'), 'social.pessoas.sugeridas.motivo_new_member')
  assert.equal(chaveDoMotivo('shared_space'), 'social.pessoas.sugeridas.motivo_shared_space')
  assert.equal(chaveDoMotivo('algo_novo'), 'social.pessoas.sugeridas.motivo_outro')
  assert.equal(chaveDoMotivo(''), 'social.pessoas.sugeridas.motivo_outro')
  assert.equal(chaveDoMotivo('constructor'), 'social.pessoas.sugeridas.motivo_outro')
})

test('MOTIVOS tem exatamente três itens', () => {
  assert.deepEqual([...MOTIVOS].sort(), ['followed_by_following', 'new_member', 'shared_space'])
})

test('chaves de i18n das sugeridas existem em pt, en e es, sem ranking', () => {
  const chaves = ['titulo', 'regiao', ...MOTIVOS.map((m) => `motivo_${m}`), 'motivo_outro']
  for (const lingua of ['pt', 'en', 'es']) {
    const json = JSON.parse(readFileSync(new URL(`../locales/${lingua}.json`, import.meta.url), 'utf8'))
    for (const c of chaves) {
      const v = buscar(json, `social.pessoas.sugeridas.${c}`)
      assert.equal(typeof v, 'string', `${lingua}: falta ${c}`)
      assert.ok(v.trim().length > 0)
      assert.doesNotMatch(v, /popular|mais seguid|most followed|top|m[aá]s seguid|ranking/i, `${lingua}: ${c} sugere ranking`)
    }
  }
})
