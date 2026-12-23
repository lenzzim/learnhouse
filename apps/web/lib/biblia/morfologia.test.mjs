// node --test lib/biblia/morfologia.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'

import { morfologiaPorExtenso, strongVisivel } from './morfologia.ts'

test('hebraico: substantivo com gênero, número e estado', () => {
  assert.equal(morfologiaPorExtenso('HNcfsa', false), 'substantivo, feminino singular, absoluto')
  assert.equal(morfologiaPorExtenso('HNcmpc', false), 'substantivo, masculino plural, construto')
  assert.equal(morfologiaPorExtenso('HNpm', false), 'nome próprio (pessoa)')
  assert.equal(morfologiaPorExtenso('HNpl', false), 'nome próprio (lugar)')
})

test('hebraico: prefixos e sufixos separados por "/" viram partes ligadas por +', () => {
  assert.equal(morfologiaPorExtenso('HR/Ncfsa', false), 'preposição + substantivo, feminino singular, absoluto')
  assert.equal(morfologiaPorExtenso('HTd/Ncmsa', false), 'artigo + substantivo, masculino singular, absoluto')
  assert.equal(
    morfologiaPorExtenso('HNcmsc/Sp3ms', false),
    'substantivo, masculino singular, construto + sufixo pronominal, 3ª pessoa masculino singular'
  )
  assert.equal(morfologiaPorExtenso('HTo', false), 'marca de objeto direto')
  assert.equal(morfologiaPorExtenso('HRd/Ncmsa', false), 'preposição com artigo + substantivo, masculino singular, absoluto')
})

test('hebraico: verbo com tronco, conjugação e pessoa', () => {
  assert.equal(morfologiaPorExtenso('HVqp3ms', false), 'verbo qal, perfeito, 3ª pessoa masculino singular')
  assert.equal(
    morfologiaPorExtenso('Hc/Vqw3ms', false),
    'conjunção + verbo qal, imperfeito consecutivo, 3ª pessoa masculino singular'
  )
  assert.equal(morfologiaPorExtenso('HR/Vqcc', false), 'preposição + verbo qal, infinitivo construto')
  assert.equal(morfologiaPorExtenso('HVqrmsa', false), 'verbo qal, particípio ativo, masculino singular, absoluto')
  assert.equal(morfologiaPorExtenso('HVhi3mp', false), 'verbo hifil, imperfeito, 3ª pessoa masculino plural')
})

test('códigos do STEPBible além do OSHB: Nt (título) e conjugação u', () => {
  assert.equal(morfologiaPorExtenso('HNtmsa', false), 'substantivo (título), masculino singular, absoluto')
  assert.equal(
    morfologiaPorExtenso('HC/Vqu3mp', false),
    'conjunção + verbo qal, imperfeito conjuntivo, 3ª pessoa masculino plural'
  )
})

test('aramaico usa os troncos do aramaico', () => {
  assert.equal(morfologiaPorExtenso('AVqp3ms', false), 'verbo peal, perfeito, 3ª pessoa masculino singular')
})

test('grego: classes sem flexão', () => {
  assert.equal(morfologiaPorExtenso('CONJ', true), 'conjunção')
  assert.equal(morfologiaPorExtenso('PREP', true), 'preposição')
  assert.equal(morfologiaPorExtenso('PRT-N', true), 'partícula negativa')
  assert.equal(morfologiaPorExtenso('ADV', true), 'advérbio')
})

test('grego: substantivos, artigos e pronomes com caso, número e gênero', () => {
  assert.equal(morfologiaPorExtenso('N-ASF', true), 'substantivo, acusativo feminino singular')
  assert.equal(morfologiaPorExtenso('T-NSM', true), 'artigo, nominativo masculino singular')
  assert.equal(morfologiaPorExtenso('N-GSM-T', true), 'substantivo, genitivo masculino singular (título)')
  assert.equal(morfologiaPorExtenso('N-NSM-P', true), 'substantivo, nominativo masculino singular (nome de pessoa)')
  assert.equal(morfologiaPorExtenso('P-1GS', true), 'pronome pessoal, 1ª pessoa, genitivo singular')
  assert.equal(morfologiaPorExtenso('P-GSM', true), 'pronome pessoal, genitivo masculino singular')
})

test('grego: verbos com tempo, voz, modo e pessoa', () => {
  assert.equal(morfologiaPorExtenso('V-PAI-3S', true), 'verbo, presente ativo indicativo, 3ª pessoa do singular')
  assert.equal(morfologiaPorExtenso('V-2AAI-3S', true), 'verbo, aoristo (2º) ativo indicativo, 3ª pessoa do singular')
  assert.equal(morfologiaPorExtenso('V-PAP-NSM', true), 'verbo, presente ativo particípio, nominativo masculino singular')
  assert.equal(morfologiaPorExtenso('V-AAN', true), 'verbo, aoristo ativo infinitivo')
})

test('grego: duas partes ligadas por +', () => {
  assert.equal(morfologiaPorExtenso('CONJ + G1565=D-ASM', true), 'conjunção + pronome demonstrativo, acusativo masculino singular')
})

test('código desconhecido ou vazio: null (a tela mostra o código cru)', () => {
  assert.equal(morfologiaPorExtenso('', false), null)
  assert.equal(morfologiaPorExtenso('ZZZ', true), null)
  assert.equal(morfologiaPorExtenso('HXq', false), null)
})

test('strongVisivel tira a letra de desambiguação do STEPBible', () => {
  assert.equal(strongVisivel('H7225G'), 'H7225')
  assert.equal(strongVisivel('G1722'), 'G1722')
  assert.equal(strongVisivel('H0001H'), 'H0001')
})
