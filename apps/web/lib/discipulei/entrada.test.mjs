// node --test lib/discipulei/entrada.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { destinoLogin, fonteOg, lerVitrine, situacaoSessao } from './entrada.ts'

const resposta = (status, corpo) => ({
  ok: status >= 200 && status < 300,
  status,
  json: async () => {
    if (corpo instanceof Error) throw corpo
    return corpo
  },
})

const AREA = {
  community_uuid: 'community_a',
  name: 'Área A',
  secao: 'comunidade',
  ordem: 1,
  frase: 'Uma frase.',
  icone: 'sun',
  cor: 'ceu',
  thumbnail_image: null,
}

test('lerVitrine: 200 devolve as áreas só com os campos da vitrine', async () => {
  const areas = await lerVitrine(resposta(200, [{ ...AREA, description: 'longa', posts: 3 }]))
  assert.deepEqual(areas, [AREA])
})

test('lerVitrine: 403 (plano abaixo do Standard), erro ou corpo estranho viram lista vazia', async () => {
  assert.deepEqual(await lerVitrine(resposta(403, { detail: 'plan' })), [])
  assert.deepEqual(await lerVitrine(resposta(429, null)), [])
  assert.deepEqual(await lerVitrine(resposta(500, null)), [])
  assert.deepEqual(await lerVitrine(resposta(200, { nao: 'lista' })), [])
  assert.deepEqual(await lerVitrine(resposta(200, new Error('json quebrado'))), [])
  assert.deepEqual(await lerVitrine(resposta(200, [{ name: 'sem uuid' }, null, 'x'])), [])
  assert.deepEqual(await lerVitrine(null), [])
})

test('destinoLogin leva ao login com a volta (next) para a rota pedida', () => {
  assert.equal(destinoLogin('/community/x'), '/login?next=%2Fcommunity%2Fx')
  assert.equal(
    destinoLogin('/community/x/discussion/y'),
    '/login?next=%2Fcommunity%2Fx%2Fdiscussion%2Fy'
  )
  assert.equal(destinoLogin('/agenda'), '/login?next=%2Fagenda')
})

test('destinoLogin nunca volta para fora do site: cai em /', () => {
  for (const ruim of [
    'https://evil',
    '//evil',
    '/\\evil',
    '\\\\evil',
    'javascript:alert(1)',
    '/\tevil',
    '',
    null,
    undefined,
  ]) {
    assert.equal(destinoLogin(ruim), '/login?next=%2F', `entrada: ${JSON.stringify(ruim)}`)
  }
})

test('fonteOg: discussão usa o compartilhado e espaço usa a vitrine', () => {
  assert.equal(fonteOg('discussao'), 'compartilhado')
  assert.equal(fonteOg('espaco'), 'vitrine')
})

test('fonteOg: o resto nunca busca conteúdo', () => {
  assert.equal(fonteOg('comunidades'), 'fixa')
  for (const t of [null, undefined, '', 'generico', 'outro']) {
    assert.equal(fonteOg(t), 'generica')
  }
})

test('situacaoSessao: sem sessão nenhuma é visitante (vai ao login)', () => {
  assert.equal(situacaoSessao(null), 'visitante')
  assert.equal(situacaoSessao(undefined), 'visitante')
})

test('situacaoSessao: cookie de refresh sem access token é membro renovando (nunca login nem 404)', () => {
  assert.equal(situacaoSessao({ user: undefined, roles: [], tokens: undefined, unresolved: true }), 'renovando')
  assert.equal(situacaoSessao({ user: {}, tokens: {} }), 'renovando')
})

test('situacaoSessao: access token válido é membro logado', () => {
  assert.equal(situacaoSessao({ user: { id: 1 }, tokens: { access_token: 'tok' } }), 'logado')
})
