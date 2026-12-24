import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { CORES, COR_MARCA_PADRAO, corValida } from '../lib/caderno/cores.ts'

const ler = (caminho) => readFileSync(new URL(`../${caminho}`, import.meta.url), 'utf8')
const css = ler('styles/discipulei-dark.css')

test('paleta: seis tons, amarelo e laranja na frente, verde continua o padrão', () => {
  assert.deepEqual([...CORES], ['amarelo', 'laranja', 'verde', 'azul', 'rosa', 'grafite'])
  assert.equal(COR_MARCA_PADRAO, 'verde')
  assert.equal(corValida('amarelo'), 'amarelo')
  assert.equal(corValida('laranja'), 'laranja')
  assert.equal(corValida('dourado'), null)
})

function tokens(seletor) {
  const bloco = new RegExp(`^${seletor} \\{([\\s\\S]*?)^\\}`, 'm').exec(css)[1]
  return Object.fromEntries([...bloco.matchAll(/--([a-z0-9-]+):\s*(#[0-9a-f]{6});/g)].map((m) => [m[1], m[2]]))
}

function luminancia(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

function contraste(a, b) {
  const [x, y] = [luminancia(a), luminancia(b)].sort((m, n) => n - m)
  return (x + 0.05) / (y + 0.05)
}

for (const [tema, seletor] of [['claro', ':root'], ['escuro', '\\.dark']]) {
  test(`tema ${tema}: todo tom tem token e contraste >= 4,5:1`, () => {
    const t = tokens(seletor)
    for (const cor of CORES) {
      assert.ok(t[`marca-${cor}`], `--marca-${cor}`)
      assert.ok(t[`cor-${cor}`], `--cor-${cor}`)
    }
    const marcas = CORES.map((c) => t[`marca-${c}`])
    for (const texto of [t.text, ...CORES.map((c) => t[`cor-${c}`])]) {
      for (const fundo of [t.page, t.panel, t.surface, ...marcas]) {
        assert.ok(contraste(texto, fundo) >= 4.5, `${texto} sobre ${fundo}: ${contraste(texto, fundo).toFixed(2)}`)
      }
    }
  })
}

test('toda família de regras [data-cor] cobre os tons novos', () => {
  for (const cor of ['amarelo', 'laranja']) {
    for (const regra of [
      `mark.caderno-marca[data-cor='${cor}'] { background-color: var(--marca-${cor}); }`,
      `span.caderno-cor[data-cor='${cor}'] { color: var(--cor-${cor}); }`,
      `:is(.caderno-marca-amostra, .caderno-amostra-marca)[data-cor='${cor}'] { background-color: var(--marca-${cor}); }`,
      `:is(.caderno-cor-amostra)[data-cor='${cor}'] { color: var(--cor-${cor}); }`,
      `.caderno-amostra-cor[data-cor='${cor}'] { background-color: var(--cor-${cor}); }`,
    ]) {
      assert.ok(css.includes(regra), regra)
    }
  }
})

test('nomes dos tons novos nos quatro idiomas e na busca do menu "/"', () => {
  for (const idioma of ['pt', 'en', 'es', 'ar']) {
    const { cores, cmd_desc } = JSON.parse(ler(`locales/${idioma}.json`)).caderno_editor
    for (const cor of CORES) assert.ok(cores[cor], `${idioma}: ${cor}`)
    assert.ok(cmd_desc.cor_texto.toLowerCase().includes(cores.laranja.toLowerCase()), `${idioma}: descrição`)
  }
  assert.match(ler('lib/caderno/comandos.ts'), /'amarelo', 'laranja'/)
})
