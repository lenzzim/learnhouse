// apps/web/lib/biblia/transliteracao.test.mjs
// Rodar (a partir de apps/web): node --test lib/biblia/transliteracao.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { transliteracaoNaLingua, hebraicoParaPt, gregoParaPt } from './transliteracao.ts'

test('hebraico: tira os pontos e as maiúsculas; tônica onde o português já lê, sem acento', () => {
  assert.equal(hebraicoParaPt('be.re.Shit'), 'bereshit')
  assert.equal(hebraicoParaPt("'E.lo.Him"), 'elohim')
  assert.equal(hebraicoParaPt("ve.'Et"), "ve'et")
  assert.equal(hebraicoParaPt('ri.Vai'), 'rivai')
  assert.equal(hebraicoParaPt("ha.'e.fOd"), "ha'efod")
  assert.equal(hebraicoParaPt("'a.Mad.ta"), 'amadta')
  assert.equal(hebraicoParaPt("ve.ya.Ge.a'"), 'veyagea')
})

test('hebraico: acento agudo quando a tônica não é a que o português lê sozinho', () => {
  assert.equal(hebraicoParaPt('ha.sha.Ma.yim'), 'hashamáyim')
  assert.equal(hebraicoParaPt("ha.'A.retz"), "ha'áretz")
  assert.equal(hebraicoParaPt("Ve.ne.'e.Na.shu"), "vene'enáshu")
  assert.equal(hebraicoParaPt('Chu.shi'), 'chúshi')
  assert.equal(hebraicoParaPt('Ti.ka.che.nu'), 'tíkachenu')
  assert.equal(hebraicoParaPt("yar.shi.'E.nu"), "yarshi'énu")
})

test('hebraico: h final mudo cai na sílaba tônica marcada (como em Torá)', () => {
  assert.equal(hebraicoParaPt("ba.Ra'"), 'bará')
  assert.equal(hebraicoParaPt("u.mal.khu.Tah'"), 'umalkhutá')
  assert.equal(hebraicoParaPt('ha.ye.Tah'), 'hayetá')
  assert.equal(hebraicoParaPt('Le.khah'), 'lekha')
})

test('hebraico: monossílabo sem acento; maqaf e espaço preservados', () => {
  assert.equal(hebraicoParaPt("'et"), 'et')
  assert.equal(hebraicoParaPt("lo'"), 'lo')
  assert.equal(hebraicoParaPt('Kol'), 'kol')
  assert.equal(hebraicoParaPt("va.'a.Sher-"), "va'asher-")
  assert.equal(hebraicoParaPt("'al-pe.Nei"), 'al-penei')
  assert.equal(hebraicoParaPt('be.re.Shit ba.Ra'), 'bereshit bará')
})

test('hebraico do léxico (sem tônica marcada): só tira os pontos; ph vira f', () => {
  assert.equal(hebraicoParaPt('o.khel'), 'okhel')
  assert.equal(hebraicoParaPt('akh.shaph'), 'akhshaf')
  assert.equal(hebraicoParaPt('ra.ah'), 'raah')
  assert.equal(hebraicoParaPt('hayah'), 'hayah')
})

test('grego: vogais longas ē e ō viram ê e ô (também maiúsculas)', () => {
  assert.equal(gregoParaPt('pisteuōn'), 'pisteuôn')
  assert.equal(gregoParaPt('zōēn'), 'zôên')
  assert.equal(gregoParaPt('Ēsaias'), 'Êsaias')
  assert.equal(gregoParaPt('Ōsēe'), 'Ôsêe')
  assert.equal(gregoParaPt('all᾽ echē'), 'all᾽ ekhê')
})

test('grego do léxico: espírito áspero no meio do ditongo vai para o começo', () => {
  assert.equal(gregoParaPt('ohutō, ohutōs'), 'houtô, houtôs')
  assert.equal(gregoParaPt('uhios'), 'huios')
  assert.equal(gregoParaPt('ehuriskō'), 'heuriskô')
  assert.equal(gregoParaPt('heneka, ehineken'), 'heneka, heineken')
  assert.equal(gregoParaPt('ahima'), 'haima')
  // h legítimo depois de vogal no meio da palavra fica
  assert.equal(gregoParaPt('ekhō'), 'ekhô')
})

test('grego: ch vira kh, ph vira f, rh vira r; o resto fica', () => {
  assert.equal(gregoParaPt('archē'), 'arkhê')
  assert.equal(gregoParaPt('tuchon'), 'tukhon')
  assert.equal(gregoParaPt('phanēs'), 'fanês')
  assert.equal(gregoParaPt('Rhōmaiōn'), 'Rômaiôn')
  assert.equal(gregoParaPt('Christos'), 'Khristos')
  assert.equal(gregoParaPt('Alpha'), 'Alfa')
  assert.equal(gregoParaPt('parrhēsia'), 'parrêsia')
  assert.equal(gregoParaPt('logos'), 'logos')
  assert.equal(gregoParaPt('theos'), 'theos')
})

test('transliteracaoNaLingua: só adapta em português', () => {
  assert.equal(transliteracaoNaLingua('ha.sha.Ma.yim', 'pt', false), 'hashamáyim')
  assert.equal(transliteracaoNaLingua('archē', 'pt', true), 'arkhê')
  assert.equal(transliteracaoNaLingua('ha.sha.Ma.yim', 'en', false), 'ha.sha.Ma.yim')
  assert.equal(transliteracaoNaLingua('archē', 'es', true), 'archē')
  assert.equal(transliteracaoNaLingua('', 'pt', false), '')
})
