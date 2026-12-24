import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

// Busca por tema (docs/superpowers/plans/2026-12-24-busca-por-tema.md)
const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8').replace(/\r\n/g, '\n')
const json = (idioma) => JSON.parse(ler(`locales/${idioma}.json`))

const TEMAS = [
  'medo', 'ansiedade', 'tristeza', 'solidao', 'perdao', 'culpa', 'forca', 'paz', 'esperanca', 'fe', 'amor',
  'casamento', 'familia', 'provisao', 'trabalho', 'doenca', 'raiva', 'tentacao', 'sabedoria', 'gratidao',
  'salvacao', 'morte', 'sofrimento', 'oracao',
]

test('serviço manda exato só quando pedido', () => {
  assert.match(ler('services/search/search.ts'), /if \(params\.exato\) q\.set\('exato', 'true'\)/)
})

test('página lê x=1 e passa exato para a busca', () => {
  const fonte = ler('components/Busca/BuscaBiblia.tsx')
  assert.match(fonte, /params\.get\('x'\) === '1'/)
  assert.match(fonte, /exato[,: ]/)
})

test('linha do tema com a saída para as palavras e a volta', () => {
  const fonte = ler('components/Busca/BuscaBiblia.tsx')
  assert.ok(fonte.includes("t('busca.por_tema'"))
  assert.ok(fonte.includes("t('busca.so_as_palavras')"))
  assert.ok(fonte.includes("t('busca.buscar_por_tema'"))
  assert.ok(fonte.includes("atualizar({ x: '1', page: null })"))
  assert.ok(fonte.includes('atualizar({ x: null, page: null })'))
  assert.ok(fonte.includes('t(`busca.temas.${'))
})

test('resposta da API tipada com tema', () => {
  const fonte = ler('components/Busca/ResultadosBiblicos.tsx')
  assert.match(fonte, /tema\?: string\[\]/)
  assert.match(fonte, /por_tema\?: boolean/)
})

test('textos do tema nos quatro idiomas', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const b = json(idioma).busca
    for (const k of ['por_tema', 'so_as_palavras', 'buscar_por_tema']) assert.ok(b[k], `${idioma}: busca.${k}`)
    assert.ok(b.por_tema.includes('{{temas}}') && b.buscar_por_tema.includes('{{temas}}'), idioma)
    for (const id of TEMAS) assert.ok(b.temas?.[id], `${idioma}: busca.temas.${id}`)
  }
})

test('linha do tema também quando não há resultado', () => {
  const fonte = ler('components/Busca/BuscaBiblia.tsx')
  assert.match(fonte, /const linhaTema =/)
  assert.ok(fonte.split('{linhaTema}').length - 1 >= 2)
})

test('busca nova sai do modo só as palavras', () => {
  const fonte = ler('components/Busca/BuscaBiblia.tsx')
  const inicio = fonte.indexOf('const enviar = ')
  assert.match(fonte.slice(inicio, fonte.indexOf('\n  }\n', inicio)), /atualizar\(\{ q: texto, page: null, v, x: null \}\)/)
})

test('busca geral mostra o tema e a saída para as palavras', () => {
  const fonte = ler('app/orgs/[orgslug]/(withmenu)/search/page.tsx')
  assert.ok(fonte.includes("t('busca.por_tema'"))
  assert.ok(fonte.includes("t('busca.so_as_palavras')"))
  assert.ok(fonte.includes('&x=1'))
})
