import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

const CARTAO = 'components/Discipulei/VersiculoDoDia/CartaoVersiculo.tsx'

test('cartao usa useTextoDoTrecho e mostra credito', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /import \{ useTextoDoTrecho \} from '@components\/Biblia\/useTextoDoTrecho'/)
  assert.match(fonte, /useTextoDoTrecho\(/)
  assert.match(fonte, /info\?\.fonte === 'licenciada' \|\| pronto\?\.recuou/)
  assert.match(fonte, /copyrightCurto/)
})

test('query troca no dia e no foco', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /queryKey: \['discipulei', 'versiculo-do-dia', diaBrasilia\(\)\]/)
  assert.match(fonte, /staleTime: 60 \* 60 \* 1000/)
  assert.match(fonte, /refetchOnWindowFocus: true/)
  assert.match(fonte, /retry: 1\b/)
})

test('anotar usa a versao mostrada', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /urlTcdComCitacao\([^\n]*data\.ref, pronto\.versao\)/)
})

test('anotar abre o TCD do dia local, como o cartao da passagem', () => {
  const chamada = ler(CARTAO).match(/urlTcdComCitacao\(.*/g)?.join('\n') ?? ''
  assert.match(chamada, /dataLocal\(\)/)
  assert.doesNotMatch(chamada, /diaBrasilia\(\)/)
})

test('cartao avisa quando cai na versao aberta', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /pronto\?\.recuou && info|pronto\.recuou && info/)
  assert.match(fonte, /t\('passagem\.versao_aberta', \{ versao: info\.nome \}\)/)
})

test('hoje mostra o versiculo antes da passagem', () => {
  const fonte = ler('app/orgs/[orgslug]/(withmenu)/hoje/hoje.tsx')
  const versiculo = fonte.indexOf('<CartaoVersiculo className="mt-8" />')
  const passagem = fonte.indexOf('<CartaoPassagem className="mt-8" />')
  assert.ok(versiculo >= 0, 'sem <CartaoVersiculo>')
  assert.ok(versiculo < passagem)
})

test('servico sem token', () => {
  const fonte = ler('services/biblia/versiculoDoDia.ts')
  assert.match(fonte, /biblia\/versiculo-do-dia/)
  assert.match(fonte, /errorHandling\(/)
  assert.doesNotMatch(fonte, /RequestBodyWithAuthHeader|Authorization/)
})

test('chaves nos quatro idiomas', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { versiculo_dia } = JSON.parse(ler(`locales/${idioma}.json`))
    for (const chave of ['titulo', 'ler_capitulo', 'anotar', 'erro_texto']) {
      assert.ok(versiculo_dia?.[chave], `${idioma}: versiculo_dia.${chave}`)
    }
  }
})

test('passagem segue com o hook movido', () => {
  const fonte = ler('components/Discipulei/Passagem/CartaoPassagem.tsx')
  assert.match(fonte, /import \{ useTextoDoTrecho \} from '@components\/Biblia\/useTextoDoTrecho'/)
  assert.doesNotMatch(fonte, /useTextoDaPassagem/)
})
