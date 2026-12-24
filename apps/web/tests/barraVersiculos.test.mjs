import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

test('barra de seleção: nome curto à vista, nome completo para o leitor de tela', () => {
  const barra = ler('components/Biblia/BarraVersiculos.tsx')
  assert.match(barra, /<span className="truncate">\{p\.rotuloCurto\}<\/span>/)
  assert.doesNotMatch(barra, /<span className="truncate">\{p\.rotulo\}<\/span>/)
  assert.match(barra, /<p className="sr-only" aria-live="polite">\s*\{p\.rotulo\} —/)
  assert.match(barra, /t\('biblia\.acoes_selecao', \{ ref: p\.rotulo \}\)/)
})

test('o leitor monta o rótulo curto abreviado, com os nomes da versão', () => {
  const leitor = ler('components/Biblia/LeitorBiblia.tsx')
  assert.match(leitor, /rotuloSelecao\(livroInfo\.id, atual\.capitulo, selecao, nomes, true\)/)
  assert.match(leitor, /rotuloCurto=\{rotuloCurtoSel\}/)
})
