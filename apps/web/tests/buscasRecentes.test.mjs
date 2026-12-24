import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  MAX_BUSCAS,
  adicionarBusca,
  buscasDoAparelho,
  gravarBuscaNoAparelho,
  lerBuscas,
} from '../lib/biblia/buscasRecentes.ts'

// Buscas recentes (docs/superpowers/plans/2026-12-24-buscas-recentes.md)
const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

test('nova busca vai para o topo, sem espaços sobrando', () => {
  assert.deepEqual(adicionarBusca(['b', 'c'], '  a   b  '), ['a b', 'b', 'c'])
})

test('repetida sobe, sem diferença de maiúsculas', () => {
  assert.deepEqual(adicionarBusca(['amor', 'Fé'], 'fé'), ['fé', 'amor'])
})

test('guarda no máximo cinco', () => {
  assert.equal(MAX_BUSCAS, 5)
  let lista = []
  for (const b of ['b1', 'b2', 'b3', 'b4', 'b5', 'b6']) lista = adicionarBusca(lista, b)
  assert.deepEqual(lista, ['b6', 'b5', 'b4', 'b3', 'b2'])
})

test('curta ou vazia não entra', () => {
  assert.deepEqual(adicionarBusca(['x1'], 'a'), ['x1'])
  assert.deepEqual(adicionarBusca(['x1'], '   '), ['x1'])
})

test('corta em 200 caracteres', () => {
  assert.equal(adicionarBusca([], 'a'.repeat(250))[0].length, 200)
})

test('dado quebrado vira lista vazia', () => {
  assert.deepEqual(lerBuscas('{'), [])
  assert.deepEqual(lerBuscas('{"a":1}'), [])
  assert.deepEqual(lerBuscas(null), [])
  assert.deepEqual(lerBuscas('["amor", 3, "", "Amor", "fé"]'), ['amor', 'fé'])
})

test('sem navegador não quebra', () => {
  assert.deepEqual(buscasDoAparelho(), [])
  assert.doesNotThrow(() => gravarBuscaNoAparelho('amor'))
})

const campo = () => ler('components/Busca/CampoBuscaBiblia.tsx')

test('campo grava ao buscar, antes de navegar', () => {
  const c = campo()
  const buscar = c.slice(c.indexOf('const buscar = (q: string)'), c.indexOf('\n  }\n', c.indexOf('const buscar = (q: string)')))
  assert.ok(buscar.includes('gravarBuscaNoAparelho(q)'), 'grava')
  assert.ok(buscar.indexOf('gravarBuscaNoAparelho(q)') < buscar.indexOf('router.push'), 'antes do push')
})

test('lista só com o campo vazio', () => {
  const c = campo()
  assert.match(c, /valor\.trim\(\) === ''/)
  assert.match(c, /t\('busca\.recentes'\)/)
  assert.match(c, /onClick=\{\(\) => buscar\(/)
  assert.match(c, /<bdi/)
})

test('limpar devolve o foco ao campo', () => {
  const c = campo()
  const i = c.indexOf('limparBuscasDoAparelho()')
  assert.ok(i > 0)
  assert.ok(c.indexOf('.focus()', i) > i)
  assert.match(c, /aria-label=\{t\('busca\.limpar_recentes_rotulo'\)\}/)
})

test('página grava só no envio', () => {
  const b = ler('components/Busca/BuscaBiblia.tsx')
  assert.equal(b.split('gravarBuscaNoAparelho(').length - 1, 1)
  const enviar = b.slice(b.indexOf('const enviar'), b.indexOf('\n  }\n', b.indexOf('const enviar')))
  assert.ok(enviar.includes('gravarBuscaNoAparelho(texto)'))
})

test('chaves das buscas recentes nos quatro idiomas', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const b = JSON.parse(ler(`locales/${idioma}.json`)).busca
    for (const k of ['recentes', 'limpar_recentes', 'limpar_recentes_rotulo']) assert.ok(b[k], `${idioma}: busca.${k}`)
  }
})

test('folha de busca rola quando a lista não cabe (celular deitado)', () => {
  const fonte = ler('components/Biblia/BarraLeitor.tsx').replace(/\r\n/g, '\n')
  const inicio = fonte.indexOf('function Busca(')
  const trecho = fonte.slice(inicio, fonte.indexOf('\n}\n', inicio))
  assert.match(trecho, /className="[^"]*min-h-0[^"]*overflow-y-auto[^"]*"/)
})
