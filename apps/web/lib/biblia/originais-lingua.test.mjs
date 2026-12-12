// apps/web/lib/biblia/originais-lingua.test.mjs
// Rodar (a partir de apps/web): node --test lib/biblia/originais-lingua.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { idiomaOriginal, glosaNaLingua, caminhoGlosas, caminhoLexicoTraduzido, chaveAvisoTraducao } from './original.ts'

test('idiomaOriginal normaliza a língua da interface', () => {
  assert.equal(idiomaOriginal('pt-BR'), 'pt')
  assert.equal(idiomaOriginal('pt'), 'pt')
  assert.equal(idiomaOriginal('es-419'), 'es')
  assert.equal(idiomaOriginal('en'), 'en')
  assert.equal(idiomaOriginal('ar'), 'en')
  assert.equal(idiomaOriginal(undefined), 'en')
})

test('glosaNaLingua cai no inglês quando falta ou está desalinhada', () => {
  assert.equal(glosaNaLingua('in/ days', 'em/ dias'), 'em/ dias')
  assert.equal(glosaNaLingua('in/ days', ''), 'in/ days')
  assert.equal(glosaNaLingua('in/ days', '  '), 'in/ days')
  const glosasDoVerso = ['e aconteceu,']           // lista mais curta que o versículo
  assert.equal(glosaNaLingua('in/ days', glosasDoVerso[1]), 'in/ days')
})

test('caminhos das traduções', () => {
  assert.equal(caminhoGlosas('RUT', 1, 'pt'), '/biblia-dados/original-pt/RUT/1.json')
  assert.equal(caminhoGlosas('RUT', 1, 'en'), null)
  assert.equal(caminhoLexicoTraduzido('H7225G', 'es'), '/biblia-dados/lexico-es/H/72.json')
  assert.equal(caminhoLexicoTraduzido('G21501', 'pt'), '/biblia-dados/lexico-pt/G/215.json')
  assert.equal(caminhoLexicoTraduzido('H7225G', 'en'), null)
  assert.equal(caminhoLexicoTraduzido('xyz', 'pt'), null)
})

test('aviso antes da revisão', () => {
  assert.equal(chaveAvisoTraducao(), 'biblia.aviso_traducao_ia')
})
