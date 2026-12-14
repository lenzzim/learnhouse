import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { CONSENT_TEXT_IS_DRAFT, mesesDeNascimento, eMaiorDeIdade } from '../lib/discipulei/consentimento.ts'

const hoje = new Date(2026, 11, 14) // 14/12/2026

test('maior de idade só a partir do mês seguinte ao do 18º aniversário', () => {
  assert.equal(eMaiorDeIdade('2008-12', hoje), false) // faz 18 neste mês
  assert.equal(eMaiorDeIdade('2008-11', hoje), true) // 18 completos no mês passado
  assert.equal(eMaiorDeIdade('2009-01', hoje), false)
})

test('nascido em 2008-12 já é maior de idade em 2027-01-01', () => {
  assert.equal(eMaiorDeIdade('2008-12', new Date(2027, 0, 1)), true)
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

const CHAVES_NOVAS = [
  'social.aceite.status_aceito',
  'social.aceite.status_revogado',
  'social.aceite.status_menor',
  'social.aceite.status_pendente',
  'social.aceite.ver_aviso',
  'social.aceite.corrigir_idade',
  'social.aceite.retirar',
  'social.aceite.confirmar_retirar',
  'social.aceite.retirar_sim',
  'social.aceite.cancelar',
  'social.aceite.aceito_toast',
  'social.aceite.retirado_toast',
  'social.pessoas.seguidores_publico_one',
  'social.pessoas.seguidores_publico_other',
]

function buscar(obj, caminho) {
  return caminho.split('.').reduce((o, k) => (o && typeof o === 'object' ? o[k] : undefined), obj)
}

test('test_i18n_keys_for_consent_exist_in_pt_en_es', () => {
  for (const lingua of ['pt', 'en', 'es']) {
    const json = JSON.parse(readFileSync(new URL(`../locales/${lingua}.json`, import.meta.url), 'utf8'))
    for (const chave of CHAVES_NOVAS) {
      const valor = buscar(json, chave)
      assert.equal(typeof valor, 'string', `${lingua}: falta ${chave}`)
      assert.ok(valor.trim().length > 0, `${lingua}: ${chave} vazia`)
    }
  }
})

const LINGUAS = ['ar','bn','de','en','es','fa','fr','hi','id','it','ja','ko','nl','pl','pt','ru','sk','th','tr','uk','vi','zh']
const carregar = (l) => JSON.parse(readFileSync(new URL(`../locales/${l}.json`, import.meta.url), 'utf8'))
const NOVOS = ['social.perfil.privacidade', 'social.pessoas.descricao', 'social.pessoas.vazio']
const MORTAS = ['social.perfil.aparecer', 'social.perfil.visivel_descricao', 'social.perfil.oculto_descricao']

test('chaves com texto antigo e falso ficam só em pt/en/es; nas outras línguas cai no fallback pt', () => {
  const pt = carregar('pt')
  for (const l of LINGUAS) {
    const json = carregar(l)
    for (const k of NOVOS) {
      const v = buscar(json, k)
      if (['pt', 'en', 'es'].includes(l)) assert.equal(typeof v, 'string', `${l}: falta ${k}`)
      else assert.equal(v, undefined, `${l}: ${k} deveria cair no fallback`)
    }
    for (const k of MORTAS) assert.equal(buscar(json, k), undefined, `${l}: chave morta ${k}`)
  }
  assert.doesNotMatch(buscar(pt, 'social.perfil.privacidade'), /Só você vê/)
})
