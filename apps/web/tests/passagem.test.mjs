import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  chaveRespostas,
  focarComentarioPeloHash,
  urlLeitor,
  urlTcdComCitacao,
  versaoDoCartao,
} from '../lib/discipulei/passagem.ts'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

test('versão do cartão: a salva no leitor, se existir; senão a padrão', () => {
  assert.equal(versaoDoCartao('nvi', 'blivre'), 'nvi')
  assert.equal(versaoDoCartao('naoexiste', 'blivre'), 'blivre')
  assert.equal(versaoDoCartao(null, 'blivre'), 'blivre')
})

test('linha de respostas: convite com 0, contagem a partir de 1', () => {
  assert.deepEqual(chaveRespostas(0), { chave: 'passagem.primeira', count: 0 })
  assert.deepEqual(chaveRespostas(3), { chave: 'passagem.respostas', count: 3 })
})

test('links do leitor e do TCD', () => {
  assert.equal(urlLeitor('MRK.1.1-8'), '/biblia?ref=MRK.1.1-8')
  assert.equal(
    urlTcdComCitacao('2027-03-10', 'MRK.1.1-8', 'nvi'),
    '/caderno/tcd/2027-03-10?citar=MRK.1.1-8&versao=nvi'
  )
})

test('#comentar leva o foco ao campo de comentário; outro hash não', () => {
  const chamadas = []
  const campo = {
    focus: (o) => chamadas.push(['focus', o]),
    scrollIntoView: (o) => chamadas.push(['scroll', o]),
  }
  assert.equal(focarComentarioPeloHash('', campo), false)
  assert.equal(focarComentarioPeloHash('#v3', campo), false)
  assert.equal(focarComentarioPeloHash('#comentar', null), false)
  assert.equal(chamadas.length, 0)
  assert.equal(focarComentarioPeloHash('#comentar', campo), true)
  assert.deepEqual(chamadas, [
    ['focus', { preventScroll: true }],
    ['scroll', { block: 'center' }],
  ])
})

test('chaves passagem.* nos quatro idiomas, com plurais (o árabe tem seis)', () => {
  const chaves = ['titulo', 'continuar', 'ler', 'anotar', 'conversar', 'primeira', 'versao_aberta', 'respostas_one', 'respostas_other']
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { passagem } = JSON.parse(ler(`locales/${idioma}.json`))
    const extras = idioma === 'ar' ? ['respostas_zero', 'respostas_two', 'respostas_few', 'respostas_many'] : []
    for (const chave of [...chaves, ...extras]) assert.ok(passagem?.[chave], `${idioma}: passagem.${chave}`)
    assert.match(passagem.versao_aberta, /\{\{versao\}\}/)
  }
  const ar = JSON.parse(ler('locales/ar.json')).passagem
  for (const valor of Object.values(ar)) assert.match(valor, /[\u0600-\u06FF]/)
})
