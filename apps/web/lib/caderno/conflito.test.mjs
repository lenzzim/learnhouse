// Conflito de edição entre aparelhos (servidor da sincronização, parte 2):
// decidir entre reenviar, adotar a versão do servidor ou guardar uma cópia.
// Rodar (a partir de apps/web):
//   node --import ./lib/caderno/testes/registrar.mjs --test lib/caderno/conflito.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'

const {
  mesmoConteudo, decidirConflito, carimbo, tituloCopia, propriedadesDaCopia, novoUuidNota,
} = await import('./conflito.ts')

const doc = (texto) => JSON.stringify({ type: 'doc', content: [{ type: 'paragraph', content: [{ type: 'text', text: texto }] }] })
const lado = (titulo, texto) => ({ titulo, json: doc(texto) })

test('mesmoConteudo trata vazio e doc vazio como iguais', () => {
  assert.equal(mesmoConteudo('', '{"type":"doc","content":[{"type":"paragraph"}]}'), true)
  assert.equal(mesmoConteudo('   ', ''), true)
})

test('mesmoConteudo ignora a ordem das chaves', () => {
  assert.equal(mesmoConteudo('{"a":1,"b":2}', '{"b":2,"a":1}'), true)
})

test('mesmoConteudo vê texto diferente', () => {
  assert.equal(mesmoConteudo(doc('um'), doc('dois')), false)
  assert.equal(mesmoConteudo('não é json', 'não é json'), true)
  assert.equal(mesmoConteudo('não é json', 'outro'), false)
})

test('decidirConflito: servidor mudou só metadados → reenviar', () => {
  const base = lado('A', 'texto')
  assert.equal(decidirConflito({ base, local: lado('A', 'texto novo'), servidor: lado('A', 'texto') }), 'reenviar')
})

test('decidirConflito: aqui mudaram só propriedades → servidor', () => {
  const base = lado('A', 'texto')
  assert.equal(decidirConflito({ base, local: lado('A', 'texto'), servidor: lado('A', 'outro aparelho') }), 'servidor')
})

test('decidirConflito: texto mudou nos dois lados → copia', () => {
  const base = lado('A', 'texto')
  assert.equal(decidirConflito({ base, local: lado('A', 'daqui'), servidor: lado('A', 'de lá') }), 'copia')
})

test('decidirConflito: título mudou nos dois lados → copia', () => {
  const base = lado('A', 'texto')
  assert.equal(decidirConflito({ base, local: lado('B', 'texto'), servidor: lado('C', 'texto') }), 'copia')
})

test('carimbo', () => {
  assert.equal(carimbo(new Date(2026, 11, 14, 9, 5)), '14/12 09:05')
})

test('tituloCopia simples', () => {
  assert.equal(tituloCopia('Culto', 'cópia do computador, 14/12 09:05', 'Sem título'),
    'Culto (cópia do computador, 14/12 09:05)')
})

test('tituloCopia sem título', () => {
  assert.equal(tituloCopia('', 'cópia do computador, 14/12 09:05', 'Sem título'),
    'Sem título (cópia do computador, 14/12 09:05)')
  assert.equal(tituloCopia('   ', 'x', 'Sem título'), 'Sem título (x)')
})

test('tituloCopia cabe em 300', () => {
  const t = tituloCopia('x'.repeat(300), 'cópia do computador, 14/12 09:05', 'Sem título')
  assert.ok(t.length <= 300, String(t.length))
  assert.ok(t.endsWith(')'))
  assert.ok(t.includes('cópia do computador'))
})

test('propriedadesDaCopia troca conflito_de', () => {
  const out = propriedadesDaCopia(
    [{ key: 'tema', value: 'Graça' }, { key: 'Conflito_de', value: 'note_velho' }], 'note_novo', null,
  )
  const conflitos = out.filter((p) => p.key.toLowerCase() === 'conflito_de')
  assert.deepEqual(conflitos, [{ key: 'conflito_de', value: 'note_novo' }])
  assert.ok(out.some((p) => p.key === 'tema' && p.value === 'Graça'))
  assert.equal(out[0].key, 'conflito_de')
})

test('propriedadesDaCopia de TCD', () => {
  const out = propriedadesDaCopia([], 'note_x', '2026-12-10')
  const val = (k) => out.find((p) => p.key === k)?.value
  assert.equal(val('tcd_date_original'), '2026-12-10')
  assert.equal(val('data'), '2026-12-10')
  const comData = propriedadesDaCopia([{ key: 'data', value: '2026-12-01' }], 'note_x', '2026-12-10')
  assert.deepEqual(comData.filter((p) => p.key === 'data'), [{ key: 'data', value: '2026-12-01' }])
  const comDate = propriedadesDaCopia([{ key: 'date', value: '2026-12-02' }], 'note_x', '2026-12-10')
  assert.equal(comDate.some((p) => p.key === 'data'), false)
})

test('propriedadesDaCopia cabe em 30', () => {
  const locais = Array.from({ length: 30 }, (_, i) => ({ key: `k${i}`, value: String(i) }))
  const out = propriedadesDaCopia(locais, 'note_x', '2026-12-10')
  assert.equal(out.length, 30)
  assert.ok(out.some((p) => p.key === 'conflito_de'))
  assert.ok(out.some((p) => p.key === 'tcd_date_original'))
})

test('novoUuidNota tem o formato aceito pela API', () => {
  const re = /^note_[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/
  for (let i = 0; i < 20; i++) assert.match(novoUuidNota(), re)
})

// --- revisão final (achados C1, I2, M1, M2) ---

const { divergiuDaBase, propriedadesAposReenvio } = await import('./conflito.ts')

test('decidirConflito: local igual ao servidor (resposta perdida) → igual, sem cópia', () => {
  const base = lado('A', 'v1')
  assert.equal(decidirConflito({ base, local: lado('A', 'v2'), servidor: lado('A', 'v2') }), 'igual')
  assert.equal(decidirConflito({ base, local: lado('B', 'v1'), servidor: lado('B', 'v1') }), 'igual')
})

test('tituloCopia não corta emoji ao meio', () => {
  const sufixo = 'cópia do computador, 14/12 09:05'
  const espaco = 300 - ` (${sufixo})`.length
  // emoji (2 unidades UTF-16) começando na última posição que cabe
  const t = tituloCopia('x'.repeat(espaco - 1) + '🙏' + 'resto', sufixo, 'Sem título')
  assert.ok(t.length <= 300)
  assert.equal(t.isWellFormed(), true)
})

test('divergiuDaBase: servidor com título ou texto diferente da base', () => {
  const base = lado('A', 'x')
  assert.equal(divergiuDaBase(base, lado('A', 'x')), false)
  assert.equal(divergiuDaBase(base, lado('A', 'y')), true)
  assert.equal(divergiuDaBase(base, lado('B', 'x')), true)
  assert.equal(divergiuDaBase({ titulo: 'TCD', json: '' }, { titulo: 'TCD', json: doc('do celular') }), true)
})

test('propriedadesAposReenvio: adota as do servidor se aqui não mudaram', () => {
  const ultimas = [{ key: 'tema', value: 'Graça' }]
  const servidor = [{ key: 'tema', value: 'Fé' }]
  assert.deepEqual(propriedadesAposReenvio(ultimas, ultimas, servidor), servidor)
  const daqui = [{ key: 'tema', value: 'Amor' }]
  assert.deepEqual(propriedadesAposReenvio(daqui, ultimas, servidor), daqui)
  assert.deepEqual(propriedadesAposReenvio(ultimas, ultimas, undefined), [])
})
