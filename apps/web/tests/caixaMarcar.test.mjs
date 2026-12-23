import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')

const USOS = [
  'components/Discipulei/Legal/CamposLegais.tsx',
  'components/Auth/CompleteSignupFields.tsx',
  'components/Auth/CustomSignupFields.tsx',
]

test('CaixaMarcar é um checkbox nativo, redesenhado, que repassa o ref', () => {
  const fonte = ler('components/Discipulei/Legal/CaixaMarcar.tsx')
  assert.match(fonte, /type="checkbox"/)
  assert.match(fonte, /appearance-none/)
  assert.match(fonte, /forwardRef/)
  assert.match(fonte, /\{\.\.\.props\}/)
  assert.match(fonte, /FOCO/)
  // FOCO zera --tw-outline-style: sem isto o anel some no tema claro.
  assert.match(fonte, /<input[\s\S]*?focus-visible:outline-solid[\s\S]*?\/>/)
  assert.doesNotMatch(fonte, /accent-|amber|yellow|gradient/)
})

test('CaixaMarcar vence o `.dark input` e o visto contrasta nos dois temas', () => {
  const fonte = ler('components/Discipulei/Legal/CaixaMarcar.tsx')
  // discipulei-dark.css está fora de @layer: sem `!` ele ganha das utilitárias.
  assert.match(fonte, /checked:bg-current!/)
  assert.match(fonte, /border-current!/)
  // O tema padrão é o escuro (currentColor claro): visto branco fixo sumiria.
  assert.match(fonte, /text-\[var\(--page\)\]/)
})

test('os pontos de cadastro e aceite usam CaixaMarcar, com alvo de toque de 44px', () => {
  for (const arquivo of USOS) {
    const fonte = ler(arquivo)
    assert.match(fonte, /import CaixaMarcar from '@components\/Discipulei\/Legal\/CaixaMarcar'/, arquivo)
    assert.doesNotMatch(fonte, /type="checkbox"/, arquivo)
    assert.doesNotMatch(fonte, /accent-/, arquivo)
    const caixas = fonte.match(/<CaixaMarcar\b/g) ?? []
    const rotulos = fonte.match(/<label className="[^"]*min-h-11[^"]*cursor-pointer[^"]*">/g) ?? []
    assert.equal(rotulos.length, caixas.length, arquivo)
    assert.equal(caixas.length, arquivo.endsWith('CamposLegais.tsx') ? 2 : 1, arquivo)
  }
})
