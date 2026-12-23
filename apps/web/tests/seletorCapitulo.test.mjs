import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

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
