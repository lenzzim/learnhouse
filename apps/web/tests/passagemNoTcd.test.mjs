// "Anotar" da passagem de hoje → TCD: os parâmetros da URL e o bloco citado.
// Rodar (a partir de apps/web): bun test tests/passagemNoTcd.test.mjs
//   ou node --import ./lib/caderno/testes/registrar.mjs --test tests/passagemNoTcd.test.mjs
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const { lerCitacaoDaUrl, montarCitacao, urlSemCitacao } = await import('../lib/discipulei/passagemNoTcd.ts')

const versos = [
  { numero: 1, texto: 'Primeiro.' },
  { numero: 2, texto: 'Segundo.' },
]

function fontes(extra = {}) {
  const lidas = []
  return {
    lidas,
    lerVersos: async (versao, ref) => {
      lidas.push([versao, ref.livroId, ref.capitulo])
      return { versos }
    },
    lerNomes: async () => ({ MRK: { nome: 'Marcos', abrev: 'Mc' } }),
    ...extra,
  }
}

const textos = (bloco) => bloco.content.map((p) => p.content[0].text)

test('URL: só vale com passagem e versão conhecidas; nunca lança', () => {
  const ok = lerCitacaoDaUrl('MRK.1.1-2', 'blivre')
  assert.equal(ok.versao.id, 'blivre')
  assert.deepEqual(ok.ref, { livroId: 'MRK', capitulo: 1, versoIni: 1, versoFim: 2 })
  for (const [citar, versao] of [
    [null, 'blivre'],
    ['MRK.1', null],
    ['XXX.1', 'blivre'],
    ['<script>', 'blivre'],
    ['MRK.999', 'blivre'],
    ['MRK.1', 'naoexiste'],
    ['MRK.1', '__proto__'],
  ]) {
    assert.equal(lerCitacaoDaUrl(citar, versao), null, `${citar} ${versao}`)
  }
})

test('versão aberta: o bloco leva o texto e a referência', async () => {
  const f = fontes()
  const c = await montarCitacao(lerCitacaoDaUrl('MRK.1.1-2', 'blivre'), f)
  assert.equal(c.titulo, 'Marcos 1:1-2')
  assert.equal(c.bloco.type, 'blockquote')
  assert.deepEqual(textos(c.bloco), ['¹ Primeiro. ² Segundo.', '— Marcos 1:1-2 (BLIVRE)'])
  assert.deepEqual(f.lidas, [['blivre', 'MRK', 1]])
})

test('versão licenciada: só a referência, e o texto nem é pedido', async () => {
  const f = fontes()
  const c = await montarCitacao(lerCitacaoDaUrl('MRK.1.1-2', 'nvi'), f)
  assert.deepEqual(textos(c.bloco), ['— Marcos 1:1-2 (NVI)'])
  assert.deepEqual(f.lidas, [])
})

test('sem rede ou sem nomes: cita só a referência, com os nomes em português', async () => {
  const falha = async () => {
    throw new Error('rede')
  }
  const c = await montarCitacao(lerCitacaoDaUrl('MRK.1.1-2', 'blivre'), { lerVersos: falha, lerNomes: falha })
  assert.deepEqual(textos(c.bloco), ['— Marcos 1:1-2 (BLIVRE)'])
})

test('intervalo acima do limite de versículos: só a referência (como no leitor)', async () => {
  const f = fontes()
  const c = await montarCitacao(lerCitacaoDaUrl('MRK.1.1-40', 'blivre'), f)
  assert.deepEqual(textos(c.bloco), ['— Marcos 1:1-40 (BLIVRE)'])
})

test('tirar os parâmetros mantém o resto da URL', () => {
  assert.equal(urlSemCitacao('/caderno/tcd/2026-12-23', '?citar=MRK.1&versao=nvi'), '/caderno/tcd/2026-12-23')
  assert.equal(
    urlSemCitacao('/caderno/tcd/2026-12-23', '?a=1&citar=MRK.1&versao=nvi&b=2', '#x'),
    '/caderno/tcd/2026-12-23?a=1&b=2#x'
  )
})

test('PaginaTcd entrega pelo mecanismo do leitor, só com o TCD vazio, e limpa a URL', () => {
  const fonte = readFileSync(new URL('../components/Caderno/Paginas.tsx', import.meta.url), 'utf8')
  assert.match(fonte, /conteudoVazio\(nota\.content_json\)/)
  assert.match(fonte, /guardarCitacaoPendente\(/)
  assert.match(fonte, /destino: \{ tipo: 'tcd', data \}/)
  assert.match(fonte, /history\.replaceState\(null, '', urlSemCitacao\(/)
  assert.doesNotMatch(fonte, /NEXT_PUBLIC/)
})

const parada = () => new Promise(() => {})

test('fonte que nunca responde não prende o TCD: cita só a referência', { timeout: 2000 }, async () => {
  const c = await montarCitacao(lerCitacaoDaUrl('MRK.1.1-2', 'blivre'), { lerVersos: parada, lerNomes: parada }, 20)
  assert.deepEqual(textos(c.bloco), ['— Marcos 1:1-2 (BLIVRE)'])
})
