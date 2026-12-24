import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { GUARDA_MENU_MS, podeAcionarMenu } from '../lib/discipulei/guardaMenu.ts'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

test('item de menu "⋯" só responde passados 400 ms da abertura', () => {
  assert.equal(GUARDA_MENU_MS, 400)
  assert.equal(podeAcionarMenu(1000, 1000), false)
  assert.equal(podeAcionarMenu(1000, 1399), false)
  assert.equal(podeAcionarMenu(1000, 1400), true)
  assert.equal(podeAcionarMenu(null, 1000), true)
})

// Captura no conteúdo (e não no item): pega também o que não repassa o
// onClick do item, como o "excluir" embrulhado no ConfirmationModal.
test('dropdown-menu.tsx guarda o conteúdo e o submenu desde a montagem', () => {
  const fonte = ler('components/ui/dropdown-menu.tsx')
  assert.match(fonte, /podeAcionarMenu\(abertoEm\.current, Date\.now\(\)\)/)
  assert.match(fonte, /e\.preventDefault\(\)\s+e\.stopPropagation\(\)/)
  assert.equal(fonte.match(/\{\.\.\.props\}\s+\{\.\.\.guarda\.props\}/g)?.length, 2)
  assert.equal(fonte.match(/\{guarda\.marca\}/g)?.length, 2)
})

for (const arquivo of ['components/Caderno/EditorNota.tsx', 'components/Caderno/ArvoreColecoes.tsx']) {
  test(`${arquivo}: o menu próprio usa a mesma guarda`, () => {
    const fonte = ler(arquivo)
    assert.match(fonte, /menuAbertoEm\.current = Date\.now\(\)/)
    assert.match(fonte, /if \(podeAcionarMenu\(menuAbertoEm\.current, Date\.now\(\)\)\) (f|op\.f)\(\)/)
  })
}
