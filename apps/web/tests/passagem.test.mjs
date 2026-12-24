import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  chaveRespostas,
  conteudoVazio,
  diaBrasilia,
  esperaCartao,
  estadoDoCartao,
  focarComentarioPeloHash,
  lembrarCartao,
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

const CARTAO = 'components/Discipulei/Passagem/CartaoPassagem.tsx'

test('cartão: a barra da pergunta segue a direção da página (sem dir="auto" no parágrafo)', () => {
  const fonte = ler(CARTAO)
  const paragrafo = fonte.match(/<p[^>]*border-s-2[^>]*>/)?.[0] ?? ''
  assert.ok(paragrafo)
  assert.doesNotMatch(paragrafo, /dir=/)
  assert.match(fonte, /<bdi>\{passagem\.pergunta\}<\/bdi>/)
})

test('cartão: o título usa os nomes dos livros do idioma, com a referência da API de reserva', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /useNomesLivros\(montado \? versaoPadrao : null\)/)
  assert.match(fonte, /referencia \? formatarReferencia\(referencia, false, nomes\) : passagem\.referencia/)
  assert.match(fonte, /<bdi>\{titulo\}<\/bdi>/)
})

test('cartão: "Anotar" cita a versão mostrada, não a pedida', () => {
  assert.match(ler(CARTAO), /urlTcdComCitacao\(dataLocal\(\), passagem\.ref, pronto\?\.versao \?\? versao\)/)
})

test('TCD vazio: sem texto, ou só o parágrafo vazio; o resto não se toca', () => {
  assert.equal(conteudoVazio(''), true)
  assert.equal(conteudoVazio(null), true)
  assert.equal(conteudoVazio(undefined), true)
  assert.equal(conteudoVazio('{"type":"doc","content":[]}'), true)
  assert.equal(conteudoVazio('{"type":"doc","content":[{"type":"paragraph"}]}'), true)
  assert.equal(conteudoVazio('{"type":"doc","content":[{"type":"paragraph","content":[{"type":"text","text":"oi"}]}]}'), false)
  assert.equal(conteudoVazio('{"type":"doc","content":[{"type":"paragraph"},{"type":"paragraph"}]}'), false)
  assert.equal(conteudoVazio('{"type":"doc","content":[{"type":"horizontalRule"}]}'), false)
  assert.equal(conteudoVazio('texto solto, não é JSON'), false)
  assert.equal(conteudoVazio('null'), false)
})

function armazenamento() {
  const m = new Map()
  const guarda = {
    getItem: (k) => m.get(k) ?? null,
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
  }
  return () => guarda
}

test('o dia do cartão é o de Brasília', () => {
  assert.equal(diaBrasilia(new Date('2027-03-10T02:59:00Z')), '2027-03-09')
  assert.equal(diaBrasilia(new Date('2027-03-10T03:01:00Z')), '2027-03-10')
})

test('lugar reservado só se o último resultado do dia (por org) teve cartão', () => {
  const g = armazenamento()
  assert.equal(esperaCartao(g, 1, '2027-03-10'), false)
  lembrarCartao(g, 1, '2027-03-10', true)
  assert.equal(esperaCartao(g, 1, '2027-03-10'), true)
  assert.equal(esperaCartao(g, 2, '2027-03-10'), false)
  assert.equal(esperaCartao(g, 1, '2027-03-11'), false)
  lembrarCartao(g, 1, '2027-03-10', false)
  assert.equal(esperaCartao(g, 1, '2027-03-10'), false)
  const bloqueado = () => {
    throw new Error('SecurityError')
  }
  assert.doesNotThrow(() => lembrarCartao(bloqueado, 1, '2027-03-10', true))
  assert.equal(esperaCartao(bloqueado, 1, '2027-03-10'), false)
})

test('estado do cartão: 204 e falha não deixam buraco; refetch falho não esconde o que já está na tela', () => {
  const cartao = { ref: 'MRK.1.1-8' }
  assert.equal(estadoDoCartao(undefined, false, false), 'nada')
  assert.equal(estadoDoCartao(undefined, false, true), 'esqueleto')
  assert.equal(estadoDoCartao(undefined, true, true), 'nada')
  assert.equal(estadoDoCartao(null, false, true), 'nada')
  assert.equal(estadoDoCartao(cartao, false, false), 'cartao')
  assert.equal(estadoDoCartao(cartao, true, false), 'cartao')
})

test('cartão: usa o estado e a lembrança do dia', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /estadoDoCartao\(passagem, isError, esperado\)/)
  assert.match(fonte, /lembrarCartao\(guarda, orgId, diaBrasilia\(\), passagem !== null\)/)
  assert.match(fonte, /esperaCartao\(guarda, orgId, diaBrasilia\(\)\)/)
})

test('cartão: a leitura do texto tem prazo (cai na versão aberta ou no erro)', () => {
  // a leitura mora no hook que este cartão divide com o do versículo do dia
  assert.match(ler(CARTAO), /useTextoDoTrecho\(passagem\?\.ref\)/)
  assert.match(ler('components/Biblia/useTextoDoTrecho.ts'), /comPrazo\(getVersesComRecuo\(id, ref, acesso\), PRAZO_FONTE_MS\)/)
})

test('cartão: PWA retomada no dia seguinte busca de novo e refaz o link do TCD', () => {
  const fonte = ler(CARTAO)
  assert.match(fonte, /refetchOnWindowFocus: true/)
  // lido no render: cada busca (mesmo com a resposta igual ou falha) redesenha e recalcula dataLocal()
  assert.match(fonte, /const \{ data: passagem, isError, dataUpdatedAt, errorUpdatedAt \} = useQuery/)
})

test('cartão: sem pergunta guardada, o parágrafo dela não aparece', () => {
  assert.match(ler(CARTAO), /\{passagem\.pergunta && \(\s*<p[^>]*border-s-2/)
})
