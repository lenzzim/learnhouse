import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { revelar } from '../lib/discipulei/revelar.ts'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

const FOLHA = 'components/Discipulei/Folha/FolhaResponsiva.tsx'
const SELETOR = 'components/Biblia/SeletorCapitulo.tsx'

test('FolhaResponsiva é folha (Dialog) no celular e popover no computador', () => {
  const fonte = ler(FOLHA)
  assert.match(fonte, /data-seletor-conteudo/)
  assert.match(fonte, /@radix-ui\/react-dialog/)
  assert.match(fonte, /@radix-ui\/react-popover/)
  // Os gatilhos de celular/tablet só existem abaixo de lg.
  assert.match(fonte, /\(min-width: 1024px\)/)
  // Mesmo z-index e mesma volta do "voltar" do Android que o Seletor.
  assert.match(fonte, /Z_INDEX\.NAV_MENU \+ 1/)
  assert.match(fonte, /__seletorFolha/)
})

test('SeletorCapitulo lê os recentes, rola até o livro e é um acordeão', () => {
  const fonte = ler(SELETOR)
  assert.match(fonte, /lerRecentes/)
  assert.match(fonte, /CHAVE_RECENTES/)
  assert.match(fonte, /scrollIntoView\(\{ block: 'start' \}\)/)
  assert.match(fonte, /aria-expanded/)
  assert.match(fonte, /filtrarOpcoes/)
  assert.match(fonte, /motion-reduce:transition-none/)
})

test('sem cor de destaque e sem lados físicos (RTL)', () => {
  for (const caminho of [FOLHA, SELETOR]) {
    assert.doesNotMatch(ler(caminho), /amber|yellow|gradient|ml-|mr-|left-|right-/, caminho)
  }
})

test('biblia.recentes existe nos quatro idiomas', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { biblia } = JSON.parse(ler(`locales/${idioma}.json`))
    assert.ok(biblia.recentes, idioma)
  }
})

function elementoFalso(animacoes = []) {
  const rolagens = []
  return {
    rolagens,
    isConnected: true,
    getAnimations: () => animacoes,
    scrollIntoView: (opcoes) => rolagens.push(opcoes),
  }
}

test('a grade recém-aberta só é trazida à tela depois de ganhar a altura final', async () => {
  let terminar
  const el = elementoFalso([{ finished: new Promise((r) => (terminar = r)) }])
  const pronto = revelar(el, false)
  await Promise.resolve()
  assert.deepEqual(el.rolagens, [], 'ainda animando')
  terminar()
  await pronto
  assert.deepEqual(el.rolagens, [{ block: 'nearest', behavior: 'smooth' }])
})

test('com movimento reduzido a rolagem não é suave', async () => {
  const el = elementoFalso()
  await revelar(el, true)
  assert.deepEqual(el.rolagens, [{ block: 'nearest', behavior: 'auto' }])
})

test('se o livro é fechado no meio da animação, não rola', async () => {
  const cancelada = Promise.reject(new Error('cancelada'))
  cancelada.catch(() => {})
  const el = elementoFalso([{ finished: cancelada }])
  await revelar(el, false)
  const fora = { ...elementoFalso(), isConnected: false }
  await revelar(fora, false)
  assert.deepEqual([el.rolagens, fora.rolagens], [[], []])
})

test('o acordeão revela o livro aberto, sem perder a compensação de rolagem', () => {
  const alternar = ler(SELETOR).match(/function alternar[\s\S]*?\n  }\n/)?.[0] ?? ''
  assert.match(alternar, /listaRef\.current\.scrollTop \+=/)
  assert.match(alternar, /scrollTop \+=[\s\S]*revelar\(/)
  assert.match(alternar, /prefers-reduced-motion: reduce/)
})

test('os títulos do seletor estão em árabe', () => {
  const { biblia } = JSON.parse(ler('locales/ar.json'))
  for (const chave of ['livro', 'antigo_testamento', 'novo_testamento']) assert.match(biblia[chave], /[؀-ۿ]/, chave)
  for (const chave of ['capitulo', 'capitulo_n', 'anterior', 'proximo']) assert.doesNotMatch(biblia[chave] ?? '', /أصحاح/, chave)
})
