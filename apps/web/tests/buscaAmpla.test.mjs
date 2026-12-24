import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

// Busca ampla (docs/superpowers/plans/2026-12-24-busca-ampla.md, Task 4)
const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')
const json = (idioma) => JSON.parse(ler(`locales/${idioma}.json`))

test('searchBible manda escopo só quando é versao', () => {
  const s = ler('services/search/search.ts')
  assert.match(s, /escopo\?: 'todas' \| 'versao'/)
  assert.match(s, /if \(params\.escopo === 'versao'\) q\.set\('escopo', 'versao'\)/)
})

test('caixa só na versão guardada na URL', () => {
  const b = ler('components/Busca/BuscaBiblia.tsx')
  assert.match(b, /params\.get\('e'\) === 'versao'/)
  assert.match(b, /type="checkbox"/)
  assert.match(b, /atualizar\(\{ e: [^}]*'versao'[^}]*page: null \}\)/)
  assert.match(b, /escopo: soNaVersao \? 'versao' : 'todas'/)
  assert.match(b, /t\('busca\.so_na_versao'/)
})

test('linha achado em, com bdi', () => {
  const r = ler('components/Busca/ResultadosBiblicos.tsx')
  assert.match(r, /t\('busca\.achado_em'/)
  assert.match(r, /<bdi>\s*<TextoDestacado texto=\{v\.trecho_achado\} destaques=\{v\.destaques_achado \?\? \[\]\} \/>\s*<\/bdi>/)
})

test('n de total só quando faltou palavra', () => {
  const r = ler('components/Busca/ResultadosBiblicos.tsx')
  const i = r.indexOf('v.palavras < v.total_palavras')
  assert.ok(i > 0)
  assert.ok(i < r.indexOf("t('busca.n_de_total_palavras'"))
})

test('rótulo por versículo', () => {
  assert.match(ler('components/Busca/ResultadosBiblicos.tsx'), /v\.versao_texto \?\?/)
})

test('chaves da busca ampla nos quatro idiomas', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const b = json(idioma).busca
    for (const k of ['so_na_versao', 'achado_em', 'n_de_total_palavras']) assert.ok(b[k], `${idioma}: busca.${k}`)
    assert.match(b.so_na_versao, /\{\{versao\}\}/)
    assert.match(b.achado_em, /\{\{versao\}\}/)
    assert.match(b.n_de_total_palavras, /\{\{n\}\}.*\{\{total\}\}/)
  }
  assert.match(json('pt').busca.biblia_dica, /espanhol/)
  assert.match(json('en').busca.biblia_dica, /Spanish/)
})
